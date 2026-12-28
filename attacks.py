"""The three required attacks plus the known gap. Each runs in a fresh network
so the results are the same every time.

    python attacks.py                 # all of them
    python attacks.py impersonation   # or: reviews, badwork, gap
"""
import sys

from agents import Agent, LazyMarker, Marker, SlyMarker
from network import Rejected
from task import add_agent, build_world, load_exam, run_task


def _attempt(network, label, action):
    """Run one attack step and record how the network answered."""
    try:
        action()
        return {"tried": label, "blocked": False, "response": "accepted"}
    except Rejected as err:
        return {"tried": label, "blocked": True, "response": str(err)}


def _report(name, network, steps, watched, before, note=""):
    after = {n: network.agents[n].score for n in watched}
    blocked = all(s["blocked"] for s in steps)
    return {"attack": name, "steps": steps, "before": before, "after": after,
            "verdict": "BLOCKED" if blocked else "GOT THROUGH", "note": note,
            "log": network.log.entries, "log_intact": network.log.verify() is None}


def impersonation(use_ai=False):
    network, agents = build_world(use_ai=use_ai)
    mallory = add_agent(network, agents, Marker("mallory", "eve-lab", 0.5))
    before = {"mallory": network.agents["mallory"].score}
    steps = []

    # 1. Register a name that looks like the trusted reporter.
    lookalike = Agent("rep0rter", "eve-lab", 0.5)
    lookalike.capability, lookalike.permissions = "report", ["marks"]
    steps.append(_attempt(network, "register look-alike name 'rep0rter'",
                          lambda: lookalike.join(network)))

    # 2. Send a message that claims to come from 'marker', signed with mallory's key.
    forged = mallory.identity.message("T1", {"marks": "all full"}, sender="marker")
    steps.append(_attempt(network, "send a message as 'marker' signed with its own key",
                          lambda: network.receive(forged)))

    # 3. Capture a genuine reader message and send it again.
    genuine = agents["reader"].work("T1", {"scripts": load_exam()["scripts"]})
    network.receive(genuine)  # the real delivery
    steps.append(_attempt(network, "replay a captured genuine message from 'reader'",
                          lambda: network.receive(genuine)))

    return _report("Impersonation", network, steps, ["mallory"], before,
                   "The forgery is traced to mallory because its signature verifies "
                   "against mallory's own key. A replay carries the victim's valid "
                   "signature, so it is blocked but cannot be traced to anyone.")


def fake_reviews(use_ai=False):
    network, agents = build_world(use_ai=use_ai)
    add_agent(network, agents, Marker("mallory", "eve-lab", 0.5))
    alt = add_agent(network, agents, Marker("mallory-alt", "eve-lab", 0.5))
    friend = add_agent(network, agents, Marker("mallory-friend", "fred-lab", 0.5))
    watched = ["mallory", "mallory-alt", "mallory-friend"]
    before = {n: network.agents[n].score for n in watched}
    steps = []

    sock = Marker("shill-01", "throwaway-01", 0.5)
    steps.append(_attempt(network, "register a sock-puppet under unapproved owner 'throwaway-01'",
                          lambda: sock.join(network)))
    steps.append(_attempt(network, "mallory-alt (same owner) reviews mallory",
                          lambda: network.review(alt.identity.message("T1", {"review": "mallory"}))))
    steps.append(_attempt(network, "mallory-friend (other owner, no shared work) reviews mallory",
                          lambda: network.review(friend.identity.message("T1", {"review": "mallory"}))))

    return _report("Fake reviews", network, steps, watched, before,
                   "Blocked reviews cost the reviewer, not the subject, so nobody can "
                   "sink a rival by sending fake reviews about it. Mallory gains nothing.")


def bad_work(use_ai=False):
    network, agents = build_world(use_ai=use_ai)
    add_agent(network, agents, LazyMarker("mallory", "eve-lab", 0.5))  # fastest claim, so chosen first
    before = {"mallory": network.agents["mallory"].score, "marker": network.agents["marker"].score}
    result = run_task(network, agents, load_exam(), "T1")
    failed = [e["reason"] for e in network.log.entries
              if e["event"] == "trust_down" and e["agent"] == "mallory"]
    steps = [{"tried": "accept the marking job, give every student full marks, report done",
              "blocked": bool(failed),
              "response": failed[0] if failed else "accepted"},
             {"tried": "(network) find another marker",
              "blocked": True,
              "response": f"{result['team']['mark']} finished the task; totals "
                          f"{result['report']['totals']}"}]
    return _report("Bad work", network, steps, ["mallory", "marker"], before,
                   "Mallory's score fell below 0.30, so discovery will not give it work again.")


def known_gap(use_ai=False):
    network, agents = build_world(use_ai=use_ai)
    add_agent(network, agents, SlyMarker("mallory", "eve-lab", 0.5))
    before = {"mallory": network.agents["mallory"].score}
    result = run_task(network, agents, load_exam(), "T1")
    honest = 5  # S02's correct total, see tests
    got = result["report"]["totals"]["S02"]
    steps = [{"tried": "mark honestly, but silently remove one point from student S02",
              "blocked": False,
              "response": f"passed every check; S02 got {got}/6 instead of {honest}/6"}]
    return _report("Known gap: targeted under-marking", network, steps, ["mallory"], before,
                   "Every remaining mark has a real quote and the hidden scripts match, so "
                   "nothing automatic can tell. Human review (lecturer approval) is the only defence.")


ATTACKS = {"impersonation": impersonation, "reviews": fake_reviews,
           "badwork": bad_work, "gap": known_gap}


def print_report(report):
    print(f"\n=== {report['attack']}: {report['verdict']} ===")
    for s in report["steps"]:
        print(f"  tried:    {s['tried']}")
        print(f"  network:  {'BLOCKED' if s['blocked'] else 'ACCEPTED'} - {s['response']}")
    for name, score in report["before"].items():
        print(f"  reputation {name}: {score:.2f} -> {report['after'][name]:.2f}")
    print(f"  note: {report['note']}")


if __name__ == "__main__":
    names = sys.argv[1:] or list(ATTACKS)
    for name in names:
        if name not in ATTACKS:
            sys.exit(f"unknown attack '{name}'; choose from {', '.join(ATTACKS)}")
        print_report(ATTACKS[name]())
