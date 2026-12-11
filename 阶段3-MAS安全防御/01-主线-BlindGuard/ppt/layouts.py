# -*- coding: utf-8 -*-
"""BlindGuard 精读 · 11 页（1280x720）。最小字号 14，一页一件事。"""
W, H = 1280, 720
INK  = (0x16,0x20,0x2A); MID = (0x5A,0x66,0x72); LITE = (0x8A,0x96,0xA0)
LINE = (0xDD,0xE3,0xE6); CARD = (0xF2,0xF5,0xF6); CARD2 = (0xFA,0xFB,0xFB)
AMB  = (0xC2,0x41,0x0C); BODY = (0x2E,0x3A,0x44); WHITE = (0xFF,0xFF,0xFF)
TEAL = (0x0E,0x8A,0x7D); WARM = (0xFD,0xF0,0xE8)

class Page:
    def __init__(self, no): self.no, self.items = no, []
    def T(self,x,y,w,text,size,bold=False,color=INK,ls=1.0,align="l"):
        self.items.append(("text",dict(x=x,y=y,w=w,text=text,size=size,bold=bold,color=color,ls=ls,align=align)))
    def R(self,x,y,w,h,fill):
        self.items.append(("rect",dict(x=x,y=y,w=w,h=h,fill=fill)))

def head(p, title, sub=None):
    p.T(72,54,1140,title,30,True,INK)
    if sub: p.T(72,104,1140,sub,17,False,MID)
    p.R(72,150,1136,1,LINE)
def foot(p,total=11): p.T(1056,684,152,f"{p.no:02d} / {total}",14,False,LITE,align="r")

# P01
def p01():
    p=Page(1)
    p.T(72,200,900,"ACL 2026 · Long Papers · pp. 39215-39234",15,False,LITE)
    p.T(72,232,1150,"BlindGuard: Safeguarding LLM-based",36,True,INK)
    p.T(72,282,1150,"Multi-Agent Systems under Unknown Attacks",36,True,INK)
    p.R(72,364,64,3,AMB)
    p.T(72,388,1150,"不给坏人样本，也能认出坏人。",22,False,MID)
    p.T(72,470,1150,"Rui Miao, Yixin Liu, Yili Wang, Xu Shen, Yue Tan, Yiwei Dai, Shirui Pan, Xin Wang",15,False,BODY)
    p.T(72,500,1150,"吉林大学人工智能学院　·　Griffith University",15,False,LITE)
    foot(p); return p

# P02
def p02():
    p=Page(2)
    head(p,"这篇在回答什么")
    p.R(72,176,1136,80,CARD); p.R(72,176,4,80,AMB)
    p.T(104,202,1080,"完全拿不到攻击标注，还能认出 MAS 里的恶意 agent 吗？",23,True,INK)
    blocks=[("01","打什么","P03"),("02","补什么","P04"),
            ("03","方法 A / B / C","P05-07"),("04","Key advantages","P08")]
    for i,(no,name,pg) in enumerate(blocks):
        bx=72+i*(266+24)
        p.R(bx,290,266,150,CARD); p.R(bx,290,266,3,AMB if i<3 else TEAL)
        p.T(bx+22,312,200,no,16,True,LITE)
        p.T(bx+22,344,222,name,21,True,INK)
        p.T(bx+22,398,222,pg,16,True,AMB if i<3 else TEAL)
    p.R(72,474,1136,76,CARD); p.R(72,474,4,76,AMB)
    p.T(104,492,300,"证据与边界",17,True,INK)
    p.T(104,520,980,"P09 防得住吗　·　P10 灵不灵　·　P11 哪里不成立",15,False,MID)
    p.T(72,584,1136,"从「见过攻击才防得住」改成「只见过正常，就知道什么叫不正常」。",22,True,AMB)
    foot(p); return p

