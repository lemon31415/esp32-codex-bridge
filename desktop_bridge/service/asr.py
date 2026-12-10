# -*- coding: utf-8 -*-
"""本地语音识别（faster-whisper）：优先 GPU，不可用时退回 CPU。"""

import os
import threading
import time

# 必须在导入 faster_whisper 之前把 nvidia DLL 目录加入 PATH
_SP = os.path.join(os.path.dirname(os.__file__), "site-packages", "nvidia")
_dll_dirs = []
if os.path.isdir(_SP):
    for _sub in ("cublas", "cudnn", "cuda_nvrtc"):
        _root = os.path.join(_SP, _sub)
        if not os.path.isdir(_root):
            continue
        for _dirpath, _dirnames, _files in os.walk(_root):
            if any(f.endswith(".dll") for f in _files):
                _dll_dirs.append(_dirpath)
                try:
                    os.add_dll_directory(_dirpath)
                except Exception:
                    pass
if _dll_dirs:
    os.environ["PATH"] = ";".join(_dll_dirs) + ";" + os.environ.get("PATH", "")

import numpy as np
from faster_whisper import WhisperModel

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODELS_DIR = os.path.join(ROOT, "data", "models")
# 优先 medium（中文准确率更高），缺失时自动退回 small
PREFERRED_MODELS = ("faster-whisper-medium", "faster-whisper-small")


def resolve_model_dir():
    for name in PREFERRED_MODELS:
        path = os.path.join(MODELS_DIR, name)
        if os.path.isfile(os.path.join(path, "model.bin")):
            return path
    return os.path.join(MODELS_DIR, "faster-whisper-small")


DEFAULT_MODEL = resolve_model_dir()

# 专有名词热词：不改模型，只告诉解码器“这些词很可能出现”。
# 修改方式：改这里，或在 config/bridge.local.json 里加 "asr_hotwords": ["..."]
DEFAULT_HOTWORDS = "Codex ESP32 DeepSeek 挑战杯 桥接 固件 烧录 OLED 麦克风 功放 会话"


class WhisperASR:
    def __init__(self, model_path=None, device="cuda", compute_type="float16", cpu_threads=8,
                 hotwords=None):
        self.hotwords = hotwords if hotwords is not None else DEFAULT_HOTWORDS
        self.model_path = model_path or resolve_model_dir()
        self.device = device
        self.compute_type = compute_type
        self.cpu_threads = cpu_threads
        self.model = None
        self.load_ms = None
        self._lock = threading.Lock()   # 避免预热线程与识别线程同时加载模型
        self.last_stats = {}

    def load(self):
        if self.model is not None:
            return
        with self._lock:
            if self.model is not None:
                return
            self._load_impl()

    def _load_impl(self):
        t0 = time.time()
        try:
            self.model = WhisperModel(self.model_path, device=self.device,
                                      compute_type=self.compute_type, cpu_threads=self.cpu_threads)
        except Exception:
            self.model = WhisperModel(self.model_path, device="cpu",
                                      compute_type="int8", cpu_threads=self.cpu_threads)
            self.device = "cpu"
            self.compute_type = "int8"
        self.load_ms = int((time.time() - t0) * 1000)

    PROMPT = "以下是普通话的句子。"

    def _run(self, audio, language="zh"):
        self.load()
        t0 = time.time()
        segments, info = self.model.transcribe(
            audio, language=language, beam_size=5,
            initial_prompt=self.PROMPT,
            hotwords=(self.hotwords or None),
            condition_on_previous_text=False)
        parts = []
        total = 0
        kept = 0
        max_nsp = 0.0
        for seg in segments:
            total += 1
            nsp = getattr(seg, "no_speech_prob", 0.0)
            max_nsp = max(max_nsp, nsp)
            # 丢弃“静音被强行识别”的片段，避免出现幻听文本
            if nsp > 0.85:
                continue
            kept += 1
            parts.append(seg.text)
        self.last_stats = {"segs": total, "kept": kept, "max_nsp": round(max_nsp, 3)}
        text = "".join(parts).strip()
        # medium 对静音会把提示词原样吐回来，需要过滤
        if text and text.rstrip("。. ") == self.PROMPT.rstrip("。. "):
            text = ""
        return text, int((time.time() - t0) * 1000)

    def transcribe_file(self, path, language="zh"):
        return self._run(path, language)

    def transcribe_pcm(self, pcm_bytes, sample_rate=16000, language="zh"):
        audio = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        return self._run(audio, language)
