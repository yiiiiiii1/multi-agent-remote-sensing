# -*- coding: utf-8 -*-
from pptx import Presentation
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR

PX = 9525
def E(px): return Emu(int(px * PX))

INK   = RGBColor(0x16,0x20,0x2A)   # 炭黑
MID   = RGBColor(0x5A,0x66,0x72)   # 次要灰
LITE  = RGBColor(0x8A,0x96,0xA0)   # 标签灰
LINE  = RGBColor(0xDD,0xE3,0xE6)   # 分隔线
CARD  = RGBColor(0xF2,0xF5,0xF6)   # 卡片底
AMB   = RGBColor(0xC2,0x41,0x0C)   # 焦橙 强调
WHITE = RGBColor(0xFF,0xFF,0xFF)

prs = Presentation()
prs.slide_width  = E(1280)
prs.slide_height = E(720)
s = prs.slides.add_slide(prs.slide_layouts[6])

def tb(x,y,w,h):
    box = s.shapes.add_textbox(E(x),E(y),E(w),E(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = 0; tf.margin_right = 0
    tf.margin_top = 0;  tf.margin_bottom = 0
    return tf

def put(tf, text, size, bold=False, color=INK, ls=1.0, align=PP_ALIGN.LEFT, first=True, space_after=0):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = align
    p.line_spacing = ls
    p.space_after = Pt(space_after)
    r = p.add_run(); r.text = text
    f = r.font
    f.name = 'STHeiti'; f.size = Pt(size); f.bold = bold; f.color.rgb = color
    return p

def rect(x,y,w,h,fill,line=None):
    from pptx.enum.shapes import MSO_SHAPE
    sp = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, E(x),E(y),E(w),E(h))
    sp.fill.solid(); sp.fill.fore_color.rgb = fill
    if line is None:
        sp.line.fill.background()
    else:
        sp.line.color.rgb = line; sp.line.width = Pt(0.75)
    sp.shadow.inherit = False
    return sp

# ---------- 标题 ----------
put(tb(72,52,1000,44), "它们的假设，在 MAS 上不成立", 30, True, INK)

# ---------- 副标题（人话 + 原始任务） ----------
put(tb(72,100,1136,28),
    "这三个基线原本是查微博水军和刷单号的 —— 靠“关系怪”抓人。MAS 里的攻击者关系一点不怪，只是把 36 说成了 27。",
    15, False, MID)

# ---------- 分隔线 ----------
rect(72,142,1136,1,LINE)

# ---------- 两个 Gap 卡 ----------
def gap_card(x, tag, title, body, arrow):
    w = 540
    rect(x, 168, w, 300, CARD)
    rect(x, 168, 4, 300, AMB)          # 左侧强调竖条
    # tag
    put(tb(x+26,188,300,18), tag, 10, True, LITE)
    # title
    put(tb(x+26,210,w-52,32), title, 19, True, INK)
    # body
    put(tb(x+26,252,w-52,120), body, 14, False, RGBColor(0x2E,0x3A,0x44), ls=1.45)
    # arrow
    put(tb(x+26,404,w-52,48), arrow, 14, True, AMB, ls=1.3)

gap_card(72, "GAP 1",
    "只看邻居，看不到“全场在说什么”",
    "现有 GAD 主要做局部聚合：一个节点只跟它直接相邻的比。\n可恶意 agent 会协同、会间接影响别人，只看一跳看不见。",
    "→ 所以要三层：自己 / 邻居 / 全场平均")

gap_card(668, "GAP 2",
    "假设异常是“关系怪”，实际是“话怪”",
    "它们假设异常体现在同质性低、连接罕见。\n被注入的 agent 连接完全正常，结构上零异常 —— 只是话变了。",
    "→ 所以异常信号只能从语义里造")

# ---------- 底部对照表 ----------
ty = 496
cw = [200, 468, 468]
rows = [
    ("", "GAD 原来的任务", "MAS 里的任务"),
    ("图的结构",   "一张大图，几万到上百万节点",   "每轮一张小图，4–10 个节点"),
    ("异常比例",   "通常 1–5%",                     "3 / 8 ≈ 37%（论文设定）"),
    ("节点“属性”", "预先算好的数值特征向量",       "一段自然语言，要现算成向量"),
]
# 表头上方的细线
rect(72, ty, 1136, 1, AMB)
y = ty + 10
for i,row in enumerate(rows):
    x = 72
    h = 34
    for j,cell in enumerate(row):
        if i==0:
            put(tb(x, y+6, cw[j]-16, 24), cell, 12, True, INK if j==2 else MID)
        else:
            col = INK if j>0 else MID
            put(tb(x, y+7, cw[j]-16, 24), cell, 13, j==2, col)
        x += cw[j]
    if i==0:
        rect(72, y+31, 1136, 1, LINE)
    y += h

# ---------- 页脚 ----------
put(tb(1080,682,128,20), "04 / 11", 11, False, LITE, align=PP_ALIGN.RIGHT)

prs.save("BlindGuard精读.pptx")
print("saved")
