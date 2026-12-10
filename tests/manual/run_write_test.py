# -*- coding: utf-8 -*-
"""3b 真实写入测试：在 Codex 桌面版关闭的情况下，由外部进程恢复原会话并提交一条消息。"""
import json, os, queue, subprocess, sys, threading, time
from datetime import datetime

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

CODEX = r"C:\Users\YOURNAME\AppData\Local\OpenAI\Codex\bin\xxxxxxxxxxxx\codex.exe"
TID = "00000000-0000-0000-0000-000000000000"
CWD = r"D:\CodexWorkspace"
OUTDIR = r"D:\CodexWorkspace\esp32-codex-bridge"
RESULT = os.path.join(OUTDIR, "bridge-test-result.json")
MSG = ("【桥接测试 3b】我是 ESP32 桥接程序，这是一条从外部程序提交的测试消息。"
       "请只回复一句话：已收到桥接测试。不要调用任何工具，不要读写文件，不要执行任何电脑任务。")

out = {"started_at": datetime.now().isoformat(timespec="seconds"),
       "target_thread_id": TID, "message": MSG}

class C:
    def __init__(self):
        self.p = subprocess.Popen([CODEX, "app-server"], cwd=CWD,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", bufsize=1)
        self.nid = 0; self.pending = {}; self.events = []; self.req = []; self.err = ""
        threading.Thread(target=self._r, daemon=True).start()
        threading.Thread(target=self._e, daemon=True).start()
    def _e(self):
        for line in self.p.stderr:
            self.err += line
    def _r(self):
        for line in self.p.stdout:
            line = line.strip()
            if not line: continue
            try: m = json.loads(line)
            except Exception: continue
            if "id" in m and m["id"] in self.pending and ("result" in m or "error" in m):
                self.pending.pop(m["id"]).put(m)
            elif "id" in m and "method" in m:
                self.req.append(m.get("method"))
                try:
                    self.p.stdin.write(json.dumps({"jsonrpc":"2.0","id":m["id"],
                        "result":{"decision":"decline"}})+"\n"); self.p.stdin.flush()
                except Exception: pass
            else:
                self.events.append((m.get("method"), m.get("params")))
    def rpc(self, method, params, timeout=60):
        self.nid += 1; i = self.nid; self.pending[i] = queue.Queue()
        self.p.stdin.write(json.dumps({"jsonrpc":"2.0","id":i,"method":method,"params":params})+"\n")
        self.p.stdin.flush()
        try: msg = self.pending[i].get(timeout=timeout)
        except queue.Empty:
            self.pending.pop(i, None); raise RuntimeError("timeout " + method)
        if "error" in msg: raise RuntimeError(json.dumps(msg["error"], ensure_ascii=False)[:600])
        return msg.get("result")
    def close(self):
        try: self.p.stdin.close()
        except Exception: pass
        try: self.p.terminate()
        except Exception: pass

def save():
    with open(RESULT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

c = C()
try:
    print("[1/5] 启动 app-server 并初始化 ...")
    c.rpc("initialize", {"clientInfo":{"name":"esp32-bridge","title":"bridge-test","version":"0.1.0"},"capabilities":None})
    out["initialize"] = "ok"

    before = c.rpc("thread/list", {"limit":50})
    out["threads_before"] = len(before.get("data") or [])

    print("[2/5] 恢复原会话 ...")
    try:
        r = c.rpc("thread/resume", {"threadId": TID, "excludeTurns": False}, timeout=90)
    except Exception as e:
        out["resume"] = "FAILED"
        out["resume_error"] = str(e)
        save(); print("恢复失败：", str(e)[:400]); raise SystemExit(1)
    th = (r or {}).get("thread") or {}
    out["resume"] = "ok"
    out["resumed_thread_id"] = th.get("id")
    out["same_thread"] = (th.get("id") == TID)
    print("      恢复成功，thread id =", th.get("id"), "（与原 ID 一致：", out["same_thread"], "）")

    print("[3/5] 提交测试消息 ...")
    t0 = time.time()
    ts = c.rpc("turn/start", {"threadId": TID, "input":[{"type":"text","text":MSG}]}, timeout=90)
    out["turn_id"] = (ts or {}).get("turn", {}).get("id") or (ts or {}).get("turnId")
    print("      turn id =", out["turn_id"])

    print("[4/5] 等待 Codex 回复 ...")
    deadline = time.time() + 300
    while time.time() < deadline:
        if any(m == "turn/completed" for m, _ in c.events):
            break
        time.sleep(1)
    out["elapsed_s"] = round(time.time() - t0, 1)

    txt = "".join(((p or {}).get("delta") or "") for m, p in c.events if m == "item/agentMessage/delta")
    out["agent_text"] = txt.strip()[:2000]
    out["event_kinds"] = sorted({m for m, _ in c.events if m})
    comp = [p for m, p in c.events if m == "turn/completed"]
    if comp:
        out["turn_status"] = (comp[-1] or {}).get("turn", {}).get("status") or (comp[-1] or {}).get("status")
    out["server_requests"] = c.req[:5]

    print("[5/5] 核对结果 ...")
    after = c.rpc("thread/list", {"limit":50})
    out["threads_after"] = len(after.get("data") or [])
    tl = c.rpc("thread/turns/list", {"threadId": TID, "limit":20})
    out["turns_after"] = len((tl or {}).get("data") or [])
    out["finished_at"] = datetime.now().isoformat(timespec="seconds")
    save()

    print("")
    print("=" * 60)
    print("完成。耗时 %.1f 秒，turn 状态：%s" % (out["elapsed_s"], out.get("turn_status")))
    print("Codex 回复：")
    print(out["agent_text"] or "(未捕获到文本)")
    print("=" * 60)
except SystemExit:
    raise
except Exception as e:
    out["error"] = str(e)[:800]
    out["stderr_tail"] = (c.err or "")[-800:]
    save()
    print("出错：", str(e)[:400])
finally:
    c.close()
    save()
