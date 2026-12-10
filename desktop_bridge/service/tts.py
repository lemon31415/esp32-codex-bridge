# -*- coding: utf-8 -*-
"""语音播报（TTS）：文字 -> 16 kHz 单声道 16 位 PCM。

两种实现，自动选择：
  1. pywin32 直接调用 SAPI（进程内，约几十毫秒），首选；
  2. 退回启动 PowerShell 调用 System.Speech（约 300 ms 额外开销）。

只负责“合成”，不做播放；播放交给 ESP32。
"""

import os
import re
import subprocess
import sys
import tempfile
import time
import wave

RATE = 16000
CHANNELS = 1
SAMPLE_WIDTH = 2

VOICES = {
    "huihui": "Microsoft Huihui Desktop",    # 中文女声（SAPI，最快）
    "kangkang": "Microsoft Kangkang",        # 中文男声（OneCore）
    "yaoyao": "Microsoft Yaoyao",            # 中文女声（OneCore，更年轻）
}
DEFAULT_VOICE = VOICES["huihui"]             # 默认固定音色
EN_VOICE = "Microsoft Zira Desktop"          # 英文回复时自动切换
last_voice = ""                              # 上一次实际使用的音色（供日志核对）
MAX_SPEAK_CHARS = 180                        # 超过这个长度只播前段

_ENUM_16K_16BIT_MONO = 18                    # SpeechAudioFormatType.SAFT16kHz16BitMono

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TMP_DIR = os.path.join(ROOT, "data", "tts")  # 沙箱内也能写，且不入库


# ---------------- 文本处理 ----------------

_MD_PATTERNS = [
    (re.compile(r"```.*?```", re.S), "。"),        # 代码块不播
    (re.compile(r"`[^`]*`"), " "),      # 行内代码直接丢掉，不念
    (re.compile(r"\*\*([^*]*)\*\*"), r"\1"),
    (re.compile(r"^#{1,6}\s*", re.M), ""),
    (re.compile(r"^\s*[-*+]\s+", re.M), ""),
    (re.compile(r"^\s*\d+\.\s+", re.M), ""),
    (re.compile(r"\[([^\]]*)\]\([^)]*\)"), r"\1"),
    (re.compile(r"[*_~>]"), ""),
    (re.compile(r"\n{2,}"), "\n"),
]


_RANGE_UNIT = "摄氏度|℃|°C|%|度|元|个|分|秒|小时|天|公里|米|厘米|毫米|GB|MB|KB|字|次|岁|斤"


def _normalize_symbols(t):
    """把符号念成中文，避免“5~15℃”被念成“五百一十五摄氏度”。"""
    t = re.sub("℃|°C", "摄氏度", t)
    # 5~15 / 5～15 -> 5到15
    t = re.sub(r"(\d)\s*[~～]\s*(\d)",
               lambda m: m.group(1) + "到" + m.group(2), t)
    # 0-100℃ 这类带单位的区间
    t = re.sub(r"(\d+)\s*-\s*(\d+)(\s*)(?=" + _RANGE_UNIT + r")",
               lambda m: m.group(1) + "到" + m.group(2) + m.group(3), t)
    # 剩下的波浪号当一个停顿
    t = t.replace("~", "、").replace("～", "、")
    # “学员/学生” -> “学员或学生”
    t = re.sub(r"(?<=[\u4e00-\u9fff])\s*/\s*(?=[\u4e00-\u9fff])", "或", t)
    return t


def clean_text(text):
    """去掉 Markdown 标记，避免把星号、井号念出来。"""
    out = _normalize_symbols(text or "")
    for pattern, repl in _MD_PATTERNS:
        out = pattern.sub(repl, out)
    return out.strip()


_SENT_END = "\u3002\uff01\uff1f\uff1b\n"          # 。！？；换行
_PATH_HINT = None   # 不再用正则，见 _looks_noisy()
_FAIL_WORDS = ("\u5931\u8d25", "\u62a5\u9519", "\u9519\u8bef", "\u5f02\u5e38",
               "\u65e0\u6cd5", "\u8d85\u65f6", "\u88ab\u62d2\u7edd")


def _tidy(t):
    """收拾清洗后留下的空档和重复标点，避免念出“写进 ，主要”。"""
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\s+(?=[\u4e00-\u9fff])", "", t)
    t = re.sub(r"\s+([\uff0c\u3002\uff1b\uff1a\u3001\uff01\uff1f])", r"\1", t)
    t = re.sub(r"([\uff0c\u3001]){2,}", r"\1", t)
    t = t.replace("\uff0c\u3002", "\u3002").replace("\uff1a\u3002", "\u3002")
    t = t.replace("\u3002\u3002", "\u3002")
    t = t.replace("\u548c\uff0c", "\uff0c").replace("\uff0c\u548c", "\uff0c")
    return t.strip()


