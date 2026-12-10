# -*- coding: utf-8 -*-
"""ESP32-Codex 研究数据中心（只读）。

只读取 data/research.db 与 data/esp32-server.log，
不写入、不修改任何运行数据；没有数据时显示“暂无数据”。
"""

import datetime
import os
import sqlite3
import statistics
import sys
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QTextCursor
from PySide6.QtWidgets import (QApplication, QCheckBox, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QMainWindow,
                               QPlainTextEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "research.db")
LOG_PATH = os.path.join(ROOT, "data", "esp32-server.log")

NO_DATA = "暂无数据"

QSS = """
QWidget { font-family: "Microsoft YaHei UI", "Microsoft YaHei"; font-size: 13px; color: #1F2430; }
QMainWindow, QWidget#page { background: #F4F6F9; }
QFrame#card { background: #FFFFFF; border: 1px solid #E3E7EE; border-radius: 10px; }
QLabel#kpiValue { font-size: 26px; font-weight: 600; color: #1A5FB4; }
QLabel#kpiLabel { color: #6B7280; font-size: 12px; }
QLabel#kpiNote { color: #9AA3B2; font-size: 11px; }
QLabel#section { font-size: 15px; font-weight: 600; color: #1F2430; }
QTableWidget { background: #FFFFFF; border: 1px solid #E3E7EE; border-radius: 8px; gridline-color: #EEF1F6; }
QHeaderView::section { background: #F7F9FC; border: none; border-bottom: 1px solid #E3E7EE; padding: 6px; color: #4B5563; font-weight: 600; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: transparent; padding: 8px 18px; color: #5B6472; }
QTabBar::tab:selected { color: #1A5FB4; font-weight: 600; border-bottom: 2px solid #1A5FB4; }
QPushButton { background: #FFFFFF; border: 1px solid #D6DCE6; border-radius: 6px; padding: 5px 12px; }
QPushButton:hover { background: #F0F4FA; }
QPlainTextEdit { background: #10151C; color: #D6DEE8; border-radius: 8px; font-family: Consolas, "Courier New"; font-size: 12px; }
"""


def connect_ro():
    if not os.path.exists(DB_PATH):
        return None
    try:
        uri = "file:%s?mode=ro" % DB_PATH.replace("\\", "/")
        conn = sqlite3.connect(uri, uri=True, timeout=3)
        conn.row_factory = sqlite3.Row
        return conn
    except Exception:
        return None


def p95(values):
    if not values:
        return None
    data = sorted(values)
    idx = max(0, min(len(data) - 1, int(round(0.95 * len(data) + 0.5)) - 1))
    return data[idx]


def today_start_ms():
    now = datetime.datetime.now()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return int(start.timestamp() * 1000)


def fmt_ms(v):
    if v is None:
        return "—"
    if v >= 1000:
        return "%.1f s" % (v / 1000.0)
    return "%d ms" % int(v)


def fmt_time(ms):
    try:
        return time.strftime("%m-%d %H:%M:%S", time.localtime(ms / 1000.0))
    except Exception:
        return "—"


class KpiCard(QFrame):
    def __init__(self, label, note=""):
        super().__init__()
        self.setObjectName("card")
        self.setMinimumHeight(96)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(2)
        self.value = QLabel(NO_DATA)
        self.value.setObjectName("kpiValue")
        self.name = QLabel(label)
        self.name.setObjectName("kpiLabel")
        self.note = QLabel(note)
        self.note.setObjectName("kpiNote")
        lay.addWidget(self.value)
        lay.addWidget(self.name)
        lay.addWidget(self.note)

    def set(self, text, note=None):
        self.value.setText(text)
        if note is not None:
            self.note.setText(note)


