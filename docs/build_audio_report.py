# -*- coding: utf-8 -*-
import os
from docx import Document
from docx.shared import Pt, Cm, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

OUT = r"D:\CodexWorkspace\esp32-codex-bridge\docs\第一次音频测试报告.docx"
FIG1 = r"D:\CodexWorkspace\.tmp\codex-probe\wave.png"
FIG2 = r"D:\CodexWorkspace\.tmp\codex-probe\wave_good.png"

CN, EN = "宋体", "Times New Roman"
doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
sec.left_margin = sec.right_margin = Inches(1)
sec.top_margin = sec.bottom_margin = Inches(1)

def set_font(run, size=12, bold=None, color=None, en=EN, cn=CN):
    if size: run.font.size = Pt(size)
    if bold is not None: run.font.bold = bold
    if color is not None: run.font.color.rgb = color
    run.font.name = en
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts'); rpr.append(rf)
    for k, v in (('w:ascii', en), ('w:hAnsi', en), ('w:eastAsia', cn), ('w:cs', en)):
        rf.set(qn(k), v)

normal = doc.styles['Normal']
normal.font.size = Pt(12)
normal.font.name = EN
normal.element.rPr.rFonts.set(qn('w:eastAsia'), CN)
normal.paragraph_format.line_spacing = 1.1
normal.paragraph_format.space_before = Pt(0)
normal.paragraph_format.space_after = Pt(6)

title_style = doc.styles['Title']
for b in title_style.element.xpath("./w:pPr/w:pBdr/w:bottom"):
    b.set(qn("w:val"), "nil")

for name, size, before, after in (('Heading 1', 15, 12, 6),):
    st = doc.styles[name]
    st.font.size = Pt(size); st.font.bold = True
    st.font.color.rgb = RGBColor(0, 0, 0); st.font.name = EN
    rpr = st.element.get_or_add_rPr()
    rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts'); rpr.append(rf)
    for k, v in (('w:ascii', EN), ('w:hAnsi', EN), ('w:eastAsia', '黑体'), ('w:cs', EN)):
        rf.set(qn(k), v)
    st.paragraph_format.space_before = Pt(before)
    st.paragraph_format.space_after = Pt(after)
    st.paragraph_format.first_line_indent = Cm(0)
    st.paragraph_format.keep_with_next = True

def para(text, indent=True, size=12, bold=False, space_after=6):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    if indent:
        p.paragraph_format.first_line_indent = Cm(0.74)
    else:
        p.paragraph_format.first_line_indent = Cm(0)
    set_font(p.add_run(text), size=size, bold=bold)
    return p

def h1(text):
    p = doc.add_heading(level=1)
    set_font(p.add_run(text), size=15, bold=True, color=RGBColor(0,0,0), cn='黑体')
    return p

def shade(cell, hexval):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear'); shd.set(qn('w:color'), 'auto'); shd.set(qn('w:fill'), hexval)
    tcPr.append(shd)

def cell_text(cell, text, bold=False, size=10.5):
    cell.text = ''
    p = cell.paragraphs[0]
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(3)
    set_font(p.add_run(text), size=size, bold=bold)

def table_borders(t):
    borders = OxmlElement('w:tblBorders')
    for edge in ('top','left','bottom','right','insideH','insideV'):
        el = OxmlElement('w:' + edge)
        el.set(qn('w:val'), 'single'); el.set(qn('w:sz'), '4')
        el.set(qn('w:space'), '0'); el.set(qn('w:color'), 'D9D9D9')
        borders.append(el)
    t._tbl.tblPr.append(borders)

