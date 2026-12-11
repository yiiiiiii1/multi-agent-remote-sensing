# -*- coding: utf-8 -*-
"""P04 版式定义（逻辑坐标 1280x720）。PIL 预览与 PPTX 共用。"""

W, H = 1280, 720
INK   = (0x16,0x20,0x2A); MID = (0x5A,0x66,0x72); LITE = (0x8A,0x96,0xA0)
LINE  = (0xDD,0xE3,0xE6); CARD = (0xF2,0xF5,0xF6); AMB = (0xC2,0x41,0x0C)
BODY  = (0x2E,0x3A,0x44); WHITE = (0xFF,0xFF,0xFF)

PAGE_NO, TOTAL = 4, 11

LAYOUT = []
def T(x,y,w,text,size,bold=False,color=INK,ls=1.0,align="l"):
    LAYOUT.append(("text",dict(x=x,y=y,w=w,text=text,size=size,bold=bold,color=color,ls=ls,align=align)))
def R(x,y,w,h,fill):
    LAYOUT.append(("rect",dict(x=x,y=y,w=w,h=h,fill=fill)))

T(72, 50, 1000, "它们的假设，在 MAS 上不成立", 30, True, INK)
T(72, 98, 1136, "这三个基线原本是查微博水军、刷单号的 —— 靠“关系怪”抓人。MAS 里的攻击者关系一点不怪，只是把 36 说成了 27。", 15, False, MID)
R(72, 142, 1136, 1, LINE)

def gap(x, tag, title, paras, arrow, y=164, w=540, h=262):
    R(x, y, w, h, CARD)
    R(x, y, 4, h, AMB)
    T(x+26, y+18, 200, tag, 10, True, LITE)
    T(x+26, y+40, w-52, title, 19, True, INK)
    yy = y + 88
    for txt, sz, bold, col in paras:
        T(x+26, yy, w-52, txt, sz, bold, col, ls=1.5)
        yy += (txt.count("\n")+1) * sz * 1.5 + 6
    T(x+26, y+h-50, w-52, arrow, 14, True, AMB, ls=1.3)

gap(72,  "G A P  1",
    "只看邻居，看不到“全场在说什么”",
    [("现有 GAD 主要做局部聚合：一个节点只跟直接相邻的比。\n可恶意 agent 会借邻居传话、会协同，一跳之外看不出来。", 14, False, BODY),
     ("结构上不报错，不等于它说的是对的。", 13, False, MID)],
    "→ 所以要三层：自己 / 邻居 / 全场平均")

gap(668, "G A P  2",
    "假设异常是“关系怪”，实际是“话怪”",
    [("它们假设异常体现在同质性低、连接罕见。\n可被注入的 agent 连接完全正常 —— 结构零异常，只是话变了。", 14, False, BODY),
     ("实测 AUC：DOMINANT 47.1 / PREM 50.7 / TAM 55.1 —— 等于瞎猜。", 13, True, INK)],
    "→ 所以异常信号只能从语义里造")

TY = 470
COLS = [200, 468, 468]
ROWS = [
    ("",            "GAD 原来的任务",          "MAS 里的任务"),
    ("图的结构",     "一张大图，几万到上百万节点",  "每轮一张小图，4–10 个节点"),
    ("异常比例",     "通常 1–5%",                "3 / 8 ≈ 37%（论文设定）"),
    ("节点“属性”",   "预先算好的数值特征向量",     "一段自然语言，要现算成向量"),
]
R(72, TY, 1136, 1, AMB)
y = TY + 14
for i,row in enumerate(ROWS):
    x = 72
    for j,cell in enumerate(row):
        if i == 0:
            T(x, y, COLS[j]-16, cell, 12, True, INK if j==2 else MID)
        else:
            T(x, y, COLS[j]-16, cell, 13, j==2, MID if j==0 else INK)
        x += COLS[j]
    if i == 0:
        R(72, y+32, 1136, 1, LINE)
    y += 38

T(1060, 684, 148, f"{PAGE_NO:02d} / {TOTAL}", 11, False, LITE, align="r")
