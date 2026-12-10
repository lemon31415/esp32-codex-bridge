# -*- coding: utf-8 -*-
"""生成 研究报告-ESP32语音终端接入Codex桌面版.docx"""
import os
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

OUT = r"D:\CodexWorkspace\esp32-codex-bridge\docs\研究报告-ESP32语音终端接入Codex桌面版.docx"
BODY_CN, HEAD_CN = "宋体", "黑体"
LATIN, LATIN_HEAD = "Times New Roman", "Arial"

doc = Document()
cp = doc.core_properties
cp.title = "研究报告：ESP32 语音终端接入 Codex 桌面版会话"
cp.author = "ESP32-Codex 项目"
cp.last_modified_by = "ESP32-Codex 项目"

sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.left_margin = sec.right_margin = Cm(2.6)
sec.top_margin = sec.bottom_margin = Cm(2.1)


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

ts = doc.styles["Title"]
for old in ts.element.get_or_add_pPr().findall(qn("w:pBdr")):
    ts.element.get_or_add_pPr().remove(old)

for name, size, before, after in (("Heading 1", 15, 14, 8), ("Heading 2", 12, 10, 6), ("Heading 3", 11, 8, 4)):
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


def para(text, indent=True, size=10.5, after=None, align=None):
    p = doc.add_paragraph()
    if not indent:
        p.paragraph_format.first_line_indent = Cm(0)
    if after is not None:
        p.paragraph_format.space_after = Pt(after)
    if align is not None:
        p.alignment = align
    set_font(p.add_run(text), size=size)
    return p


def rich(parts, indent=True, size=10.5, after=None):
    p = doc.add_paragraph()
    if not indent:
        p.paragraph_format.first_line_indent = Cm(0)
    if after is not None:
        p.paragraph_format.space_after = Pt(after)
    for text, bold in parts:
        set_font(p.add_run(text), size=size, bold=bold)
    return p


def h1(t, new_page=True):
    if new_page and (t.startswith("第") or t.startswith("参考文献") or t.startswith("附录")):
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    p = doc.add_heading(level=1)
    set_font(p.add_run(t), latin=LATIN_HEAD, ea=HEAD_CN, size=15, bold=True, color=RGBColor(0, 0, 0))
    return p


def h2(t):
    p = doc.add_heading(level=2)
    set_font(p.add_run(t), latin=LATIN_HEAD, ea=HEAD_CN, size=12, bold=True, color=RGBColor(0, 0, 0))
    return p


def shade(cell, hexval):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hexval)
    tcPr.append(shd)


def cell_text(cell, text, bold=False, size=9.5, align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.15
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


def add_table(headers, rows, widths, size=9.5, caption=None, keep=True):
    if caption:
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.keep_with_next = True
        set_font(p.add_run(caption), size=9.5, bold=True)
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    for i, htext in enumerate(headers):
        cell_text(t.rows[0].cells[i], htext, bold=True, size=size)
        shade(t.rows[0].cells[i], "EFEFEF")
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cell_text(cells[i], val, size=size)
    fix_widths(t, widths)
    trPr = t.rows[0]._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))
    th = OxmlElement("w:tblHeader")
    th.set(qn("w:val"), "true")
    trPr.append(th)
    for r_ in t.rows[1:]:
        r_._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    rows_to_keep = t.rows[:-1] if keep else t.rows[:1]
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

# ================= 封面 =================
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(90)
p.paragraph_format.first_line_indent = Cm(0)
set_font(p.add_run("研究报告"), latin=LATIN_HEAD, ea=HEAD_CN, size=16, bold=True, color=RGBColor(0x44, 0x44, 0x44))

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(24)
p.paragraph_format.first_line_indent = Cm(0)
set_font(p.add_run("ESP32 语音终端接入 Codex 桌面版会话"), latin=LATIN_HEAD, ea=HEAD_CN,
         size=24, bold=True, color=RGBColor(0, 0, 0))

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(12)
p.paragraph_format.first_line_indent = Cm(0)
set_font(p.add_run("让嵌入式语音硬件与桌面 AI 共用同一条对话"), size=13, color=RGBColor(0x33, 0x33, 0x33))

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(70)
p.paragraph_format.first_line_indent = Cm(0)

meta = doc.add_table(rows=5, cols=2)
for i, (k, v) in enumerate([
    ("项目名称", "ESP32 与 Windows Codex 桌面版单会话互通系统"),
    ("作者", "____________________"),
    ("指导教师", "____________________"),
    ("完成日期", "2026 年 12 月"),
    ("版本", "v1.0（对应 Git 提交 d8dd3d5）"),
]):
    c0, c1 = meta.rows[i].cells
    cell_text(c0, k, bold=True, size=11)
    cell_text(c1, v, size=11)
fix_widths(meta, [3.6, 9.6])

doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

