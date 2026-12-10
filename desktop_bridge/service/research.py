# -*- coding: utf-8 -*-
"""研究数据采集：把运行时的真实事件写入 data/research.db。

设计原则：
1. 只记录真实发生的事，不补造数据；
2. 任何写入失败都不能影响语音主链路（全部 try/except，只记日志）；
3. 单连接 + 锁，允许多线程调用。
"""

import json
import os
import threading
import time
import uuid

from desktop_bridge.service.db import Store


def _now_ms():
    return int(time.time() * 1000)


class Recorder:
    def __init__(self, data_dir, thread_id="", logger=None):
        self.enabled = False
        self.errors = 0
        self.lock = threading.Lock()
        self.thread_id = thread_id or ""
        self._log = logger or (lambda msg: None)
        self.store = None
        try:
            self.store = Store(data_dir)
            self.store.migrate()
            self.enabled = True
        except Exception as exc:
            self._log("研究数据采集不可用: %r" % (exc,))

    # ---------- 内部 ----------
    def _safe(self, fn, what):
        if not self.enabled:
            return None
        try:
            with self.lock:
                return fn()
        except Exception as exc:
            self.errors += 1
            self._log("数据写入失败(%s): %r" % (what, exc))
            if self.errors >= 5:
                self.enabled = False   # 连续出错才关闭，避免一次小错就丢数据
                self._log("数据采集已关闭（连续 5 次写入失败）")
            return None

    # ---------- 对外 ----------
    def service_start(self, info):
        def _do():
            self.store.event("info", "lifecycle", "桥接服务启动", event_code="service_start",
                             detail=json.dumps(info, ensure_ascii=False), thread_id=self.thread_id)
        return self._safe(_do, "service_start")

    def service_stop(self, reason=""):
        def _do():
            self.store.event("info", "lifecycle", "桥接服务停止", event_code="service_stop",
                             detail=reason, thread_id=self.thread_id)
        return self._safe(_do, "service_stop")

    def user_message(self, text, source="esp32_voice", asr_ms=None, audio_sec=None):
        """记录一条用户输入，返回 message_id。"""
        mid = "msg_" + uuid.uuid4().hex[:16]

        def _do():
            self.store.message(mid, self.thread_id, None, "user", source, text)
            if asr_ms is not None:
                self.store.metric("asr_ms", asr_ms, message_id=mid,
                                  note="%.1f 秒音频" % (audio_sec or 0))
            if audio_sec:
                self.store.metric("audio_ms", audio_sec * 1000.0, message_id=mid,
                                  note="音频时长")
        self._safe(_do, "user_message")
        return mid

    def turn_start(self, text, trigger="esp32_voice", root_message_id=None):
        """一轮开始，返回 task_id。"""
        task_id = "task_" + uuid.uuid4().hex[:16]
        now = _now_ms()

        def _do():
            self.store.task_start(task_id, self.thread_id, None, now, trigger_source=trigger)
            if root_message_id:
                self.store.task_update(task_id, root_message_id=root_message_id, title=(text or "")[:80])
            self.store.task_event(task_id, "turn_started", payload=text[:200])
        self._safe(_do, "turn_start")
        return task_id

    def turn_reply(self, task_id, text, cost_ms, status):
        now = _now_ms()

        def _do():
            mid = "msg_" + uuid.uuid4().hex[:16]
            self.store.message(mid, self.thread_id, None, "assistant", "codex", text)
            self.store.metric("turn_total_ms", cost_ms, task_id=task_id, message_id=mid)
            self.store.task_update(task_id, status=(status or "unknown"), finished_at_ms=now,
                                   duration_ms=cost_ms, result_summary=(text or "")[:200])
            self.store.task_event(task_id, "turn_completed", ok=1, payload=(status or ""))
        self._safe(_do, "turn_reply")

    def tts(self, text, cost_ms, voice="", volume=1.0, task_id=None):
        def _do():
            self.store.metric("tts_ms", cost_ms, task_id=task_id,
                              note="音色 %s 音量 %.2f 字数 %d" % (voice, volume, len(text or "")))
        self._safe(_do, "tts")

    def error(self, where, detail, level="error"):
        def _do():
            self.store.event(level, "error", str(detail)[:500], event_code=where)
        self._safe(_do, "error")

    def counts(self):
        if not self.enabled:
            return {}
        try:
            with self.lock:
                return self.store.counts()
        except Exception:
            return {}
