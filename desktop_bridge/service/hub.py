# -*- coding: utf-8 -*-
"""共享后端客户端：连接、初始化、订阅与事件读取。"""

import json
import time

from websockets.sync.client import connect


class HubClient:
    def __init__(self, url, token, on_method=None):
        self.url = url
        self.token = token
        self.on_method = on_method or (lambda m, p: None)
        self.ws = None
        self._id = 0
        self._pending = {}

    def connect(self):
        headers = {"Authorization": "Bearer " + self.token} if self.token else {}
        self.ws = connect(self.url, additional_headers=headers, max_size=None)
        self.initialize()

    def initialize(self):
        self.rpc("initialize", {
            "clientInfo": {"name": "esp32-bridge-recorder", "title": "Recorder", "version": "0.3.0"},
            "capabilities": None,
        })

    def rpc(self, method, params, timeout=30):
        self._id += 1
        rid = self._id
        self.ws.send(json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}))
        deadline = time.time() + timeout
        while time.time() < deadline:
            raw = self.ws.recv(timeout=max(0.2, deadline - time.time()))
            msg = json.loads(raw)
            if msg.get("id") == rid:
                if "error" in msg:
                    raise RuntimeError(json.dumps(msg["error"], ensure_ascii=False)[:300])
                return msg.get("result")
            self._dispatch(msg)
        raise RuntimeError("timeout: " + method)

    def _dispatch(self, msg):
        method = msg.get("method")
        if method:
            self.on_method(method, msg.get("params") or {})

    def subscribe(self, thread_id):
        """恢复会话以订阅其事件。同一后端内为 rejoin，不会抢占桌面端。"""
        return self.rpc("thread/resume", {"threadId": thread_id, "excludeTurns": True})

    def threads(self):
        return (self.rpc("thread/list", {"limit": 100}) or {}).get("data") or []

    def pump(self, stop_flag):
        """持续读取通知。异常时返回，由调用方决定是否重连。"""
        while not stop_flag.is_set():
            try:
                raw = self.ws.recv(timeout=5)
            except TimeoutError:
                continue
            except Exception:
                return
            try:
                self._dispatch(json.loads(raw))
            except Exception:
                pass

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass
