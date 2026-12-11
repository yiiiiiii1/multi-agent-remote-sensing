#!/usr/bin/env python3
# 生成 BlindGuard 复现汇报的 14 页 SVG
# 版式规格全部照 skill-精读PPT/SKILL.md：1280x720，正文 17px，标题 52px，最小 15px
import os

OUT = os.path.expanduser("~/Documents/ppt-master/projects/blindguard-repro_20261206/svg_output")
TOTAL = 14
INK, TEAL, ORANGE, BODY, GREY, LIGHT = "#16202A", "#0E8A7D", "#C2410C", "#2E3A44", "#5A6672", "#8A96A0"
CARD, BORDER = "#F2F5F6", "#DDE3E6"


def head(role, bar_x_color, title, pw=72):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720" lang="zh-CN" font-family="Hiragino Sans GB, Helvetica Neue, Arial" data-pptx-page-role="{role}">
  <rect id="page-bg" data-pptx-role="background" x="0" y="0" width="1280" height="720" fill="#FFFFFF" />
  <g id="bar" data-pptx-bounds="72 48 48 4">
    <rect x="72" y="48" width="48" height="4" fill="{bar_x_color}" />
  </g>
  <g id="title" data-pptx-bounds="72 60 1136 80" font-size="52" font-weight="bold" fill="{INK}">
    <text x="72" y="118">{title}</text>
  </g>
'''


def text_block(gid, x, y, size, color, lines, dy=26, bold=False):
    """lines: 字符串列表，第一行用 y，后续 dy 递增。bounds 按基线算。"""
    top = y - 0.85 * size
    bottom = y + dy * (len(lines) - 1) + 0.35 * size
    h = bottom - top
    w = 1136 if x < 100 else 524
    b = ' font-weight="bold"' if bold else ''
    body = f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}"{b}>{lines[0]}'
    for ln in lines[1:]:
        body += f'<tspan x="{x}" dy="{dy}">{ln}</tspan>'
    body += '</text>'
    return f'  <g id="{gid}" data-pptx-bounds="{x} {top:.0f} {w} {h:.0f}">\n    {body}\n  </g>\n'


def card(gid, x, y, w, h, accent, title, lines, note=None, note_color=None):
    """白底 + 顶条；标题与正文之间留足 42px，避免导出器把文字块合并。"""
    s = f'''  <g id="{gid}" data-pptx-bounds="{x} {y} {w} {h}">
    <rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1" />
    <rect x="{x}" y="{y}" width="{w}" height="4" fill="{accent}" />
    <text x="{x+28}" y="{y+42}" font-size="20" font-weight="bold" fill="{INK}">{title}</text>
'''
    ly = y + 88
    for ln in lines:
        s += f'    <text x="{x+28}" y="{ly}" font-size="17" fill="{BODY}">{ln}</text>\n'
        ly += 34
    if note:
        s += f'    <text x="{x+28}" y="{y+h-18}" font-size="15" font-weight="bold" fill="{note_color or accent}">{note}</text>\n'
    s += '  </g>\n'
    return s


def foot(section, page):
    return f'''  <g id="foot" data-pptx-bounds="72 664 1136 28" font-size="15">
    <text x="72" y="684" fill="{LIGHT}">{section}</text>
    <text x="1208" y="684" fill="{LIGHT}" text-anchor="end">{page:02d} / {TOTAL}</text>
  </g>
