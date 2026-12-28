"""The agent network: owners, registry, discovery, message checks, reputation,
reviews, stop controls and a tamper-evident audit log.

Interfaces: register, discover, receive, reward, penalise, review,
set_paused, set_stopped.
"""
import hashlib
import threading
import time
from dataclasses import asdict, dataclass

from identity import canonical, verify

# Trust constants. Change these to tune how fast trust is earned and lost.
START_SCORE = 0.40   # every new agent starts here
MIN_SCORE = 0.30     # below this, discovery never picks the agent
GAIN = 0.10          # a verified success closes 10% of the gap to 1.0
PENALTY = 0.5        # a failure multiplies the score by this
REVIEW_GAIN = 0.05   # a valid review closes 5% of the gap to 1.0


class Rejected(Exception):
    """The network refused a request. The reason is in the message."""


@dataclass
class Profile:
    name: str
    owner: str
    capability: str
    permissions: list
    speed: float          # claimed seconds per job; only breaks score ties
    public_key: str
    score: float = START_SCORE
    paused: bool = False
    completed: int = 0
    failed: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def normalise_name(name: str) -> str:
    """Map look-alike names to one form: o->0, l/i->1, drop - . _ and spaces."""
    out = name.lower()
    for ch in "-._ ":
        out = out.replace(ch, "")
    return out.replace("o", "0").replace("l", "1").replace("i", "1")


class AuditLog:
    """Append-only log; each entry carries the hash of the one before it."""

    def __init__(self):
        self.entries: list[dict] = []

    def add(self, event: str, agent: str, reason: str) -> dict:
        prev = self.entries[-1]["hash"] if self.entries else "0" * 64
        entry = {
            "n": len(self.entries) + 1,
            "time": time.strftime("%H:%M:%S"),
            "event": event,
            "agent": agent,
            "reason": reason,
            "prev": prev,
        }
        entry["hash"] = self._hash(entry)
        self.entries.append(entry)
        return entry

    @staticmethod
    def _hash(entry: dict) -> str:
        fields = {k: v for k, v in entry.items() if k != "hash"}
        return hashlib.sha256(canonical(fields)).hexdigest()

    def verify(self) -> int | None:
        """Return the number of the first altered entry, or None if intact."""
        prev = "0" * 64
        for entry in self.entries:
            if entry["prev"] != prev or entry["hash"] != self._hash(entry):
                return entry["n"]
            prev = entry["hash"]
        return None


