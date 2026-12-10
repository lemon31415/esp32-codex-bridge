# -*- coding: utf-8 -*-
"""打印研究数据库的概况（本地只读查看）。"""
import os
import sqlite3
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "research.db")

def main():
    if not os.path.exists(DB):
        print("数据库还不存在:", DB)
        return
    c = sqlite3.connect(DB)
    print("=" * 56)
    print("研究数据库:", DB)
    print("=" * 56)
    for t in ("system_events", "messages", "tasks", "task_events",
              "performance_metrics", "experiments", "function_tests"):
        try:
            n = c.execute("select count(*) from %s" % t).fetchone()[0]
        except Exception:
            n = "-"
        print("  %-20s %6s 行" % (t, n))

    print("\n最近 5 条消息:")
    rows = c.execute("select created_at_ms, role, content_text from messages order by created_at_ms desc limit 5").fetchall()
    if not rows:
        print("  （暂无数据）")
    for ts, role, text in rows:
        print("  %s  %-9s %s" % (time.strftime("%m-%d %H:%M:%S", time.localtime(ts / 1000)), role, (text or "")[:40]))

    print("\n最近 5 个任务:")
    rows = c.execute("select created_at_ms, status, duration_ms, result_summary from tasks order by created_at_ms desc limit 5").fetchall()
    if not rows:
        print("  （暂无数据）")
    for ts, status, dur, summary in rows:
        print("  %s  %-10s %6s ms  %s" % (time.strftime("%m-%d %H:%M:%S", time.localtime(ts / 1000)),
                                          status, dur, (summary or "")[:30]))

    print("\n性能指标（按名称统计）:")
    try:
        rows = c.execute("select metric, count(*), avg(value_ms), min(value_ms), max(value_ms) "
                         "from performance_metrics group by metric").fetchall()
    except Exception:
        rows = []
    if not rows:
        print("  （暂无数据）")
    for metric, n, avg, lo, hi in rows:
        print("  %-14s n=%-4d 平均 %8.0f ms  最小 %8.0f  最大 %8.0f" % (metric, n, avg or 0, lo or 0, hi or 0))


if __name__ == "__main__":
    main()
