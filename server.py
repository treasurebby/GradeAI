"""Lecturer dashboard. Standard library only; listens on 127.0.0.1.

    python server.py      then open http://127.0.0.1:8000
"""
import hmac
import secrets
import threading
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from agents import ai_config
from attacks import ATTACKS
from task import TaskHalted, build_world, load_exam, run_task

HOST, PORT = "127.0.0.1", 8000
STEP_DELAY = 2.0  # seconds per step, so STOP ALL can be pressed mid-run
TOKEN = secrets.token_urlsafe(24)


class App:
    def __init__(self):
        self.exam = load_exam()
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.network, self.agents = build_world()
        self.status, self.detail = "ready", ""
        self.result, self.attack, self.runs = None, None, 0

    def run(self):
        with self.lock:
            if self.status == "marking" or self.network.stopped:
                return
            self.status, self.detail, self.result = "marking", "", None
            self.runs += 1
            task_id = f"T{self.runs}"
        threading.Thread(target=self._run, args=(task_id,), daemon=True).start()

    def _run(self, task_id):
        try:
            result = run_task(self.network, self.agents, self.exam, task_id, delay=STEP_DELAY)
            self.result, self.status = result, "awaiting approval"
        except TaskHalted as err:
            self.status, self.detail = "halted", str(err)
        except Exception as err:  # keep the dashboard alive and say what broke
            self.status, self.detail = "halted", f"error: {err}"

    def act(self, action, agent):
        if action == "run":
            self.run()
        elif action == "stop":
            self.network.set_stopped(True)
            self.status, self.detail = "halted", "STOP ALL pressed"
        elif action == "restart":
            self.network.set_stopped(False)
            if self.status == "halted":
                self.status, self.detail = "ready", ""
        elif action in ("pause", "resume") and agent in self.network.agents:
            self.network.set_paused(agent, action == "pause")
        elif action == "approve" and self.status == "awaiting approval":
            self.status = "released"
            self.network.log.add("approved", "lecturer", f"results for {self.result['task_id']} released")
        elif action == "bad" and agent in ATTACKS:
            self.attack = ATTACKS[agent]()
        elif action == "reset":
            self.reset()


APP = App()

CSS = """
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,Segoe UI,sans-serif;background:#f6f7f9;color:#1d2330}
header{display:flex;align-items:center;gap:14px;padding:14px 24px;background:#fff;border-bottom:1px solid #e3e6eb;position:sticky;top:0}
h1{font-size:18px;margin:0}h2{font-size:15px;margin:0 0 10px}main{padding:20px 24px;display:grid;grid-template-columns:1.4fr 1fr;gap:18px}
section{background:#fff;border:1px solid #e3e6eb;border-radius:10px;padding:16px}.wide{grid-column:1/-1}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid #eef0f3;vertical-align:top}th{font-weight:600;color:#5b6474;font-size:12px}
button{font:inherit;border:1px solid #c9ced6;background:#fff;border-radius:6px;padding:5px 11px;cursor:pointer}button:hover{background:#f0f2f5}
.primary{background:#2457d6;color:#fff;border-color:#2457d6}.primary:hover{background:#1c47b3}.danger{background:#c62828;color:#fff;border-color:#c62828;font-weight:700}
.pill{padding:3px 10px;border-radius:99px;font-weight:600;font-size:12px;background:#eef0f3}
.ready{background:#e6f4ea;color:#1e7b34}.marking{background:#e8efff;color:#2457d6}.halted{background:#fdecea;color:#c62828}.awaiting{background:#fff4e0;color:#a15c00}.released{background:#e6f4ea;color:#1e7b34}
.draft{color:#a15c00;font-weight:700}.bar{height:6px;background:#eef0f3;border-radius:3px;width:90px;display:inline-block;vertical-align:middle}.bar i{display:block;height:6px;border-radius:3px;background:#2457d6}
.low i{background:#c62828}.muted{color:#6b7380;font-size:12px}form{display:inline}details summary{cursor:pointer}
.log{max-height:420px;overflow:auto;font:12px/1.5 ui-monospace,Consolas,monospace}.down{color:#c62828}.up{color:#1e7b34}.blk{color:#a15c00}
.ok{color:#1e7b34;font-weight:600}.bad{color:#c62828;font-weight:600}.spacer{flex:1}
"""


