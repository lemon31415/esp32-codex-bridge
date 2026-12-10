# -*- coding: utf-8 -*-
"""分片多线程下载 faster-whisper-medium（ModelScope 源），支持断点续传。"""
import os, sys, time, threading, urllib.request, urllib.error

URL = "https://modelscope.cn/models/pengzhendong/faster-whisper-medium/resolve/master/model.bin"
DST = r"D:\CodexWorkspace\esp32-codex-bridge\data\models\faster-whisper-medium\model.bin"
THREADS = 8
os.environ["HTTP_PROXY"] = ""
os.environ["HTTPS_PROXY"] = ""

req = urllib.request.Request(URL, headers={"Range": "bytes=0-0"})
with urllib.request.urlopen(req, timeout=30) as r:
    cr = r.headers.get("Content-Range") or ""
    total = int(cr.split("/")[-1]) if "/" in cr else int(r.headers["Content-Length"])
print("总大小 %.1f MB" % (total / 1048576), flush=True)

if os.path.exists(DST) and os.path.getsize(DST) == total:
    print("已存在完整文件，跳过"); sys.exit(0)

f = open(DST, "r+b") if os.path.exists(DST) else open(DST, "wb")
f.truncate(total)
lock = threading.Lock()
done = [0]
errors = []

def worker(idx, start, end):
    pos = start
    while pos <= end:
        stop = min(pos + 4 * 1024 * 1024 - 1, end)
        for attempt in range(6):
            try:
                rq = urllib.request.Request(URL, headers={"Range": "bytes=%d-%d" % (pos, stop)})
                with urllib.request.urlopen(rq, timeout=60) as r:
                    buf = r.read()
                if len(buf) != stop - pos + 1:
                    raise IOError("短读 %d" % len(buf))
                with lock:
                    f.seek(pos)
                    f.write(buf)
                    done[0] += len(buf)
                pos = stop + 1
                break
            except Exception as exc:
                if attempt == 5:
                    with lock:
                        errors.append((idx, pos, repr(exc)))
                    return
                time.sleep(2 * (attempt + 1))

per = total // THREADS
spans = []
for i in range(THREADS):
    s = i * per
    e = total - 1 if i == THREADS - 1 else (i + 1) * per - 1
    spans.append((i, s, e))

t0 = time.time()
ts = [threading.Thread(target=worker, args=sp) for sp in spans]
[t.start() for t in ts]
while any(t.is_alive() for t in ts):
    time.sleep(10)
    el = time.time() - t0
    print("进度 %.1f%%  %.1f/%.1f MB  %.0f KB/s" % (
        done[0] * 100.0 / total, done[0] / 1048576, total / 1048576, done[0] / el / 1024), flush=True)
[t.join() for t in ts]
f.close()

size = os.path.getsize(DST)
print("完成 %.1f MB，用时 %.1f 分钟" % (size / 1048576, (time.time() - t0) / 60))
if errors:
    print("有失败分片:", errors[:3]); sys.exit(1)
if size != total:
    print("大小不匹配"); sys.exit(1)
print("SIZE_OK")
