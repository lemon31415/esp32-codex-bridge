import json, os, queue, subprocess, sys, threading, time
B = r"D:\CodexWorkspace\esp32-codex-bridge\proto\codexbridge.exe"
p = subprocess.Popen([B,"app-server","-c","features.code_mode_host=true","--analytics-default-enabled"],
                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     text=True, encoding="utf-8", errors="replace", bufsize=1)
res = {}
def rpc(method, params, timeout=40):
    global nid
    nid += 1; i = nid
    p.stdin.write(json.dumps({"jsonrpc":"2.0","id":i,"method":method,"params":params})+"\n"); p.stdin.flush()
    end = time.time()+timeout
    while time.time() < end:
        line = p.stdout.readline()
        if not line: break
        try: m = json.loads(line)
        except Exception: continue
        if m.get("id") == i:
            if "error" in m: raise RuntimeError(json.dumps(m["error"])[:200])
            return m.get("result")
    raise RuntimeError("timeout "+method)
nid = 0
try:
    res["initialize"] = "ok" if rpc("initialize", {"clientInfo":{"name":"gui-sim","title":"gui","version":"0"},"capabilities":None}) is not None else "ok"
    st = rpc("thread/list", {"limit":5})
    res["threads"] = len((st or {}).get("data") or [])
    res["thread_ids"] = [t.get("id") for t in ((st or {}).get("data") or [])]
finally:
    p.terminate()
log = r"D:\CodexWorkspace\esp32-codex-bridge\proto\bridge.log"
res["bridge_log"] = open(log, encoding="utf-8").read()[-500:] if os.path.exists(log) else "(no log)"
print(json.dumps(res, ensure_ascii=False, indent=1))
