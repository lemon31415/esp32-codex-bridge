# -*- coding: utf-8 -*-
"""等待桌面版打开目标会话 -> 自动发送测试消息 -> 记录全部事件。"""
import json, os, time
from websockets.sync.client import connect

URL = "ws://127.0.0.1:49880"
TOKEN_FILE = r"D:\CodexWorkspace\esp32-codex-bridge\proto\hub.token"
TID = "00000000-0000-0000-0000-000000000000"
OUT = r"D:\CodexWorkspace\esp32-codex-bridge\proto"
EVENTS = os.path.join(OUT, "live-events.jsonl")
LOG = os.path.join(OUT, "live-test.log")
MSG = ("【双向测试】这是从外部桥接程序发到本会话的消息。请只回复一句：已收到双向测试。"
       "不要调用任何工具，不要读写文件，不要执行任何电脑任务。")

def log(m):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write("%s %s\n" % (time.strftime("%H:%M:%S"), m))

def rec(m):
    with open(EVENTS, "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": time.strftime("%H:%M:%S"), "method": m.get("method"),
                            "params": m.get("params")}, ensure_ascii=False)[:6000] + "\n")

tok = open(TOKEN_FILE, encoding="utf-8").read().strip()
ws = connect(URL, additional_headers={"Authorization": "Bearer " + tok}, max_size=None)
nid = 0

def rpc(method, params, timeout=30):
    global nid
    nid += 1; i = nid
    ws.send(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}))
    end = time.time() + timeout
    while time.time() < end:
        m = json.loads(ws.recv(timeout=max(0.2, end - time.time())))
        if m.get("id") == i:
            if "error" in m:
                raise RuntimeError(json.dumps(m["error"], ensure_ascii=False)[:300])
            return m.get("result")
        rec(m)
    raise RuntimeError("timeout " + method)

log("=== started, waiting for desktop to open thread ===")
rpc("initialize", {"clientInfo": {"name": "esp32-bridge", "title": "live", "version": "0.3.0"}, "capabilities": None})

deadline = time.time() + 900
opened = False
while time.time() < deadline:
    try:
        tl = rpc("thread/list", {"limit": 20}, timeout=20)
    except Exception as e:
        log("list error %r" % (e,)); time.sleep(2); continue
    st = None
    for t in (tl or {}).get("data") or []:
        if t.get("id") == TID:
            st = (t.get("status") or {}).get("type")
    log("status=%s" % st)
    if st and st != "idle":
        opened = True
        break
    time.sleep(2)

if not opened:
    log("TIMEOUT: desktop never opened the thread")
    raise SystemExit(0)

log("desktop opened the thread, sending in 3s")
time.sleep(3)
r = rpc("thread/resume", {"threadId": TID, "excludeTurns": True})
log("resumed %s" % (r or {}).get("thread", {}).get("id"))
ts = rpc("turn/start", {"threadId": TID, "input": [{"type": "text", "text": MSG}]})
log("turn started %s" % json.dumps((ts or {}).get("turn", {}).get("id")))

end2 = time.time() + 900
while time.time() < end2:
    try:
        m = json.loads(ws.recv(timeout=5))
    except Exception:
        continue
    rec(m)
    if m.get("method") == "turn/completed":
        log("turn completed")
log("done")
