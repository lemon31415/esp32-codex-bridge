# -*- coding: utf-8 -*-
"""Codex 后端中间层：把桌面版的后端转接到共享后端；异常时退回原生后端。

配置来源：<项目根>/config/bridge.local.json（不入库），缺失时使用内置默认值。
"""

import json
import os
import socket
import subprocess
import sys
import threading
import time

from websockets.sync.client import connect

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "config", "bridge.local.json")

DEFAULTS = {
    "hub_url": "ws://127.0.0.1:49880",
    "token_file": "config/hub.token",
    "codex_exe": r"C:\Users\YOURNAME\AppData\Local\OpenAI\Codex\bin\xxxxxxxxxxxx\codex.exe",
    "log_file": "proto/bridge.log",
}

# 一次性调用：桌面只读一次输出、不喂输入，必须直连原生后端
ONESHOT_FLAGS = ("--print-startup-config", "--version", "-V", "--help", "-h")


def _load_config():
    cfg = dict(DEFAULTS)
    try:
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, encoding="utf-8") as f:
                cfg.update(json.load(f))
    except Exception:
        pass
    for key in ("token_file", "log_file"):
        p = cfg.get(key) or DEFAULTS[key]
        if not os.path.isabs(p):
            p = os.path.join(ROOT, p)
        cfg[key] = os.path.normpath(p)
    return cfg


CFG = _load_config()
LOG = CFG["log_file"]
HUB_URL = CFG["hub_url"]
TOKEN_FILE = CFG["token_file"]
REAL = CFG["codex_exe"]


def log(msg):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
    except Exception:
        pass


def _ensure_token_file():
    """首次运行时把旧位置的令牌迁移到配置指定位置。"""
    if os.path.exists(TOKEN_FILE):
        return
    legacy = os.path.join(ROOT, "proto", "hub.token")
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    if os.path.exists(legacy):
        with open(legacy, encoding="utf-8") as src, open(TOKEN_FILE, "w", encoding="utf-8") as dst:
            dst.write(src.read().strip())
        log("token migrated from proto/hub.token")
    else:
        with open(TOKEN_FILE, "w", encoding="utf-8") as f:
            f.write("local-hub-%d" % int(time.time()))
        log("token created")


def _port_open(timeout=0.5):
    try:
        host_port = HUB_URL.split("://", 1)[1]
        host, port = host_port.rsplit(":", 1)
        s = socket.create_connection((host, int(port)), timeout)
        s.close()
        return True
    except Exception:
        return False


def _config_overrides(args):
    out = []
    i = 0
    while i < len(args):
        if args[i] == "-c" and i + 1 < len(args):
            out += ["-c", args[i + 1]]
            i += 2
        else:
            i += 1
    return out


def start_hub(args):
    _ensure_token_file()
    DETACHED = 0x00000008 | 0x00000200
    overrides = _config_overrides(args)
    log("starting hub overrides=%s" % overrides)
    subprocess.Popen(
        [REAL, "app-server", "--listen", HUB_URL, "--ws-auth", "capability-token",
         "--ws-token-file", TOKEN_FILE] + overrides,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=DETACHED, close_fds=True,
    )


def fallback(args):
    log("FALLBACK to native codex")
    return subprocess.call([REAL] + args)


def relay():
    token = ""
    try:
        if os.path.exists(TOKEN_FILE):
            with open(TOKEN_FILE, encoding="utf-8") as f:
                token = f.read().strip()
    except Exception as exc:
        log("token read failed %r" % (exc,))
    headers = {"Authorization": "Bearer " + token} if token else {}
    ws = connect(HUB_URL, additional_headers=headers, max_size=None)
    log("relay connected")
    out = sys.stdout.buffer

    def pump_out():
        try:
            for msg in ws:
                data = msg.encode("utf-8") if isinstance(msg, str) else msg
                out.write(data)
                out.write(b"\n")
                out.flush()
        except Exception as exc:
            log("ws->stdout ended %r" % (exc,))
        finally:
            os._exit(0)

    threading.Thread(target=pump_out, daemon=True).start()

    for line in sys.stdin.buffer:
        line = line.strip()
        if not line:
            continue
        try:
            ws.send(line.decode("utf-8", "replace"))
        except Exception as exc:
            log("stdin->ws failed %r" % (exc,))
            break
    try:
        ws.close()
    except Exception:
        pass


def main():
    args = sys.argv[1:]
    log("argv=%s" % json.dumps(args, ensure_ascii=False))
    if "app-server" not in args or any(a in ONESHOT_FLAGS for a in args):
        log("oneshot passthrough -> native")
        sys.exit(fallback(args))
    if not _port_open():
        start_hub(args)
        for _ in range(80):
            if _port_open():
                break
            time.sleep(0.25)
    if not _port_open():
        log("hub unreachable")
        sys.exit(fallback(args))
    try:
        relay()
    except Exception as exc:
        log("relay failed %r" % (exc,))
        sys.exit(fallback(args))


if __name__ == "__main__":
    main()