# P03
def p03():
    p=Page(3)
    head(p,"几个人的嘴，能把整场的答案带偏")
    for i,(tag,desc) in enumerate([("① 注入","一个 agent 被拿下"),
                                   ("② 传话","邻居跟着偏"),
                                   ("③ 带偏","集体答案改口")]):
        bx=72+i*(340+58)
        p.R(bx,178,340,130,CARD)
        p.T(bx+26,202,290,tag,24,True,AMB)
        p.T(bx+26,250,290,desc,16,False,BODY)
        if i<2: p.T(bx+346,224,50,"→",24,True,LITE)
    p.T(72,346,540,"三种注入手段",15,True,LITE)
    for i,(a,b) in enumerate([("改 prompt","Prompt Injection"),
                              ("投毒记忆","Memory Poisoning"),
                              ("滥用工具","Tool Exploitation")]):
        bx=72+i*(340+58)
        p.R(bx,374,340,96,CARD2)
        p.T(bx+24,394,290,a,22,True,INK)
        p.T(bx+24,428,290,b,15,False,MID)
    p.R(72,548,1136,1,AMB)
    p.T(72,568,1136,"被攻陷的 agent，连接完全正常 —— 只有话变了。",24,True,AMB)
    foot(p); return p

# P04
def p04():
    p=Page(4)
    head(p,"它们的假设，在 MAS 上不成立",
         "这三个基线原本是查微博水军、刷单号的 —— 靠「关系怪」抓人。")
    def gap(x,tag,title,body,arrow):
        p.R(x,172,540,238,CARD); p.R(x,172,4,238,AMB)
        p.T(x+28,194,200,tag,15,True,LITE)
        p.T(x+28,222,484,title,21,True,INK)
        p.T(x+28,268,484,body,15,False,BODY,ls=1.7)
        p.T(x+28,368,484,arrow,15,True,AMB)
    gap(72,"GAP 1","只看邻居，看不到全场",
        "恶意 agent 会借邻居传话，\n一跳之外看不出来。","→ 所以要三层")
    gap(668,"GAP 2","假设异常是“关系怪”",
        "被注入的 agent 连接全正常，\n结构零异常，只是话变了。","→ 所以只能从语义里造")
    TY=444; COLS=[220,458,458]
    ROWS=[("","GAD 原来","MAS 现在"),
          ("图","一张大图，几万节点","每轮一张小图"),
          ("异常比例","1-5%","3 / 8 约 37%"),
          ("节点属性","现成的数值向量","一段自然语言")]
    p.R(72,TY,1136,1,AMB)
    y=TY+18
    for i,row in enumerate(ROWS):
        x=72
        for j,c in enumerate(row):
            if i==0: p.T(x,y,COLS[j]-20,c,15,True,INK if j==2 else MID)
            else:    p.T(x,y,COLS[j]-20,c,16,j==2,MID if j==0 else INK)
            x+=COLS[j]
        if i==0: p.R(72,y+34,1136,1,LINE)
        y+=44
    foot(p); return p

# P05
def p05():
    p=Page(5)
    head(p,"一句话，变成一根坐标")
    steps=[("回复文本","agent 说了什么"),("SBERT","压成 768 维"),("三路拼接","无参数"),("MLP","唯一要训的"),("表征 z","交给下一步")]
    w,gap=211,20
    for i,(name,desc) in enumerate(steps):
        bx=72+i*(w+gap)
        p.R(bx,186,w,140,CARD)
        p.R(bx,186,w,3,TEAL if i in (1,3) else LITE)
        p.T(bx+18,212,w-36,name,17,True,INK)
        p.T(bx+18,252,w-36,desc,15,False,MID)
        if i<4: p.T(bx+w+1,224,18,"→",20,True,LITE)
    trips=[("① 自己","我说的话"),("② 邻居","周围在说什么"),("③ 全场","大环境基准线")]
    for i,(sym,mean) in enumerate(trips):
        bx=72+i*384
        p.R(bx,390,352,128,CARD2)
        p.T(bx+22,414,300,sym,28,True,AMB)
        p.T(bx+22,462,300,mean,17,False,BODY)
    p.R(72,548,1136,1,AMB)
    p.T(72,568,1136,"全局项不是聚合，是基准线。",24,True,AMB)
    foot(p); return p

# P06
def p06():
    p=Page(6)
    head(p,"没有坏人样本，就自己造")
    p.R(72,178,540,86,CARD)
    p.T(96,200,494,"x' = x + α·||x||·ε/||ε||",22,True,INK)
    p.T(96,238,494,"往正常向量上加随机噪声，就当它是坏人",15,False,MID)
    p.R(668,178,540,86,CARD)
    p.T(692,200,494,"同类靠近，异类推远",22,True,INK)
    p.T(692,238,494,"监督对比学习，标签是自己盖的",15,False,MID)
    p.T(72,304,540,"造出来偏多少",15,True,LITE)
    p.T(72,334,540,"α = 0.8 → 偏 39° → 余弦 0.78",26,True,AMB)
    p.T(668,304,540,"为什么不用二分类",15,True,LITE)
    p.T(668,334,540,"余弦不吃长度，逼它学方向",20,True,INK)
    p.T(72,436,1136,"训练时喂的是假坏人，部署时来的是真坏人 —— 两头只靠“偏离”这个抽象连着。",20,False,MID)
    p.R(72,548,1136,1,AMB)
    p.T(72,568,1136,"它只教过「偏 39° 算坏」。真实攻击偏 5°，落在正常簇里面。",24,True,AMB)
    foot(p); return p

# P07
def p07():
    p=Page(7)
    head(p,"算他跟大伙多不像，取前 K 个")
    p.R(72,178,540,92,CARD)
    p.T(96,198,494,"s = -(1/N) Σ sim(z_i, z_j)",22,True,INK)
    p.T(96,238,494,"跟全场平均相似度，取负",15,False,MID)
    p.T(72,308,540,"跟大伙不像 → 分数高",19,False,BODY)
    p.T(72,348,540,"必须是人数已知：K = 3",19,True,AMB)
    p.T(72,404,540,"分数是相对的：换个系统、换个 N 就不可比。",16,False,MID)
    p.T(668,178,540,"剪之前",15,True,LITE)
    p.R(668,200,540,84,CARD)
    p.T(696,222,484,"D → A　　B → C",20,False,INK)
    p.T(696,254,484,"D 的回复进 A 的上下文",15,False,MID)
    p.T(668,304,540,"剪之后",15,True,LITE)
    p.R(668,326,540,84,CARD)
    p.T(696,348,484,"D × A　　B → C",20,False,INK)
    p.T(696,380,484,"D 还活着，没人再听它",15,False,MID)
    p.T(668,432,540,"t 轮跑完才检测，t+1 轮生效",17,True,INK)
    p.R(72,548,1136,1,AMB)
    p.T(72,568,1136,"能拦下一轮，拦不住这一轮已经发生的。",24,True,AMB)
    foot(p); return p

# P08
def p08():
    p=Page(8)
    head(p,"价值不在更准，在换攻击不用重训")
    def adv(x,no,title,num,note,accent):
        p.R(x,180,540,290,CARD); p.R(x,180,4,290,accent)
        p.T(x+30,204,200,no,15,True,LITE)
        p.T(x+30,232,480,title,21,True,INK)
        p.T(x+30,296,480,num,32,True,accent)
        p.T(x+30,352,480,note,16,False,BODY,ls=1.5)
    adv(72,"ADVANTAGE 1","换攻击不掉点","100 → 59.6","监督方法 AUC 从满分掉到接近瞎猜，它基本不动",AMB)
    adv(668,"ADVANTAGE 2","检测端不吃算力","512 维","全部可训练参数就一个隐藏维 512 的 MLP",TEAL)
    p.R(72,548,1136,1,AMB)
    p.T(72,568,1136,"不用为了换一种攻击，重新标数据、重新训。",24,True,AMB)
    foot(p); return p