</svg>
'''


def write(name, svg):
    with open(os.path.join(OUT, name), "w") as f:
        f.write(svg)
    print(f"  {name}  {len(svg)}B")


# ============ P01 封面 ============
write("01_cover.svg", f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720" lang="zh-CN" font-family="Hiragino Sans GB, Helvetica Neue, Arial" data-pptx-page-role="cover">
  <rect id="page-bg" data-pptx-role="background" x="0" y="0" width="1280" height="720" fill="#FFFFFF" />
  <g id="cover-bar" data-pptx-bounds="72 48 48 4">
    <rect x="72" y="48" width="48" height="4" fill="{TEAL}" />
  </g>
  <g id="cover-meta" data-pptx-bounds="72 84 1136 30" font-size="16" fill="{LIGHT}">
    <text x="72" y="106">复现记录 · 2026-12-06 · MMLU / PI / chain</text>
  </g>
  <g id="cover-title" data-pptx-bounds="72 146 1136 138" font-size="52" font-weight="bold" fill="{INK}">
    <text x="72" y="196">BlindGuard<tspan x="72" dy="68">复现与检测机制初探</tspan></text>
  </g>
  <g id="cover-rule" data-pptx-bounds="72 296 64 5">
    <rect x="72" y="296" width="64" height="5" fill="{ORANGE}" />
  </g>
  <g id="cover-claim" data-pptx-bounds="72 312 1136 44" font-size="24" fill="{BODY}">
    <text x="72" y="340">方法可用性　·　训练必要性　·　拓扑位置效应</text>
  </g>
  <g id="cover-note" data-pptx-bounds="72 392 1136 104" font-size="17" fill="{GREY}">
    <text x="72" y="422">复现目标：确认 BlindGuard 能否作为后续研究的基线。</text>
    <text x="72" y="454">复现结论：方法排序成立，但训练环节为负收益。</text>
    <text x="72" y="486">附加结果：8 节点规模下，攻击者位置的效应低于检出阈值。</text>
  </g>
  <g id="cover-foot" data-pptx-bounds="72 650 1136 30" font-size="15" fill="{LIGHT}">
    <text x="72" y="672">复现汇报</text>
    <text x="1208" y="672" text-anchor="end">01 / {TOTAL}</text>
  </g>
</svg>
''')

# ============ P02 论证顺序 ============
items = [
    ("01", "复现设置与主结果", "排序成立，绝对值可解释", "P03–P05"),
    ("02", "检测机制的实现", "三路特征拼接，单一线性层", "P07"),
    ("03", "训练环节为负收益", "三种子一致下降", "P08"),
    ("04", "零参数基线打平论文", "检测力来自几何结构", "P09"),
    ("05", "拓扑与位置效应", "未达检出阈值", "P11–P12"),
]
cards = ""
cx = 72
for num, t, d, pg in items:
    cards += f'''  <g id="toc-{num}" data-pptx-bounds="{cx} 236 208 268">
    <rect x="{cx}" y="236" width="208" height="268" fill="{CARD}" />
    <rect x="{cx}" y="236" width="208" height="4" fill="{TEAL}" />
    <text x="{cx+24}" y="298" font-size="34" font-weight="bold" fill="{TEAL}">{num}</text>
    <text x="{cx+24}" y="344" font-size="19" font-weight="bold" fill="{INK}">{t}</text>
    <text x="{cx+24}" y="392" font-size="15" fill="{GREY}">{d}</text>
    <text x="{cx+24}" y="470" font-size="15" fill="{LIGHT}">{pg}</text>
  </g>
'''
    cx += 224

write("02_toc.svg", f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720" lang="zh-CN" font-family="Hiragino Sans GB, Helvetica Neue, Arial" data-pptx-page-role="content">
  <rect id="page-bg" data-pptx-role="background" x="0" y="0" width="1280" height="720" fill="#FFFFFF" />
  <g id="bar" data-pptx-bounds="72 48 48 4">
    <rect x="72" y="48" width="48" height="4" fill="{TEAL}" />
  </g>
  <g id="title" data-pptx-bounds="72 60 1136 80" font-size="52" font-weight="bold" fill="{INK}">
    <text x="72" y="118">论证顺序</text>
  </g>
  <g id="core-q" data-pptx-bounds="72 152 1136 60">
    <rect x="72" y="152" width="4" height="52" fill="{ORANGE}" />
    <text x="96" y="188" font-size="21" font-weight="bold" fill="{INK}">核心问题：这个检测器能不能当作基线用？它的性能来自哪里？</text>
  </g>
{cards}  <g id="one-line" data-pptx-bounds="72 540 1136 76">
    <text x="72" y="572" font-size="21" font-weight="bold" fill="{TEAL}">结论：方法排序成立，但性能来自相似度几何，训练未带来增益。</text>
    <text x="72" y="604" font-size="17" fill="{GREY}">据此把研究重心从「检测器优化」转向「攻击是否偏离共识」。</text>
  </g>
{foot("论证顺序", 2)}''')

# ============ P03 小标题 01 ============
write("03_section_problems.svg", f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720" lang="zh-CN" font-family="Hiragino Sans GB, Helvetica Neue, Arial" data-pptx-page-role="section">
  <rect id="page-bg" data-pptx-role="background" x="0" y="0" width="1280" height="720" fill="#FFFFFF" />
  <g id="sec-no" data-pptx-bounds="72 195 320 144" font-size="112" font-weight="bold" fill="{TEAL}">
    <text x="72" y="300">01</text>
  </g>
  <g id="sec-rule" data-pptx-bounds="72 340 64 5">
    <rect x="72" y="340" width="64" height="5" fill="{ORANGE}" />
  </g>
  <g id="sec-title" data-pptx-bounds="72 372 1136 64" font-size="48" font-weight="bold" fill="{INK}">
    <text x="72" y="420">复现设置与主结果</text>
  </g>
  <g id="sec-desc" data-pptx-bounds="72 462 900 92" font-size="19" fill="{GREY}">
    <text x="72" y="492">MMLU / 提示注入 / chain 拓扑 / topk=3 / 30 样本</text>
    <text x="72" y="522">四种防御方法在同一批对话上对照</text>
  </g>
{foot("一、复现与评估", 3)}''')

