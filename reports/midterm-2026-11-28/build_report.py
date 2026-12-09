from pathlib import Path
import json
from docx import Document
from docx.shared import Cm,Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
ROOT=Path(__file__).resolve().parent;WORK=ROOT;OUT=ROOT
DATA=ROOT
summaries=json.loads((WORK/'summaries.json').read_text());sources=json.loads((DATA/'sources.json').read_text())
groups={k:{(r['sample_id'],r['mode']):r for r in v['groups']} for k,v in summaries.items()}
g15={**groups['B'],**groups['C']};modes=['S0','S1','S2','S3']
names={'01':'禁止拍照','02':'门禁告示','03':'草坪告示','04':'球场规则','05':'酒店须知','06':'禁止吸烟','07':'排队提示','08':'墙面安静提示','09':'请按门铃','10':'遮挡的私人区域告示','11':'植物园步道提示','14':'远处公园规则','15':'机场鱼池喂食告示'}
shortnames={'06':'禁止吸烟','07':'排队提示','08':'安静提示','09':'请按门铃','10':'遮挡告示','11':'步道提示','14':'公园规则','15':'鱼池告示'}
ids_new=list(summaries['C']['input_sha256'])
def lat(g):return '无成功数据' if g['mean_ms'] is None else f"{g['mean_ms']:.1f} ± {g['sd_ms']:.1f}"
def upload(g):return '无成功数据' if g['mean_upload_body_bytes'] is None else f"{g['mean_upload_body_bytes']/1024:.3f}"
def link(p,label,url):
    h=OxmlElement('w:hyperlink');h.set(qn('r:id'),p.part.relate_to(url,RT.HYPERLINK,is_external=True));r=OxmlElement('w:r');pr=OxmlElement('w:rPr');size=OxmlElement('w:sz');size.set(qn('w:val'),'18');pr.append(size);r.append(pr);t=OxmlElement('w:t');t.text=label;r.append(t);h.append(r);p._p.append(h)
d=Document();sec=d.sections[0];sec.page_width=Cm(21);sec.page_height=Cm(29.7);sec.top_margin=Cm(1.9);sec.bottom_margin=Cm(1.8);sec.left_margin=sec.right_margin=Cm(2)
for sty in ['Normal','Title','Subtitle','Heading 1','Heading 2','Caption']:
 st=d.styles[sty];st.font.name='Times New Roman';st._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Songti SC');st.font.color.rgb=RGBColor(0,0,0)
 st.font.size=Pt(11)
 st.paragraph_format.space_after=Pt(6);st.paragraph_format.line_spacing=Pt(16)
for sty,size in [('Title',21),('Heading 1',15),('Heading 2',12)]:
 d.styles[sty].font.size=Pt(size);d.styles[sty].font.bold=True;d.styles[sty]._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Heiti SC')
d.styles['Heading 1'].paragraph_format.space_before=Pt(8)
d.styles['Heading 2'].paragraph_format.space_before=Pt(7)
d.styles['Caption'].font.size=Pt(9)
d.core_properties.title='移动端 OCR 与机器翻译计算划分中期报告';d.core_properties.author='程宇啸 黄雨霖 李唯思 姚行健';d.core_properties.subject='软件架构课程中期报告'
foot=sec.footer.paragraphs[0];foot.alignment=WD_ALIGN_PARAGRAPH.CENTER
r=foot.add_run();fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'PAGE');r._r.addnext(fld)
def p(t,style=None):return d.add_paragraph(t,style)
pending_page=False
def h(t):
 global pending_page
 q=d.add_heading(t,1)
 if pending_page:q.paragraph_format.page_break_before=True
 pending_page=False
def h2(t):d.add_heading(t,2)
def page():
 global pending_page
 pending_page=True
def cap(t):
 q=p(t,'Caption');q.paragraph_format.keep_with_next=True