# ================= 摘要 =================
h1("摘　要", new_page=False)
para("本文面向“让嵌入式语音终端直接接入桌面 AI 智能体”这一实际问题，设计并实现了一套 ESP32 语音终端与 Windows Codex 桌面版共用同一会话的交互系统。系统不重新开发 AI 智能体、不更换底层模型，而是通过一个纯 C# 编写的转接层，使桌面版与我们自建的桥接服务连接到同一个本地后端，从而在协议层面真正共享同一条对话线程（Thread），而非两个独立会话之间的消息同步。")
para("在硬件上，系统以 ESP32-S3 为核心，接入 INMP441 数字麦克风、MAX98357A 音频功放与 SSD1306 OLED 显示屏，实现按键录音、语音播报与状态显示。在软件上，桌面桥接程序负责音频收集与归一化、GPU 端语音识别、消息提交、事件订阅、审批转发、语音合成以及研究数据采集；显示屏上的中文内容由电脑端渲染为 128×64 点阵后下发，板端只负责点阵显示，从而避免在嵌入式端引入字库。")
para("系统实现了语音输入、流式显示、长文本滚屏、语音播报、高风险操作审批、断线自动重连与断网状态提示等完整功能。经实测，服务中断 15 秒后板子在 3~4 秒内自动恢复；手机热点中断 27 秒与 214 秒两种情形下均可自动恢复，最长中断恢复过程中板子重试 30 次且全程无需人工复位；设备断电重启后约 7 秒恢复连接。语音识别在本地 GPU 上耗时约 0.3~0.8 秒。")
para("本文如实记录了研发过程中发现的八类典型缺陷及其修复过程，包括录音样本丢失、模型重复加载竞争、提示词回声幻听、屏幕刷新与录音争夺总线等，并对尚未量化的部分（识别准确率、双端同步时延、长时间运行统计）作出明确说明，不做无依据的结论。")

p = doc.add_paragraph()
p.paragraph_format.first_line_indent = Cm(0)
p.paragraph_format.space_before = Pt(8)
set_font(p.add_run("关键词："), size=10.5, bold=True)
set_font(p.add_run("ESP32-S3；Codex；会话共享；语音识别；嵌入式显示；异常恢复"), size=10.5)

doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