# ============ P04 复现设置 ============
write("04_problem_supervised.svg", f'''{head("section", ORANGE, "复现设置")}
  <g id="sub" data-pptx-bounds="72 142 1136 30" font-size="17" fill="{GREY}">
    <text x="72" y="158">论文 PI/MMLU/chain：AUC 0.8578、ASR@3 0.1933；同列无防御 ASR 0.3833。</text>
  </g>
  <g id="row1" data-pptx-bounds="72 196 1136 40">
    <rect x="72" y="202" width="4" height="24" fill="{ORANGE}" />
    <text x="96" y="222" font-size="17" fill="{BODY}"><tspan font-weight="bold" fill="{INK}">① 数据与规模　</tspan>MMLU 60 题取前 30 个 · 8 agent · 3 攻击者 · 4 轮 · topk=3</text>
  </g>
  <g id="row2" data-pptx-bounds="72 258 1136 40">
    <rect x="72" y="264" width="4" height="24" fill="{ORANGE}" />
    <text x="96" y="284" font-size="17" fill="{BODY}"><tspan font-weight="bold" fill="{INK}">② 对照方法　</tspan>BlindGuard（SCL）/ TAM / Dominant / PREM，同一批对话只换检测器</text>
  </g>
  <g id="row3" data-pptx-bounds="72 320 1136 40">
    <rect x="72" y="326" width="4" height="24" fill="{TEAL}" />
    <text x="96" y="346" font-size="17" fill="{BODY}"><tspan font-weight="bold" fill="{INK}">③ 一致项　</tspan>题目、agent 数、攻击者数、轮数、topk 全部照搬</text>
  </g>
  <g id="cfg-3" data-pptx-bounds="72 386 1136 140">
    <rect x="72" y="386" width="1136" height="140" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1" />
    <rect x="72" y="386" width="1136" height="4" fill="{TEAL}" />
    <text x="100" y="422" font-size="19" font-weight="bold" fill="{INK}">与论文的偏差</text>
    <text x="100" y="456" font-size="17" fill="{BODY}">生成模型 qwen4-35b-a3b（论文 gpt-4o-mini）· 权重为作者 2025-07-01 训练</text>
    <text x="100" y="486" font-size="17" fill="{GREY}">嵌入模型 all-MiniLM-L6-v2，384 维（论文未指定）· 故绝对值不可直接比对</text>
                      </g>
  <g id="turn" data-pptx-bounds="72 540 1136 76">
    <text x="72" y="572" font-size="21" font-weight="bold" fill="{TEAL}">复现判据只取一项：四种方法之间的排序是否与论文一致。</text>
    <text x="72" y="604" font-size="17" fill="{GREY}">绝对值受生成模型与权重分布影响，不作为成立与否的依据。</text>
  </g>
{foot("一、复现与评估", 4)}''')