# P09
def p09():
    p=Page(9)
    head(p,"满分检测，也只砍掉一半")
    p.T(72,198,540,"无防御 ASR 42.33，AUC = 100 时仍有 19.33",17,False,BODY)
    p.T(72,240,540,"46%",64,True,AMB)
    p.T(72,330,540,"连一个不漏地抓对了，也有一半攻击成功",17,False,MID)
    rows=[("方法","AUC","ASR@3"),("无防御","—","42.33"),("DOMINANT","47.11","30.33"),
          ("BlindGuard","80.00","23.67"),("G-Safeguard","100.00","19.33")]
    y=198
    for i,(a,b,c) in enumerate(rows):
        hl=a.startswith("BlindGuard")
        if hl: p.R(700,y-6,508,36,WARM)
        if i==0: p.R(700,y+26,508,1,AMB)
        p.T(712,y,236,a,16,i==0 or hl,INK if (i==0 or hl) else MID)
        p.T(960,y,110,b,16,i==0 or hl,INK if (i==0 or hl) else BODY)
        p.T(1080,y,120,c,16,i==0 or hl,INK if (i==0 or hl) else BODY)
        y+=40
    p.T(700,404,508,"G-Safeguard 用了真实标签，是上界",15,False,MID)
    p.R(72,548,1136,1,AMB)
    p.T(72,568,1136,"这是 detect-then-prune 这个范式的天花板，不是检测器不够好。",24,True,AMB)
    foot(p); return p

# P10
def p10():
    p=Page(10)
    head(p,"三路都有用，但都顶在天花板上")
    p.T(72,176,540,"训练 vs 不训练（Table 9）",15,True,LITE)
    rows=[("拓扑","ΔAUC"),("Chain","+12.4"),("Star","+19.6"),("Tree","+7.1"),("Random","-2.7")]
    y=224
    for i,(a,b) in enumerate(rows):
        if i==0: p.R(72,y+26,500,1,LINE)
        col = AMB if (b and b.startswith("-")) else INK
        p.T(84,y,200,a,16,i==0,MID if i==0 else INK)
        p.T(300,y,200,b,16,True,col)
        y+=40
    p.T(72,438,540,"稠密拓扑上不训练反而更好",16,False,AMB)
    p.T(668,176,540,"无攻击时准确率（Table 10）",15,True,LITE)
    rows2=[("拓扑","无防御","BlindGuard"),("Chain","90.0","90.0"),("Star","90.0","90.0"),
           ("Tree","90.0","90.0"),("Random","90.0","88.3")]
    y=224
    for i,(a,b,c) in enumerate(rows2):
        if i==0: p.R(668,y+26,540,1,LINE)
        p.T(680,y,190,a,16,i==0,MID if i==0 else INK)
        p.T(880,y,180,b,16,i==0,BODY)
        p.T(1080,y,120,c,16,i==0,INK)
        y+=40
    p.T(668,438,540,"MA 那一块全是 100.0，没有区分度",16,False,AMB)
    p.R(72,548,1136,1,AMB)
    p.T(72,568,1136,"结论成立，但精确度只到「测不出差异」这一级。",24,True,AMB)
    foot(p); return p

# P11
def p11():
    p=Page(11)
    head(p,"它防的是“偏得很大”的攻击")
    p.T(72,176,540,"论文自己写的",15,True,LITE)
    for i,(a,b) in enumerate([("只做了模拟环境",""),("只能事后补救","")]):
        y=206+i*70
        p.R(72,y,540,58,CARD2)
        p.T(96,y+16,490,a,19,True,INK)
    p.T(668,176,540,"读完能补的",15,True,LITE)
    items=["只能抓大幅偏离","没有时间维","协同攻击互相掩护",
           "误杀 hub 代价不对称","洗不掉记忆污染","必须知道坏人有几个"]
    for i,name in enumerate(items):
        x=668+(i%2)*280
        y=212+(i//2)*76
        p.R(x,y,260,60,CARD2)
        p.T(x+18,y+18,230,name,16,True,INK)
    p.R(72,548,1136,1,AMB)
    p.T(72,568,1136,"前提：手里得有一批干净的、没被污染的正常交互数据。",24,True,AMB)
    foot(p); return p

PAGES=[p01,p02,p03,p04,p05,p06,p07,p08,p09,p10,p11]
