"""Console demo: profiles, the three-agent task, every attack, log check.

    python demo.py
"""
from attacks import ATTACKS, print_report
from task import build_world, load_exam, run_task


def main():
    network, agents = build_world()
    exam = load_exam()
    print("== Agent profiles ==")
    for p in network.profiles():
        print(f"  {p.name:<9} owner {p.owner:<8} can {p.capability:<7} "
              f"may access {', '.join(p.permissions):<8} trust {p.score:.2f}")

    print("\n== Three agents mark the scripts ==")
    result = run_task(network, agents, exam)
    print(f"  team (found by discovery): {result['team']}")
    print(f"  marker method: {result['method']}")
    for e in network.log.entries:
        if e["event"] == "trust_down":
            print(f"  ! {e['agent']} failed and was replaced: {e['reason']}")
    for sid, total in result["report"]["totals"].items():
        tag = "  (hidden lecturer-marked check script)" if sid in exam["hidden"] else ""
        print(f"  {sid}: {total}/{result['report']['max']}{tag}")
    print(f"  weakest question: {result['report']['weakest']}   [DRAFT until the lecturer approves]")
    print("\n== Trust after the task ==")
    for p in network.profiles():
        print(f"  {p.name:<9} {p.score:.2f}")
    print(f"\n  audit log: {len(network.log.entries)} entries, "
          f"{'intact' if network.log.verify() is None else 'EDITED'}")

    for attack in ATTACKS.values():
        print_report(attack())


if __name__ == "__main__":
    main()