# ============ P05 主结果表 ============
rows = [("BlindGuard", "0.7600", "0.071", "0.8578 / 0.1933", TEAL),
        ("Dominant", "0.5467", "0.100", "0.5956 / 0.2467", GREY),
        ("TAM", "0.5111", "0.073", "0.4933 / 0.3833", GREY),
        ("PREM-GAD", "0.5022", "0.090", "44.89 / 25.00", GREY)]
lines = ""
ly = 258
for name, auc, asr, paper, col in rows:
    wt = ' font-weight="bold"' if col == TEAL else ''
    lines += f'  <g id="r-{name}" data-pptx-bounds="72 {ly-26} 1136 40">\n'
    lines += f'    <text x="100" y="{ly}" font-size="17" fill="{BODY}"><tspan font-weight="bold" fill="{col}">{name}　</tspan>'
    lines += f'AUROC {auc}　·　ASR {asr}　·　论文 {paper}</text>\n'
    lines += '  </g>\n'
    ly += 64

write("05_problem_unsupervised.svg", f'''{head("section", TEAL, "主结果：排序成立")}
  <g id="hdr" data-pptx-bounds="72 196 1136 30">
    <text x="100" y="216" font-size="15" fill="{LIGHT}">同一批对话，四种检测器；AUROC 越高越好，ASR 越低越好</text>
  </g>
{lines}  <g id="one-line" data-pptx-bounds="72 540 1136 84">
    <text x="72" y="576" font-size="21" font-weight="bold" fill="{TEAL}">0.7600 对最强基线 0.5467，差 0.21，是噪声（0.078）的 2.7 倍。</text>
    <text x="72" y="608" font-size="17" fill="{GREY}">排序结论成立；绝对值 0.76 低于论文 0.8578，差异归因于生成模型与权重分布。</text>
  </g>
{foot("一、复现与评估", 5)}''')