def table(headers,rows,widths,size=10):
 t=d.add_table(rows=1,cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
 for c,w in zip(t.columns,widths):c.width=Cm(w)
 for cell,txt in zip(t.rows[0].cells,headers):cell.text=txt
 for row in rows:
  for cell,txt in zip(t.add_row().cells,row):cell.text=str(txt)
 for ri,row in enumerate(t.rows):
  trpr=row._tr.get_or_add_trPr();el=OxmlElement('w:cantSplit');trpr.append(el)
  if ri==0:el=OxmlElement('w:tblHeader');trpr.append(el)
  for ci,cell in enumerate(row.cells):
   cell.width=Cm(widths[ci]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
   pr=cell._tc.get_or_add_tcPr();m=OxmlElement('w:tcMar')
   for side in ['top','bottom','left','right']:
    e=OxmlElement('w:'+side);e.set(qn('w:w'),'75');e.set(qn('w:type'),'dxa');m.append(e)
   pr.append(m);b=OxmlElement('w:tcBorders')
   for side in ['top','bottom','left','right']:
    e=OxmlElement('w:'+side);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'4');e.set(qn('w:color'),'D9D9D9');b.append(e)
   pr.append(b)
   if ri==0:
    e=OxmlElement('w:shd');e.set(qn('w:fill'),'E8EEF5');pr.append(e)
   for q in cell.paragraphs:
    q.paragraph_format.space_after=Pt(1);q.paragraph_format.line_spacing=Pt(13)
    q.alignment=WD_ALIGN_PARAGRAPH.LEFT if len(cell.text)>20 else WD_ALIGN_PARAGRAPH.CENTER
    for r in q.runs:r.font.size=Pt(size);r.bold=(ri==0)
 p('').paragraph_format.space_after=Pt(0)
 return t

p('基于移动端光学字符识别与机器翻译流水线的\n计算划分与动态调度策略','Title')
p('软件架构课程中期报告','Subtitle')
p('Computation Partitioning and Dynamic Scheduling Strategy\nBased on Mobile OCR and Machine Translation Pipeline','Subtitle')
p('小组成员  程宇啸  黄雨霖  李唯思  姚行健\n报告日期  2026 年 11 月 28 日')
h('摘要')
p('本项目面向英文印刷体图片到中文翻译，将处理过程划分为图像预处理 P、光学字符识别 O、文本整理 C 和机器翻译 T 四个模块，研究不同部署位置下的任务耗时与通信量。当前已实现 iOS 客户端、Mac 服务器及 S0 至 S3 四种固定划分，并在 iPhone 16 Pro 与 iPhone 15 Pro Max 上完成三个独立批次的测量。')
p('实验覆盖 13 张不同的真实场景照片。其中五张在两台手机上分别测试，新增八张仅在 15 Pro Max 上测试；每个图片与方案组合重复 10 次，共 720 次正式测量，另有 72 次预热。正式记录中 640 次返回结果，79 次触发译文生成上限，1 次连接中断。中断批次不拼接，运行状态变化单独标记。')
p('固定方案的相对表现随输入和实验条件改变。在 15 Pro Max 的原图批次中，酒店须知图的 S2 平均耗时最低；新增八图均为 S0 最低。S2 的文本请求体远小于图像方案，但并非总能获得最低延迟。两设备批次的网络与系统环境不同，不能据此单独判断手机硬件的影响。SUCCESS 仅表示流水线完成，不代表译文正确。动态调度和受控网络评价仍未完成。')
p('关键词  移动计算；计算划分；OCR；机器翻译；性能测量')
h('1 阶段目标与完成情况')
p('课程中期要求展示应用程序的不同划分方式及执行性能 [1]。本阶段已完成模块划分、四种固定方案、两台真机的功能验证，以及多输入重复实验。原 Android 路线已调整为现有 iOS 设备。Part B 的输入与部署位置分析已有数据基础，网络和硬件影响仍需控制变量实验；Part C 的动态选择尚处于设计阶段。')

page();h('2 模块结构与计算划分')
h2('2 1 流水线与代码职责')
p('应用采用顺序数据流：图片 → P → O → C → T → 中文结果。P 输出标准化 PNG；O 输出文本块；C 输出可翻译句段；T 输出带句段标识的中文译文。此拆分使图像与文本两种传输边界能够分别测量。模块结构、运行时交互和部署位置分别描述职责、连接与资源分配 [2]。')
cap('表 1  处理模块与主要实现')
table(['模块','输入与输出','实现与边界'],[
['P 图像预处理','原始图像 → PNG','方向校正、RGB、最长边不超过 1600 像素；iOS 用 ImageIO，服务器用 Pillow'],
['O 文字识别','PNG → 文本块','RapidOCR 固定模型；iOS 原生 ONNX 推理，服务器 Python 推理'],
['C 文本整理','文本块 → 句段','按 OCR 返回行顺序组织，去除首尾空白；暂不实现复杂版面重排'],
['T 机器翻译','英文句段 → 中文句段','固定 OPUS 英译中量化 ONNX 模型；逐行贪心生成，无 KV 缓存']], [2.6,4.1,10.3])
p('客户端 Pipeline.swift 负责方案编排、网络请求和任务日志，LocalOCR.swift 封装本地引擎，BenchmarkRunner.swift 执行批量测量。服务器 lab/server.py 处理 HTTP 请求，lab/core.py 实现处理阶段。scripts/analyze_ios_benchmark.py 验证日志并统计数据 [3]。')
h2('2 2 四种固定部署方案')
cap('表 2  模块到计算资源的分配')
table(['方案','手机执行','Mac 执行','上传内容'],[['S0','P O C T','无','无'],['S1','P','O C T','预处理后的 PNG'],['S2','P O C','T','JSON 文本句段'],['S3','采集与显示','P O C T','原始 JPEG 字节']],[1.5,3.4,3.4,8.7])
p('S0 在手机完成全部处理，计时任务不发出健康检查或推理请求。S1、S3 通过 POST /v1/image 上传图像，分别从 O 或 P 开始服务端处理；S2 通过 POST /v1/translate 上传句段。手机接收结果后按句段标识显示，服务端推理采用串行锁并记录排队等待。Mac 在本实验中承担局域网远程服务器角色，不是公网云服务。')
h2('2 3 一致性与故障处理')
p('端云固定模型清单并校验 SHA256，翻译使用 CPU、关闭图优化和确定性执行配置 cpu-unfused-deterministic-v1。模型文件相同并不保证所有输入的输出相同，运行库版本和预处理实现差异仍需验证。固定方案发生失败时显式记录 ERROR，不自动切换执行位置；否则性能数据会混合不同方案。')



page();h('3 实验环境与批次设计')
h2('3 1 设备与运行配置')
p('三个完整批次分别记为 A、B、C。A 使用 iPhone 16 Pro；B、C 使用 iPhone 15 Pro Max。两台设备均完成本地及四方案共 74 项功能自检；自检使用固定合成样例，只证明相应检查通过，不替代真实图片性能或准确率评测。')
cap('表 3  完整批次的环境差异')
table(['项目','批次 A','批次 B 与 C'],[
['日期与手机','11 月 27 日\niPhone 16 Pro','11 月 28 日\niPhone 15 Pro Max'],
['手机系统','iOS 27.2.1','iOS 26.6.2'],
['应用构建','0.3.0 / Release / build 4','0.3.0 / Release / build 5'],
['Mac 服务器','Apple M5 / 16 GiB\nmacOS 26.6.2','Apple M5 / 16 GiB\nmacOS 26.7.3'],
['网络','局域网 A\n未测带宽与 RTT','另一局域网 B\n未测带宽与 RTT'],
['供电与运行条件','连接电源，非低电量模式','连接电源，充电或已充满\n非低电量模式']], [3.1,6.95,6.95],9.5)
p('build 5 仅更正批量日志的设备标签并更新构建号，模型及推理配置未变。两端均使用固定 RapidOCR 模型与 Xenova/opus-mt-en-zh revision 046f55a；翻译采用 CPU、关闭图优化及确定性执行，单句输入上限 256 token、生成上限 128 token。Python 为 3.12.14，Python/iOS 的 ONNX Runtime 分别为 1.31.1/1.24.2，SentencePiece 分别为 0.2.3/0.2.1。')
h2('3 2 样本覆盖与测量规模')
cap('表 4  三批结果分别统计  返回结果不代表正确翻译')
table(['批次','图片与设备','正式次数','返回结果','错误','预热'],[
['A','原五图 / 16 Pro','200','160','40','20'],['B','原五图 / 15 Pro Max','200','160','40','20'],['C','新增八图 / 15 Pro Max','320','320','0','32'],['合计','13 张不同图片','720','640','80','72']], [1.3,5.3,2.6,2.6,2.6,2.6],9.5)
p('A、B 的原始图像 SHA256 逐一相同；C 使用另一组八张图。A、B 的返回率均为 80%，C 为 100%。图片组成不同，因此不能把 C 的较高返回率解释成模型升级或翻译质量提升。B、C 也不代表 16 Pro 已测试全部 13 张图。')
p('每组先预热 1 次，再进行 10 轮正式测量；每轮打乱图片及方案顺序，种子固定为 27112026，任务之间暂停 2 秒。不同批次独立预热、独立记录，未做两台设备同步或交错对照。')

page();h('4 输入样本与测量口径')
h2('4 1 十三张输入图像')
p('图片来自 Wikimedia Commons，保留下载后的原始 JPEG 字节与 SHA256；不是本次手机现场拍摄。新增图中两张候选因多栏版式在推理前排除，故编号 12、13 空缺；失败的球场规则图 04 继续保留。来源链接见第 10 节。')
cap('表 5  图像目录  01 至 05 用于 A 与 B  其余用于 C')
table(['编号','内容','分辨率','原文件 KiB'],[[x['id'],names[x['id']],f"{x['width']} × {x['height']}",f"{x['input_bytes']/1024:.1f}"] for x in sources],[1.4,6.4,4.7,4.5],9.5)
h2('4 2 计时与完整性核验')
p('任务耗时采用手机单调时钟，包含处理阶段、请求编码、远程请求及解析；排除选图读盘、模型准备、健康检查、日志、界面显示、轮次间隔与降温等待。它不是从按下拍照按钮到结果显示的完整用户等待时间。成功耗时只统计 SUCCESS；均值与样本标准差均基于组内重复记录，失败不按零耗时处理。')
p('核验每个图片、方案和重复编号恰有一条记录，并检查输入哈希、任务标识、原始日志一致性、模型标识、阶段位置和 S0 零网络字段。开始任务时要求温度 nominal、应用 active 且非低电量模式；结束时也记录状态。A、C 的正式记录前后均符合这些条件；B 有三条结束状态变化，详见第 8 节。检查点状态不能证明整个计时区间始终保持同一状态。')
p('正式记录只取完成并通过结构校验的批次。16 Pro 的早期 32 次中断记录，以及 15 Pro Max 的 20 次新增图中断记录和另一批仅 3 次预热，均单独保留，不计入表 4；其他试跑也不混入。')

page();h('5 原五图在两台设备上的结果')
cap('表 6  成功耗时均值 ± 样本标准差  单位 ms  每成功组 n 为 10')
rows=[]
for key,dev in [('A','16 Pro'),('B','15 Pro Max')]:
 for sid in ['01','02','03','04','05']:
  rows.append([dev,sid+' '+names[sid]]+[lat(groups[key][sid,m]) for m in modes])
table(['设备','图片','S0','S1','S2','S3'],rows,[1.9,2.5,3.15,3.15,3.15,3.15],8.7)
p('图片 01、02、03、05 的各方案均为 10/10 返回，图片 04 的各方案均为 0/10。表中保留完整批次的全部成功记录，包括 B 的图片 01 第 5 轮 S1 在结束时升温的那次测量；事后筛选结果另列，不静默删除。','Caption')
h2('5 1 最低观测均值随条件改变')
p('批次 A 中，图片 01、02、05 的最低均值为 S3，图片 03 为 S0。批次 B 中，图片 01 为 S3，图片 02、03 为 S0，图片 05 为 S2。由此可见，原五图的方案排序在两个实验条件下并不完全相同。')
p('在 B 的酒店须知图上，S2 平均耗时为 5334.0 ms，S3 为 5498.7 ms，S0 为 6652.6 ms。S2 在该组同时保留了小文本上传的特点，但其最低均值只是本批次描述性结果，尚未进行显著性检验，也未得到可推广的网络切换阈值。')
h2('5 2 两设备数据的可比范围')
p('两批原始照片和翻译配置相同，但手机系统、Mac 系统、局域网及测量时段均不同。S1、S2、S3 同时受手机、网络和服务器影响，不能把表中差异全部归因于处理器。即使 S0 不发出任务网络请求，也仍包含手机系统、运行库及当时运行状态的影响。')
p('共同原图不保证两端生成的中间 PNG 完全一致。图片 02 的 S1 平均请求体在 A 为 4373.159 KiB，在 B 为 4353.722 KiB；其他共同输入的各方案请求体见配套统计。尚未通过逐像素对照确定该差异的具体来源。两设备的图片 05 均存在 S3 与其他方案 OCR 输出不同的问题，比较时还包含翻译工作量差异。')

page();h('6 新增八图的性能结果')
cap('表 7  批次 C 成功耗时均值 ± 样本标准差  单位 ms  每组 n 为 10')
table(['图片','S0','S1','S2','S3'],[[sid+' '+shortnames[sid]]+[lat(groups['C'][sid,m]) for m in modes] for sid in ids_new],[3.4,3.4,3.4,3.4,3.4],9)
p('八张图的四方案各运行 10 次，共 320 次，全部返回结果。每张图的观测最低平均耗时均为 S0；这不代表本地执行在其他网络或更长文本上始终最优。')
q=p('');q.paragraph_format.line_spacing=1.0;q.add_run().add_picture(str(WORK/'expanded-latency.png'),width=Cm(16.8))
p('图 1  15 Pro Max 新增八图的成功任务耗时。纵轴为秒，误差线为样本标准差，共用纵轴尺度；各组 n 为 10。图片 10、14 的方案间 OCR 输出存在差异。','Caption')
p('图 10 的 S3 为 5228.5 ± 1345.2 ms，S0 为 611.8 ± 10.2 ms；图 11 的 S3 为 4826.0 ± 1509.0 ms。图像请求的耗时波动在这些组中较明显，但由于没有带宽、RTT 和服务器负载的同步控制，不能仅凭这些数据确定波动来源。')
p('除图片 10、14 外，新增图片的四方案及重复运行各只有一种 OCR 输出和一种译文。输出一致并不说明输出正确；照片遮挡、远处小字和逐行翻译仍可能降低可用性。')

page();h('7 通信量与阶段耗时')
h2('7 1 文本上传与图像上传')
cap('表 8  15 Pro Max 成功任务平均上传请求体  单位 KiB')
table(['图片','S0','S1','S2','S3'],[[sid]+[upload(g15[sid,m]) for m in modes] for sid in names],[2.6,3.6,3.6,3.6,3.6],9)
p('1 KiB = 1024 字节。请求体包含 multipart 或 JSON 内容，但不含 HTTP 头及底层协议开销，不是链路总流量。图片 04 没有成功任务，故不展示成功组上传均值。S0 的任务网络字段为零。','Caption')
p('S2 的成功请求体为 169 至 1838 字节，远小于图像方案。S1 的长边缩放不保证减小字节数：图 01 的 PNG 请求体约为 S3 原始 JPEG 请求体的 9.7 倍；对于图 10、11、14，S1 请求体又小于 S3。编码格式和场景内容共同决定通信量。')
h2('7 2 酒店须知的阶段组成')
cap('表 9  批次 B 图片 05 的阶段均值  单位 ms')
table(['方案','P','O','C','T','任务总耗时'],[[m]+[f"{g15['05',m]['mean_stage_ms'][k]:.3f}" if k=='C' else f"{g15['05',m]['mean_stage_ms'][k]:.1f}" for k in 'POCT']+[f"{g15['05',m]['mean_ms']:.1f}"] for m in modes],[1.6,2.9,2.9,2.9,2.9,3.8],9)
p('该图 S0 的翻译阶段平均为 4934.2 ms，约占任务耗时的 74.2%。阶段计时来自不同执行位置，网络与编码等开销不完全包含在阶段和中；HTTP 请求时间已经包含服务器处理，不能再与服务器阶段时间相加。S3 的 OCR 输出不同，阶段耗时比较也包含工作量变化。')

page();h('8 失败分类与实验有效性')
h2('8 1 失败类型与耗时')
cap('表 10  图片 04 的失败情况及失败平均耗时  每方案共 10 次')
rows=[]
for key,dev in [('A','16 Pro'),('B','15 Pro Max')]:
 for m in modes:
  z=groups[key]['04',m];net=1 if key=='B' and m=='S1' else 0
  rows.append([dev,m,str(10-net),str(net),f"{z['failure_mean_ms']:.1f}"])
table(['设备','方案','生成上限次数','连接中断次数','失败均值 ms'],rows,[3,2,4,4,4],9.5)
p('两台设备的图片 04 均未产生成功译文，但错误不能统称为生成上限：A 为 40 次上限错误；B 为 39 次上限错误及 1 次连接中断。连接中断发生在 B 的第 6 轮 S1，耗时 12852.3 ms，结束状态为 inactive。日志不能证明状态变化与连接中断之间的因果关系。失败耗时较短不意味着方案更优。')
h2('8 2 三条运行状态变化及敏感性检查')
cap('表 11  批次 B 的状态变化记录  均保留在主统计中')
table(['图片与方案','重复轮次','结果','结束状态'],[['01 / S1','5','SUCCESS','温度由 nominal 升为 fair'],['04 / S2','6','ERROR 生成上限','应用由 active 变为 inactive'],['04 / S1','6','ERROR 连接中断','应用由 active 变为 inactive']],[3.1,2.2,5.0,6.7],9.2)
p('B 随后有 190 秒降温等待，不计入任务耗时。A 与 C 没有同类端点状态变化或降温等待。两次因离开前台中止的新增图批次与表 11 不同：它们未完成实验计划，已整体排除在三个完整批次之外。')
p('事后移除表 11 的三条记录，15 Pro Max 的检查视图剩余 517 次；它不是预先规定的主分析，也不再保证每组 10 次。图片 01 的 S1 成功均值由 2498.8 ± 679.5 ms（n=10）变为 2385.4 ± 612.3 ms（n=9），仍未成为该图最低均值。另两条只影响失败统计。主表保留全部记录，筛选索引随附件提供。')

page();h('9 局限 后续计划与结论')
h2('9 1 质量与推断边界')
p('部分返回结果仍包含重复词语和语义误译，例如门禁告示的译文存在明显语义问题。逐行翻译会缺少上下文，OCR 断行及行序也可能影响生成；尚未通过消融实验确定各因素贡献。没有人工参考文本和译文，因此不报告 OCR 准确率、BLEU、COMET 或总体翻译准确率。')
p('13 张照片是便利选样；每组 10 次重复反映同一输入下的波动，不能当作 720 张独立测试图片。新增八图仅在一台设备和一个局域网中测量，网络带宽、RTT、并发和能耗尚未受控或测量。温度与前台状态仅在任务端点记录，不能排除区间内的短暂变化。本报告不报告稳定尾延迟、硬件优劣或动态调度收益。')
h2('9 2 下一阶段计划')
cap('表 12  下一阶段工作与验收依据')
table(['时间','工作','验收依据'],[
['中期提交前','核对人员信息和全部附件','四方案、指标、失败与环境差异说明齐全'],
['11 月 30 日至\n12 月 6 日','人工标注；定位重复译文和生成上限问题','修复使用新版本与独立批次，保留当前基线'],
['12 月 7 日至 13 日','两设备同网络交错测试；受控带宽与 RTT','同版本、同输入，预先规定状态异常处理规则'],
['12 月 14 日至 20 日','成本预测与动态选择；独立评测','比较固定方案、简单规则和动态策略；计入决策开销']], [3.5,6.4,7.1],9.2)
p('动态调度拟基于输入规模、近期阶段耗时和网络状态估计各方案成本，在任务开始前选择执行位置，并考虑上传约束和服务器可用性。该组件尚未实现或验收。课程要求于 12 月 21 日前提交最终报告和代码，12 月 23 日演示 [1]。')
h2('9 3 阶段结论')
p('本阶段完成了四种固定计算划分及两台真机三个完整批次的测量。观测结果支持按输入和运行条件考虑不同部署方案：文本上传更小，但其总耗时仍取决于本地识别和远程翻译；预处理可能增加也可能减少字节数。新增样本扩大了场景覆盖，但性能结果必须与输出质量、失败原因和状态变化一起解释。下一阶段将先建立受控实验与质量基线，再评价动态选择。')

page();h('10 复现信息与参考资料')
h2('10 1 数据与版本索引')
p('完整批次为 A：formal-20261127-02；B：iphone15pm-baseline-20261128-01；C：iphone15pm-expanded-20261128-03。A 的原始目录为中期实验附件中的 raw-formal-02；B、C 分别为扩展实验附件中的 raw-baseline、raw-expanded。')
p('各目录的 config.json、metadata.json、trials.jsonl、ios-runs.jsonl 和 progress.json 分别记录输入与次数、版本与模型、逐次输出与条件、性能日志及完成状态。summary.json 或对应的分批 summary 文件可追溯到原始日志哈希。扩展附件含 measurement-quality.json、事后筛选视图和 SHA256SUMS.txt。复核时先检查完整性，再解释均值；不将 incomplete 目录用于主统计。')
p('公开源码仓库为 https://github.com/PHILWS4/photo-translation-lab。本次构建的源码基础提交为 32d3438；build 5 的标签与构建号补丁随实验附件保存。报告与扩充数据以本次配套文件为准，不假定全部内容已同步至远程仓库。原始图片和全文输出不在报告中重印。')
h2('10 2 参考资料')
for t in ['[1] 软件架构课程 Project Assignment，2026 年，第 14 至 18 页（项目与实验要求）、第 20 至 21 页（中期内容与提交日期）。',
'[2] 软件架构课程 Chapter 1，2026 年，模块结构、组件与连接器结构、分配结构相关教学内容。',
'[3] 本项目 0.3.0 源代码、两台真机功能检查与三个完整实验批次，2026 年 11 月 27 至 28 日。',
'[4] 模型来源：RapidAI / RapidOCR；Xenova / opus-mt-en-zh，固定 revision 046f55aec303cdee3e0318604406d4df20f1e8ea。模型清单及校验值见实验元数据。']:
 q=p(t);q.paragraph_format.space_after=Pt(4)
h2('10 3 图片来源')
p('下列名称链接至 Wikimedia Commons 文件页面；尺寸、原文件下载地址和 SHA256 保存在 sources.json。图片为公开来源的本地实验输入，本报告不重新分发照片。','Caption')
for x in sources:
 q=p('');q.paragraph_format.space_after=Pt(3);q.paragraph_format.line_spacing=Pt(12)
 r=q.add_run(x['id']+'  ');r.font.size=Pt(9)
 link(q,x['title'],x['source_page'])

for q in d.paragraphs:q.paragraph_format.widow_control=True
for shape in d.inline_shapes:shape._inline.docPr.set('descr','iPhone 15 Pro Max 新增八图四种固定划分的平均任务耗时与样本标准差')
for el in list(d.styles.element.iter(qn('w:pBdr')))+list(d.element.iter(qn('w:pBdr'))):el.getparent().remove(el)
for el in list(d.element.iter(qn('w:docGrid'))):el.getparent().remove(el)
for st in d.styles:
 if st.type==1:
  pr=st.element.get_or_add_pPr();snap=OxmlElement('w:snapToGrid');snap.set(qn('w:val'),'0');pr.append(snap)
 for rf in st.element.iter(qn('w:rFonts')):
  for k in list(rf.attrib):
   if 'Theme' in k or 'theme' in k:del rf.attrib[k]
d.styles['Title'].paragraph_format.line_spacing=Pt(28)
d.styles['Heading 1'].paragraph_format.line_spacing=Pt(21)
d.styles['Heading 2'].paragraph_format.line_spacing=Pt(18)
p=OUT/'拍照翻译计算划分中期报告_更新版.docx';d.save(p);print(p)