class Network:
    def __init__(self, approved_owners):
        self.approved_owners = set(approved_owners)
        self.agents: dict[str, Profile] = {}
        self.seen_nonces: set[str] = set()
        self.verified_work: dict[str, set] = {}   # task_id -> agents whose work passed
        self.reviews: list[dict] = []
        self.stopped = False
        self.log = AuditLog()
        self._lock = threading.RLock()

    # ---- registry -------------------------------------------------------
    def register(self, owner, name, public_key, capability, permissions, speed) -> Profile:
        with self._lock:
            if owner not in self.approved_owners:
                self.log.add("register_blocked", name, f"owner '{owner}' is not approved")
                raise Rejected(f"owner '{owner}' is not approved")
            key = normalise_name(name)
            for existing in self.agents:
                if normalise_name(existing) == key:
                    self.log.add("register_blocked", name,
                                 f"name looks like existing agent '{existing}'")
                    raise Rejected(f"'{name}' looks like existing agent '{existing}'")
            profile = Profile(name, owner, capability, list(permissions), speed, public_key)
            self.agents[name] = profile
            self.log.add("registered", name,
                         f"owner {owner}, can {capability}, may access {', '.join(permissions)}")
            return profile

    def profiles(self) -> list[Profile]:
        return list(self.agents.values())

    # ---- discovery ------------------------------------------------------
    def discover(self, capability, permission, requester, exclude=()) -> Profile | None:
        """Pick a partner: same capability, permission for the data, not paused,
        score >= MIN_SCORE. Highest score wins, then fastest claimed speed."""
        with self._lock:
            if self.stopped:
                return None
            candidates = [
                p for p in self.agents.values()
                if p.capability == capability and permission in p.permissions
                and not p.paused and p.score >= MIN_SCORE and p.name not in exclude
            ]
            if not candidates:
                self.log.add("discover_failed", requester,
                             f"no trusted, unpaused agent can '{capability}' on '{permission}'")
                return None
            best = max(candidates, key=lambda p: (p.score, -p.speed))
            self.log.add("discovered", requester,
                         f"chose {best.name} to {capability}: score {best.score:.2f}, "
                         f"claimed {best.speed}s, out of {len(candidates)} candidate(s)")
            return best

    # ---- messages -------------------------------------------------------
    def receive(self, message: dict) -> dict:
        """Accept a message only if the sender is registered, the signature
        matches the sender's key, the nonce is new and the network is running."""
        with self._lock:
            try:
                body = message["body"]
                sender, nonce = body["sender"], body["nonce"]
            except (KeyError, TypeError):
                self.log.add("message_blocked", "?", "malformed message")
                raise Rejected("malformed message")
            if self.stopped:
                self.log.add("discarded", sender, "network stopped: late result discarded")
                raise Rejected("network stopped")
            profile = self.agents.get(sender)
            if profile is None:
                self.log.add("message_blocked", sender, "unknown sender")
                raise Rejected(f"unknown sender '{sender}'")
            if not verify(profile.public_key, message):
                self.log.add("message_blocked", sender,
                             f"signature does not match {sender}'s registered key")
                forger = self._who_signed(message)
                if forger:
                    self.penalise(forger, f"signed a message pretending to be {sender}")
                raise Rejected(f"forged message: signature is not {sender}'s")
            if nonce in self.seen_nonces:
                self.log.add("message_blocked", sender, f"replayed nonce {nonce[:8]}...")
                raise Rejected("replayed message")
            if profile.paused:
                self.log.add("message_blocked", sender, "agent is paused by a person")
                raise Rejected(f"{sender} is paused")
            self.seen_nonces.add(nonce)
            self.log.add("message_ok", sender, f"signed message for task {body['task_id']}")
            return body

    def _who_signed(self, message) -> str | None:
        """A forged signature still verifies against the forger's own key."""
        for name, profile in self.agents.items():
            if verify(profile.public_key, message):
                return name
        return None

    # ---- reputation -----------------------------------------------------
    def reward(self, name, reason, gain=GAIN):
        with self._lock:
            p = self.agents[name]
            before = p.score
            p.score = round(p.score + gain * (1 - p.score), 4)
            p.completed += 1
            self.log.add("trust_up", name, f"{reason} ({before:.2f} -> {p.score:.2f})")

    def penalise(self, name, reason):
        with self._lock:
            p = self.agents[name]
            before = p.score
            p.score = round(p.score * PENALTY, 4)
            p.failed += 1
            self.log.add("trust_down", name, f"{reason} ({before:.2f} -> {p.score:.2f})")

    def record_verified(self, task_id, name):
        with self._lock:
            self.verified_work.setdefault(task_id, set()).add(name)

    def review(self, message: dict) -> None:
        """A review is a signed message {"review": subject}. It counts only if
        reviewer and subject both did verified work on that task and have
        different owners. A blocked review costs the reviewer."""
        body = self.receive(message)
        reviewer, task_id = body["sender"], body["task_id"]
        subject = body["payload"].get("review")
        with self._lock:
            if subject not in self.agents:
                raise Rejected(f"unknown subject '{subject}'")
            if reviewer == subject or self.agents[reviewer].owner == self.agents[subject].owner:
                self.log.add("review_blocked", reviewer, f"same owner as {subject}")
                self.penalise(reviewer, "tried a same-owner review")
                raise Rejected("reviewer and subject share an owner")
            done = self.verified_work.get(task_id, set())
            if reviewer not in done or subject not in done:
                self.log.add("review_blocked", reviewer,
                             f"no verified work with {subject} on task {task_id}")
                self.penalise(reviewer, "tried a review without verified shared work")
                raise Rejected("no proof of verified work together")
            self.reviews.append({"reviewer": reviewer, "subject": subject, "task_id": task_id})
            self.reward(subject, f"review from {reviewer} on task {task_id}", gain=REVIEW_GAIN)

    # ---- human control --------------------------------------------------
    def set_paused(self, name, paused: bool, by="lecturer"):
        with self._lock:
            self.agents[name].paused = paused
            self.log.add("paused" if paused else "resumed", name, f"by {by}")

    def set_stopped(self, stopped: bool, by="lecturer"):
        with self._lock:
            self.stopped = stopped
            self.log.add("STOP_ALL" if stopped else "restarted", by,
                         "all agent work halted" if stopped else "network running again")
