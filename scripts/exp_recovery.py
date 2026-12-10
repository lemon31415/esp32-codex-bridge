# -*- coding: utf-8 -*-
"""异常恢复实验：停服务 -> 等 15 秒 -> 起服务 -> 量板子多久自动连上。跑 3 轮。"""
import json, os, re, subprocess, time, sqlite3

ROOT = r"D:\CodexWorkspace\esp32-codex-bridge"
LOG = os.path.join(ROOT, "data", "esp32-server.log")
DB = os.path.join(ROOT, "data", "research.db")


def service_pid():
    out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, encoding="mbcs", errors="replace").stdout
    for line in out.splitlines():
        if ":8765" in line and "LISTENING" in line:
            return int(line.split()[-1])
    return None


def kill_service():
    pid = service_pid()
    if pid:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
    return pid


def start_service():
    subprocess.Popen(["cmd", "/c", os.path.join(ROOT, "scripts", "启动桥接服务.bat")],
                     cwd=ROOT, creationflags=0x08000000)


def read_new(pos):
    with open(LOG, "rb") as f:
        f.seek(pos)
        data = f.read().decode("utf-8", "replace")
    return data


def log_size():
    return os.path.getsize(LOG)


results = []
for i in range(1, 4):
    print("\n=== 第 %d 轮 ===" % i, flush=True)
    t_kill = time.time()
    old = kill_service()
    print("已停止服务 PID=%s" % old, flush=True)
    pos = log_size()
    time.sleep(15)          # 模拟电脑端不可用 15 秒
    t_start = time.time()
    start_service()
    print("已发起启动（%s）" % time.strftime("%H:%M:%S", time.localtime(t_start)), flush=True)
    deadline = t_start + 60
    hit = None
    while time.time() < deadline:
        txt = read_new(pos)
        pos = log_size()
        for line in txt.splitlines():
            if "板子已连接" in line:
                hit = time.time()
                break
        if hit:
            break
        time.sleep(0.5)
    if hit:
        rec = round(hit - t_start, 1)
        print("恢复成功：从发起启动到板子连上 = %.1f 秒" % rec, flush=True)
    else:
        rec = None
        print("60 秒内未恢复（失败）", flush=True)
    results.append({"round": i, "recovery_s": rec, "outage_s": 15})
    time.sleep(5)

ok = [r["recovery_s"] for r in results if r["recovery_s"] is not None]
print("\n=== 汇总 ===")
print(json.dumps(results, ensure_ascii=False))
if ok:
    print("成功率 %d/3，平均 %.1f 秒，最短 %.1f，最长 %.1f" % (len(ok), sum(ok) / len(ok), min(ok), max(ok)))

# 写入研究数据库
c = sqlite3.connect(DB)
now = int(time.time() * 1000)
eid = "exp-recovery-" + time.strftime("%Y%m%d-%H%M%S")
c.execute("""insert or replace into experiments
 (id,name,hypothesis,design_json,condition_json,code_version,bridge_version,firmware_version,
  model_config_hash,status,planned_runs,operator,created_at_ms,started_at_ms,finished_at_ms,notes)
 values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
    eid, "异常恢复能力实验",
    "电脑端服务中断后，板子应能自动重连，无需人工复位",
    json.dumps({"scenario": "service_down_15s", "rounds": 3, "metric": "recovery_s"}, ensure_ascii=False),
    json.dumps({"outage_s": 15, "network": "phone_hotspot"}, ensure_ascii=False),
    "9aa864d", "v3", "ESP-IDF 5.5.6", "faster-whisper-medium",
    "finished" if len(ok) == 3 else "partial", 3, "AI Agent(执行)+用户(在场)",
    now, now, int(time.time() * 1000),
    "停服务 15 秒后重启，测量自动重连耗时"))
for r in results:
    c.execute("""insert or replace into experiment_runs
     (id,experiment_id,run_index,planned_params_json,actual_params_json,started_at_ms,finished_at_ms,
      outcome,created_at_ms)
     values (?,?,?,?,?,?,?,?,?)""", (
        eid + "-r%d" % r["round"], eid, r["round"],
        json.dumps({"outage_s": 15}), json.dumps(r, ensure_ascii=False),
        now, now, "ok" if r["recovery_s"] is not None else "fail", now))
c.commit()
print("已写入 research.db，实验 ID =", eid)
