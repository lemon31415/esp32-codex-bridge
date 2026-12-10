# -*- coding: utf-8 -*-
"""ESP32 接入服务 v3：读/写/处理三线程，支持打断追加与语音审批。"""

import base64
import json
import os
import queue
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from websockets.sync.server import serve

from desktop_bridge.service import display as disp
from desktop_bridge.service import tts as TTSMOD
from desktop_bridge.service.research import Recorder
from desktop_bridge.service.asr import WhisperASR
from desktop_bridge.service.bridge_core import Board, CodexBridge, load_config, log, normalize_pcm

WS_PORT = 8765
DISCOVERY_PORT = 8766

_cfg_for_asr = {}
try:
    _cfg_for_asr = load_config()
except Exception:
    pass
ASR = WhisperASR(hotwords=_cfg_for_asr.get("asr_hotwords"))
log("ASR 模型: %s" % ASR.model_path)
# 启动时后台预热模型，避免第一次说话多等 1~2 秒
threading.Thread(target=ASR.load, name="asr-warmup", daemon=True).start()

AUDIO = bytearray()
JOBS = queue.Queue()


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "0.0.0.0"
    finally:
        s.close()


def discovery_server(stop):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", DISCOVERY_PORT))
    sock.settimeout(1.0)
    log("发现服务监听 UDP %d" % DISCOVERY_PORT)
    while not stop.is_set():
        try:
            data, addr = sock.recvfrom(512)
        except socket.timeout:
            continue
        except Exception as exc:
            log("发现服务异常: %r" % (exc,))
            break
        if data.decode("utf-8", "replace").strip().upper() == "DISCOVER":
            try:
                sock.sendto(json.dumps({"service": "esp32-codex-bridge", "ws_port": WS_PORT}).encode(), addr)
                log("响应发现请求 <- %s:%d" % addr)
            except Exception as exc:
                log("响应失败: %r" % (exc,))
    sock.close()


def worker(bridge, boards):
    """串行处理识别与提交；识别期间不影响接收新的录音。"""
    while True:
        job = JOBS.get()
        if job is None:
            break
        kind = job[0]
        board = boards.get("current")
        try:
            if kind == "audio":
                pcm, rate = job[1], job[2]
                if board is None:
                    continue
                board.send({"type": "display", "bmp": disp.render_message("识别中...")})
                t0 = time.time()
                text, asr_ms = ASR.transcribe_pcm(pcm, rate)
                st = getattr(ASR, "last_stats", {}) or {}
                log("识别(%.1f 秒音频, %d ms): %s  [片段%d 保留%d no_speech=%.2f]"
                    % (len(pcm) / 2.0 / rate, asr_ms, text, st.get("segs", -1), st.get("kept", -1), st.get("max_nsp", -1.0)))
                if REC:
                    REC.user_message(text, source="esp32_voice", asr_ms=asr_ms,
                                     audio_sec=len(pcm) / 2.0 / rate)
                board.send({"type": "asr_text", "text": text})
                board.send({"type": "display", "bmp": disp.render_message("你说：\n" + text)})
                job = ("text", text, "recorded")
                kind = "text"
                if not text.strip():
                    board.send({"type": "display_pending", "text": "没听清，请再说一次"})
                    continue
            if kind == "text":
                text = job[1]
                if board is None:
                    continue
                if REC and (len(job) < 3 or job[2] != "recorded"):
                    REC.user_message(text, source="esp32_text")
                if bridge.busy():
                    bridge.steer(text)
                    board.send({"type": "display_pending", "text": "已追加:" + text[:12]})
                    continue
                # 轮次放到独立线程跑，处理线程立刻可以接下一句
                threading.Thread(target=run_turn_job, args=(bridge, board, text), daemon=True).start()
        except Exception as exc:
            log("处理失败: %r" % (exc,))
            if board is not None:
                board.send({"type": "display_pending", "text": "处理失败"})
        finally:
            JOBS.task_done()


