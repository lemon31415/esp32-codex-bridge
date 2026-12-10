# -*- coding: utf-8 -*-
"""把共享后端的通知转换为数据库记录。"""

import json
import time


def _now_ms():
    return int(time.time() * 1000)


def to_ms(v):
    """共享后端的时间戳是秒，本地记录统一用毫秒。"""
    if v in (None, 0, ""):
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return int(v * 1000) if v < 1e11 else int(v)


class Recorder:
    """维护 turn → task 的映射，并按事件写入数据库。"""

    TOOL_ITEM_TYPES = {"commandExecution", "fileChange", "mcpToolCall", "webSearch"}

    def __init__(self, store, subscribe=None):
        self.store = store
        self.subscribe = subscribe or (lambda tid: None)
        self.turn_task = {}       # turnId -> taskId
        self.turn_first = {}      # turnId -> 首个输出时间戳
        self.turn_last_notif = {} # turnId -> 最近事件时间戳
        self.turn_receipt = {}    # turnId -> 本地收到 turn/started 的时刻
        self.active_threads = set()

    # ---------- 通知入口 ----------

    def handle(self, method, params):
        handler = getattr(self, "_on_" + method.replace("/", "_").replace("-", "_"), None)
        if handler is None:
            return
        try:
            handler(params or {})
        except Exception as exc:
            self.store.event("ERROR", "recorder", "处理 %s 失败: %r" % (method, exc), event_code="handler_failed")

    # ---------- 具体事件 ----------

    def _on_turn_started(self, p):
        thread_id = p.get("threadId")
        turn = p.get("turn") or {}
        turn_id = turn.get("id")
        if not turn_id:
            return
        task_id = turn_id
        self.turn_task[turn_id] = task_id
        self.turn_receipt[turn_id] = _now_ms()
        self.turn_last_notif[turn_id] = _now_ms()
        self.store.task_start(task_id, thread_id, turn_id, to_ms(turn.get("startedAt")) or _now_ms())
        self.store.task_event(task_id, "turn_started")

    def _ensure_task(self, turn_id, thread_id):
        """中途加入时可能错过 turn/started，这里补建任务记录。"""
        if not turn_id:
            return None
        task_id = self.turn_task.get(turn_id)
        if task_id:
            return task_id
        self.turn_task[turn_id] = turn_id
        self.store.task_start(turn_id, thread_id, turn_id, _now_ms(), trigger_source="joined_midturn")
        self.store.task_event(turn_id, "turn_joined")
        return turn_id

    def _on_item_started(self, p):
        turn_id = p.get("turnId") or (p.get("item") or {}).get("turnId")
        item = p.get("item") or {}
        task_id = self._ensure_task(turn_id, p.get("threadId"))
        itype = item.get("type")
        if itype in self.TOOL_ITEM_TYPES:
            self.store.task_event(task_id, "tool_started", item_id=item.get("id"),
                                   tool_name=itype, payload=json.dumps(item, ensure_ascii=False)[:2000])
            self.store.task_update(task_id, status="running")
        elif itype == "agentMessage":
            if turn_id not in self.turn_first:
                self.turn_first[turn_id] = _now_ms()

    def _on_item_completed(self, p):
        turn_id = p.get("turnId")
        item = p.get("item") or {}
        itype = item.get("type")
        thread_id = p.get("threadId")
        task_id = self._ensure_task(turn_id, thread_id)

        if itype == "agentMessage":
            if turn_id and turn_id not in self.turn_first:
                self.turn_first[turn_id] = _now_ms()
            self.store.message(
                item.get("id") or ("msg-" + str(_now_ms())),
                thread_id, turn_id, "assistant",
                "codex", item.get("text") or "",
                origin_item_id=item.get("id"),
                raw=json.dumps(item, ensure_ascii=False)[:8000],
            )
        elif itype in ("userMessage", "user_message"):
            client_id = item.get("clientId")
            text = "".join((c or {}).get("text", "") for c in (item.get("content") or []))
            source = "desktop" if client_id else "bridge"
            self.store.message(
                item.get("id") or ("msg-" + str(_now_ms())),
                thread_id, turn_id, "user",
                source, text,
                origin_item_id=item.get("id"), client_id=client_id,
                raw=json.dumps(item, ensure_ascii=False)[:8000],
            )
        elif itype in self.TOOL_ITEM_TYPES:
            if task_id:
                self.store.task_event(task_id, "tool_finished", item_id=item.get("id"),
                                       tool_name=itype, ok=1,
                                       payload=json.dumps(item, ensure_ascii=False)[:2000])

    def _on_item_agentMessage_delta(self, p):
        turn_id = p.get("turnId")
        if turn_id and turn_id not in self.turn_first:
            self.turn_first[turn_id] = _now_ms()

    def _on_turn_completed(self, p):
        thread_id = p.get("threadId")
        turn = p.get("turn") or {}
        turn_id = turn.get("id") or p.get("turnId")
        task_id = self.turn_task.get(turn_id)
        if not task_id:
            return
        status = turn.get("status") or "completed"
        ok = status == "completed"
        err = turn.get("error")
        started = to_ms(turn.get("startedAt")) or to_ms(turn.get("started_at"))
        finished = to_ms(turn.get("completedAt")) or _now_ms()
        duration = (finished - started) if started else None
        self.store.task_update(
            task_id,
            status="success" if ok else ("cancelled" if status == "interrupted" else "failed"),
            finished_at_ms=finished,
            duration_ms=duration,
            result_summary=json.dumps(turn.get("items"), ensure_ascii=False)[:500] if turn.get("items") else None,
            error_code=(json.dumps(err, ensure_ascii=False)[:200] if err else None),
        )
        self.store.task_event(task_id, "turn_completed", ok=1 if ok else 0)
        # 指标统一用本地时钟，避免服务端时间戳只有秒级精度带来的误差
        receipt = self.turn_receipt.get(turn_id)
        done_local = _now_ms()
        if receipt:
            self.store.metric("codex_total_ms", float(done_local - receipt), task_id=task_id,
                              note="本地 turn/started 收到 → turn/completed 收到")
        first = self.turn_first.get(turn_id)
        if first and receipt and first >= receipt:
            self.store.metric("codex_first_token_ms", float(first - receipt), task_id=task_id,
                              note="本地 turn/started 收到 → 首个 assistant 输出")
        self.turn_task.pop(turn_id, None)
        self.turn_first.pop(turn_id, None)
        self.turn_last_notif.pop(turn_id, None)
        self.turn_receipt.pop(turn_id, None)

    def _on_thread_started(self, p):
        thread = p.get("thread") or {}
        tid = thread.get("id")
        if tid:
            self.active_threads.add(tid)
            try:
                self.subscribe(tid)
                self.store.event("INFO", "thread", "新会话并已订阅: %s" % tid,
                                 event_code="thread_started", thread_id=tid)
            except Exception as exc:
                self.store.event("WARN", "thread", "订阅新会话失败: %r" % (exc,),
                                 event_code="subscribe_failed", thread_id=tid)

    def _on_thread_status_changed(self, p):
        tid = p.get("threadId")
        st = (p.get("status") or {}).get("type")
        if st and st != "idle":
            return
        self.store.event("DEBUG", "thread", "会话状态: %s" % st, event_code="thread_status", thread_id=tid)