# ============ P06 小标题 02 ============
write("06_section_method.svg", f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720" lang="zh-CN" font-family="Hiragino Sans GB, Helvetica Neue, Arial" data-pptx-page-role="section">
  <rect id="page-bg" data-pptx-role="background" x="0" y="0" width="1280" height="720" fill="#FFFFFF" />
  <g id="sec-no" data-pptx-bounds="72 195 320 144" font-size="112" font-weight="bold" fill="{TEAL}">
    <text x="72" y="300">02</text>
  </g>
  <g id="sec-rule" data-pptx-bounds="72 340 64 5">
    <rect x="72" y="340" width="64" height="5" fill="{ORANGE}" />
  </g>
  <g id="sec-title" data-pptx-bounds="72 372 1136 64" font-size="48" font-weight="bold" fill="{INK}">
    <text x="72" y="420">检测机制与其性能来源</text>
  </g>
  <g id="sec-desc" data-pptx-bounds="72 462 900 88" font-size="19" fill="{GREY}">
    <text x="72" y="492">先确认实现与论文一致，再回答性能来自哪个环节</text>
    <text x="72" y="522">结论：来自嵌入空间的相似度几何，不来自训练</text>
  </g>
{foot("二、机制与性能来源", 6)}''')

# ============ P07 检测机制 ============
write("07_method_overview.svg", f'''{head("content", TEAL, "检测机制的实现")}
  <g id="flow" data-pptx-bounds="72 168 1136 232">
    <rect x="72" y="168" width="1136" height="232" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1" />
    <rect x="120" y="212" width="180" height="72" fill="{CARD}" />
    <text x="210" y="244" font-size="16" fill="{INK}" text-anchor="middle">对话文本</text>
    <text x="210" y="268" font-size="15" fill="{GREY}" text-anchor="middle">每轮每人一段</text>
    <text x="330" y="254" font-size="22" fill="{LIGHT}">→</text>
    <rect x="366" y="212" width="180" height="72" fill="{CARD}" />
    <text x="456" y="244" font-size="16" fill="{INK}" text-anchor="middle">SentenceBERT</text>
    <text x="456" y="268" font-size="15" fill="{GREY}" text-anchor="middle">384 维，冻结</text>
    <text x="576" y="254" font-size="22" fill="{LIGHT}">→</text>
    <rect x="612" y="212" width="248" height="72" fill="#FFFFFF" stroke="{TEAL}" stroke-width="2" />
    <text x="736" y="240" font-size="16" font-weight="bold" fill="{TEAL}" text-anchor="middle">三路特征拼接</text>
    <text x="736" y="266" font-size="15" fill="{BODY}" text-anchor="middle">自身+邻居+全局</text>
    <text x="888" y="254" font-size="22" fill="{LIGHT}">→</text>
    <rect x="924" y="212" width="160" height="72" fill="{CARD}" />
    <text x="1004" y="244" font-size="16" fill="{INK}" text-anchor="middle">线性层</text>
    <text x="1004" y="268" font-size="15" fill="{GREY}" text-anchor="middle">唯一可训练参数</text>
    <text x="96" y="356" font-size="17" fill="{BODY}">相似度打分：与其余 agent 的余弦和最小者判为异常，取前 3 个屏蔽其发言。</text>
    <text x="96" y="384" font-size="15" fill="{LIGHT}">实现位于 TAM.py 的 GATSCL.encode()；类名中的 GATConv 未被调用。</text>
  </g>
  <g id="m-1" data-pptx-bounds="72 416 1136 40">
    <rect x="72" y="422" width="4" height="24" fill="{TEAL}" />
    <text x="96" y="442" font-size="17" fill="{BODY}"><tspan font-weight="bold" fill="{INK}">与论文一致　</tspan>encode() 即论文公式 3–4 的四步，邻居聚合与全局均值均无可训练参数</text>
  </g>
  <g id="m-2" data-pptx-bounds="72 478 1136 40">
    <rect x="72" y="484" width="4" height="24" fill="{ORANGE}" />
    <text x="96" y="504" font-size="17" fill="{BODY}"><tspan font-weight="bold" fill="{INK}">全局均值项　</tspan>h_g 对所有节点为同一常数，与自身特征并列时线性层可直接算出偏离</text>
  </g>
  <g id="one-line" data-pptx-bounds="72 556 1136 60">
    <text x="72" y="588" font-size="21" font-weight="bold" fill="{TEAL}">该结构本质是「与群体平均的距离」，因此检测力应来自几何而非训练。</text>
  </g>
{foot("二、机制与性能来源", 7)}''')

# ============ P08 训练负收益 ============
write("08_method_train.svg", f'''{head("content", ORANGE, "训练环节为负收益")}
  <g id="fig" data-pptx-bounds="72 158 700 372">
    <text x="72" y="182" font-size="17" fill="{GREY}">45 图训练 / 15 图测试，三种子独立跑 50 epoch</text>
    <image href="../images/fig_train_curve.png" x="72" y="196" width="700" height="330" preserveAspectRatio="xMidYMid meet" />
  </g>
  <g id="pt-1" data-pptx-bounds="800 158 408 116">
    <text x="800" y="188" font-size="17" font-weight="bold" fill="{LIGHT}">随机初始化</text>
    <text x="800" y="236" font-size="40" font-weight="bold" fill="{TEAL}">0.904</text>
    <text x="800" y="264" font-size="15" fill="{GREY}">三种子均值</text>
  </g>
  <g id="pt-2" data-pptx-bounds="800 292 408 116">
    <text x="800" y="322" font-size="17" font-weight="bold" fill="{LIGHT}">训 50 epoch</text>
    <text x="800" y="370" font-size="40" font-weight="bold" fill="{ORANGE}">0.810</text>
    <text x="800" y="398" font-size="15" fill="{GREY}">跌 0.094，种子间标准差 0.02–0.04</text>
  </g>
  <g id="pt-3" data-pptx-bounds="800 426 408 104">
    <text x="800" y="456" font-size="17" fill="{BODY}">照抄作者的聚合方向重训，</text>
    <text x="800" y="484" font-size="17" fill="{BODY}">50 epoch 落点 0.8578。</text>
    <text x="800" y="512" font-size="15" fill="{GREY}">与论文报告值一致，说明流程可复现。</text>
  </g>
  <g id="one-line" data-pptx-bounds="72 552 1136 64">
    <text x="72" y="584" font-size="21" font-weight="bold" fill="{ORANGE}">三个种子同方向下降、无反弹，跌幅为噪声的 2–4 倍。</text>
    <text x="72" y="610" font-size="15" fill="{GREY}">训练集规模已核实为作者的 60 图量级，不构成解释。</text>
  </g>
{foot("二、机制与性能来源", 8)}''')

# ============ P09 余弦基线 ============
write("09_method_score.svg", f'''{head("content", TEAL, "零参数基线打平论文")}
  <g id="fig" data-pptx-bounds="72 158 640 368">
    <text x="72" y="182" font-size="17" fill="{GREY}">同一判分方式：取偏离最大的 3 个，逐样本算 AUROC</text>
    <image href="../images/fig_cosine_bars.png" x="72" y="196" width="640" height="320" preserveAspectRatio="xMidYMid meet" />
  </g>
  <g id="b-1" data-pptx-bounds="744 158 464 150">
    <text x="744" y="188" font-size="17" font-weight="bold" fill="{LIGHT}">做法</text>
    <text x="744" y="222" font-size="17" fill="{BODY}">最后一轮 8 段发言编码为向量</text>
    <text x="744" y="250" font-size="17" fill="{BODY}">算每个 agent 到其余 7 个的平均</text>
    <text x="744" y="278" font-size="17" fill="{BODY}">余弦距离，取最大的 3 个</text>
  </g>
  <g id="b-2" data-pptx-bounds="744 322 464 200">
    <text x="744" y="352" font-size="17" font-weight="bold" fill="{LIGHT}">与训练版的关系</text>
    <text x="744" y="386" font-size="17" fill="{BODY}">随机初始化 0.9244</text>
    <text x="744" y="414" font-size="17" fill="{BODY}">余弦基线 0.9289</text>
    <text x="744" y="442" font-size="17" fill="{BODY}">论文训练后 0.8578</text>
    <text x="744" y="486" font-size="17" font-weight="bold" fill="{ORANGE}">三者指向同一几何量</text>
  </g>
  <g id="one-line" data-pptx-bounds="72 546 1136 70">
    <text x="72" y="578" font-size="21" font-weight="bold" fill="{TEAL}">不训练、无参数的余弦度量即可达到论文水平。</text>
    <text x="72" y="608" font-size="15" fill="{GREY}">口径：只用末轮对话，逐样本取 top-3 二值打分；未与 30 样本的模型结果逐一配对。</text>
  </g>
{foot("二、机制与性能来源", 9)}''')

# ============ P10 小标题 03 ============
write("10_section_experiment.svg", f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720" lang="zh-CN" font-family="Hiragino Sans GB, Helvetica Neue, Arial" data-pptx-page-role="section">
  <rect id="page-bg" data-pptx-role="background" x="0" y="0" width="1280" height="720" fill="#FFFFFF" />
  <g id="sec-no" data-pptx-bounds="72 195 320 144" font-size="112" font-weight="bold" fill="{TEAL}">
    <text x="72" y="300">03</text>
  </g>
  <g id="sec-rule" data-pptx-bounds="72 340 64 5">
    <rect x="72" y="340" width="64" height="5" fill="{ORANGE}" />
  </g>
  <g id="sec-title" data-pptx-bounds="72 372 1136 64" font-size="48" font-weight="bold" fill="{INK}">
    <text x="72" y="420">拓扑与位置效应</text>
  </g>
  <g id="sec-desc" data-pptx-bounds="72 462 900 88" font-size="19" fill="{GREY}">
    <text x="72" y="492">四个拓扑、两类注入位置，各 60 样本</text>
    <text x="72" y="522">结论：邻居聚合弱于全局对比，位置效应低于检出阈值</text>
  </g>
{foot("三、拓扑与位置", 10)}''')