class OverviewPage(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(12)

        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.c_rounds = KpiCard("今日对话轮数", "以数据库中的任务计")
        self.c_asr = KpiCard("平均语音识别耗时", "Whisper 转文字")
        self.c_turn = KpiCard("平均 Codex 回复耗时", "提交到完成")
        self.c_tts = KpiCard("平均语音合成耗时", "文字到音频")
        for c in (self.c_rounds, self.c_asr, self.c_turn, self.c_tts):
            cards.addWidget(c, 1)
        lay.addLayout(cards)

        tables = QHBoxLayout()
        tables.setSpacing(12)

        box1 = QVBoxLayout()
        box1.setSpacing(6)
        t1 = QLabel("最近对话")
        t1.setObjectName("section")
        self.msg_table = self._make_table(["时间", "角色", "内容"], [120, 70, 400])
        box1.addWidget(t1)
        box1.addWidget(self.msg_table)

        box2 = QVBoxLayout()
        box2.setSpacing(6)
        t2 = QLabel("最近任务")
        t2.setObjectName("section")
        self.task_table = self._make_table(["时间", "状态", "耗时", "结果摘要"], [120, 90, 80, 200])
        box2.addWidget(t2)
        box2.addWidget(self.task_table)

        tables.addLayout(box1, 3)
        tables.addLayout(box2, 2)
        lay.addLayout(tables, 1)

        self.hint = QLabel("数据来自 data/research.db，只读；没有真实记录时显示“暂无数据”。")
        self.hint.setObjectName("kpiNote")
        lay.addWidget(self.hint)

    def _make_table(self, headers, widths):
        t = QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        t.setSelectionBehavior(QTableWidget.SelectRows)
        t.horizontalHeader().setStretchLastSection(True)
        for i, w in enumerate(widths[:-1]):
            t.horizontalHeader().setSectionResizeMode(i, QHeaderView.Interactive)
            t.setColumnWidth(i, w)
        t.horizontalHeader().setSectionResizeMode(len(headers) - 1, QHeaderView.Stretch)
        return t

    def refresh(self):
        conn = connect_ro()
        if conn is None:
            self.c_rounds.set(NO_DATA, "数据库不存在")
            return
        try:
            start = today_start_ms()
            rows = conn.execute(
                "SELECT duration_ms FROM tasks WHERE created_at_ms >= ? AND duration_ms IS NOT NULL",
                (start,)).fetchall()
            self.c_rounds.set(str(len(rows)) if rows else NO_DATA, "今日任务数")

            def avg_metric(name, since_ms):
                v = conn.execute(
                    "SELECT value_ms FROM performance_metrics WHERE metric=? AND ts_ms>=?",
                    (name, since_ms)).fetchall()
                return (statistics.mean([r[0] for r in v]) if v else None), len(v)

            a, na = avg_metric("asr_ms", start)
            self.c_asr.set(fmt_ms(a), "%d 个样本" % na if na else "今日暂无样本")
            a, nt = avg_metric("turn_total_ms", start)
            self.c_turn.set(fmt_ms(a), "%d 个样本" % nt if nt else "今日暂无样本")
            a, ns = avg_metric("tts_ms", start)
            self.c_tts.set(fmt_ms(a), "%d 个样本" % ns if ns else "今日暂无样本")

            msgs = conn.execute(
                "SELECT created_at_ms, role, content_text FROM messages "
                "ORDER BY created_at_ms DESC LIMIT 15").fetchall()
            self.msg_table.setRowCount(len(msgs))
            for i, m in enumerate(msgs):
                self.msg_table.setItem(i, 0, QTableWidgetItem(fmt_time(m["created_at_ms"])))
                self.msg_table.setItem(i, 1, QTableWidgetItem("我" if m["role"] == "user" else "Codex"))
                text = (m["content_text"] or "").replace("\n", " ")
                self.msg_table.setItem(i, 2, QTableWidgetItem(text[:80]))

            tasks = conn.execute(
                "SELECT created_at_ms, status, duration_ms, result_summary FROM tasks "
                "ORDER BY created_at_ms DESC LIMIT 15").fetchall()
            self.task_table.setRowCount(len(tasks))
            for i, t in enumerate(tasks):
                self.task_table.setItem(i, 0, QTableWidgetItem(fmt_time(t["created_at_ms"])))
                self.task_table.setItem(i, 1, QTableWidgetItem(t["status"] or ""))
                self.task_table.setItem(i, 2, QTableWidgetItem(fmt_ms(t["duration_ms"])))
                summary = (t["result_summary"] or "").replace("\n", " ")
                self.task_table.setItem(i, 3, QTableWidgetItem(summary[:40]))
        except Exception as exc:
            self.hint.setText("读取数据库出错：%r" % (exc,))
        finally:
            conn.close()


class PerfPage(QWidget):
    """性能统计：样本数、平均、中位数、P95、最小、最大。"""

    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)

        title = QLabel("性能统计")
        title.setObjectName("section")
        lay.addWidget(title)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["指标", "样本数", "平均", "中位数", "P95", "最小", "最大"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table, 1)

        note = QLabel("口径：asr_ms = 音频收齐到识别完成；turn_total_ms = turn/start 到 turn/completed；"
                      "tts_ms = 合成开始到 WAV 写出。跨设备指标（板子到电脑）暂不在此表，需先做时钟校准。")
        note.setWordWrap(True)
        note.setObjectName("kpiNote")
        lay.addWidget(note)

    def refresh(self):
        conn = connect_ro()
        if conn is None:
            self.table.setRowCount(0)
            return
        try:
            names = [r[0] for r in conn.execute(
                "SELECT DISTINCT metric FROM performance_metrics").fetchall()]
            names.sort()
            self.table.setRowCount(len(names))
            for i, name in enumerate(names):
                vals = [r[0] for r in conn.execute(
                    "SELECT value_ms FROM performance_metrics WHERE metric=?", (name,)).fetchall()]
                vals = [v for v in vals if v is not None]
                self.table.setItem(i, 0, QTableWidgetItem(name))
                self.table.setItem(i, 1, QTableWidgetItem(str(len(vals))))
                if vals:
                    self.table.setItem(i, 2, QTableWidgetItem(fmt_ms(statistics.mean(vals))))
                    self.table.setItem(i, 3, QTableWidgetItem(fmt_ms(statistics.median(vals))))
                    self.table.setItem(i, 4, QTableWidgetItem(fmt_ms(p95(vals))))
                    self.table.setItem(i, 5, QTableWidgetItem(fmt_ms(min(vals))))
                    self.table.setItem(i, 6, QTableWidgetItem(fmt_ms(max(vals))))
                else:
                    for c in range(2, 7):
                        self.table.setItem(i, c, QTableWidgetItem(NO_DATA))
        except Exception:
            self.table.setRowCount(0)
        finally:
            conn.close()