# ================= 目录 =================
h1("目　录", new_page=False)
toc_items = [
    (("第一章  绪论", "4")),
    ("  1.1 研究背景", ""),
    ("  1.2 相关工作", ""),
    ("  1.3 研究目标与约束", ""),
    (("第二章  系统总体设计", "6")),
    ("  2.1 设计原则", ""),
    ("  2.2 分层架构", ""),
    ("  2.3 会话共享机制", ""),
    ("  2.4 线程模型与事件流", ""),
    ("  2.5 通信协议", ""),
    (("第三章  硬件设计", "9")),
    (("第四章  软件实现", "11")),
    (("第五章  测试与实验", "13")),
    (("第六章  创新点与不足", "15")),
    (("第七章  总结与展望", "16")),
    (("参考文献", "17")),
    (("附录", "18")),
]
for item, page in toc_items:
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.tab_stops.add_tab_stop(Cm(15.4), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
    set_font(p.add_run(item), size=10.5)
    if page:
        set_font(p.add_run("\t" + page), size=10.5)


# ================= 第一章 =================
h1("第一章  绪论")

h2("1.1 研究背景")
para("近两年，具备工具调用能力的桌面级 AI 智能体逐渐普及。这类系统可以读写文件、执行命令、生成文档，已经具备“替人办事”的能力。但它们的交互方式仍以键鼠为主：用户需要坐回电脑前，打开窗口，输入文字，等待结果。")
para("另一方面，语音交互在家庭场景中已被智能音箱验证有效，但通用音箱只能回答固定领域的问题，无法承担“帮我改代码、做表格、整理文件”这类真正的生产任务。把语音入口接到桌面智能体上，是两者结合的自然方向，却面临一个根本性的技术障碍：")
rich([("大多数“语音助手 + 智能体”的方案，本质上是两个独立的 AI 会话在互相同步文本。", True)])
para("这带来三个后果：上下文断裂（语音端说的话桌面端不知道）、任务状态割裂（桌面端在等审批，语音端毫不知情）、以及最严重的——用户以为在跟同一个助手对话，实际上是在跟两个互不相干的实例说话。")

h2("1.2 相关工作")
add_table(
    ["方案类型", "代表形态", "优点", "局限"],
    [
        ["智能音箱", "固定技能 + 云端问答", "体验成熟、成本低", "只回答，不执行复杂任务；上下文极短"],
        ["开源语音助手", "本地唤醒 + 自定义技能", "可定制、隐私好", "需要自己实现全部能力，无通用任务执行"],
        ["桌面 Agent 插件", "在 IDE / 编辑器内接语音", "贴近开发场景", "绑定单一软件，无法脱离电脑使用"],
        ["双会话同步", "语音端一问、桌面端再问一遍", "实现简单", "上下文割裂，任务状态不同步，本质不是同一助手"],
        ["本工作", "语音终端与桌面版共用同一 Thread", "同一主体、同一上下文、同一任务状态", "依赖桌面版可替换后端的机制"],
    ],
    [3.0, 5.0, 3.8, 4.0],
    caption="表 1-1  相关方案对比",
)

h2("1.3 研究目标与约束")
para("本研究的目标可以一句话概括：让 ESP32 语音终端与 Windows 上的 Codex 桌面版，使用户与它们对话时，实际上是在与同一个 AI 主体、同一条对话线程交互。")
para("为达成这一目标，同时设定了五条硬性约束，这些约束直接决定了技术路线：")
add_table(
    ["编号", "约束", "含义"],
    [
        ["C1", "不重新开发 AI 智能体", "不另起一套提示词与工具链，直接复用桌面版"],
        ["C2", "不更换底层模型", "继续使用现有 DeepSeek 配置，不因本项目改变推理来源"],
        ["C3", "不破坏现有桌面环境", "不卸载、不重置、不改动用户已在使用的配置与会话"],
        ["C4", "真实性优先", "宁可承认做不到，也不用“文本同步”冒充“会话共享”"],
        ["C5", "可回滚", "所有改动纳入版本管理，任何一步都能退回"],
    ],
    [1.6, 5.0, 8.8],
    caption="表 1-2  设计约束",
)

h2("1.4 本文主要工作")
para("（1）在不改动模型、不重建智能体的前提下，通过自研转接层使桌面版与外部程序连接到同一个本地后端，实现真正意义上的会话共享，并以五条判据完成验证。")
para("（2）设计并实现 ESP32-S3 语音终端，包含按键录音、点阵显示、音频播报三类外设，解决了中文显示、录音丢样本、总线竞争等工程问题。")
para("（3）实现桌面桥接程序，负责音频归一化、GPU 语音识别、消息提交、事件订阅、审批转发、语音合成与运行数据采集。")
para("（4）设计断线自恢复机制，包括服务中断、网络中断、设备断电三类故障场景，并用实测数据验证恢复能力。")
para("（5）建立研发过程档案：54 次版本提交、26 份过程记录、10 份技术文档，如实区分人工设计与 Agent 生成的工作。")

# ================= 第二章 =================
h1("第二章  系统总体设计")

h2("2.1 设计原则")
para("系统设计中始终坚持四条原则，它们解释了后文许多看似“绕远”的选择。")
rich([("真实性优先于完成度。", True), ("如果底层接口不支持真正共享会话，就明确说明并停止，而不是用文本同步包装成共享。", False)])
rich([("单一 AI 主体。", True), ("系统中只有 Codex 一个智能体，桥接程序不参与理解与决策，只做搬运、呈现与状态管理。", False)])
rich([("重计算留在电脑端。", True), ("语音识别、中文渲染、语音合成全部在电脑完成，板子只负责采集、显示与播放。", False)])
rich([("状态必须显式。", True), ("连接、识别、执行、审批、失败都要在屏幕上可见，不能靠“没报错”推断成功。", False)])

h2("2.2 分层架构")
para("系统自上而下分为五层，各层职责与实现位置如下表。")
add_table(
    ["层次", "职责", "实现位置"],
    [
        ["交互层", "按键录音、屏幕显示、语音播放", "ESP32-S3 固件（main.c，约 900 行）"],
        ["传输层", "WebSocket 长连接、UDP 设备发现、断线重连", "固件 + 桥接服务（端口 8765 / 8766）"],
        ["桥接层", "音频处理、语音识别、消息提交、事件订阅、审批、语音合成", "Python 服务（13 个模块，约 1700 行）"],
        ["会话层", "与桌面版共享同一个本地后端（127.0.0.1:49880）", "C# 转接层（CodexBridgeRelay.cs，209 行）"],
        ["智能层", "意图理解、规划、工具调用、任务执行", "Codex 桌面版 + 现有 DeepSeek 模型"],
    ],
    [2.4, 7.0, 6.0],
    caption="表 2-1  系统分层与实现位置",
)

h2("2.3 会话共享机制")
para("这是本项目的核心技术问题，也是最容易被含糊处理的地方。需要先区分三种不同的“共享”：")
add_table(
    ["方案", "做法", "本质", "问题"],
    [
        ["文本同步", "语音端把识别文本再发给另一个会话", "两个 AI 实例", "上下文、任务状态都不共享"],
        ["双会话镜像", "两边各自对话，定期把消息互抄", "两个 AI 实例", "会出现两个答案，任务状态冲突"],
        ["同一线程", "两端连接同一个后端，操作同一个 Thread", "一个 AI 实例", "需要后端支持外部接入"],
    ],
    [2.8, 6.4, 3.4, 3.8],
    caption="表 2-2  三种“共享”的辨析",
)
para("本项目采用的是第三种。其关键机制是：桌面版在启动时通过环境变量 CODEX_CLI_PATH 指向一个自制的转接程序，该程序把桌面版的后端连接请求转发到我们预先启动的共享后端；桥接服务同时连接这个后端，并在初始化时对目标会话发起 thread/resume。这样桌面版的界面与外部程序看到的是同一条 Thread、同一份消息序列。")
para("为了证明“真的共享”而不是“看起来像共享”，本文设定了五条判据，缺一不可：")
add_table(
    ["判据", "内容", "验证结果"],
    [
        ["A", "能恢复原来那条 Thread，而非新建", "通过（返回的 threadId 与原会话一致）"],
        ["B", "能读到该 Thread 的历史消息", "通过"],
        ["C", "能向该 Thread 提交新消息", "通过"],
        ["D", "桌面版能实时看到外部提交的消息", "通过"],
        ["E", "外部程序能收到桌面版提交的消息", "通过"],
    ],
    [1.6, 9.0, 5.2],
    caption="表 2-3  会话共享的五条判据",
)
para("其中 D、E 两条最容易被忽略，它们才是“实时双向”的证据；仅凭 thread/resume 成功，只能说明连上了会话，不能说明两端同步。")

h2("2.4 线程模型与事件流")
para("桥接服务采用三线程模型，目的是让“收、发、处理”互不阻塞：识别耗时不会导致收不到新录音，等待审批时也不会卡住其他消息。")
add_table(
    ["线程", "职责", "关键点"],
    [
        ["读线程", "唯一接收后端事件与响应", "响应与通知分流；服务端请求单独开线程处理"],
        ["写线程", "唯一向板子发送数据", "发送走队列，避免多线程同时写 WebSocket"],
        ["处理线程", "识别、提交、等待结果", "串行处理任务，轮次放到独立线程避免阻塞"],
    ],
    [2.6, 6.4, 6.8],
    caption="表 2-4  三线程模型",
)
para("一次完整交互的事件顺序为：音频块上传、识别完成、turn/start 提交、turn/started 通知、item/agentMessage/delta 流式增量、item/completed 收集结果、turn/completed 置完成标志。屏幕上的“逐字出现”正是把 delta 增量节流后转发的结果。")

h2("2.5 通信协议")
para("板子与电脑之间使用 JSON 文本帧，主要消息类型如下。")
add_table(
    ["消息类型", "方向", "作用"],
    [
        ["audio_chunk", "板上行", "分块上传录音（base64、含 last 标志）"],
        ["user_text", "板上行", "串口输入文本（备用通道）"],
        ["approval_reply", "板上行", "审批按键结果"],
        ["display", "电脑下行", "静态点阵图（128×64）"],
        ["display_scroll", "电脑下行", "长文本长图（128×N，板端滚动）"],
        ["display_init", "电脑下行", "要求板子重新初始化屏幕"],
        ["local_status", "电脑下行", "下发“已连接 / 已断开”两张状态图供本地切换"],
        ["asr_text / assistant_text", "电脑下行", "识别结果与回复文本（日志与显示用）"],
        ["tts_begin / tts_chunk / tts_end", "电脑下行", "语音播报数据流"],
    ],
    [4.6, 2.4, 8.8],
    caption="表 2-5  主要通信消息",
)

# ================= 第三章 =================
h1("第三章  硬件设计")

h2("3.1 器件选型")
add_table(
    ["器件", "型号", "作用", "选型理由"],
    [
        ["主控", "ESP32-S3（16 MB Flash / 8 MB PSRAM）", "联网、控制外设", "自带 Wi-Fi、双核、支持 I2S 与 PSRAM"],
        ["麦克风", "INMP441（I2S 数字麦克风）", "采集语音", "数字输出抗干扰，免去模拟放大与 ADC 噪声"],
        ["功放", "MAX98357A（I2S 功放）", "驱动扬声器", "内置 DAC，直接吃 I2S 数字流"],
        ["显示屏", "SSD1306 OLED 128×64（I2C）", "显示文字与状态", "接线简单、功耗低、点阵数据可远程下发"],
        ["交互", "板载 BOOT 键（GPIO0）", "录音与审批输入", "无需额外按键，长按/短按可区分"],
    ],
    [2.2, 5.4, 3.6, 4.6],
    caption="表 3-1  主要器件",
)
para("值得注意的是，麦克风与功放都使用 I2S，但分属两个独立通道（I2S_NUM_0 用于接收，I2S_NUM_1 用于发送），互不干扰。这一点在设计初期曾被怀疑是“录音被喇叭干扰”的原因，实测排除。")

h2("3.2 引脚分配")
add_table(
    ["模块", "信号", "ESP32-S3 引脚", "备注"],
    [
        ["SSD1306", "SDA", "GPIO8", "I2C，地址 0x3C"],
        ["SSD1306", "SCL", "GPIO9", "400 kHz"],
        ["INMP441", "BCLK", "GPIO4", "I2S 位时钟"],
        ["INMP441", "WS / LRCLK", "GPIO5", "左右声道选择"],
        ["INMP441", "SD", "GPIO6", "数据输出"],
        ["INMP441", "L/R", "GND", "接地表示输出左声道"],
        ["MAX98357A", "BCLK", "GPIO15", "I2S 位时钟"],
        ["MAX98357A", "LRC", "GPIO16", "帧时钟"],
        ["MAX98357A", "DIN", "GPIO17", "数据输入"],
        ["MAX98357A", "SD", "3.3 V", "使能，不接则静音"],
        ["按键", "BOOT", "GPIO0", "板载，低电平按下"],
    ],
    [3.2, 3.0, 4.2, 5.4],
    caption="表 3-2  引脚分配",
)

h2("3.3 硬件相关的三个工程问题")
rich([("（1）I2C 速率与刷新开销。", True),
      ("屏幕每帧 1024 字节，在 400 kHz 下约需 21 毫秒、200 kHz 下约 43 毫秒。录音循环中若每读一小块音频就整屏刷新，会挤占大量时间导致音频丢失（详见 5.4 节 F03）。最终采用“录音期间进度条限流到 400 毫秒一次 + I2C 保持 400 kHz”。", False)])
rich([("（2）I2S 接收缓冲深度。", True),
      ("默认 DMA 缓冲仅能容纳约 90 毫秒音频，一旦主循环被其他任务打断就会溢出丢样本。改为 8 个描述符 × 512 帧（约 250 毫秒）后，短时卡顿不再造成数据丢失。", False)])
rich([("（3）OLED 冷启动状态不确定。", True),
      ("该模块未引出 RESET 引脚，依赖上电复位，个别情况下上电后会进入异常显示状态（表现为边缘亮、中间黑）。解决方案不是改硬件，而是软件兜底：① 去掉开机时的黑白自检画面（它本身长得就像花屏）；② 每次与电脑建立连接后，由电脑端下发指令让板子重新发送初始化序列并清屏。", False)])

# ================= 第四章 =================
h1("第四章  软件实现")

h2("4.1 桥接服务")
para("桥接服务是系统的中枢，负责三件事：与板子通信、与 Codex 后端通信、把两者的事件互相翻译。启动流程为：读取本地配置（不入库）→ 启动 UDP 发现服务（8766）→ 启动 WebSocket 服务（8765）→ 首次使用时连接后端并恢复会话 → 启动处理线程。")
para("一个实际踩过的坑值得记录：启动脚本最初使用 pythonw.exe 以隐藏窗口方式运行，结果板子怎么广播都连不上。经对比实验确认，Windows 防火墙只放行了 python.exe，未放行 pythonw.exe，导致局域网 UDP 广播收不到。最终改为用 python.exe + 隐藏窗口启动，既无黑窗口也不影响联网。")

h2("4.2 语音识别")
para("识别采用 faster-whisper 加载 medium 模型（约 1.46 GB），在本地 RTX 5060 Laptop 上以 CUDA float16 运行。为提升实际可用性，做了四项处理：")
add_table(
    ["处理", "目的", "实现要点"],
    [
        ["峰值归一化", "解决小声说话识别率低", "识别前把音频峰值拉到 24000，去直流分量"],
        ["热词偏置", "提升专有名词识别率", "传入项目相关词汇（ESP32、Codex、挑战杯等）"],
        ["静音片段过滤", "抑制幻听", "丢弃 no_speech_prob 过高的片段；整段等于提示词时按空结果处理"],
        ["加载加锁", "避免模型被重复加载", "预热线程与识别线程共用一把锁，防止同时加载抢占显存"],
    ],
    [2.8, 5.0, 8.0],
    caption="表 4-1  识别环节的四项处理",
)
para("实测识别耗时约 0.3~0.8 秒（3 秒左右音频）。需要说明的是，这些数字来自日常使用的日志样本，属于非受控观测，不等同于受控实验条件下的性能指标。")

h2("4.3 显示子系统")
para("板子没有中文字库，因此所有文字都在电脑端用系统字体渲染成 128×64 单色点阵，转换为 SSD1306 页格式后以 base64 下发，一帧约 1368 个字符。围绕显示做了四项增强：")
add_table(
    ["功能", "做法"],
    [
        ["即时反馈", "松手即显示“识别中…”，识别完成显示“你说：xxx”"],
        ["流式显示", "监听后端 agentMessage 增量，每 0.6 秒把最新内容渲染上屏"],
        ["长文本滚屏", "整段回答渲染成 128×N 长图（最高 1024 像素），板端每 120 毫秒下移 1 像素，到底自停"],
        ["断网状态提示", "电脑端预先下发两张状态图（已连接/已断开），断网时板子本地切换"],
    ],
    [3.2, 12.6],
    caption="表 4-2  显示子系统的四项增强",
)
para("滚屏采用“整图下发 + 板端滚动”而非“逐帧下发”，原因是后者受网络抖动影响会出现跳帧，前者只传输一次（约 22 KB），滚动过程完全本地化，视觉连续。")

h2("4.4 语音播报")
para("语音播报在电脑端完成合成，按句子切块推送到板子播放，板子只在本地维护一个播放队列。为兼顾信息量与时长，采用“关键点模式”：长回答先压缩为不超过 90 字的要点再合成，代码块与文件路径自动跳过。播报过程中按下按键会立即打断并清空待播队列。")
para("合成耗时实测 68~855 毫秒（取决于文本长度与音色），播报音色可配置。需要注意：语音摘要只用于听觉呈现，原始对话记录始终完整保留在会话中。")

h2("4.5 高风险操作审批")
para("当 Codex 请求执行命令、修改文件或申请权限时，桥接服务把请求转发到板子：屏幕显示授权说明，按键从“录音键”临时变为“授权键”——长按超过 800 毫秒表示允许，短按表示拒绝，60 秒无响应则自动拒绝。作出决定后屏幕立即显示“已允许，正在执行…”或“已拒绝”，避免用户面对一张静止的提示图无法判断系统是否响应。")
para("这里的安全默认值是“超时即拒绝”而非“超时即允许”，原因是语音场景下用户可能离开，默认放行会带来不可控风险。")

h2("4.6 可靠性设计")
para("可靠性由三层机制共同保证：")
add_table(
    ["层级", "机制", "参数"],
    [
        ["Wi-Fi", "无限重试 + 退避", "1s→2s→4s→8s→10s（上限），永不放弃"],
        ["WebSocket", "客户端自动重连", "3 秒间隔"],
        ["设备发现", "断线后周期性重新广播寻找电脑", "10 秒间隔"],
        ["屏幕", "连上即重新初始化 + 状态图本地切换", "无需人工干预"],
    ],
    [2.6, 8.4, 4.8],
    caption="表 4-3  可靠性机制",
)
para("早期版本中 Wi-Fi 重连最多尝试 20 次（约 20~25 秒）后彻底放弃，导致断网时间稍长就必须手动断电重启。改为无限重试并引入退避后，实测中断 214 秒仍能自动恢复（详见 5.2 节）。")

# ================= 第五章 =================
h1("第五章  测试与实验")

h2("5.1 功能验收")
para("功能验收以“可观察证据”为准，不以“代码写完”为准。下表列出主要功能项与证据来源。")
add_table(
    ["编号", "功能", "验收标准", "结果", "证据"],
    [
        ["F01", "会话共享", "五条判据 A~E 全部通过", "通过", "协议抓包与双端操作记录"],
        ["F02", "设备发现", "板子上电后自动找到电脑，无需写死 IP", "通过", "服务日志“响应发现请求”"],
        ["F03", "语音录入与识别", "说 3~5 秒可得到对应文本", "通过", "日志中的识别文本与耗时"],
        ["F04", "屏幕即时反馈", "松手后立即出现“识别中…”", "通过", "人工目视"],
        ["F05", "流式显示", "回答生成过程中屏幕持续更新", "通过", "人工目视 + 日志"],
        ["F06", "长文本滚屏", "超过 5 行的回答可完整阅读", "通过", "人工目视 + 算法比对测试"],
        ["F07", "语音播报", "回答以语音播出，可按键打断", "通过", "人工试听 + 日志合成耗时"],
        ["F08", "高风险审批", "长按允许、短按拒绝，屏幕有反馈", "通过", "实测一次允许流程"],
        ["F09", "断线自动重连", "服务/网络恢复后自动连上", "通过", "见 5.2 节实测数据"],
        ["F10", "断网状态提示", "断网时屏幕显示“连接已断开”", "通过", "人工目视 + 串口日志"],
        ["F11", "断电恢复", "重新上电后自动连上，屏幕正常", "通过", "人工目视"],
        ["F12", "运行数据采集", "消息、任务、指标自动写入数据库", "通过", "数据库记录计数"],
    ],
    [1.2, 3.4, 5.4, 1.4, 4.4],
    size=9,
    caption="表 5-1  功能验收清单",
)

h2("5.2 异常恢复实验")
para("本组实验是全文唯一做了系统测量的部分，共覆盖四类故障场景。")
add_table(
    ["场景", "操作", "恢复用时", "备注"],
    [
        ["电脑端服务中断", "停服务 15 秒后重启，重复 3 轮", "3~4 秒", "3/3 成功，无需复位板子"],
        ["手机热点中断（短）", "关闭热点约 20 秒后恢复", "27.4 秒", "板端重试 8 次"],
        ["手机热点中断（长）", "关闭热点较长时间后恢复", "214 秒", "板端重试 30 次，验证无限重连"],
        ["设备断电重启", "拔电 3 秒后重新上电", "约 7 秒", "屏幕正常，先白闪后显示欢迎语"],
    ],
    [4.0, 6.6, 2.6, 4.6],
    caption="表 5-2  异常恢复实测数据",
)
para("需要说明测量口径：表中“服务中断”一项分别记录了“从服务就绪到板子连上”（3 秒左右）与“从发起启动到板子连上”（4.5 秒）两个数值，前者反映协议层能力，后者才是用户感受；断电一项的 7 秒取自同日的串口启动记录，属于同口径近似值。")
para("实验同时暴露了一个设计缺陷：旧固件的 Wi-Fi 重连上限为 20 次，断网超过约 25 秒将永久离线。该缺陷已修复（无限重试 + 退避）并通过 214 秒中断场景复测。")

h2("5.3 日常运行观测")
para("系统在正常使用中会自动记录每轮任务的识别耗时、回复耗时等指标。下列数值来自这些日志样本，属于非受控观测，仅用于说明量级，不作为受控实验结论。")
add_table(
    ["指标", "观测范围", "样本说明"],
    [
        ["语音识别耗时", "约 0.3~0.8 秒", "medium 模型 + GPU，音频 1~3 秒"],
        ["Codex 回复耗时", "约 3~11 秒；长任务可达 33 秒", "取决于任务复杂度与工具调用"],
        ["语音合成耗时", "68~855 毫秒", "与文本长度、音色有关"],
        ["屏幕单帧刷新", "约 21 毫秒", "1024 字节 @ 400 kHz I2C"],
        ["屏幕滚动速度", "约 8 像素/秒", "120 毫秒/像素"],
    ],
    [4.0, 6.4, 5.4],
    caption="表 5-3  日常观测指标（非受控）",
)
para("识别准确率、双端同步时延、长时间运行平稳性三项未做系统性统计。在报告中只能表述为“经日常使用验证正常”，不能给出百分比或毫秒级结论。")

h2("5.4 典型缺陷与修复记录")
para("研发过程中发现并修复了九类问题，其中多数属于“表面现象与真实原因相距很远”的类型，具有参考价值。")
add_table(
    ["编号", "现象", "根因", "修复"],
    [
        ["D01", "板子断线后不再重连，需手动复位", "开机只尝试 5 次发现即放弃", "改为后台每 10 秒重试"],
        ["D02", "用启动脚本起服务后板子连不上", "防火墙只放行 python.exe，脚本用 pythonw.exe", "改用 python.exe 隐藏窗口启动"],
        ["D03", "屏幕要等整轮回答结束才变化", "只在结束时推一张图，中间无反馈", "即时反馈 + 流式刷新 + 滚屏"],
        ["D04", "静音时识别出“以下是普通话的句子”", "medium 对无语音音频回吐提示词", "过滤高 no_speech 片段与提示词回声"],
        ["D05", "识别偶尔耗时三十余秒", "预热线程与识别线程同时加载模型", "加载加锁，避免重复加载"],
        ["D06", "说话内容识别不出来", "录音丢约 72% 样本（刷屏占用 I2C + DMA 过小）", "进度条限流 + DMA 加大 + I2C 提速"],
        ["D07", "上电时屏幕边缘亮、中间黑", "开机自检画面即为黑底白框，易被误认为花屏", "删除自检 + 连上即重新初始化屏幕"],
        ["D08", "断网超过约 25 秒后永久离线", "Wi-Fi 重连上限 20 次", "无限重试 + 指数退避"],
        ["D09", "断网后屏幕仍显示“已连接”", "板子无字库，断网时无法接收新图", "电脑预下发两张状态图，板端本地切换"],
    ],
    [1.2, 5.0, 5.6, 4.0],
    size=9,
    caption="表 5-4  典型缺陷与修复",
)
para("其中 D06 最具代表性：现象是“识别不准”，直觉会去换模型、调参数，实际原因是录音环节丢了四分之三的音频——被压缩成“快进版”的语音，任何模型都无法正确识别。这提示在语音系统中，“先确认数据完整，再谈模型精度”。")

# ================= 第六章 =================
h1("第六章  创新点与不足")

h2("6.1 主要创新点")
rich([("（1）以“同一线程”而非“文本同步”实现双端共享。", True),
      ("通过自制转接层让桌面版与外部程序连接同一后端，用户与语音终端的交互直接发生在桌面版当前打开的会话里；并以五条判据完成了真实性验证，避免“看起来像同一个助手”的伪共享。", False)])
rich([("（2）把中文显示的计算放在电脑端。", True),
      ("板端不存字库，只接收 1 KB 点阵，既节省 Flash，又让字体、排版、滚动速度都可远程调整；长文本采用整图下发 + 本地滚动，兼顾流量与流畅度。", False)])
rich([("（3）状态图预缓存机制。", True),
      ("在连接正常时把“已连接 / 已断开”两张图存入板子内存，断网瞬间由板子本地切换，解决了“没有字库就无法提示断网”的矛盾。", False)])
rich([("（4）把高风险审批迁移到物理按键。", True),
      ("长按允许、短按拒绝、超时拒绝，配合屏幕即时反馈，使语音场景下的授权操作可完成、可追溯。", False)])

h2("6.2 不足与限制")
add_table(
    ["编号", "限制", "影响", "可能的改进"],
    [
        ["L1", "依赖桌面版可替换后端的机制", "桌面版升级后可能失效，需要重新适配", "关注官方对外接口，优先切换"],
        ["L2", "桌面版每次启动弹一次连接提示", "需手动确认一次", "等待官方修复或提供静默选项"],
        ["L3", "识别准确率未做量化评测", "口音场景下个别字错误无法量化", "建立评测集，计算字错误率"],
        ["L4", "无自适应降噪与端点检测", "嘈杂环境与录音头尾静音影响识别", "引入 VAD 与降噪"],
        ["L5", "单板单用户", "多设备无法同时接入", "引入设备标识与多路会话管理"],
    ],
    [1.2, 5.2, 5.4, 5.0],
    size=9,
    caption="表 6-1  已知限制",
)

# ================= 第七章 =================
h1("第七章  总结与展望")
para("本文围绕“让嵌入式语音终端接入桌面 AI 智能体”这一具体问题，完成了一套可运行、可验证、可追溯的系统。核心贡献不在于把语音接上大模型——这在今天并不困难——而在于坚持了“同一会话”这一真实性要求：不做文本同步的假共享，不新建第二个 AI 主体，不为了演示效果而掩盖接口限制。")
para("工程上，系统的价值更多体现在那些不起眼的细节：一次屏幕刷新会吃掉四分之三的录音、一个 pythonw 会让整块板子连不上、二十次重连上限会在三分钟后让设备永久离线。这些问题在演示视频里都看不见，但决定了系统能不能长期使用。")
para("后续工作有三个方向：其一，补齐量化评测，建立语音识别评测集与双端同步时延统计，让“准确率”和“同步性”有数字可依；其二，增强语音前端，引入端点检测与降噪，改善嘈杂环境下的可用性；其三，扩展多设备与远程接入，使系统不再局限于同一局域网内的单块开发板。")

# ================= 参考文献 =================
h1("参考文献")
refs = [
    "[1] OpenAI. Codex CLI 与 app-server 协议文档[EB/OL]. https://github.com/openai/codex.",
    "[2] Espressif Systems. ESP-IDF Programming Guide v5.5[EB/OL]. https://docs.espressif.com/projects/esp-idf/.",
    "[3] SYSTRAN. faster-whisper: Faster Whisper transcription with CTranslate2[EB/OL]. https://github.com/SYSTRAN/faster-whisper.",
    "[4] InvenSense. INMP441 Omnidirectional Microphone with Bottom Port and I2S Digital Output[Z]. Datasheet.",
    "[5] Maxim Integrated. MAX98357A/MAX98357B PCM Class D Amplifier[Z]. Datasheet.",
    "[6] Solomon Systech. SSD1306 128×64 Dot Matrix OLED/PLED Segment/Common Driver with Controller[Z]. Datasheet.",
    "[7] Radford A, Kim J W, Xu T, et al. Robust Speech Recognition via Large-Scale Weak Supervision[C]. ICML, 2023.",
    "[8] 本项目源代码仓库[EB/OL]. https://github.com/lemon31415/esp32-codex-bridge（私有）.",
]
for r in refs:
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(3)
    set_font(p.add_run(r), size=10)

# ================= 附录 =================
h1("附录 A  代码规模与结构")
add_table(
    ["模块", "文件数", "代码行数", "说明"],
    [
        ["ESP32 固件", "1 个主文件 + 头文件", "约 914 行", "C，ESP-IDF 5.5.6"],
        ["桌面桥接服务", "13 个 Python 模块", "约 1702 行", "Python 3.12"],
        ["C# 转接层", "1 个源文件", "209 行", ".NET，编译为 codexbridge.exe"],
        ["文档与记录", "10 份文档 + 26 份过程记录", "—", "Markdown 与 Word"],
    ],
    [3.6, 5.0, 3.0, 4.4],
    caption="表 A-1  代码规模",
)
para("目录结构：esp32_firmware（固件）、desktop_bridge（桥接与数据中心）、proto（转接层源码）、docs（技术文档）、research_records（研发过程记录）、experiments / tests（实验与测试）、legacy（历史版本归档）。")

h1("附录 B  人与 AI 的分工记录")
para("本项目在开发过程中明确区分人工与 AI Agent 的工作，以下为具有代表性的分工情况。")
add_table(
    ["工作类别", "人工承担", "AI Agent 承担"],
    [
        ["需求与取舍", "提出目标、确定约束、决定做与不做", "整理选项、分析影响"],
        ["方案设计", "拍板技术路线", "给出方案对比与风险说明"],
        ["代码实现", "审阅、验收", "编写与修改代码"],
        ["硬件操作", "接线、拔插电源、开关热点", "给出接线图与操作步骤"],
        ["测试执行", "目视确认、物理操作", "采集日志、计算指标、编写脚本"],
        ["文档撰写", "审阅与定稿", "起草与排版"],
    ],
    [3.2, 6.6, 6.0],
    caption="表 B-1  人机分工",
)
para("需要说明：本文所述代码主要由 AI Agent 依据人工需求编写，人工负责目标设定、方案选择与结果验收。研发记录中每一次修改均标注了对应提交，可回溯核对。")

h1("附录 C  交付物清单")
for item in [
    "1. ESP32 固件源码（esp32_firmware/）与可烧录镜像；",
    "2. 桌面桥接服务与数据中心（desktop_bridge/）；",
    "3. C# 转接层源码与可执行文件（proto/）；",
    "4. 技术文档：通信链路说明、依赖清单、研究数据体系设计等；",
    "5. 研发过程记录 26 份（按日期编号）；",
    "6. 运行数据库 research.db（含真实使用数据）；",
    "7. 实验记录：异常恢复四类场景实测数据。",
]:
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(2)
    set_font(p.add_run(item), size=10.5)

doc.save(OUT)
print("saved:", OUT)