def speak(board, reply, status=None, task_id=None):
    """把 Codex 回复合成语音推给板子；失败只记日志，不影响文字链路。"""
    try:
        text = TTSMOD.prepare(reply, status=status, mode=TTS_MODE, max_chars=TTS_MAX)
        if not text:
            return
        voice = TTSMOD.pick_voice(text)
        pcm, rate, ms = TTSMOD.synth(text, voice_name=voice, volume=TTS_VOLUME)
        if not pcm:
            return
        log("播报: 合成 %d ms, %.1f 秒音频, %d 字, 音量 %.2f, 音色 %s" % (ms, len(pcm) / 2.0 / rate, len(text), TTS_VOLUME, TTSMOD.last_voice))
        board.send({"type": "tts_begin", "rate": rate, "bytes": len(pcm)})
        step = 8192
        for off in range(0, len(pcm), step):
            board.send({
                "type": "tts_chunk",
                "seq": off // step,
                "data": base64.b64encode(pcm[off:off + step]).decode("ascii"),
            })
        board.send({"type": "tts_end"})
        if REC:
            REC.tts(text, ms, voice=TTSMOD.last_voice, volume=TTS_VOLUME, task_id=task_id)
    except Exception as exc:
        log("语音播报失败: %r" % (exc,))

def run_turn_job(bridge, board, text):
    """在独立线程里执行一轮，完成后把结果发回板子。"""
    try:
        board.send({"type": "display_pending", "text": "处理中..."})
        task_id = REC.turn_start(text, trigger="esp32_voice") if REC else None
        t1 = time.time()
        reply, status = bridge.run_turn(text)
        cost = int((time.time() - t1) * 1000)
        log("Codex 回复(%s, %dms): %s" % (status, cost, reply[:80]))
        scroll = disp.render_scroll(reply) if reply else None
        if scroll:
            # 回答长于一屏：发整段长图，由板子滚屏展示
            board.send({"type": "display_scroll", "bmp": scroll[0]})
        else:
            board.send({"type": "display", "bmp": disp.render_message(reply)})
        board.send({"type": "assistant_text", "text": reply, "status": status, "cost_ms": cost})
        if REC:
            REC.turn_reply(task_id, reply, cost, status)
        if TTS_ON:
            threading.Thread(target=speak, args=(board, reply, status, task_id), daemon=True).start()
    except Exception as exc:
        log("轮次执行失败: %r" % (exc,))
        board.send({"type": "display_pending", "text": "执行失败"})


def make_delta_sender(boards, interval=0.6):
    """把 Codex 正在生成的文字限流到屏幕，提高“响应快”的感觉。"""
    last = {"t": 0.0}

    def cb(text):
        now = time.time()
        if now - last["t"] < interval:
            return
        last["t"] = now
        board = boards.get("current")
        if board is None:
            return
        board.send({"type": "display", "bmp": disp.render_message(text.strip()[-200:])})

    return cb


def tts_test_watcher(boards):
    """调试用：把要试听的文字写进 data/tts_test.txt，服务 1 秒内会念出来。

    这样不用重启服务、也不用模拟客户端，就能单独验证喇叭和音色。
    """
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "data", "tts_test.txt")
    while True:
        time.sleep(1.0)
        if not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read().strip()
            os.remove(path)
        except Exception:
            continue
        board = boards.get("current")
        if not text or board is None:
            log("试听请求被忽略（内容为空或板子未连接）")
            continue
        log("试听: %s" % text[:40])
        threading.Thread(target=speak, args=(board, text), daemon=True).start()


