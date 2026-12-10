# -*- coding: utf-8 -*-
import os
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

OUT = r"D:\CodexWorkspace\esp32-codex-bridge\项目报告-ESP32接入Codex桌面版会话.docx"
BODY_CN, HEAD_CN = "宋体", "黑体"
LATIN, LATIN_HEAD = "Times New Roman", "Arial"

doc = Document()

sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.left_margin = sec.right_margin = Cm(2.6)
sec.top_margin = sec.bottom_margin = Cm(2.1)
sec.header_distance = sec.footer_distance = Cm(1.3)

def set_font(run, latin=LATIN, ea=BODY_CN, size=None, bold=None, color=None):
    if size is not None: run.font.size = Pt(size)
    if bold is not None: run.font.bold = bold
    if color is not None: run.font.color.rgb = color
    run.font.name = latin
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts'); rpr.append(rf)
    for k, v in (('w:ascii', latin), ('w:hAnsi', latin), ('w:eastAsia', ea), ('w:cs', latin)):
        rf.set(qn(k), v)

normal = doc.styles['Normal']
normal.font.size = Pt(10.5)
normal.font.name = LATIN
normal.element.rPr.rFonts.set(qn('w:eastAsia'), BODY_CN)
normal.paragraph_format.line_spacing = 1.34
normal.paragraph_format.space_after = Pt(5)
normal.paragraph_format.first_line_indent = Cm(0.74)

title_style = doc.styles['Title']
t_pPr = title_style.element.get_or_add_pPr()
for old in t_pPr.findall(qn('w:pBdr')):
    t_pPr.remove(old)

for name, size, before, after in (('Heading 1', 14.5, 12, 6), ('Heading 2', 12, 10, 5)):
    st = doc.styles[name]
    st.font.size = Pt(size); st.font.bold = True
    st.font.color.rgb = RGBColor(0, 0, 0)
    st.font.name = LATIN_HEAD
    rpr = st.element.get_or_add_rPr()
    rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts'); rpr.append(rf)
    for k, v in (('w:ascii', LATIN_HEAD), ('w:hAnsi', LATIN_HEAD), ('w:eastAsia', HEAD_CN), ('w:cs', LATIN_HEAD)):
        rf.set(qn(k), v)
    st.paragraph_format.space_before = Pt(before)
    st.paragraph_format.space_after = Pt(after)
    st.paragraph_format.first_line_indent = Cm(0)
    st.paragraph_format.keep_with_next = True

def para(text, indent=True, size=10.5, space_after=None):
    p = doc.add_paragraph()
    if not indent: p.paragraph_format.first_line_indent = Cm(0)
    if space_after is not None: p.paragraph_format.space_after = Pt(space_after)
    set_font(p.add_run(text), size=size)
    return p

def h1(text):
    p = doc.add_heading(level=1)
    set_font(p.add_run(text), latin=LATIN_HEAD, ea=HEAD_CN, size=14.5, bold=True, color=RGBColor(0,0,0))
    return p

def h2(text):
    p = doc.add_heading(level=2)
    set_font(p.add_run(text), latin=LATIN_HEAD, ea=HEAD_CN, size=12, bold=True, color=RGBColor(0,0,0))
    return p

def no_borders(table):
    borders = OxmlElement('w:tblBorders')
    for edge in ('top','left','bottom','right','insideH','insideV'):
        el = OxmlElement('w:' + edge)
        el.set(qn('w:val'), 'none'); el.set(qn('w:sz'), '0')
        borders.append(el)
    table._tbl.tblPr.append(borders)

def shade(cell, hexval):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear'); shd.set(qn('w:color'), 'auto'); shd.set(qn('w:fill'), hexval)
    tcPr.append(shd)

