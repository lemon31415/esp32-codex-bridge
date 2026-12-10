# -*- coding: utf-8 -*-
"""生成 docs/通信链路说明.docx（版式与 项目报告 一致）。"""
import os
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

OUT = r"D:\CodexWorkspace\esp32-codex-bridge\docs\通信链路说明.docx"
BODY_CN, HEAD_CN = "宋体", "黑体"
LATIN, LATIN_HEAD = "Times New Roman", "Arial"
MONO = "Consolas"

doc = Document()
cp = doc.core_properties
cp.title = "\u901a\u4fe1\u94fe\u8def\u8bf4\u660e\uff1a\u4ece\u4e00\u53e5\u8bed\u97f3\u5230\u5c4f\u5e55\u56de\u590d"
cp.author = "ESP32-Codex 项目"
cp.last_modified_by = "ESP32-Codex 项目"
cp.subject = "ESP32-Codex \u53cc\u7aef\u7cfb\u7edf\u5185\u90e8\u6280\u672f\u6587\u6863"
cp.comments = ""
cp.revision = 1

sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.left_margin = sec.right_margin = Cm(2.6)
sec.top_margin = sec.bottom_margin = Cm(2.1)
sec.header_distance = sec.footer_distance = Cm(1.3)


def set_font(run, latin=LATIN, ea=BODY_CN, size=None, bold=None, color=None):
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color
    run.font.name = latin
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    for k, v in (("w:ascii", latin), ("w:hAnsi", latin), ("w:eastAsia", ea), ("w:cs", latin)):
        rf.set(qn(k), v)


normal = doc.styles["Normal"]
normal.font.size = Pt(10.5)
normal.font.name = LATIN
normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_CN)
normal.paragraph_format.line_spacing = 1.34
normal.paragraph_format.space_after = Pt(5)
normal.paragraph_format.first_line_indent = Cm(0.74)

title_style = doc.styles["Title"]
t_pPr = title_style.element.get_or_add_pPr()
for old in t_pPr.findall(qn("w:pBdr")):
    t_pPr.remove(old)

for name, size, before, after in (("Heading 1", 14.5, 12, 6), ("Heading 2", 12, 10, 5)):
    st = doc.styles[name]
    st.font.size = Pt(size)
    st.font.bold = True
    st.font.color.rgb = RGBColor(0, 0, 0)
    st.font.name = LATIN_HEAD
    rpr = st.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    for k, v in (("w:ascii", LATIN_HEAD), ("w:hAnsi", LATIN_HEAD), ("w:eastAsia", HEAD_CN), ("w:cs", LATIN_HEAD)):
        rf.set(qn(k), v)
    st.paragraph_format.space_before = Pt(before)
    st.paragraph_format.space_after = Pt(after)
    st.paragraph_format.first_line_indent = Cm(0)
    st.paragraph_format.keep_with_next = True


def para(text, indent=True, size=10.5, space_after=None):
    p = doc.add_paragraph()
    if not indent:
        p.paragraph_format.first_line_indent = Cm(0)
    if space_after is not None:
        p.paragraph_format.space_after = Pt(space_after)
    set_font(p.add_run(text), size=size)
    return p


def rich(parts, indent=True, space_after=None):
    """parts: [(text, bold)]"""
    p = doc.add_paragraph()
    if not indent:
        p.paragraph_format.first_line_indent = Cm(0)
    if space_after is not None:
        p.paragraph_format.space_after = Pt(space_after)
    for text, bold in parts:
        set_font(p.add_run(text), size=10.5, bold=bold)
    return p


def h1(text):
    p = doc.add_heading(level=1)
    set_font(p.add_run(text), latin=LATIN_HEAD, ea=HEAD_CN, size=14.5, bold=True, color=RGBColor(0, 0, 0))
    return p


def h2(text):
    p = doc.add_heading(level=2)
    set_font(p.add_run(text), latin=LATIN_HEAD, ea=HEAD_CN, size=12, bold=True, color=RGBColor(0, 0, 0))
    return p


def no_borders(table):
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement("w:" + edge)
        el.set(qn("w:val"), "none")
        el.set(qn("w:sz"), "0")
        borders.append(el)
    table._tbl.tblPr.append(borders)


def shade(cell, hexval):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hexval)
    tcPr.append(shd)


