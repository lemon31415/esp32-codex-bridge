# -*- coding: utf-8 -*-
"""录音波形查看器：监听 data/audio-debug.wav，每次录音后自动刷新。"""

import os
import sys
import tkinter as tk
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WAV = os.path.join(ROOT, "data", "audio-debug.wav")
CW, CH = 920, 300


def read_wav(path):
    with wave.open(path, "rb") as w:
        n, rate = w.getnframes(), w.getframerate()
        raw = w.readframes(n)
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    return a, rate


class Viewer:
    def __init__(self, root):
        self.root = root
        root.title("ESP32 录音波形")
        self.canvas = tk.Canvas(root, width=CW, height=CH, bg="#121212", highlightthickness=0)
        self.canvas.pack()
        self.info = tk.Label(root, text="等待录音……按住 BOOT 键说话，松手后这里会刷新",
                             bg="#121212", fg="#8fd8a8", font=("Microsoft YaHei", 10))
        self.info.pack(fill="x", pady=6)
        self.last_mtime = 0
        self.tick()

    def draw(self, a, rate):
        c = self.canvas
        c.delete("all")
        mid = CH // 2
        c.create_line(0, mid, CW, mid, fill="#3a3a3a")
        if len(a) == 0:
            return
        step = max(1, len(a) // CW)
        peak = float(np.max(np.abs(a))) or 1.0
        scale = (mid - 12) / max(peak, 1.0)
        for x in range(CW):
            seg = a[x * step:(x + 1) * step]
            if len(seg) == 0:
                continue
            y1 = mid - seg.max() * scale
            y2 = mid - seg.min() * scale
            c.create_line(x, y1, x, y2, fill="#4ade80")

        rms = float(np.sqrt(np.mean(a ** 2)))
        dur = len(a) / rate
        color = "#4ade80" if peak > 1500 else "#f87171"
        c.create_text(10, 12, anchor="nw", fill=color, font=("Consolas", 11),
                      text="时长 %.2fs   采样率 %d   峰值 %.0f   RMS %.0f   %s" %
                           (dur, rate, peak, rms,
                            "信号正常" if peak > 1500 else "信号过弱（接线或格式问题）"))

    def tick(self):
        try:
            if os.path.exists(WAV):
                m = os.path.getmtime(WAV)
                if m != self.last_mtime:
                    self.last_mtime = m
                    a, rate = read_wav(WAV)
                    self.draw(a, rate)
                    self.info.config(text="已更新：%s" % WAV)
        except Exception as exc:
            self.info.config(text="读取失败: %r" % (exc,))
        self.root.after(500, self.tick)


if __name__ == "__main__":
    r = tk.Tk()
    Viewer(r)
    r.mainloop()