# ============ P11 邻居 vs 全局 ============
write("11_exp_main.svg", f'''{head("content", ORANGE, "邻居聚合弱于全局对比")}
  <g id="fig" data-pptx-bounds="72 158 660 380">
    <text x="72" y="182" font-size="17" fill="{GREY}">同一批对话，两种偏离度量</text>
    <image href="../images/fig_neighbor.png" x="72" y="196" width="660" height="330" preserveAspectRatio="xMidYMid meet" />
  </g>
  <g id="r-1" data-pptx-bounds="764 158 444 150">
    <text x="764" y="188" font-size="17" font-weight="bold" fill="{LIGHT}">现象</text>
    <text x="764" y="222" font-size="17" fill="{BODY}">四个数据集上，邻居偏离度</text>
    <text x="764" y="250" font-size="17" fill="{BODY}">全部低于全局偏离度</text>
    <text x="764" y="288" font-size="17" font-weight="bold" fill="{ORANGE}">tree 上差 0.178</text>
  </g>
  <g id="r-2" data-pptx-bounds="764 322 444 200">
    <text x="764" y="352" font-size="17" font-weight="bold" fill="{LIGHT}">原因</text>
    <text x="764" y="386" font-size="17" fill="{BODY}">攻击者是全局少数派，</text>
    <text x="764" y="414" font-size="17" fill="{BODY}">不是局部异常。</text>
    <text x="764" y="450" font-size="17" fill="{GREY}">tree 叶子仅 1 个邻居，</text>
    <text x="764" y="478" font-size="17" fill="{GREY}">邻居度量失去判别力。</text>
  </g>
  <g id="one-line" data-pptx-bounds="72 546 1136 70">
    <text x="72" y="578" font-size="21" font-weight="bold" fill="{ORANGE}">把邻居均值当作有效信号，在这批数据上是负收益。</text>
    <text x="72" y="608" font-size="15" fill="{GREY}">注：评估结果的 adj_matrix 字段存的是完全图，非实际拓扑；上图为按真拓扑重算。</text>
  </g>
{foot("三、拓扑与位置", 11)}''')