def cell_text(cell, text, bold=False, size=9.5, mono=False, align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.15
    if mono:
        set_font(p.add_run(text), latin=MONO, ea=BODY_CN, size=size, bold=bold)
    else:
        set_font(p.add_run(text), size=size, bold=bold)


def fix_widths(t, widths):
    t.autofit = False
    tbl = t._tbl
    tblPr = tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:type"), "dxa")
    tblW.set(qn("w:w"), str(int(sum(widths) / 2.54 * 1440)))
    tblPr.append(tblW)
    grid = tbl.find(qn("w:tblGrid"))
    if grid is not None:
        for gc, w in zip(grid.findall(qn("w:gridCol")), widths):
            gc.set(qn("w:w"), str(int(w / 2.54 * 1440)))
    for row in t.rows:
        for c, w in zip(row.cells, widths):
            c.width = Cm(w)


def add_table(headers, rows, widths, mono_cols=(), keep_together=False):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    for i, htext in enumerate(headers):
        cell_text(t.rows[0].cells[i], htext, bold=True)
        shade(t.rows[0].cells[i], "EFEFEF")
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cell_text(cells[i], val, mono=(i in mono_cols))
    fix_widths(t, widths)
    trPr = t.rows[0]._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))
    th = OxmlElement("w:tblHeader")
    th.set(qn("w:val"), "true")
    trPr.append(th)
    for r_ in t.rows[1:]:
        r_._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    rows_to_keep = t.rows[:-1] if keep_together else t.rows[:1]
    for r_ in rows_to_keep:
        for c in r_.cells:
            for p in c.paragraphs:
                p.paragraph_format.keep_with_next = True
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return t


def add_field(paragraph, instr, size=9):
    r = paragraph.add_run()
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), instr)
    t = OxmlElement("w:t")
    t.text = "1"
    ir = OxmlElement("w:r")
    ir.append(t)
    fld.append(ir)
    r._element.addnext(fld)
    set_font(r, size=size)


footer = sec.footer
fp = footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
fp.paragraph_format.first_line_indent = Cm(0)
set_font(fp.add_run("- "), size=9, color=RGBColor(0x59, 0x59, 0x59))
add_field(fp, "PAGE", size=9)
set_font(fp.add_run(" -"), size=9, color=RGBColor(0x59, 0x59, 0x59))

# ---------------- 正文 ----------------
tp = doc.add_paragraph()
tp.style = doc.styles["Title"]
tp.paragraph_format.first_line_indent = Cm(0)
tp.paragraph_format.space_before = Pt(0)
tp.paragraph_format.space_after = Pt(3)
set_font(tp.add_run("通信链路说明：从一句语音到屏幕回复"),
         latin=LATIN_HEAD, ea=HEAD_CN, size=17, bold=True, color=RGBColor(0, 0, 0))

sub = doc.add_paragraph()
sub.paragraph_format.first_line_indent = Cm(0)
sub.paragraph_format.space_after = Pt(10)
set_font(sub.add_run("ESP32-Codex 双端系统内部技术文档（代码行号对照版）"), size=10.5,
         color=RGBColor(0x44, 0x44, 0x44))

meta = doc.add_table(rows=4, cols=2)
no_borders(meta)
for i, (k, v) in enumerate([
    ("项目名称", "ESP32 语音终端与 Windows Codex 桌面版单会话互通"),
    ("文档用途", "说明一句语音如何变成 Codex 消息、回复如何回到 OLED，以及审批链路"),
    ("代码版本", "2026 年 12 月 3 日，提交 7bad8bc（行号以此版本为准）"),
    ("对应源码", "esp32_firmware/main/main.c、desktop_bridge/service/*.py"),
]):
    c0, c1 = meta.rows[i].cells
    cell_text(c0, k, bold=True, size=10)
    cell_text(c1, v, size=10)
fix_widths(meta, [3.2, 12.6])

doc.add_paragraph().paragraph_format.space_after = Pt(2)

h1("一、链路总览")
para("系统由上到下分为六层，语音从麦克风进入，最后以点阵形式出现在 OLED 上。"
     "中间任何一层出错，都可以按本文档的行号直接定位到具体代码。")
add_table(
    ["层次", "所在位置", "职责"],
    [
        ["采集", "main.c:276  send_audio()", "按住按键期间读 I2S 麦克风，取左声道存为 16 位 PCM"],
        ["上传", "main.c:313-329", "按块切片、base64 编码，通过 WebSocket 发往电脑"],
        ["接收与识别", "esp32_server.py:134-144 / asr.py:55-63", "拼包、音量归一化、Whisper 转文字"],
        ["提交", "bridge_core.py:300-315  run_turn()", "走 app-server 的 turn/start 提交到共享会话"],
        ["回传", "bridge_core.py:215-229", "读线程接收 turn/item 通知，取出回复文本"],
        ["显示", "display.py:74-77 → main.c:413-427", "文字渲染成 128×64 点阵，板上解码后刷屏"],
    ],
    [2.4, 6.2, 7.2],
    mono_cols=(1,),
)

