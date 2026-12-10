# -*- coding: utf-8 -*-
"""双向实时测试：连上共享后端，恢复目标会话，发一条消息，然后持续记录所有事件。"""
import json, os, sys, time
from websockets.sync.client import connect

PORT = 49880
URL = "ws://127.0.0.1:%d" % PORT
TOKEN_FILE = r"D:\CodexWorkspace\esp32-codex-bridge\proto\hub.token"
TID = "00000000-0000-0000-0000-000000000000"
OUTDIR = r"D:\CodexWorkspace\esp32-codex-bridge\proto"
EVENTS = os.path.join(OUTDIR, "live-events.jsonl")
LOG = os.path.join(OUTDIR, "live-test.log")
MSG = ("【双向测试】这是从外部桥接程序发到本会话的消息。请只回复一句：已收到双向测试。"
       "不要调用任何工具，不要读写文件，不要执行任何电脑任务。")

def log(m):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write("%s %s\n" % (time.strftime("%H:%M:%S"), m))

tok = open(TOKEN_FILE, encoding="utf-8").read().strip()
ws = connect(URL, additional_headers={"Authorization": "Bearer " + tok}, max_size=None)
nid = 0

def rpc(method, params, timeout=40):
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
        record(m)
    raise RuntimeError("timeout " + method)

def record(m):
    with open(EVENTS, "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": time.strftime("%H:%M:%S"), "method": m.get("method"),
                            "params": m.get("params")}, ensure_ascii=False)[:4000] + "\n")

log("start")
rpc("initialize", {"clientInfo": {"name": "esp32-bridge", "title": "live-test", "version": "0.2.0"}, "capabilities": None})
r = rpc("thread/resume", {"threadId": TID, "excludeTurns": True})
log("resumed %s" % (r or {}).get("thread", {}).get("id"))
ts = rpc("turn/start", {"threadId": TID, "input": [{"type": "text", "text": MSG}]})
log("turn started %s" % json.dumps((ts or {}).get("turn", {}).get("id")))
print("MSG_SENT")

deadline = time.time() + 900
while time.time() < deadline:
    try:
        m = json.loads(ws.recv(timeout=5))
    except Exception:
        continue
    record(m)
    if m.get("method") == "turn/completed":
        log("turn completed")
log("done")