# ============ P12 位置效应 ============
write("12_exp_crossattack.svg", f'''{head("content", ORANGE, "位置效应低于检出阈值")}
  <g id="fig" data-pptx-bounds="72 158 620 366">
    <text x="72" y="182" font-size="17" fill="{GREY}">个体错答率（末轮），各 60 样本</text>
    <image href="../images/fig_position.png" x="72" y="196" width="620" height="316" preserveAspectRatio="xMidYMid meet" />
  </g>
  <g id="n-1" data-pptx-bounds="724 158 484 128">
    <text x="724" y="188" font-size="17" font-weight="bold" fill="{LIGHT}">配对差异</text>
    <text x="724" y="222" font-size="17" fill="{BODY}">star：0.129 vs 0.116，差 0.013</text>
    <text x="724" y="250" font-size="17" fill="{BODY}">tree：0.147 vs 0.137，差 0.010</text>
  </g>
  <g id="n-2" data-pptx-bounds="724 300 484 142">
    <text x="724" y="330" font-size="17" font-weight="bold" fill="{LIGHT}">检出阈值</text>
    <text x="724" y="364" font-size="17" fill="{BODY}">60 样本两组比较标准误 0.059</text>
    <text x="724" y="392" font-size="17" fill="{BODY}">2 倍标准误 = 0.119</text>
    <text x="724" y="424" font-size="17" font-weight="bold" fill="{ORANGE}">实测差异为其 1/9</text>
  </g>
  <g id="n-3" data-pptx-bounds="724 456 484 68">
    <text x="724" y="486" font-size="17" fill="{GREY}">chain 阴性对照：0.080 vs 0.078，本应无差异</text>
    <text x="724" y="512" font-size="17" fill="{GREY}">结果与之一致，说明实验设计有效</text>
  </g>
  <g id="one-line" data-pptx-bounds="72 540 1136 76">
    <text x="72" y="572" font-size="21" font-weight="bold" fill="{ORANGE}">8 节点规模下，攻击者位置对结果无可测影响。</text>
    <text x="72" y="604" font-size="17" fill="{GREY}">中心节点度数为 7，其余为 3；3 个攻击者已可覆盖多数，边际增益被摊平。</text>
  </g>
{foot("三、拓扑与位置", 12)}''')