def add_table(headers, rows, widths):
    t = doc.add_table(rows=1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    t.autofit = False
    table_borders(t)
    for i, h in enumerate(headers):
        cell_text(t.rows[0].cells[i], h, bold=True)
        shade(t.rows[0].cells[i], 'EDEDED')
    for r_i, row in enumerate(rows):
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cell_text(cells[i], v)
            if r_i % 2 == 1:
                shade(cells[i], 'F7F7F7')
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Inches(w)
    t.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
    doc.add_paragraph().paragraph_format.space_after = Pt(2)

def figure(path, caption, width=5.9):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.add_run().add_picture(path, width=Inches(width))
    c = doc.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.paragraph_format.first_line_indent = Cm(0)
    c.paragraph_format.space_after = Pt(10)
    set_font(c.add_run(caption), size=9.5, color=RGBColor(0x44,0x44,0x44))

tp = doc.add_paragraph(); tp.style = doc.styles['Title']
tp.paragraph_format.first_line_indent = Cm(0)
tp.paragraph_format.space_after = Pt(4)
set_font(tp.add_run("第一次音频测试报告：ESP32 语音输入接入 Codex"), size=19, bold=True, color=RGBColor(0,0,0), cn='黑体')

meta = doc.add_table(rows=4, cols=2)
meta.autofit = False
b = OxmlElement('w:tblBorders')
for edge in ('top','left','bottom','right','insideH','insideV'):
    el = OxmlElement('w:' + edge); el.set(qn('w:val'), 'none'); b.append(el)
meta._tbl.tblPr.append(b)
for i, (k, v) in enumerate([
    ("报告", "第一次音频测试报告"),
    ("编写", "作者 提出需求并执行测试，Codex 负责实现与调试"),
    ("读者", "项目组、挑战杯评审"),
    ("日期", "2026 年 12 月 2 日"),
]):
    c0, c1 = meta.rows[i].cells
    cell_text(c0, k, bold=True); cell_text(c1, v)
    c0.width = Inches(0.9); c1.width = Inches(5.6)
doc.add_paragraph().paragraph_format.space_after = Pt(4)

h1("摘要")
para("12 月 2 日，ESP32 语音终端第一次完成「说话、识别、写入 Codex 会话、回复回传屏幕」的完整闭环。测试中说出「帮我看一下今天的工作安排」，识别结果一字不差，Codex 在既有会话中给出回答，全过程约 15 秒。")
para("测试同时暴露了两个此前未发现的问题：录音数据因 I2S 声道配置错误而错位，以及麦克风输出电平仅为满量程的 6%。两者已修复，判断依据是录音波形与频谱数据，不是猜测。")

h1("背景")
para("被测系统由四部分组成：ESP32-S3 终端负责采集与显示，Python 桥接服务负责转发与协调，共享后端承载真实的 Codex 会话，模型仍为 DeepSeek。语音链路为按住 BOOT 键录音，采样 16 kHz、16 位、单声道，经 WebSocket 分片上传，电脑端用 faster-whisper 识别，文本写入会话 00000000，回复渲染成 128x64 点阵回传屏幕。")
para("本次只验证语音输入，不涉及语音播报。功放 MAX98357A 已接线但未接扬声器，全程以文字和屏幕输出为准。")

add_table(["项目", "配置"], [
    ["主控", "ESP32-S3，8 MB PSRAM，16 MB Flash"],
    ["麦克风", "INMP441，I2S，BCLK=GPIO4，WS=GPIO5，SD=GPIO6，L/R 接地"],
    ["屏幕", "SSD1306 128x64，I2C，SDA=GPIO8，SCL=GPIO9"],
    ["功放", "MAX98357A，I2S，引脚 15/16/17，未接扬声器"],
    ["网络", "手机热点，板子 192.168.1.50，电脑 192.168.1.100"],
    ["识别", "faster-whisper small，CPU int8，8 线程"],
], [1.3, 5.2])

h1("测试结果")
para("第一次测试识别结果为空。保存录音并分析波形后，峰值为 1335，约一半采样值为零，过零率 99.9%，频谱能量集中在 0 Hz 与 8000 Hz。这种每隔一个采样就反相的特征说明数据流错位，而不是麦克风没有收到声音。原因是 I2S 配置为单声道模式，读取时却按双声道帧长度解析。")
figure(FIG1, "图 1　修正前的录音波形：几乎没有语音起伏，呈现为等幅噪声", width=5.4)

para("修正为双声道模式并只取左声道后，波形立刻呈现正常的语音包络，但识别仍为空。进一步测量发现峰值只有 2058，仅为满量程 32767 的 6%，Whisper 将其判定为静音。电脑端在识别前加入去直流与峰值归一化，目标电平 24000，识别随即成功。")

para("最终结果：1.92 秒语音，归一化后峰值 24000，RMS 3951.6，识别耗时 5406 毫秒，内容为「帮我看一下今天的工作安排。」，Codex 耗时 9381 毫秒，回复正确且写入了原会话。")
figure(FIG2, "图 2　修正后的录音波形：语音包络清晰，峰值达到 24000", width=5.4)

add_table(["阶段", "耗时", "结果"], [
    ["录音与上传", "约 0.3 秒", "1.92 秒音频，61440 字节"],
    ["语音识别", "5406 毫秒", "帮我看一下今天的工作安排。"],
    ["Codex 回复", "9381 毫秒", "正确回答并写入会话 00000000"],
    ["合计", "约 15 秒", "首次端到端成功"],
], [1.6, 1.6, 3.3])

h1("建议")
para("第一，把识别搬到 GPU。当前 5.4 秒的识别耗时占全程三分之一，CUDA 依赖仍在下载，装好后预计降到 1 秒以内。")
para("第二，接入语音播报。功放已接线，只需电脑端合成音频并下发，即可让回复说出来。")
para("第三，把本次数据写入研究数据库。这次已经拿到峰值、RMS、识别耗时、回复耗时四项指标，可作为性能实验的第一个样本。后续连续测试 20 次，统计成功率与耗时分布，才谈得上可复现。")
para("第四，接受当前 15 秒的交互节奏。语音对话在 15 秒内完成属于可用范围，但连续追问会显得慢，建议在 GPU 落地后再评估是否需要流式识别。")

h1("附录")
para("测量方法：录音由板子按 16 kHz 单声道采集，电脑端保存为 WAV 后统计峰值、RMS 与过零率。识别与回复耗时由桥接服务在本机时钟上打点，不使用跨设备时间戳相减。")
para("已知限制：未验证长时间连续录音的稳定性，也未测试扬声器接入后的回声影响。设备端与电脑端时钟未同步，因此没有测量端到端单向延迟。")

doc.save(OUT)
print("SAVED", os.path.getsize(OUT))