h1("二、上行：一句话变成一条 Codex 消息")
para("下表按执行顺序列出上行链路的全部节点。序号 7 之后已经在电脑端运行，"
     "因此排查顺序建议是：先看串口有没有“音频已上传”，再看日志有没有“识别(... ms)”，最后看有没有“轮次开始”。")
add_table(
    ["序号", "代码位置", "做什么"],
    [
        ["1", "main.c:334  talk_task()", "按键主循环，每 50 ms 轮询一次 BOOT 键"],
        ["2", "main.c:352-383", "存在待审批请求时，按键改走授权分支，不进入录音"],
        ["3", "main.c:386-395", "按下并保持超过 30 ms，调用 send_audio()"],
        ["4", "main.c:284-294", "循环读取 I2S；立体声每两帧取左声道，写入缓冲区"],
        ["5", "main.c:296-308", "计算峰值，低于 200 判定麦克风未接好，直接放弃本次录音"],
        ["6", "main.c:313-329", "分块 base64，组装 audio_chunk（含 rate 与 last 标志）后逐条发送"],
        ["7", "esp32_server.py:134-144", "累积音频块；last 为真时收尾，交给归一化处理"],
        ["8", "bridge_core.py:69-84", "normalize_pcm()：去直流并归一化峰值到 24000"],
        ["9", "esp32_server.py:144", "任务入队，由 worker 串行消费"],
        ["10", "esp32_server.py:63-101", "worker()：先下发“识别中...”，再进入识别"],
        ["11", "asr.py:68-70", "PCM 转 float32，送入 Whisper"],
        ["12", "asr.py:55-63", "中文识别，beam_size=1，附普通话提示词"],
        ["13", "asr.py:41-53", "模型加载：优先 CUDA float16，失败回退 CPU int8"],
        ["14", "esp32_server.py:79-85", "记录识别耗时与文本；空结果提示“没听清”"],
        ["15", "esp32_server.py:86-95", "按忙碌状态分流：追加到当前轮次，或新开一轮"],
        ["16", "bridge_core.py:276-298", "busy() 判定与 steer() 追加，携带 expectedTurnId"],
        ["17", "esp32_server.py:104-116", "run_turn_job()：独立线程执行一轮，完成后回传结果"],
        ["18", "bridge_core.py:300-315", "run_turn()：turn/start 提交，等待完成事件"],
        ["19", "bridge_core.py:311-315", "从 item/completed 中取 agentMessage 作为回复文本"],
        ["20", "bridge_core.py:144-160", "首次使用时建立后端连接并恢复会话（见第三节）"],
    ],
    [1.2, 6.4, 8.2],
    mono_cols=(1,),
)

h1("三、关键一步：如何接进桌面版正在使用的同一个会话")
para("整个系统里，真正决定“是不是同一条对话”的只有一处：建立连接时发送的 thread/resume。"
     "其余代码都只是在这条会话上收发消息。")
add_table(
    ["代码位置", "内容", "说明"],
    [
        ["bridge_core.py:38", "hub_url = ws://127.0.0.1:49880", "指向桌面版自己也在连接的那个本地后端，而不是另起一个服务"],
        ["bridge_core.py:144-160", "ensure()", "首次使用时连接后端：发送 initialize，然后启动常驻读线程"],
        ["bridge_core.py:157", 'thread/resume\uff08threadId = \u539f\u4f1a\u8bdd ID\uff0cexcludeTurns = true\uff09', "恢复配置文件中指定的会话；只拉取会话本身，不重放历史轮次"],
        ["bridge_core.py:180-213", "_read_loop()", "统一接收响应、通知与服务端请求，是唯一读入口"],
        ["config/bridge.local.json", "esp32_thread_id", "会话 ID 的存放位置，与桌面版当前对话一致"],
    ],
    [5.2, 6.4, 4.2],
    mono_cols=(0,),
)
rich([("因此，判断是否真的共享同一个会话，不能只看“是否连上”，而要同时满足：", False)], space_after=3)
para("（1）thread/resume 使用的是原会话 ID；（2）桌面版当时打开的也是这条会话；"
     "（3）外部提交的消息出现在桌面版界面上；（4）桌面版提交的消息能被外部读线程收到。"
     "四条中最容易被忽略的是后两条，它们才是“实时双向”的证据。", indent=True)

