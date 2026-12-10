# -*- coding: utf-8 -*-
"""采集服务入口：连接共享后端，订阅会话，持续记录。

用法（项目根目录下）：
    python desktop_bridge/service/main.py
停止：Ctrl+C
"""

import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from desktop_bridge.service import config, db as dbmod, hub as hubmod, recorder as recmod


def log(store, msg, level="INFO"):
    store.event(level, "service", msg, event_code="lifecycle")


def run():
    cfg = config.load()
    store = dbmod.Store(cfg["data_dir"])
    pid_file = os.path.join(cfg["data_dir"], "recorder.pid")
    try:
        with open(pid_file, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except Exception:
        pass
    store.migrate()
    backup = store.backup()
    log(store, "采集服务启动，数据库 %s，备份 %s" % (store.path, os.path.basename(backup) if backup else "无"))

    token = config.read_token(cfg)
    if not token:
        log(store, "未找到令牌，无法连接共享后端", "ERROR")
        return 2

    recorder = None
    stop = threading.Event()

    def on_method(method, params):
        recorder.handle(method, params)

    client = hubmod.HubClient(cfg["hub_url"], token, on_method)
    recorder = recmod.Recorder(store, subscribe=client.subscribe)
    try:
        client.connect()
        log(store, "已连接共享后端 %s" % cfg["hub_url"])
    except Exception as exc:
        log(store, "连接失败: %r" % (exc,), "ERROR")
        return 3

    # 订阅现有会话
    subscribed = 0
    for t in client.threads():
        tid = t.get("id")
        try:
            client.subscribe(tid)
            subscribed += 1
        except Exception as exc:
            log(store, "订阅 %s 失败: %r" % (tid, exc), "WARN")
    log(store, "已订阅 %d 个会话" % subscribed)

    print("recorder running: %s" % store.path, flush=True)
    try:
        client.pump(stop)
    except KeyboardInterrupt:
        pass
    finally:
        log(store, "采集服务停止")
        client.close()
        store.close()
        try:
            os.remove(pid_file)
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(run())
