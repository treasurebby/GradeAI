"""Runs the three-agent marking task. At each step the previous agent
discovers its partner through the network; if the partner's work fails the
check, it is penalised and the next trusted agent is tried."""
import json
import time
from pathlib import Path

from agents import Marker, Reader, Reporter, ai_config
from checks import check_mark, check_read, check_report
from network import Network, Rejected

DATA = Path(__file__).parent / "data" / "exam.json"
APPROVED_OWNERS = ["dept-cs", "ai-lab", "eve-lab", "fred-lab"]


class TaskHalted(Exception):
    """The task stopped before finishing (STOP ALL, or no trusted agent left)."""


def load_exam() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def build_world(use_ai=None):
    """The honest network: Reader, two Markers, Reporter. `agents` maps a name
    to the running agent, the way an address book maps a name to an endpoint."""
    use_ai = bool(ai_config()) if use_ai is None else use_ai
    network = Network(APPROVED_OWNERS)
    agents = {}
    for agent in (Reader("reader", "dept-cs", 1.0),
                  Marker("marker", "ai-lab", 2.0, use_ai=use_ai),
                  Marker("marker-b", "ai-lab", 3.0, use_ai=False),
                  Reporter("reporter", "dept-cs", 1.0)):
        agent.join(network)
        agents[agent.name] = agent
    return network, agents


def add_agent(network, agents, agent):
    agent.join(network)
    agents[agent.name] = agent
    return agent


def run_step(network, agents, task_id, requester, capability, permission,
             data, check, delay=0.0, before_receive=None):
    tried = []
    while True:
        if network.stopped:
            raise TaskHalted("STOP ALL pressed")
        profile = network.discover(capability, permission, requester, exclude=tried)
        if profile is None:
            raise TaskHalted("STOP ALL pressed" if network.stopped
                             else f"no trusted agent left to {capability}")
        tried.append(profile.name)
        message = agents[profile.name].work(task_id, data)
        if delay:
            time.sleep(delay)
        if before_receive:
            before_receive(profile.name)
        try:
            body = network.receive(message)
        except Rejected as err:
            if network.stopped:
                raise TaskHalted("STOP ALL pressed: late result discarded") from err
            continue
        ok, reason = check(body["payload"])
        if ok:
            network.reward(profile.name, f"{capability} verified: {reason}")
            network.record_verified(task_id, profile.name)
            return profile.name, body["payload"]
        network.penalise(profile.name, f"{capability} failed the check: {reason}")


def run_task(network, agents, exam, task_id="T1", delay=0.0, before_receive=None):
    """Reader -> Marker -> Reporter, each found by discovery, each checked."""
    network.log.add("task_started", "lecturer", f"task {task_id}: mark {len(exam['scripts'])} scripts")
    step = dict(network=network, agents=agents, task_id=task_id, delay=delay,
                before_receive=before_receive)

    reader, read = run_step(requester="lecturer", capability="read", permission="scripts",
                            data={"scripts": exam["scripts"]},
                            check=lambda p: check_read(exam, p), **step)
    answers = read["answers"]

    marker, marked = run_step(requester=reader, capability="mark", permission="scripts",
                              data={"guide": exam["guide"], "answers": answers},
                              check=lambda p: check_mark(exam, answers, p), **step)

    reporter, report = run_step(requester=marker, capability="report", permission="marks",
                                data={"guide": exam["guide"], "marks": marked["marks"]},
                                check=lambda p: check_report(exam, marked["marks"], p), **step)

    # The reporter worked with the marker on verified work, so its review counts.
    try:
        network.review(agents[reporter].identity.message(task_id, {"review": marker}))
    except Rejected as err:
        if network.stopped:
            raise TaskHalted("STOP ALL pressed") from err
    network.log.add("awaiting_approval", "lecturer", f"task {task_id}: draft results ready")
    return {"task_id": task_id, "team": {"read": reader, "mark": marker, "report": reporter},
            "answers": answers, "method": marked["method"], "marks": marked["marks"],
            "report": report}