h1("四、下行：Codex 回复如何变成屏幕内容")
add_table(
    ["序号", "代码位置", "做什么"],
    [
        ["1", "bridge_core.py:215-229", "turn/started 记录轮次；item/completed 累积内容；turn/completed 置完成标志"],
        ["2", "esp32_server.py:110-113", "计算耗时，渲染点阵，下发 display 与 assistant_text"],
        ["3", "display.py:74-77", "点阵转 base64，长度约 1368 字符"],
        ["4", "display.py:28-55", "用系统字体绘制 128×64，逐字测宽换行，最多 5 行，超出补省略号"],
        ["5", "display.py:58-71", "转换为 SSD1306 页格式：8 页 × 128 列，低位在上"],
        ["6", "main.c:475-496", "接收数据帧，支持多帧拼接，凑成完整 JSON 才解析"],
        ["7", "main.c:413-427", "base64 解码、长度校验，写入显存后刷屏"],
        ["8", "main.c:140-155", "oled_flush() 按页写入 I2C；oled_clear() 清屏"],
        ["9", "main.c:158-181", "oled_progress()：录音期间在屏幕上绘制百分比进度条"],
    ],
    [1.2, 6.4, 8.2],
    mono_cols=(1,),
)

h1("五、审批链路：高风险操作如何交给人确认")
para("审批是唯一会把“执行权”交回给用户的环节，因此默认值是拒绝而不是允许。")
add_table(
    ["序号", "代码位置", "做什么"],
    [
        ["1", "bridge_core.py:231-245", "收到后端的 requestApproval 请求，截取不超过 40 字的说明"],
        ["2", "bridge_core.py:246-252", "下发 approval 消息（含 id），同时推一张“长按=允许 短按=拒绝”的提示图"],
        ["3", "bridge_core.py:43, 254-262", "建立等待队列；超时 60 秒自动判为拒绝"],
        ["4", "main.c:435-446", "板上置“待审批”标志，按键从录音键切换为授权键"],
        ["5", "main.c:352-384", "松开时计算按住时长：超过 800 ms 视为允许，否则拒绝"],
        ["6", "main.c:364-377", "兼容 id 为数字或字符串两种形式，回传 approval_reply"],
        ["7", "esp32_server.py:149-150", "收到回复后调用 answer_approval()"],
        ["8", "bridge_core.py:263-273", "放行等待队列，向 后端回传 accept 或 decline"],
    ],
    [1.2, 6.4, 8.2],
    mono_cols=(1,),
)

h1("六、连接与设备发现")
p6 = para("为了不把电脑 IP 写死在固件里，板子通过 UDP 广播寻找电脑，找到后再建立 WebSocket。")
p6.paragraph_format.keep_with_next = True
add_table(
    ["代码位置", "做什么"],
    [
        ["esp32_server.py:40-60", "电脑端监听 UDP 8766，收到 DISCOVER 后把自己的地址回给板子"],
        ["main.c:551-578", "板子广播 DISCOVER，2 秒超时；收到回应即记下电脑地址"],
        ["main.c:503-516", "ws_start()：用发现的地址连接 ws://IP:8765/"],
        ["main.c:523-546", "link_task()：断线后每 10 秒重试；电脑地址变化则重建连接"],
        ["esp32_server.py:178-180", "在 0.0.0.0:8765 上提供 WebSocket 服务"],
    ],
    [6.0, 9.8],
    mono_cols=(0,),
    keep_together=True,
)

h1("七、可用于报告的设计要点")
para("以下五点是与普通“聊天机器人”实现的主要区别，适合在研究报告的技术方案章节展开。")
rich([("线程分离。 ", True), ("接收、发送、处理各由一个线程负责，识别或等待审批时不会阻塞收消息，"
                            "这是“回答过程中还能继续说话”的前提。", False)])
rich([("追加而非新消息。 ", True), ("一轮尚未结束时再次说话，走 turn/steer 并携带 expectedTurnId，"
                                 "内容并入当前轮次，避免会话分叉或出现两个并行回答。", False)])
rich([("中文渲染放在电脑端。 ", True), ("板子不保存中文字库，只接收 1 KB 点阵，既节省 Flash，"
                                "也保证了显示效果与字体一致性。", False)])
rich([("安全默认值。 ", True), ("审批在 60 秒内无响应即判为拒绝，而不是默认放行；失败也会如实回传状态。", False)])
rich([("入模前归一化。 ", True), ("识别前把音频峰值拉齐到固定水平，明显改善小声说话时的识别率。", False)])