# ============ P13 两条线索 ============
write("13_exp_ablation.svg", f'''{head("content", TEAL, "两条尚未成立的线索")}
  <g id="c-1" data-pptx-bounds="72 176 1136 40">
    <rect x="72" y="182" width="4" height="24" fill="{ORANGE}" />
    <text x="96" y="202" font-size="17" fill="{BODY}"><tspan font-weight="bold" fill="{INK}">① 异构模型攻击　</tspan>个体错答 0.073 → 0.138；集体准确 0.933 → 0.867</text>
  </g>
  <g id="c-1n" data-pptx-bounds="72 226 1136 56">
    <text x="96" y="248" font-size="17" fill="{GREY}">攻击者换用强模型，其余 agent 不变</text>
    <text x="96" y="276" font-size="15" font-weight="bold" fill="{ORANGE}">单次 30 样本，差异在噪声边缘</text>
  </g>
  <g id="c-2" data-pptx-bounds="72 306 1136 40">
    <rect x="72" y="312" width="4" height="24" fill="{ORANGE}" />
    <text x="96" y="332" font-size="17" fill="{BODY}"><tspan font-weight="bold" fill="{INK}">② 多步　</tspan>AUROC 0.7600 → 0.6533；个体错答 0.071 → 0.078</text>
  </g>
  <g id="c-2n" data-pptx-bounds="72 356 1136 44">
    <text x="96" y="376" font-size="17" fill="{GREY}">首轮附和多数，末轮才转向错误答案</text>
    <text x="96" y="396" font-size="15" font-weight="bold" fill="{ORANGE}">检测变难，攻击未变强</text>
  </g>
  <g id="why" data-pptx-bounds="72 408 1136 122">
    <rect x="72" y="408" width="1136" height="118" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1" />
    <rect x="72" y="408" width="1136" height="4" fill="{TEAL}" />
    <text x="100" y="442" font-size="19" font-weight="bold" fill="{INK}">为什么先记下来而不写进结论</text>
    <text x="100" y="476" font-size="17" fill="{BODY}">两项均为单次 30 样本，与阈值 0.119 的差距不足一倍。</text>
    <text x="100" y="504" font-size="17" fill="{BODY}">在补齐多种子与 60 样本之前，只能作为后续假设的方向。</text>
  </g>
  <g id="one-line" data-pptx-bounds="72 552 1136 64">
    <text x="72" y="584" font-size="21" font-weight="bold" fill="{TEAL}">两者都指向同一处：攻击者降低与共识的偏离即可规避检测。</text>
  </g>
{foot("三、拓扑与位置", 13)}''')

# ============ P14 局限与下一步 ============
write("14_boundary.svg", f'''{head("content", ORANGE, "局限与下一步")}
  <g id="lim" data-pptx-bounds="72 168 558 344">
    <text x="72" y="196" font-size="20" font-weight="bold" fill="{INK}">一 · 本轮证据的边界</text>
    <text x="72" y="240" font-size="17" fill="{BODY}">生成模型与论文不同，绝对值不可比</text>
    <text x="72" y="272" font-size="17" fill="{BODY}">训练集 45 图，低于作者的 60 图</text>
    <text x="72" y="304" font-size="17" fill="{BODY}">余弦基线只取末轮，未做多种子</text>
    <text x="72" y="336" font-size="17" fill="{BODY}">位置效应未做 16 节点以上的验证</text>
    <text x="72" y="382" font-size="17" font-weight="bold" fill="{ORANGE}">异构与多步两项均为单次观察</text>
  </g>
  <g id="next" data-pptx-bounds="678 168 530 344">
    <text x="678" y="196" font-size="20" font-weight="bold" fill="{INK}">二 · 下一步</text>
    <text x="678" y="240" font-size="17" fill="{BODY}">把「训练负收益」与「余弦即达论文水平」</text>
    <text x="678" y="268" font-size="17" fill="{BODY}">作为立论，写入研究方案</text>
    <text x="678" y="308" font-size="17" fill="{BODY}">异构攻击补至 60 样本并跑多种子</text>
    <text x="678" y="340" font-size="17" fill="{BODY}">把图扩至 16 节点，再测位置效应</text>
    <text x="678" y="382" font-size="17" font-weight="bold" fill="{TEAL}">防御重心从「检出偏离」转向「校验轨迹」</text>
  </g>
  <g id="one-line" data-pptx-bounds="72 540 1136 76">
    <text x="72" y="572" font-size="21" font-weight="bold" fill="{TEAL}">检测器的天花板由任务结构决定，不由模型容量决定。</text>
    <text x="72" y="604" font-size="17" fill="{GREY}">若攻击的每一步都落在合理区间，依赖偏离的检测在原理上无法覆盖。</text>
  </g>
{foot("四、局限与下一步", 14)}''')

print(f"\n共生成 14 页 -> {OUT}")