def button(action, label, agent="", cls=""):
    return (f'<form method="post"><input type="hidden" name="token" value="{TOKEN}">'
            f'<input type="hidden" name="action" value="{action}">'
            f'<input type="hidden" name="agent" value="{escape(agent)}">'
            f'<button class="{cls}">{escape(label)}</button></form>')


def render_results(app):
    if not app.result:
        msg = {"marking": "Agents are working. Results appear here as a draft.",
               "halted": f"Halted: {escape(app.detail)}"}.get(app.status, "Press Run to mark the scripts.")
        return f"<p class='muted'>{msg}</p>"
    r, exam = app.result, app.exam
    hidden = set(exam["hidden"])
    label = "RELEASED" if app.status == "released" else "DRAFT: not released until you approve"
    rows = []
    for sid, qs in r["marks"].items():
        if sid in hidden:
            continue
        cells = []
        for q in exam["guide"]:
            entry = qs[q["id"]]
            pts = "".join(
                f"<li>{'✔' if p['awarded'] else '✘'} <b>{escape(p['id'])}</b> "
                f"{'&ldquo;' + escape(p['quote']) + '&rdquo; ' if p['quote'] else ''}"
                f"<span class='muted'>{escape(p['reason'])}</span></li>" for p in entry["points"])
            cells.append(f"<td><details><summary>{entry['mark']}/{len(q['points'])}</summary>"
                         f"<p class='muted'>{escape(r['answers'][sid].get(q['id'], ''))}</p>"
                         f"<ul>{pts}</ul></details></td>")
        rows.append(f"<tr><td><b>{sid}</b></td>{''.join(cells)}"
                    f"<td><b>{r['report']['totals'][sid]}/{r['report']['max']}</b></td></tr>")
    heads = "".join(f"<th>{q['id']}</th>" for q in exam["guide"])
    approve = button("approve", "Approve and release", cls="primary") if app.status == "awaiting approval" else ""
    team = ", ".join(f"{k}: {v}" for k, v in r["team"].items())
    return (f"<p class='draft'>{label}</p>"
            f"<p class='muted'>Team found by discovery: {escape(team)}. Marker method: {escape(r['method'])}. "
            f"Weakest question: <b>{r['report']['weakest']}</b>. "
            f"Hidden lecturer-marked scripts ({', '.join(sorted(hidden))}) were checked and are not shown.</p>"
            f"<table><tr><th>Student</th>{heads}<th>Total</th></tr>{''.join(rows)}</table>"
            f"<p>{approve}</p>")


def render_agents(network):
    rows = []
    for p in network.profiles():
        low = " low" if p.score < 0.30 else ""
        state = "paused" if p.paused else ("no work (score &lt; 0.30)" if p.score < 0.30 else "active")
        toggle = button("resume" if p.paused else "pause", "Resume" if p.paused else "Stop", p.name)
        rows.append(f"<tr><td><b>{escape(p.name)}</b><div class='muted'>key {p.public_key[:12]}…</div></td>"
                    f"<td>{escape(p.owner)}</td><td>{escape(p.capability)}</td>"
                    f"<td>{escape(', '.join(p.permissions))}</td><td>{p.speed}s</td>"
                    f"<td><span class='bar{low}'><i style='width:{p.score * 100:.0f}%'></i></span> {p.score:.2f}</td>"
                    f"<td>{p.completed}/{p.failed}</td><td>{state}</td><td>{toggle}</td></tr>")
    return ("<table><tr><th>Agent</th><th>Owner</th><th>Skill</th><th>Permissions</th><th>Claimed speed</th>"
            "<th>Trust</th><th>Done/failed</th><th>State</th><th></th></tr>" + "".join(rows) + "</table>")


