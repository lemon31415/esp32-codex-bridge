# -*- coding: utf-8 -*-
"""ESP32 接入服务 v3

三线程模型：
    读线程  —— 只负责接收板子消息
    写线程  —— 只负责向板子发送（避免多线程同时 write）
    处理线程 —— 识别、调用 Codex、审批等待

支持：
    1. 一轮未结束时再次说话，用 turn/steer 追加到当前轮次
    2. 审批请求转发到板子，由用户按键决定（默认 60 秒超时拒绝）
"""

import base64
import json
import os
import queue
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from websockets.sync.client import connect
from websockets.sync.server import serve

from desktop_bridge.service import display as disp
from desktop_bridge.service.asr import WhisperASR

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONFIG_PATH = os.path.join(ROOT, "config", "bridge.local.json")
WS_PORT = 8765
DISCOVERY_PORT = 8766
LOG_PATH = os.path.join(ROOT, "data", "esp32-server.log")

DEFAULTS = {
    "hub_url": "ws://127.0.0.1:49880",
    "token_file": "config/hub.token",
    "esp32_thread_id": "",
}

APPROVAL_TIMEOUT = 60


def log(msg):
    line = "%s %s" % (time.strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    if not os.path.isabs(cfg["token_file"]):
        cfg["token_file"] = os.path.join(ROOT, cfg["token_file"])
    return cfg


def normalize_pcm(pcm, target=24000):
    try:
        import array
        arr = array.array("h")
        arr.frombytes(pcm[: (len(pcm) // 2) * 2])
        if not arr:
            return pcm
        mean = sum(arr) / len(arr)
        peak = max(abs(x - mean) for x in arr)
        if peak < 50:
            return pcm
        gain = target / peak
        out = array.array("h", (max(-32768, min(32767, int((x - mean) * gain))) for x in arr))
        return out.tobytes()
    except Exception:
        return pcm


class Board:
    """一条板子连接：发送队列 + 写线程。"""

    def __init__(self, ws, on_message):
        self.ws = ws
        self.out = queue.Queue()
        self.on_message = on_message
        self.closed = False
        self.peer = getattr(ws, "remote_address", ("?", 0))
        threading.Thread(target=self._writer, daemon=True).start()

    def send(self, obj):
        if not self.closed:
            self.out.put(json.dumps(obj, ensure_ascii=False))

    def _writer(self):
        while True:
            item = self.out.get()
            if item is None:
                break
            try:
                self.ws.send(item)
            except Exception as exc:
                log("发送失败: %r" % (exc,))
                break

    def close(self):
        self.closed = True
        self.out.put(None)


class CodexBridge:
    """常驻 Codex 连接：统一读线程，支持 steer 与审批。"""

    def __init__(self, cfg):
        self.cfg = cfg
        self.ws = None
        self.rid = 0
        self.pending = {}
        self.events = []            # 当前轮次的事件累积
        self.turn_id = None
        self.turn_status = None
        self.done = threading.Event()
        self.lock = threading.Lock()
        self.reader = None
        self.board = None
        self.on_delta = None         # 流式回复回调（可选）
        self.stream_buf = ""
        self.approvals = {}         # request id -> queue
        self.thread_id = cfg.get("esp32_thread_id") or ""

    # ---------- 连接 ----------
    def _token(self):
        try:
            with open(self.cfg["token_file"], encoding="utf-8") as f:
                return f.read().strip()
        except Exception:
            return ""

    def ensure(self):
        if self.ws is not None:
            return
        tok = self._token()
        hdr = {"Authorization": "Bearer " + tok} if tok else {}
        self.ws = connect(self.cfg["hub_url"], additional_headers=hdr, max_size=None, ping_interval=None)
        self._send_rpc("initialize", {
            "clientInfo": {"name": "esp32-terminal", "title": "ESP32 Terminal", "version": "0.4.0"},
            "capabilities": None,
        })
        self.reader = threading.Thread(target=self._read_loop, daemon=True)
        self.reader.start()
        try:
            self._call("thread/resume", {"threadId": self.thread_id, "excludeTurns": True})
        except Exception as exc:
            log("恢复会话失败: %r" % (exc,))
        log("已连接 Codex 后端")

    def _send_rpc(self, method, params):
        self.rid += 1
        rid = self.rid
        fut = {"event": threading.Event(), "result": None, "error": None}
        self.pending[rid] = fut
        self.ws.send(json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}))
        return rid, fut

    def _call(self, method, params, timeout=30):
        rid, fut = self._send_rpc(method, params)
        if not fut["event"].wait(timeout):
            self.pending.pop(rid, None)
            raise RuntimeError("超时: " + method)
        self.pending.pop(rid, None)
        if fut["error"]:
            raise RuntimeError(fut["error"])
        return fut["result"]

    def _read_loop(self):
        while True:
            try:
                raw = self.ws.recv(timeout=1)
            except TimeoutError:
                continue
            except Exception as exc:
                log("后端连接断开: %r" % (exc,))
                self.ws = None
                return
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            mid = msg.get("id")
            method = msg.get("method")
            # 服务端发来的请求（审批）
            if mid is not None and method:
                threading.Thread(target=self._on_server_request, args=(mid, method, msg.get("params") or {}),
                                 daemon=True).start()
                continue
            # 我发出的请求的响应
            if mid is not None and ("result" in msg or "error" in msg):
                fut = self.pending.get(mid)
                if fut:
                    if "error" in msg:
                        fut["error"] = json.dumps(msg["error"], ensure_ascii=False)[:400]
                    else:
                        fut["result"] = msg.get("result")
                    fut["event"].set()
                continue
            # 通知
            if method:
                self._on_notification(method, msg.get("params") or {})

    def _on_notification(self, method, p):
        if method == "turn/started":
            self.stream_buf = ""
            turn = p.get("turn") or {}
            self.turn_id = turn.get("id")
            self.turn_status = "running"
            self.done.clear()
            log("  轮次开始 %s" % (self.turn_id or "")[:13])
        elif method == "item/agentMessage/delta":
            delta = p.get("delta") or ""
            if delta:
                self.stream_buf += delta
                cb = self.on_delta
                if cb is not None:
                    try:
                        cb(self.stream_buf)
                    except Exception as exc:
                        log("流式回调异常: %r" % (exc,))
        elif method == "item/completed":
            self.events.append(p.get("item") or {})
        elif method == "turn/completed":
            turn = p.get("turn") or {}
            self.turn_status = turn.get("status")
            if turn.get("id") == self.turn_id:
                self.turn_id = None
            self.done.set()

    def _on_server_request(self, mid, method, params):
        """后端要求审批，转发到板子并等待按键。"""
        reason = (params.get("reason") or "").strip()
        cmd = (params.get("command") or "").strip()
        if method == "item/commandExecution/requestApproval":
            text = reason or cmd or "执行命令"
        elif method == "item/fileChange/requestApproval":
            text = reason or "修改文件"
        elif method == "item/permissions/requestApproval":
            text = reason or "申请权限"
        else:
            text = reason or method.split("/")[-1]
        if len(text) > 40:
            text = text[:40] + "…"
        log("审批请求: %s -> %s" % (method, text[:60]))
        if self.board:
            self.board.send({"type": "approval", "id": mid, "text": text})
            try:
                prompt = "需要授权\n" + text + "\n长按=允许 短按=拒绝"
                self.board.send({"type": "display", "bmp": disp.render_message(prompt)})
            except Exception as exc:
                log("审批提示渲染失败: %r" % (exc,))

        q = queue.Queue()
        self.approvals[mid] = q
        try:
            approved = q.get(timeout=APPROVAL_TIMEOUT)
        except queue.Empty:
            approved = False
            log("审批超时，自动拒绝")
        finally:
            self.approvals.pop(mid, None)
        decision = "accept" if approved else "decline"
        try:
            self.ws.send(json.dumps({"jsonrpc": "2.0", "id": mid, "result": {"decision": decision}}))
            log("审批结果: %s" % decision)
        except Exception as exc:
            log("回传审批失败: %r" % (exc,))

    def answer_approval(self, rid, approved):
        q = self.approvals.get(rid)
        if q:
            q.put(approved)

    # ---------- 提交 ----------
    def busy(self):
        return self.turn_id is not None

    def steer(self, text):
        """把新输入追加到正在执行的轮次，立即返回。"""
        self.ensure()
        tid = self.turn_id
        if not tid:
            return False
        log("  追加到轮次 %s" % tid[:13])
        threading.Thread(target=self._steer_async, args=(text, tid), daemon=True).start()
        return True

    def _steer_async(self, text, tid):
        try:
            self._call("turn/steer", {
                "threadId": self.thread_id,
                "expectedTurnId": tid,
                "input": [{"type": "text", "text": text}],
            })
            log("  追加成功")
        except Exception as exc:
            log("  追加失败: %r" % (exc,))

    def run_turn(self, text, timeout=180):
        """新开一轮并等待完成，返回 (回复文本, 状态)。"""
        self.ensure()
        self.events = []
        self.done.clear()
        self._call("turn/start", {"threadId": self.thread_id,
                                  "input": [{"type": "text", "text": text}]}, timeout=60)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.done.wait(0.5):
                break
        text_out = ""
        for it in self.events:
            if it.get("type") == "agentMessage":
                text_out = it.get("text") or text_out
        return text_out.strip(), (self.turn_status or "unknown")