h1("八、语音播报（TTS）规则")
para("播报在电脑端合成，板子只负责播放。它与屏幕显示有本质区别："
     "屏幕是流式的，一个字一个字往外长；播报则是“一轮结束后整段播”。"
     "播报只是听觉呈现，不替代对话记录。")

h2("（1）什么时候播")
add_table(
    ["条件", "行为"],
    [
        ["一轮回答完成", "把最终回复送去播报"],
        ["轮内追加（steer）", "不单独播，并入当前轮，结束时一起播"],
        ["回复里出现失败类字眼", "开头加一句“任务出错了。”（前 60 字内匹配）"],
        ["配置 tts_enabled = false", "不播报"],
    ],
    [5.0, 10.8],
    mono_cols=(0,),
)

h2("（2）播什么：按长度分三档")
add_table(
    ["回复长度", "播报方式"],
    [
        ["≤ 60 字", "完整播报"],
        ["60 字 ~ 130 字", "只播关键点（上限 90 字）"],
        ["播报比原文少 40 字以上", "关键点 + “其余看屏幕。（通常对应原文超 130 字）”"],
        ["关键点为空（全是代码）", "退回首句，保证一定有声音"],
    ],
    [5.0, 10.8],
    mono_cols=(0,),
)
para("关键点的提取规则：逐行取首句；中文行需汉字不少于 8 个（或 ≥ 4 且英文词 < 5）；"
     "英文行尽量保留整句；累加到 90 字停止，余量不足 12 字也停止，避免半句话。")

h2("（3）清洗规则：避免把代码念出来")
add_table(
    ["内容", "处理"],
    [
        ["代码块", "整块不播"],
        ["行内代码、路径、URL、文件名", "删除"],
        ["snake_case 标识符、函数名()、--参数", "删除"],
        ["Markdown 标记（** # - 1. 链接）", "去掉，只留文字"],
        ["℃、温度区间 0-100℃", "念作“摄氏度”“0到100”"],
        ["斜杠（学员/学生）", "念作“或”"],
    ],
    [7.4, 8.4],
)

h2("（4）什么声音念")
add_table(
    ["情况", "音色"],
    [
        ["默认", "Microsoft Huihui Desktop（中文女声，最快）"],
        ["中文 < 4 字 且 英文词 ≥ 5", "切换为 Microsoft Zira Desktop"],
        ["中英混排", "仍用中文音色，避免中文被念歪"],
        ["可选音色", "huihui / kangkang（男）/ yaoyao（年轻女声）"],
    ],
    [7.4, 8.4],
)

h2("（5）怎么播到板子上")
add_table(
    ["环节", "说明"],
    [
        ["合成", "16 kHz / 16 bit / 单声道 PCM，进程内调用 SAPI，约 68~855 ms"],
        ["传输", "按 8 KB 分块：tts_begin → tts_chunk… → tts_end"],
        ["播放", "板端队列逐块写 I2S；无声音时持续送静音保持功放时钟"],
        ["打断", "按 BOOT 键立即停止并清空待播队列"],
        ["记录", "每次播报写入数据库：合成耗时、字数、音色、音量"],
    ],
    [3.0, 12.8],
    mono_cols=(0,),
)

h2("（6）可调参数")
add_table(
    ["参数", "位置", "当前值"],
    [
        ["tts_enabled", "配置文件", "true"],
        ["tts_mode", "配置文件（auto / full / points）", "auto"],
        ["tts_max_chars", "配置文件", "90"],
        ["tts_volume", "配置文件", "0.2"],
        ["整段播报阈值", "tts.py prepare()", "60 字"],
        ["追加提示条件", "tts.py prepare()", "少 40 字以上"],
    ],
    [5.0, 7.4, 3.4],
    mono_cols=(0,),
)

h1("九、附注")
para("本文档中的行号对应 2026 年 12 月 3 日的代码版本（提交 7bad8bc）。"
     "12 月 4 日之后固件又新增了滚动、断网状态图、Wi-Fi 无限重连等功能，部分行号已发生偏移；"
     "新增的第八节（语音播报）不涉及行号。实际排查时建议以函数名检索，比直接跳转行号更可靠。")
para("文档由 AI Agent 依据实际源码整理，其中代码位置与流程经人工核对；"
     "结论性判断（例如“是否共享同一会话”）以第四节所列四项证据为准，不以连接成功本身作为依据。")

doc.save(OUT)
print("saved:", OUT)