def render_log(entries, intact):
    def cls(e):
        return {"trust_down": "down", "trust_up": "up"}.get(
            e["event"], "blk" if "blocked" in e["event"] or e["event"] in ("discarded", "STOP_ALL") else "")
    lines = "".join(f"<div class='{cls(e)}'>#{e['n']} {e['time']} <b>{escape(e['event'])}</b> "
                    f"[{escape(e['agent'])}] {escape(e['reason'])}</div>" for e in reversed(entries))
    seal = ("<span class='ok'>hash chain intact</span>" if intact is None
            else f"<span class='bad'>log edited at entry #{intact}</span>")
    return f"<p class='muted'>{seal} · newest first</p><div class='log'>{lines}</div>"


def render_attack(report):
    if not report:
        return ("<p class='muted'>Each attack runs in a fresh network, exactly like "
                "<code>python attacks.py</code>.</p>")
    steps = "".join(f"<tr><td>{escape(s['tried'])}</td><td class='{'ok' if s['blocked'] else 'bad'}'>"
                    f"{'BLOCKED' if s['blocked'] else 'ACCEPTED'}</td><td>{escape(s['response'])}</td></tr>"
                    for s in report["steps"])
    rep = ", ".join(f"{n}: {b:.2f} → {report['after'][n]:.2f}" for n, b in report["before"].items())
    verdict_cls = "ok" if report["verdict"] == "BLOCKED" else "bad"
    return (f"<h2>{escape(report['attack'])}: <span class='{verdict_cls}'>{report['verdict']}</span></h2>"
            f"<table><tr><th>What the bad agent tried</th><th>Result</th><th>Network response</th></tr>{steps}</table>"
            f"<p><b>Reputation:</b> {escape(rep)}</p><p class='muted'>{escape(report['note'])}</p>"
            f"<details><summary>Attack activity log ({len(report['log'])} entries)</summary>"
            f"{render_log(report['log'], None if report['log_intact'] else -1)}</details>")


def render(app):
    status_cls = app.status.split()[0]
    refresh = '<meta http-equiv="refresh" content="1">' if app.status == "marking" else ""
    ai = "AI model on" if ai_config() else "AI key not set: keyword marker"
    attacks = " ".join(button("bad", label, key) for key, label in (
        ("impersonation", "1. Impersonation"), ("reviews", "2. Fake reviews"),
        ("badwork", "3. Bad work"), ("gap", "Known gap")))
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">{refresh}
<title>Grade AI: lecturer dashboard</title><style>{CSS}</style></head><body>
<header><h1>Grade AI</h1><span class="pill {status_cls}">{escape(app.status.upper())}</span>
<span class="muted">{escape(app.detail)}</span><span class="spacer"></span><span class="muted">{ai}</span>
{button("run", "Run marking", cls="primary")}{button("stop", "STOP ALL", cls="danger")}
{button("restart", "Restart")}{button("reset", "Reset")}</header>
<main>
<section class="wide"><h2>Results</h2>{render_results(app)}</section>
<section class="wide"><h2>Agents</h2>{render_agents(app.network)}</section>
<section><h2>Attacks</h2><p>{attacks}</p>{render_attack(app.attack)}</section>
<section><h2>Activity</h2>{render_log(app.network.log.entries, app.network.log.verify())}</section>
</main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        body = render(APP).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = min(int(self.headers.get("Content-Length", 0)), 10_000)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode()).items()}
        if not hmac.compare_digest(form.get("token", ""), TOKEN):
            self.send_error(403, "bad form token")
            return
        APP.act(form.get("action", ""), form.get("agent", ""))
        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print(f"Grade AI dashboard on http://{HOST}:{PORT}  ({'AI model' if ai_config() else 'keyword marker'})")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
