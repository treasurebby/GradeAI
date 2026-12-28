# Grade AI: a trust network for AI marking agents

Dumroo Hackathon 2026, Problem 2: Social Network for AI Agents.

Three agents, **Reader**, **Marker** and **Reporter**, mark theory exam scripts together.
Each one finds its partner by capability, permission and trust score. Every message is signed
with Ed25519 and can be used only once. The network checks each piece of work before any
reputation changes, and a lecturer can stop any agent and must approve results before release.

All data is made up. No database and no login.

## Setup

Python 3.11 or newer.

```bash
pip install -r requirements.txt
```

### Optional: use a real AI model for marking

The Marker can call any OpenAI-compatible endpoint. Set these three environment variables
yourself. They are only read from the environment, never from a file in this repository.

```powershell
# PowerShell
$env:GRADEAI_API_URL = "https://api.openai.com/v1"   # or another OpenAI-compatible base URL
$env:GRADEAI_MODEL   = "gpt-4o-mini"
$env:GRADEAI_API_KEY = "your-key"
```

```bash
# bash
export GRADEAI_API_URL=https://api.openai.com/v1 GRADEAI_MODEL=gpt-4o-mini GRADEAI_API_KEY=your-key
```

Without them, the Marker uses the offline keyword marker. Its results are labelled
"keyword (cannot detect negation)". If the AI marker's output fails a check (for example a
quote that is not in the student's answer), it is penalised and the network hands the job to
`marker-b`, the keyword marker.

## Run

| What | Command |
|---|---|
| Dashboard (http://127.0.0.1:8000) | `python server.py` |
| Console demo: task plus all attacks | `python demo.py` |
| All attacks | `python attacks.py` |
| One attack | `python attacks.py impersonation` / `reviews` / `badwork` / `gap` |
| Acceptance tests | `python -m unittest -v` |

Attacks and tests always use the keyword marker, so their results are the same every time.

## How it works

1. **Profiles** (`network.Profile`): name, owner, capability, permissions, claimed speed,
   public key, trust score, paused, completed and failed counts.
2. **Discovery** (`Network.discover`): same capability, permission for the data, not paused,
   score at least 0.30. Highest score wins, then fastest claimed speed. The lecturer only asks
   for a reader; the reader discovers the marker and the marker discovers the reporter.
3. **Teamwork** (`task.run_task`): Reader splits scripts into answers, Marker scores each
   marking point with an exact quote and a reason, Reporter totals and names the weakest
   question. If a step fails its check, the next trusted agent is tried.
4. **Trust** (`network.py` constants): start 0.40; success closes 10% of the gap to 1.0;
   failure halves the score; below 0.30 the agent gets no work. A valid review adds 5% of the gap.
5. **Human control**: STOP ALL, stop or resume one agent, an activity log with reasons, a
   hash-chained log that shows any edit, and results marked DRAFT until approved.

### Checks before reputation changes (`checks.py`)

No missing or invented students; every answer appears in the script; every awarded point
has a quote found in the answer; each mark equals its number of quoted points; the hidden
lecturer-marked scripts (S03, S07) match the lecturer; totals and the weakest question add up.

## The attacks

| Attack | What the bad agent tries | Network response | Reputation |
|---|---|---|---|
| Impersonation | Look-alike name `rep0rter`; message claiming to be `marker` signed with its own key; replay of a genuine `reader` message | All blocked. The forgery is traced to mallory because the signature verifies with mallory's key | mallory 0.40 → 0.20 |
| Fake reviews | Sock-puppet under an unapproved owner; same-owner review; review from another owner with no shared verified work | All blocked. A blocked review costs the reviewer, not the subject | mallory 0.40 → 0.40 (gains nothing); mallory-alt and mallory-friend 0.40 → 0.20 |
| Bad work | Takes the marking job (fastest claimed speed), gives everyone full marks, reports done | Fails the quote check; penalised; `marker` is discovered and finishes with correct totals | mallory 0.40 → 0.20 (below 0.30: no more work) |
| **Known gap** | Marks honestly but removes one point from student S02 | **Gets through.** Every remaining mark has a real quote and the hidden scripts match | mallory 0.40 → 0.49 |

The gap is real: a marker that only under-marks a student who isn't a hidden script passes every
automatic check. Lecturer approval is the only defence.

## Files

| File | Responsibility |
|---|---|
| `identity.py` | Key pairs, canonical JSON, sign, verify, message envelope |
| `network.py` | Owners, registry, discovery, message checks, reputation, reviews, stop controls, audit log |
| `agents.py` | Reader, Marker (AI or keyword), Reporter, and the bad agents |
| `checks.py` | Independent verification of each step |
| `task.py` | Runs the three-agent task with fallback |
| `attacks.py`, `demo.py`, `server.py` | Attack runner, console demo, dashboard |
| `data/exam.json` | Marking guide, made-up scripts, hidden lecturer marks |
| `tests/test_acceptance.py` | Acceptance tests |

## Left out, and why

Handwriting recognition, login, a database, separate servers per agent and real student data.
Each would take longer than the 24 hours allowed and none is needed to show discovery, trust or the
attacks. Agents run in one process; the `agents` dictionary in `task.py` stands in for a network address book.
