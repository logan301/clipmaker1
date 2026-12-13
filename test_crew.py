# Self-check: a fake provider on localhost; checks that a thread keeps the conversation and a failed call changes nothing.
import json, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

seen = []

class Fake(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.append(body)
        if body["model"] == "garbage":  # a proxy or error page answering in plain text
            self.send_response(200); self.end_headers(); self.wfile.write(b"OK"); return
        code, out = (429, {"error": "slow down"}) if body["model"] == "busy" else \
            (200, {"choices": [{"message": {"content": f"reply {len(body['messages'])}"}}]})
        self.send_response(code); self.end_headers(); self.wfile.write(json.dumps(out).encode())
    def log_message(self, *a): pass

srv = HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
home = tempfile.mkdtemp()
patch = f"import crew; crew.PROVIDERS['fake'] = ('http://127.0.0.1:{srv.server_port}', 'X', ''); "
run = lambda *a: subprocess.run([sys.executable, "-c", patch + "import sys; sys.argv=['crew.py',*sys.argv[1:]]; crew.ask(*sys.argv[2:])", *a],
                                cwd=Path(__file__).parent, env={"HOME": home, "NO_PROXY": "*"}, capture_output=True, text=True)

assert run("ask", "fake/m", "t1", "first").stdout.strip() == "reply 1"
assert run("ask", "fake/m", "t1", "fix it").stdout.strip() == "reply 3"
assert [m["content"] for m in seen[-1]["messages"]] == ["first", "reply 1", "fix it"]  # follow-up carried the history
saved = json.loads(Path(home, ".crew", "t1.json").read_text())
assert [m["content"] for m in saved] == ["first", "reply 1", "fix it", "reply 3"], saved
r = run("ask", "fake/busy", "t1", "again")
assert r.returncode != 0 and "429" in r.stderr, r
assert len(json.loads(Path(home, ".crew", "t1.json").read_text())) == 4  # failed call left the thread alone
crew_cmd = lambda *a: subprocess.run([sys.executable, "crew.py", *a], cwd=Path(__file__).parent, env={"HOME": home}, capture_output=True, text=True)
crew_cmd("me", "planning")
b = json.loads(crew_cmd("board").stdout)["agents"]
assert [r["job"] for r in b] == ["claude", "t1"], b  # Claude listed first
assert b[1]["status"] == "error" and b[1]["round"] == 3 and b[1]["doing"] == "first", b[1]
crew_cmd("ok", "t1")
assert json.loads(crew_cmd("board").stdout)["agents"][1]["status"] == "approved"
crew_cmd("new", "next task")
assert json.loads(crew_cmd("board").stdout) == {"task": "next task", "agents": []}
r = run("ask", "fake/garbage", "t2", "hello")
assert r.returncode != 0 and "failed" in r.stderr and "Traceback" not in r.stderr, r
assert json.loads(crew_cmd("board").stdout)["agents"][0]["status"] == "error"  # board shows the failure
print("ok")