class LogPage(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)

        bar = QHBoxLayout()
        title = QLabel("实时日志")
        title.setObjectName("section")
        bar.addWidget(title)
        bar.addStretch(1)
        self.follow = QCheckBox("自动跟随")
        self.follow.setChecked(True)
        bar.addWidget(self.follow)
        self.pause = QPushButton("暂停刷新")
        self.pause.setCheckable(True)
        bar.addWidget(self.pause)
        lay.addLayout(bar)

        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setMaximumBlockCount(3000)
        lay.addWidget(self.text, 1)

        self._pos = 0
        self._load_all()

    def _load_all(self):
        if not os.path.exists(LOG_PATH):
            self.text.setPlainText("还没有日志文件：%s" % LOG_PATH)
            return
        try:
            with open(LOG_PATH, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()[-800:]
            self.text.setPlainText("".join(lines))
            self._pos = os.path.getsize(LOG_PATH)
            self._scroll_bottom()
        except Exception as exc:
            self.text.setPlainText("读取日志失败：%r" % (exc,))

    def _scroll_bottom(self):
        if self.follow.isChecked():
            self.text.moveCursor(QTextCursor.End)

    def refresh(self):
        if self.pause.isChecked() or not os.path.exists(LOG_PATH):
            return
        try:
            size = os.path.getsize(LOG_PATH)
            if size < self._pos:
                self._pos = 0
                self.text.clear()
            if size == self._pos:
                return
            with open(LOG_PATH, "r", encoding="utf-8", errors="replace") as f:
                f.seek(self._pos)
                chunk = f.read()
                self._pos = f.tell()
            if chunk:
                self.text.appendPlainText(chunk.rstrip("\n"))
                self._scroll_bottom()
        except Exception:
            pass


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ESP32-Codex 研究数据中心")
        self.resize(1200, 760)

        tabs = QTabWidget()
        self.overview = OverviewPage()
        self.perf = PerfPage()
        self.log = LogPage()
        tabs.addTab(self.overview, "运行总览")
        tabs.addTab(self.perf, "性能分析")
        tabs.addTab(self.log, "实时日志")
        self.setCentralWidget(tabs)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(3000)
        self.refresh()

    def refresh(self):
        self.overview.refresh()
        self.perf.refresh()
        self.log.refresh()


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