_EN_WORD = re.compile(r"[A-Za-z]{2,}")


def _english_clean(line):
    """英文行：保留单词，去掉代码标记、路径、网址。"""
    t = _INLINE_CODE.sub(" ", line)
    t = _URL.sub(" ", t)
    t = _WIN_PATH.sub(" ", t)
    t = _FILE_EXT.sub(" ", t)
    t = re.sub(r"[`*#_>|~]+", " ", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def _first_sentence_en(line):
    """英文行取第一句（按 . ! ? 切）。"""
    m = re.search(r"[.!?](?=\s|$)", line)
    return line[:m.end()].strip() if m else line.strip()


def _en_sentences(line):
    """把英文行切成句子列表。"""
    parts = re.split(r"(?<=[.!?])\s+", line.strip())
    return [x.strip() for x in parts if x.strip()]


def pick_voice(text):
    """英文为主的内容用英文音色念，避免中文音色读英文单词很别扭。"""
    cn = len(_CN.findall(text))
    en = len(_EN_WORD.findall(text))
    # 只有几乎没有中文时才切英文音色；中英混排仍用中文音色，避免中文被念歪
    if cn < 4 and en >= 5:
        return EN_VOICE
    return DEFAULT_VOICE


def _first_sentence(line):
    """取一行里的第一句（遇到句号/问号/感叹号/分号就停）。"""
    buf = []
    for ch in line:
        if ch in _SENT_END:
            break
        buf.append(ch)
    return "".join(buf).strip(" \t\u3000-*")


_INLINE_CODE = re.compile(r"`[^`]*`")
_WIN_PATH = re.compile(r"[A-Za-z]:\\[^\s\uff0c\u3002\uff1b\uff09]*")
_URL = re.compile(r"https?://\S+")
_FILE_EXT = re.compile(r"[\w./-]+\.(py|js|md|json|txt|cs|bat|c|cpp|h|wav)\b")
_ASCII_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")
_CN = re.compile(r"[\u4e00-\u9fff]")
_IDENT = re.compile(r"\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+\b")   # snake_case 标识符
_CALL = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\(\)")            # 函数名
_FLAG = re.compile(r"(?<!\w)--?[A-Za-z][A-Za-z-]*")              # 命令行参数


def _sanitize_line(line):
    """去掉行内代码、路径、URL、英文标识符，只留下能念的中文。"""
    t = _INLINE_CODE.sub("", line)
    t = _URL.sub("", t)
    t = _WIN_PATH.sub("", t)
    t = _FILE_EXT.sub("", t)
    t = _IDENT.sub("", t)
    t = _CALL.sub("", t)
    t = _FLAG.sub("", t)
    t = t.replace("（）", "").replace("()", "")
    return t.strip(" \t\u3000\uff0c,\u3001:\uff1a-*")


def key_points(text, max_chars=90):
    """只保留关键点：中文行取首句，英文行保留原句，凑到字数上限为止。"""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    picked = []          # [(片段, 是否英文)]
    total = 0
    for line in lines:
        clean = _sanitize_line(line)
        sent = _first_sentence(clean)
        cn = len(_CN.findall(sent))
        en_line = _english_clean(line)
        en_words = len(_EN_WORD.findall(en_line))

        if cn >= 8 or (cn >= 4 and en_words < 5):
            piece, is_en = sent, False
        elif en_words >= 3 and len(en_line) >= 10:
            # 英文尽量多念几句，直到接近字数上限
            room = max_chars - total
            buf = ""
            for sent_en in _en_sentences(en_line):
                if len(buf) + len(sent_en) + 1 > room:
                    break
                buf = (buf + " " + sent_en).strip()
            piece, is_en = (buf or _first_sentence_en(en_line)), True
        else:
            continue

        if total + len(piece) > max_chars:
            left = max_chars - total
            if left < 12:
                break
            piece = piece[:left]
            is_en = False   # 截断后按中文规则收尾
        picked.append((piece, is_en))
        total += len(piece) + 1
        if total >= max_chars:
            break

    if not picked:
        return ""

    cn_parts = [p.strip("\u3002\uff0c") for p, e in picked if not e]
    en_parts = [p.strip() for p, e in picked if e]
    chunks = []
    if cn_parts:
        chunks.append("\u3002".join(cn_parts).strip("\u3002") + "\u3002")
    if en_parts:
        chunks.append(" ".join(en_parts))
    return _tidy(" ".join(chunks))


def prepare(text, status=None, mode="auto", max_chars=90):
    """决定念什么。

    mode = "auto"：短回复整句念；长回复只念关键点；失败类回复先报状态。
    mode = "full"：尽量整段念（仍受 max_chars*3 限制）
    mode = "points"：只念关键点
    """
    body = clean_text(text)
    if not body:
        return ""

    prefix = ""
    if status and any(w in body[:60] for w in _FAIL_WORDS):
        prefix = "\u4efb\u52a1\u51fa\u9519\u4e86\u3002"

    if mode == "full":
        core = body if len(body) <= max_chars * 3 else key_points(body, max_chars * 3)
    elif mode == "points":
        core = key_points(body, max_chars)
    else:  # auto
        if len(body) <= 60:
            core = body if body.endswith(tuple("\u3002\uff01\uff1f")) else body + "\u3002"
        else:
            core = key_points(body, max_chars)
            if not core:
                # 全是代码或英文被滤空时，退回正文首句，保证一定有声音
                core = _first_sentence(_english_clean(body.splitlines()[0])) or body[:max_chars]
            # 只要「念出来的」比「原文」短很多（超过 40 字），就提醒看屏幕。
            # 用原文长度判断，而不是清洗后长度：代码型回答清洗后变短，但屏幕上确实还有很多内容
            raw_len = len((text or "").strip())
            if raw_len - len(core) > 40:
                if pick_voice(core) == EN_VOICE:
                    core += " See the screen for the rest."
                else:
                    core += "\u5176\u4f59\u770b\u5c4f\u5e55\u3002"

    return _tidy((prefix + (core or body[:max_chars]))[: max_chars * 3 + 40])


# ---------------- 合成 ----------------

def _synth_win32(text, voice_name, wav_path):
    import win32com.client as win32

    voice = win32.Dispatch("SAPI.SpVoice")
    if voice_name:
        tokens = voice.GetVoices()
        for i in range(tokens.Count):
            if voice_name.lower() in tokens.Item(i).GetDescription().lower():
                voice.Voice = tokens.Item(i)
                break

    stream = win32.Dispatch("SAPI.SpFileStream")
    fmt = win32.Dispatch("SAPI.SpAudioFormat")
    fmt.Type = _ENUM_16K_16BIT_MONO
    stream.Format = fmt
    try:
        stream.Open(wav_path, 3, False)     # 3 = SSFMCreateForWrite
    except Exception:
        stream.Open(wav_path, 3)
    voice.AudioOutputStream = stream
    try:
        voice.Speak(text, 0)            # 0 = 同步、不弹 UI
    finally:
        stream.Close()


_PS_SCRIPT = r"""
param([string]$textFile, [string]$wav, [string]$voice, [string]$nameFile)
Add-Type -AssemblyName System.Speech
$t = [IO.File]::ReadAllText($textFile, [Text.Encoding]::UTF8)
$sp = New-Object System.Speech.Synthesis.SpeechSynthesizer
if ($voice) { $sp.SelectVoice($voice) }
if ($nameFile) { [IO.File]::WriteAllText($nameFile, $sp.Voice.Name, [Text.Encoding]::UTF8) }
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000,
        [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
        [System.Speech.AudioFormat.AudioChannel]::Mono)
$sp.SetOutputToWaveFile($wav, $fmt)
$sp.Speak($t)
$sp.Dispose()
"""


def _synth_powershell(text, voice_name, wav_path):
    """返回实际使用的音色名。音色不存在时 SelectVoice 会抛错，不会静默退回默认音色。"""
    os.makedirs(TMP_DIR, exist_ok=True)
    tag = str(int(time.time() * 1000))
    txt_path = os.path.join(TMP_DIR, "text_%s.txt" % tag)
    ps_path = os.path.join(TMP_DIR, "tts_%s.ps1" % tag)
    name_path = os.path.join(TMP_DIR, "name_%s.txt" % tag)
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(text)
    with open(ps_path, "w", encoding="utf-8-sig") as f:
        f.write(_PS_SCRIPT)
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-WindowStyle", "Hidden", "-File", ps_path,
             txt_path, wav_path, voice_name or "", name_path],
            check=True, capture_output=True, timeout=60,
        )
        actual = ""
        if os.path.exists(name_path):
            try:
                with open(name_path, encoding="utf-8-sig") as f:
                    actual = f.read().strip()
            except Exception:
                actual = ""
        return actual
    finally:
        for path in (txt_path, ps_path, name_path):
            try:
                os.remove(path)
            except OSError:
                pass


