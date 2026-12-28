"""Independent verification of each step. The network runs these before any
reputation changes. Each returns (ok, reason)."""
from agents import summarise


def norm(text) -> str:
    return " ".join(str(text).lower().split())


def check_read(exam, payload):
    answers = payload.get("answers")
    if not isinstance(answers, dict):
        return False, "no answers returned"
    expected = {s["id"] for s in exam["scripts"]}
    if set(answers) != expected:
        return False, (f"missing students {sorted(expected - set(answers))}, "
                       f"invented students {sorted(set(answers) - expected)}")
    texts = {s["id"]: norm(s["text"]) for s in exam["scripts"]}
    for sid, qs in answers.items():
        for qid, text in qs.items():
            if not text or norm(text) not in texts[sid]:
                return False, f"{sid} {qid}: answer does not appear in the script"
    return True, f"{len(answers)} scripts split, every answer found in its script"


def check_mark(exam, answers, payload):
    if payload.get("error"):
        return False, payload["error"]
    marks = payload.get("marks")
    if not isinstance(marks, dict) or set(marks) != set(answers):
        return False, "missing or invented students in the marks"
    for sid, qs in marks.items():
        for q in exam["guide"]:
            entry = qs.get(q["id"]) if isinstance(qs, dict) else None
            if not isinstance(entry, dict) or not isinstance(entry.get("points"), list):
                return False, f"{sid} {q['id']}: no marks returned"
            points = entry["points"]
            ids = [p.get("id") for p in points if isinstance(p, dict)]
            if sorted(ids) != sorted(p["id"] for p in q["points"]):
                return False, f"{sid} {q['id']}: unknown or missing point ids {ids}"
            answer = norm(answers[sid].get(q["id"], ""))
            for p in points:
                if p.get("awarded") is True:
                    quote = norm(p.get("quote", ""))
                    if not quote or quote not in answer:
                        return False, (f"{sid} {p['id']}: quote "
                                       f"\"{p.get('quote', '')}\" is not in the answer")
            evidence = sum(1 for p in points if p.get("awarded") is True)
            if entry.get("mark") != evidence:
                return False, f"{sid} {q['id']}: mark {entry.get('mark')} but {evidence} quoted point(s)"
    for sid, expected in exam["hidden"].items():
        for qid, mark in expected.items():
            given = marks[sid][qid]["mark"]
            if given != mark:
                return False, (f"hidden lecturer-marked script {sid} {qid}: "
                               f"marker gave {given}, lecturer gave {mark}")
    return True, "every mark quoted from the answer; hidden scripts match the lecturer"


def check_report(exam, marks, payload):
    expected = summarise(exam["guide"], marks)
    for key in ("totals", "max", "weakest"):
        if payload.get(key) != expected[key]:
            return False, f"report {key} is wrong: got {payload.get(key)}, expected {expected[key]}"
    return True, f"totals add up; weakest question {expected['weakest']}"
