# -*- coding: utf-8 -*-
"""读取项目配置。默认值仅用于本机开发，正式值来自 config/bridge.local.json。"""

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONFIG_PATH = os.path.join(ROOT, "config", "bridge.local.json")

DEFAULTS = {
    "hub_url": "ws://127.0.0.1:49880",
    "token_file": "config/hub.token",
    "data_dir": "data",
}


def load():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    for key in ("token_file", "data_dir"):
        if not os.path.isabs(cfg[key]):
            cfg[key] = os.path.join(ROOT, cfg[key])
    cfg["root"] = ROOT
    return cfg


def read_token(cfg):
    try:
        with open(cfg["token_file"], encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""