def cell_text(cell, text, bold=False, size=9.5, align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ''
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
    layout = OxmlElement('w:tblLayout'); layout.set(qn('w:type'), 'fixed'); tblPr.append(layout)
    tblW = OxmlElement('w:tblW'); tblW.set(qn('w:type'), 'dxa')
    tblW.set(qn('w:w'), str(int(sum(widths) / 2.54 * 1440))); tblPr.append(tblW)
    grid = tbl.find(qn('w:tblGrid'))
    if grid is not None:
        for gc, w in zip(grid.findall(qn('w:gridCol')), widths):
            gc.set(qn('w:w'), str(int(w / 2.54 * 1440)))
    for row in t.rows:
        for c, w in zip(row.cells, widths):
            c.width = Cm(w)

def add_table(headers, rows, widths):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = 'Table Grid'
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    for i, htext in enumerate(headers):
        cell_text(t.rows[0].cells[i], htext, bold=True)
        shade(t.rows[0].cells[i], 'EFEFEF')
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cell_text(cells[i], val)
    fix_widths(t, widths)
    trPr = t.rows[0]._tr.get_or_add_trPr()
    trPr.append(OxmlElement('w:cantSplit'))
    th = OxmlElement('w:tblHeader'); th.set(qn('w:val'), 'true'); trPr.append(th)
    for r_ in t.rows[1:]:
        r_._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
    for r_ in t.rows[:-1]:
        for c in r_.cells:
            for p in c.paragraphs:
                p.paragraph_format.keep_with_next = True
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return t

def add_field(paragraph, instr, size=9):
    r = paragraph.add_run()
    fld = OxmlElement('w:fldSimple'); fld.set(qn('w:instr'), instr)
    t = OxmlElement('w:t'); t.text = '1'
    ir = OxmlElement('w:r'); ir.append(t); fld.append(ir)
    r._element.addnext(fld)
    set_font(r, size=size)

footer = sec.footer
fp = footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
fp.paragraph_format.first_line_indent = Cm(0)
set_font(fp.add_run('- '), size=9, color=RGBColor(0x59,0x59,0x59))
add_field(fp, 'PAGE', size=9)
set_font(fp.add_run(' -'), size=9, color=RGBColor(0x59,0x59,0x59))

tp = doc.add_paragraph(); tp.style = doc.styles['Title']
tp.paragraph_format.first_line_indent = Cm(0)
tp.paragraph_format.space_before = Pt(0)
tp.paragraph_format.space_after = Pt(3)
set_font(tp.add_run('项目报告：ESP32 接入 Codex 桌面版现有会话'),
         latin=LATIN_HEAD, ea=HEAD_CN, size=17, bold=True, color=RGBColor(0,0,0))

sub = doc.add_paragraph()
sub.paragraph_format.first_line_indent = Cm(0)
sub.paragraph_format.space_after = Pt(12)
set_font(sub.add_run('阶段一至阶段三：环境检查、会话接入、真实写入与双向实时验证'), size=10.5, color=RGBColor(0x44,0x44,0x44))

meta = doc.add_table(rows=4, cols=2)
no_borders(meta)
for i, (k, v) in enumerate([
    ('项目名称', 'ESP32 与 Windows Codex 桌面版单会话互通'),
    ('项目负责人', '作者'),
    ('日期', '2026 年 12 月 1 日'),
    ('当前状态', '共享后端已打通，双端实时互通验证通过'),
]):
    c0, c1 = meta.rows[i].cells
    cell_text(c0, k, bold=True, size=10)
    cell_text(c1, v, size=10)
fix_widths(meta, [3.0, 12.4])
doc.add_paragraph().paragraph_format.space_after = Pt(2)

h1('一、概述')
para('本项目要解决的问题是：让 ESP32 语音终端与 Windows 上的 Codex 桌面版共用同一个 Codex 会话。两端看到的是同一条对话、同一份任务状态，而不是各自开启会话后再同步文字。按照目标架构，ESP32 负责语音输入、文字显示和语音播放，Codex 是唯一的 AI 主体，中间的 Python 桌面桥接程序负责通信、会话协调、审批转发和语音合成。')
para('本次工作只做环境检查与可行性验证。检查过程没有安装任何软件，没有修改现有配置，也没有向现有会话写入任何内容。这样做的原因是：现有 Codex 与 DeepSeek 的组合正在正常使用，在确认接入方式之前，任何改动都可能破坏当前可用的工作流。')
para('验证得到四个结论。第一，Codex 命令行工具已经随桌面版一起安装在本地，版本与桌面版后端一致，无需另行安装。第二，App Server 接口可用，现有会话能够被外部程序恢复、读取历史，并已实测写入消息、收到回复。第三，桌面版默认启动私有后端，外部程序无法接入，跨进程既没有写入权限，也没有事件推送。第四，把两端改为连接同一个后端之后，桌面版与外部程序可以同时操作同一条会话，消息实时互见，这一点已在真实环境中验证通过。')

h1('二、目标与验收标准')
para('项目目标分为两层。功能目标是两端共用一条 Codex 会话：用户在 ESP32 上说话，语音识别文本进入现有会话，Codex 回复同步回 ESP32 显示并播报；用户在电脑上输入的内容，ESP32 同样能看到。技术目标是复用现有 Codex 与 DeepSeek，不新建 AI 主体，不更换模型，不重建会话。')
para('验收不能只看接口调用是否成功。一个会话是否真正被共享，需要同时满足五项条件：外部程序能恢复指定的原会话，且恢复后的标识与原标识一致；能读到该会话的完整历史，轮次与条数与桌面版一致；能向该会话提交消息；桌面版能实时看到外部提交的内容，无需手动刷新；外部程序能实时收到桌面版的提交。任何一项缺失，都只能算部分接通。')
para('需要强调的是，恢复成功不等于共享成功。如果只能做到前三项，那只是"外部程序也能用这条会话"，两台设备仍然不是同一份实时视图。')

h1('三、范围')
para('本阶段包含四项工作：确认桌面版与命令行的安装位置和版本；确认 App Server 组件是否随附可用；梳理当前版本的会话管理接口；验证目标会话能否被恢复和读取。')
para('不包含的内容同样明确：不新建第二个 AI 会话，不更换或替换 DeepSeek 配置，不删除或迁移现有会话数据，不修改环境变量与注册表，不为测试而退出、重置或重新登录现有账号。桌面端界面开发、语音识别与语音合成、ESP32 固件，都属于后续阶段。')

h1('四、环境检查结果')
para('检查在一台 Windows 11 设备上进行，桌面版处于正常运行状态。结果如下表。')
add_table(
    ['检查项', '结果'],
    [
        ['桌面软件包', 'OpenAI.Codex 版本 26.1120.6357.0'],
        ['安装位置', 'C:\\Program Files\\WindowsApps\\OpenAI.Codex_26.1120.6357.0_x64__2p2nqsd0c76g0'],
        ['主程序', 'app\\ChatGPT.exe，界面基于 Electron'],
        ['运行时组件', 'OpenAI.CodexPrimaryRuntime 版本 26.1123.915.0'],
        ['命令行工具', '已存在，C:\\Users\\YOURNAME\\AppData\\Local\\OpenAI\\Codex\\bin\\xxxxxxxxxxxx\\codex.exe'],
        ['命令行版本', '0.171.0-alpha.13.2，与会话存档记录的版本一致'],
        ['App Server', '随附可用，命令为 codex app-server，标注为实验性'],
        ['接口规模', '客户端方法 189 个，服务端通知 87 个'],
        ['会话存储', '会话存档与索引均位于 C:\\Users\\YOURNAME\\.codex\\sessions'],
        ['模型提供方', 'dashscope，配置文件 C:\\Users\\YOURNAME\\.codex\\config.toml'],
    ],
    [3.6, 11.8]
)
para('关于此前在 PowerShell 中执行 codex 命令报"无法识别"的现象，检查结果是命令行工具确实存在，且所在目录已在系统路径中。这一报错最可能来自较早打开、路径尚未刷新的终端窗口，而不是缺少安装。重新打开一个终端即可正常调用，因此不需要安装任何组件，也不需要管理员权限。')
para('桌面版在运行时启动了三个相关进程：界面进程、一个 codex 后端进程，以及电脑操作与沙箱服务。其中后端进程以标准输入输出管道与界面相连，不监听任何网络端口，也不开放本地套接字。这一点在后文的同步结论中起决定作用。')

h1('五、会话接入验证结果')
h2('5.1 桌面版后端的连接方式')
para('桌面版在 Windows 上每次启动都会自行拉起一个属于自己的后端进程，通过私有管道通信，外部程序无法接入这个进程。桌面版也不提供"连接到指定后端"的设置项。因此桌面端与外部程序默认处于两个互不相通的后端之上，这是当前无法实时共享的根本原因，而不是接口能力不足。')
h2('5.2 会话能否恢复与读取')
para('目标会话标识为 00000000-0000-0000-0000-000000000000，标题为"去 GitHub 上找一个能帮你做 PPT 的插件给自己装上"。为避免影响原数据，验证先在该会话存档的副本上进行，随后又在真实环境中做只读核对。')
para('结果是：恢复成功，返回的会话标识与原标识完全一致，不是新建会话；历史读取成功，共四个轮次，状态分别为完成、被中断、完成、完成，最长的一轮持续约二十分钟；读取过程没有把会话置为加载状态，也就是说只读操作没有接管会话。只读核对阶段调用的是查询接口，没有恢复、没有提交消息。')
para('一个必须记录的前置条件是：会话存档中记录的模型提供方必须仍然存在于配置中。在缺少该提供方配置的环境中，恢复操作会直接失败并提示提供方未配置。这说明外部程序必须使用与桌面版相同的配置目录，任何"换一个干净环境跑"的做法都不可行。')
h2('5.3 多端共享的边界')
para('为区分"接口支持"和"实际可用"，做了两组对照实验。第一组让两个独立的后端进程先后恢复同一条会话，第二个进程被拒绝，提示该会话已有活动的写入者，并且两个进程之间收不到对方的任何事件。第二组让两个客户端连接到同一个后端进程，两个客户端都能恢复同一条会话，其中一方修改会话名称后，另一方立即收到了名称变更通知。')
para('两组实验的差别说明：接口层面支持多客户端共享实时事件，但实时性只在同一个后端进程内成立；跨进程既拿不到写入权限，也没有事件推送。据此对五项验收条件逐条判定如下。')
add_table(
    ['验收条件', '判定', '依据'],
    [
        ['A 恢复原会话', '通过', '副本与真实环境均返回原会话标识'],
        ['B 读取会话历史', '通过', '读取到四个轮次及完整条目'],
        ['C 提交消息', '通过', '12 月 1 日 19:38 实测写入并收到回复'],
        ['D 桌面版实时看到外部消息', '通过', '外部发出后界面即时出现，无需刷新'],
        ['E 外部实时收到桌面版消息', '通过', '桌面端手动输入的内容被实时捕获'],
    ],
    [5.4, 2.6, 7.4]
)
para('这组实验说明了两件事：跨进程没有实时性，只有同一进程内才有；而实时性正是双端共享的必要条件。因此在完成写入验证之后，解决方案确定为让两端连接同一个后端，并在第 5.5 节做了实际切换与测试。')

h2('5.4 真实写入验证')
para('在确认只读读取无误后，做了一次完整的写入验证。为避免与桌面版的写锁冲突，验证时桌面版处于关闭状态。外部进程恢复原会话，提交一条明确要求"只回复一句话、不调用任何工具"的测试消息，随后等待回复。')
para('结果是：恢复返回的会话标识仍为原标识；提交耗时 3.0 秒，轮次状态为完成，没有触发任何工具调用或审批请求；收到回复"已收到桥接测试。"。核对存档可见，新轮次追加在原记录末尾，原文件由 1,643,012 字节增至 1,666,873 字节，会话总数前后都是两条，没有新建会话，也没有出现分叉。重新打开桌面版后，这两条消息可以被正常看到。')
para('这项验证确认了写入路径可用，同时也确认了同步的边界：消息是在桌面版关闭期间写入的，重新打开后才读到。这说明在各自独立后端的前提下，双端只能先后查看，无法同时。')

h2('5.5 双向实时验证')
para('解决思路是把两端的后端合并为一个：由中间层启动共享后端，桌面版通过命令行路径覆盖设置改为连接这个共享后端，外部程序直接连接同一个后端。先在隔离目录验证协议可行，再在真实环境中切换并测试。')
para('切换过程中出现过一次桌面版启动失败，提示\u201c无法加载组织设置\u201d。原因是桌面版启动时会用一次性参数读取配置，这类调用只读取一次输出、不提供输入；中间层把它也转给了共享后端，输出为空，桌面版因此判定配置加载失败并暂停。修正办法是让这类一次性调用直连原生后端，修正后启动恢复正常。')
para('切换完成后，桌面版无需退出即可与外部程序同时操作同一条会话。测试当天的完整时间线如下。')
add_table(
    ['时间', '事件', '方向'],
    [
        ['20:36:20', '外部客户端发出双向测试消息', '外部到会话'],
        ['20:36:23', 'Codex 回复已收到测试', '会话到外部'],
        ['20:36:29', '桌面版手动输入一句确认', '桌面到会话'],
        ['20:36:29', '外部客户端实时捕获到该消息', '会话到外部'],
        ['20:36:32', 'Codex 回复链路正常', '会话到两端'],
    ],
    [2.4, 8.6, 4.4]
)
para('两端消息的到达延迟在 3 秒以内，均由后端主动推送，不依赖界面刷新。会话标识全程未变，没有产生副本，也没有出现分叉。至此五项验收条件全部满足。')

h1('六、主要风险与待决事项')
para('第一项风险来自接入方式本身。桌面版的后端现在由项目目录中的中间层提供，中间层依赖本机的 Python 环境与固定路径。桌面版升级后如果启动参数发生变化，中间层可能识别不到，届时会退回原生后端，双端共享随之失效。每次升级后应重新做一次互通验证，发现问题可用禁用脚本回滚。')
para('第二项是写入权限的限制。桌面版在运行期间会对已打开的会话持有写锁，另一个独立进程无法恢复该会话，实测确认了这一行为。本项目已选择共用同一后端的方案，两端在同一进程内操作，该限制随之消失；若将来改用其他接入方式，仍需重新考虑这一点。')
para('第三项是配置安全。现有配置文件中，模型服务的访问密钥以明文形式保存。本次检查读取配置时该密钥被输出到了会话记录中，建议尽快在模型服务平台轮换该密钥并更新配置文件。这项操作涉及账号，需要由项目负责人本人完成。')
para('第四项是版本风险。桌面版为定制构建，版本号 0.171.0-alpha.13.2 不对应公开版本，App Server 也标注为实验性接口。桌面版升级后，接口名称与行为都可能变化，桥接程序需要保留版本检测与降级处理，并保留回滚方案。')

h1('七、里程碑')
add_table(
    ['阶段', '内容', '状态'],
    [
        ['M1 环境与接口检查', '确认版本、组件、接口清单与会话可读性', '已完成，12 月 1 日'],
        ['M2 真实会话写入验证', '外部写入一条消息并收到回复', '已完成，12 月 1 日'],
        ['M3 共享后端', '桌面版接入共享后端，双端实时互通', '已完成，12 月 1 日'],
        ['M4 桥接程序与 ESP32 联调', '语音输入、显示、播报、状态同步', '未开始'],
        ['M5 桌面管理程序', '可视化界面、后台运行、审批与任务面板', '未开始'],
    ],
    [4.5, 6.9, 4.0]
)
para('M3 已完成部署，桌面版当前通过中间层连接共享后端。这套结构依赖本机 Python 与项目目录，桌面版升级后需要重新验证；需要回退时运行禁用脚本并重启桌面版即可。')

h1('八、结论与建议')
para('底层接口足以支撑本项目，现有 Codex 与 DeepSeek 配置完整保留，双端共享同一会话已在实际环境中跑通。')
para('下一步是桥接程序与 ESP32。按目前安排，这两部分暂不开始，等硬件与语音方案确定后再推进；在此之前，保持现有接入方式稳定即可。')

doc.save(OUT)
print("SAVED", os.path.getsize(OUT))