def apply_volume(pcm, volume=1.0):
    """调整数字音量。

    volume < 1：直接线性衰减；
    volume > 1：用 tanh 软限幅，响度提升但不会像硬削波那样刺耳。
    """
    if not pcm or abs(volume - 1.0) < 0.01:
        return pcm
    import numpy as np
    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    if volume <= 1.0:
        y = x * volume
    else:
        y = np.tanh(x * volume) * 0.97
    y = np.clip(y, -1.0, 1.0)
    return (y * 32767.0).astype(np.int16).tobytes()


def synth(text, voice_name=DEFAULT_VOICE, volume=1.0):
    """合成语音，返回 (pcm_bytes, sample_rate, 耗时 ms)。volume=1.0 为原始音量。

    脚本语言（SAPI，进程内）优先；不是 SAPI 音色（如 OneCore 的康康/瑶瑶）时
    改用 PowerShell 的 System.Speech。两种方式都会核对“实际用上的音色”，
    名字对不上就报错，绝不静默退回默认音色。
    """
    global last_voice
    text = (text or "").strip()
    if not text:
        return b"", RATE, 0

    t0 = time.time()
    os.makedirs(TMP_DIR, exist_ok=True)
    wav_path = os.path.join(TMP_DIR, "tts_%d.wav" % int(time.time() * 1000))
    actual = ""
    try:
        sapi_voices = list_voices()
        use_sapi = any(voice_name.lower() in v.lower() for v in sapi_voices)
        if use_sapi:
            _synth_win32(text, voice_name, wav_path)
            actual = voice_name
        else:
            actual = _synth_powershell(text, voice_name, wav_path)

        if voice_name and actual and voice_name.lower() not in actual.lower():
            raise RuntimeError("音色未生效: 期望 %s，实际 %s" % (voice_name, actual))

        with wave.open(wav_path, "rb") as w:
            rate = w.getframerate()
            ch = w.getnchannels()
            width = w.getsampwidth()
            data = w.readframes(w.getnframes())
    finally:
        try:
            os.remove(wav_path)
        except OSError:
            pass

    if (rate, ch, width) != (RATE, CHANNELS, SAMPLE_WIDTH):
        raise RuntimeError("合成格式异常: %d Hz / %d 声道 / %d 字节" % (rate, ch, width))
    last_voice = actual or voice_name
    data = apply_volume(data, volume)
    return data, rate, int((time.time() - t0) * 1000)


def list_voices():
    """SAPI 音色（程序内可直接用）。"""
    try:
        import win32com.client as win32
        voice = win32.Dispatch("SAPI.SpVoice")
        tokens = voice.GetVoices()
        return [tokens.Item(i).GetDescription() for i in range(tokens.Count)]
    except Exception:
        return []


def list_all_voices():
    """系统全部音色（含 OneCore），用于排查“为什么没换音色”。"""
    os.makedirs(TMP_DIR, exist_ok=True)
    ps_path = os.path.join(TMP_DIR, "list_voices.ps1")
    with open(ps_path, "w", encoding="utf-8-sig") as f:
        f.write(r"""
Add-Type -AssemblyName System.Speech
$sp = New-Object System.Speech.Synthesis.SpeechSynthesizer
foreach ($v in $sp.GetInstalledVoices()) { Write-Output $v.VoiceInfo.Name }
$sp.Dispose()
""")
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-WindowStyle", "Hidden", "-File", ps_path],
            capture_output=True, text=True, timeout=30,
        )
        return [x.strip() for x in out.stdout.splitlines() if x.strip()]
    except Exception:
        return []
    finally:
        try:
            os.remove(ps_path)
        except OSError:
            pass


if __name__ == "__main__":
    sample = sys.argv[1] if len(sys.argv) > 1 else "语音播报测试，如果你听到这句话，说明链路正常。"
    pcm, rate, ms = synth(sample)
    print("合成完成: %.2f 秒音频, %d ms, %d 字节" % (len(pcm) / 2.0 / rate, ms, len(pcm)))
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "tts_sample.wav")
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with wave.open(out, "wb") as w:
        w.setnchannels(CHANNELS)
        w.setsampwidth(SAMPLE_WIDTH)
        w.setframerate(rate)
        w.writeframes(pcm)
    print("已保存:", out)

