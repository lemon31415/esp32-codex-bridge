# -*- coding: utf-8 -*-
import json, os, time
from websockets.sync.client import connect
URL="ws://127.0.0.1:49880"
TOK=open(r"D:\CodexWorkspace\esp32-codex-bridge\proto\hub.token",encoding="utf-8").read().strip()
TID="00000000-0000-0000-0000-000000000000"
OUT=r"D:\CodexWorkspace\esp32-codex-bridge\proto"
LOG=os.path.join(OUT,"live-test.log"); EV=os.path.join(OUT,"live-events.jsonl")
MSG=("【双向测试】这是从外部桥接程序发到本会话的消息。请只回复一句：已收到双向测试。"
     "不要调用任何工具，不要读写文件，不要执行任何电脑任务。")
def log(m):
    with open(LOG,"a",encoding="utf-8") as f: f.write("%s %s\n"%(time.strftime("%H:%M:%S"),m))
def rec(m):
    with open(EV,"a",encoding="utf-8") as f:
        f.write(json.dumps({"t":time.strftime("%H:%M:%S"),"method":m.get("method"),"params":m.get("params")},ensure_ascii=False)[:6000]+"\n")
ws=connect(URL,additional_headers={"Authorization":"Bearer "+TOK},max_size=None)
nid=0
def rpc(m,p,t=30):
    global nid; nid+=1; i=nid
    ws.send(json.dumps({"jsonrpc":"2.0","id":i,"method":m,"params":p}))
    end=time.time()+t
    while time.time()<end:
        msg=json.loads(ws.recv(timeout=max(0.2,end-time.time())))
        if msg.get("id")==i:
            if "error" in msg: raise RuntimeError(json.dumps(msg["error"],ensure_ascii=False)[:300])
            return msg.get("result")
        rec(msg)
    raise RuntimeError("timeout "+m)
log("=== sender armed, will send in 45s ===")
rpc("initialize",{"clientInfo":{"name":"esp32-bridge","title":"sender","version":"0.4.0"},"capabilities":None})
rpc("thread/resume",{"threadId":TID,"excludeTurns":True})
log("subscribed")
time.sleep(45)
ts=rpc("turn/start",{"threadId":TID,"input":[{"type":"text","text":MSG}]})
log("SENT turn=%s at %s"%(json.dumps((ts or {}).get("turn",{}).get("id")),time.strftime("%H:%M:%S")))
end=time.time()+900
while time.time()<end:
    try: m=json.loads(ws.recv(timeout=5))
    except Exception: continue
    rec(m)
    if m.get("method")=="turn/completed": log("turn completed")