def make_handler(bridge, boards):
    def handler(ws):
        board = Board(ws, None)
        boards["current"] = board
        bridge.board = board
        log("板子已连接 <- %s:%s" % (board.peer[0], board.peer[1]))
        # 先把“已连接 / 已断开”两张状态图缓存到板子，
        # 这样断网时板子能本地立即显示“已断开”，不需要等电脑端回应
        try:
            board.send({"type": "local_status",
                        "conn": disp.render_message("已连接电脑\n按住 BOOT 键说话"),
                        "lost": disp.render_message("连接已断开\n正在自动重连...\n请稍候")})
        except Exception as exc:
            log("状态图下发失败: %r" % (exc,))
        # 再让板子重新初始化屏幕：上电若屏幕状态异常，这一步会把它拉回正常
        board.send({"type": "display_init"})
        board.send({"type": "display", "bmp": disp.render_message("已连接电脑\n按住 BOOT 键说话")})

        # 自检用：设置了 ESP32_TTS_TEST 环境变量时，连上就播一句，方便验证喇叭
        test_text = os.environ.get("ESP32_TTS_TEST", "").strip()
        if test_text:
            threading.Thread(target=speak, args=(board, test_text), daemon=True).start()
        try:
            for raw in ws:
                raw = raw.rstrip("\x00")
                try:
                    msg = json.loads(raw)
                except Exception:
                    continue
                mtype = msg.get("type")
                if mtype == "audio_chunk":
                    try:
                        AUDIO.extend(base64.b64decode(msg.get("data") or ""))
                    except Exception as exc:
                        log("音频解码失败: %r" % (exc,))
                    if msg.get("last"):
                        pcm = normalize_pcm(bytes(AUDIO))
                        rate = int(msg.get("rate") or 16000)
                        AUDIO.clear()
                        log("收到音频 %.1f 秒" % (len(pcm) / 2.0 / rate))
                        JOBS.put(("audio", pcm, rate))
                elif mtype == "user_text":
                    text = (msg.get("text") or "").strip()
                    if text:
                        JOBS.put(("text", text))
                elif mtype == "approval_reply":
                    approve = bool(msg.get("approve"))
                    bridge.answer_approval(msg.get("id"), approve)
                    # 先给人可见的反馈，否则屏幕会一直停在授权提示上
                    board.send({"type": "display", "bmp": disp.render_message(
                        "已允许，正在执行...\n请稍候" if approve else "已拒绝\n任务不会执行")})
                    log("审批反馈已下发屏幕: %s" % ("允许" if approve else "拒绝"))
                elif mtype == "ping":
                    board.send({"type": "ack", "ts": int(time.time() * 1000), "echo": "ping"})
        except Exception as exc:
            log("连接异常: %r" % (exc,))
        finally:
            board.close()
            if boards.get("current") is board:
                boards["current"] = None
            bridge.board = None
            log("板子已断开")
    return handler


def main():
    global REC, TTS_ON, TTS_MODE, TTS_MAX, TTS_VOLUME
    cfg = load_config()
    TTS_ON = bool(cfg.get("tts_enabled", True))
    TTS_MODE = str(cfg.get("tts_mode", "auto"))
    TTS_MAX = int(cfg.get("tts_max_chars", 90))
    TTS_VOLUME = float(cfg.get("tts_volume", 1.0))
    bridge = CodexBridge(cfg)
    boards = {}
    stop = threading.Event()

    log("=" * 50)
    log("ESP32 接入服务 v3  本机 IP=%s  WS=%d  UDP=%d" % (local_ip(), WS_PORT, DISCOVERY_PORT))
    log("目标会话: %s" % (cfg.get("esp32_thread_id") or "(未配置)"))

    global REC
    ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    REC = Recorder(os.path.join(ROOT_DIR, "data"), cfg.get("esp32_thread_id") or "", log)
    if REC.enabled:
        log("研究数据采集已启用: %s" % REC.store.path)
        REC.service_start({"ip": local_ip(), "ws_port": WS_PORT})
    else:
        log("研究数据采集未启用（不影响语音链路）")

    bridge.on_delta = make_delta_sender(boards)
    threading.Thread(target=worker, args=(bridge, boards), daemon=True).start()
    threading.Thread(target=discovery_server, args=(stop,), daemon=True).start()
    threading.Thread(target=tts_test_watcher, args=(boards,), daemon=True).start()

    try:
        with serve(make_handler(bridge, boards), "0.0.0.0", WS_PORT, max_size=None, ping_interval=None) as server:
            log("WebSocket 监听 0.0.0.0:%d" % WS_PORT)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        JOBS.put(None)
        if REC:
            REC.service_stop("normal")
        log("服务停止")


if __name__ == "__main__":
    main()
