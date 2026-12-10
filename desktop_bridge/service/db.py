# -*- coding: utf-8 -*-
"""SQLite 访问层：建库、迁移、备份与写入辅助。"""

import glob
import os
import sqlite3
import time

MIGRATIONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "migrations")


def _now_ms():
    return int(time.time() * 1000)


class Store:
    def __init__(self, data_dir):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        self.backup_dir = os.path.join(data_dir, "backup")
        os.makedirs(self.backup_dir, exist_ok=True)
        self.path = os.path.join(data_dir, "research.db")
        self.conn = sqlite3.connect(self.path, timeout=10, isolation_level=None,
                                    check_same_thread=False)  # 多线程写入，配合调用方加锁
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA synchronous=NORMAL")

    # ---------- 结构与备份 ----------

    def migrate(self):
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version INTEGER PRIMARY KEY, applied_at_ms INTEGER NOT NULL, description TEXT)"
        )
        applied = {r["version"] for r in self.conn.execute("SELECT version FROM schema_migrations")}
        for path in sorted(glob.glob(os.path.join(MIGRATIONS_DIR, "*.sql"))):
            name = os.path.basename(path)
            try:
                version = int(name.split("_", 1)[0])
            except ValueError:
                continue
            if version in applied:
                continue
            with open(path, encoding="utf-8") as f:
                sql = f.read()
            self.conn.executescript(sql)
            self.conn.execute(
                "INSERT OR REPLACE INTO schema_migrations(version, applied_at_ms, description) VALUES (?,?,?)",
                (version, _now_ms(), name),
            )
        return True

    def backup(self, keep=14):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = os.path.join(self.backup_dir, "research-%s.db" % stamp)
        try:
            self.conn.execute("VACUUM INTO ?", (target,))
        except Exception:
            return None
        old = sorted(glob.glob(os.path.join(self.backup_dir, "research-*.db")))
        for path in old[:-keep]:
            try:
                os.remove(path)
            except Exception:
                pass
        return target

    # ---------- 写入辅助 ----------

    def event(self, level, category, message, component="bridge", event_code=None,
              detail=None, thread_id=None, task_id=None):
        self.conn.execute(
            "INSERT INTO system_events(ts_ms, level, category, component, event_code, message, detail_json, thread_id, task_id)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (_now_ms(), level, category, component, event_code, message, detail, thread_id, task_id),
        )

    def message(self, mid, thread_id, turn_id, role, source, text, origin_item_id=None,
                client_id=None, created_at_ms=None, received_at_ms=None, raw=None):
        self.conn.execute(
            "INSERT OR REPLACE INTO messages(id, thread_id, turn_id, role, source, origin_item_id, client_id,"
            " content_text, content_json, created_at_ms, received_at_ms) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (mid, thread_id, turn_id, role, source, origin_item_id, client_id, text, raw,
             created_at_ms or _now_ms(), received_at_ms or _now_ms()),
        )

    def task_start(self, task_id, thread_id, turn_id, started_at_ms, trigger_source="unknown"):
        self.conn.execute(
            "INSERT OR REPLACE INTO tasks(id, thread_id, turn_id, status, trigger_source, created_at_ms, started_at_ms)"
            " VALUES (?,?,?,?,?,?,?)",
            (task_id, thread_id, turn_id, "thinking", trigger_source, started_at_ms, started_at_ms),
        )

    def task_update(self, task_id, **kw):
        if not kw:
            return
        keys = ", ".join("%s=?" % k for k in kw)
        self.conn.execute("UPDATE tasks SET %s WHERE id=?" % keys, list(kw.values()) + [task_id])

    def task_event(self, task_id, event_type, item_id=None, tool_name=None, ok=None, payload=None):
        self.conn.execute(
            "INSERT INTO task_events(task_id, ts_ms, event_type, item_id, tool_name, ok, payload_json)"
            " VALUES (?,?,?,?,?,?,?)",
            (task_id, _now_ms(), event_type, item_id, tool_name, ok, payload),
        )

    def metric(self, name, value_ms, task_id=None, message_id=None, note=None,
               measured_on="bridge", clock_method="direct", confidence="high"):
        self.conn.execute(
            "INSERT INTO performance_metrics(metric, value_ms, task_id, message_id, measured_on,"
            " clock_method, confidence, ts_ms, note) VALUES (?,?,?,?,?,?,?,?,?)",
            (name, value_ms, task_id, message_id, measured_on, clock_method, confidence, _now_ms(), note),
        )

    # ---------- 只读查询 ----------

    def counts(self):
        out = {}
        for table in ("system_events", "messages", "tasks", "task_events", "performance_metrics"):
            out[table] = self.conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
        return out

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass
