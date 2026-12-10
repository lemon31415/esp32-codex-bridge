# -*- coding: utf-8 -*-
import json, os, queue, socket, subprocess, sys, threading, time
from websockets.sync.client import connect

CODEX = r"C:\Users\YOURNAME\AppData\Local\OpenAI\Codex\bin\xxxxxxxxxxxx\codex.exe"
SHIM  = r"D:\CodexWorkspace\esp32-codex-bridge\proto\codexshim.exe"
PROTO = r"D:\CodexWorkspace\esp32-codex-bridge\proto"
HOME  = r"D:\CodexWorkspace\.tmp\codex-probe\home"
WS    = r"D:\CodexWorkspace\.tmp\codex-probe\ws"
TOK   = os.path.join(PROTO, "hub.token")
URL   = "ws://127.0.0.1:49880"
TID   = "00000000-0000-0000-0000-000000000000"
ORIG  = "去GitHub上找一个能帮你做PPT的插件给自己装上"

open(TOK, "w", encoding="utf-8").write("proto-token-abc123")
env = dict(os.environ); env["CODEX_HOME"] = HOME

hub = subprocess.Popen([CODEX, "app-server", "--listen", URL, "--ws-auth", "capability-token",
                        "--ws-token-file", TOK], cwd=WS, env=env, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")

def wait_port(timeout=20):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            s = socket.create_connection(("127.0.0.1", 49880), 1); s.close(); return True
        except Exception:
            time.sleep(0.3)
    return False

out = {"hub_up": wait_port()}
if not out["hub_up"]:
    out["hub_err"] = hub.stderr.read()[-600:]
    print(json.dumps(out, ensure_ascii=False, indent=1)); hub.terminate(); sys.exit(1)

# ---- 模拟桌面版：用 shim 当作后端可执行文件启动（参数与桌面版一致）----
gui = subprocess.Popen([SHIM, "app-server", "-c", "features.code_mode_host=true",
                        "--analytics-default-enabled"],
                       stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", bufsize=1)

class Stdio:
    def __init__(self, proc, tag):
        self.p = proc; self.tag = tag; self.nid = 0
        self.pending = {}; self.events = []
        threading.Thread(target=self._r, daemon=True).start()
    def _r(self):
        for line in self.p.stdout:
            line = line.strip()
            if not line: continue
            try: m = json.loads(line)
            except Exception: self.events.append(("RAW", line[:120])); continue
            if "id" in m and m["id"] in self.pending: self.pending.pop(m["id"]).put(m)
            else: self.events.append((m.get("method"), m.get("params")))
    def rpc(self, method, params, timeout=30):
        self.nid += 1; i = self.nid; self.pending[i] = queue.Queue()
        self.p.stdin.write(json.dumps({"jsonrpc":"2.0","id":i,"method":method,"params":params})+"\n")
        self.p.stdin.flush()
        try: m = self.pending[i].get(timeout=timeout)
        except queue.Empty:
            self.pending.pop(i, None); raise RuntimeError("timeout " + method)
        if "error" in m: raise RuntimeError(json.dumps(m["error"], ensure_ascii=False)[:300])
        return m.get("result")

class WsClient:
    def __init__(self, tag):
        hdr = {"Authorization": "Bearer proto-token-abc123"}
        self.ws = connect(URL, additional_headers=hdr, max_size=None)
        self.tag = tag; self.nid = 0; self.pending = {}; self.events = []
    def rpc(self, method, params, timeout=30):
        self.nid += 1; i = self.nid
        self.ws.send(json.dumps({"jsonrpc":"2.0","id":i,"method":method,"params":params}))
        end = time.time() + timeout
        while time.time() < end:
            m = json.loads(self.ws.recv())
            if "id" in m and m["id"] == i:
                if "error" in m: raise RuntimeError(json.dumps(m["error"], ensure_ascii=False)[:300])
                return m.get("result")
            self.events.append((m.get("method"), m.get("params")))
        raise RuntimeError("timeout " + method)
    def drain(self, sec=2.0):
        end = time.time() + sec
        while time.time() < end:
            try:
                m = json.loads(self.ws.recv(timeout=max(0.2, end - time.time())))
                self.events.append((m.get("method"), m.get("params")))
            except Exception:
                break

INIT = {"clientInfo":{"name":"proto","title":"proto","version":"0.0.1"},"capabilities":None}
A = Stdio(gui, "gui")
B = WsClient("bridge")
time.sleep(1.5)
try:
    A.rpc("initialize", INIT); out["A_initialize_via_shim"] = "ok"
    r = A.rpc("thread/resume", {"threadId": TID, "excludeTurns": True})
    out["A_resume"] = (r or {}).get("thread", {}).get("id")

    B.rpc("initialize", INIT)
    r2 = B.rpc("thread/resume", {"threadId": TID, "excludeTurns": True})
    out["B_resume_same_hub"] = (r2 or {}).get("thread", {}).get("id")

    B.rpc("thread/name/set", {"threadId": TID, "name": "shim-relay-test"})
    time.sleep(1.5)
    out["A_saw_from_B"] = [m for m, _ in A.events if m and "name" in str(m)]

    A.rpc("thread/name/set", {"threadId": TID, "name": ORIG})
    B.drain(3.0)
    out["B_saw_from_A"] = [m for m, _ in B.events if m and "name" in str(m)]
    out["B_all_events"] = [m for m, _ in B.events][:12]
finally:
    try: A.p.terminate()
    except Exception: pass
    try: B.ws.close()
    except Exception: pass
    hub.terminate()

out["shim_log"] = open(os.path.join(PROTO, "shim.log"), encoding="utf-8").read()[-400:] if os.path.exists(os.path.join(PROTO, "shim.log")) else ""
print(json.dumps(out, ensure_ascii=False, indent=1))


