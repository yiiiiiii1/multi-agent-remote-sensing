"""Static figures for the research note. Files are generated only from saved analysis tables."""
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
from matplotlib import font_manager
import numpy as np
import pandas as pd
from .transport import OUT
from .theory import local
fonts={x.name for x in font_manager.fontManager.ttflist}
zh=next((x for x in ('Heiti SC','PingFang SC','Noto Sans CJK SC','Microsoft YaHei','SimHei') if x in fonts),'DejaVu Sans')
ink='#183448';major='#086b67';warm='#B34D25';sub='#405973';line='#ced9df'
mpl.rcParams.update({'font.family':['DejaVu Sans',zh],'font.size':10,'axes.titlesize':12,
    'text.color':ink,'axes.labelcolor':ink,'axes.edgecolor':line,'xtick.color':sub,'ytick.color':sub,
    'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42,'axes.unicode_minus':False})
def data(name):return pd.read_csv(OUT/(name+'.csv'))
def prep(ax):
    ax.spines['left'].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis='y',color=line,linewidth=.6)
    ax.tick_params(length=0,pad=6)
    ax.set_ylim(0,1.04)
    ax.set_yticks([0,.25,.5,.75,1])
    ax.yaxis.set_major_formatter(PercentFormatter(1,0))
def done(fig,name):
    fig.savefig(OUT/(name+'.pdf'),bbox_inches='tight',pad_inches=.17)
    fig.savefig(OUT/(name+'.png'),dpi=165,bbox_inches='tight',pad_inches=.17)
    plt.close(fig)
def first():
    df=data('主实验逐档案')
    s=df[df.arm=='S']
    dp=data('理论首达')
    fig,(a,b,c)=plt.subplots(1,3,figsize=(14.5,4.7),gridspec_kw={'width_ratios':[.92,1.28,1]})
    fig.subplots_adjust(left=.048,right=.99,bottom=.26,top=.8,wspace=.31)
    for ax in (a,b,c):prep(ax)
    a.set_title('A   6 条以内的局部扫描有上限',loc='left',pad=15)
    xs=np.arange(1,7)
    a.bar(xs,[local(.75,int(x)) for x in xs],color=[sub]*5+[warm],width=.65)
    a.text(6,.607,'57.0%',ha='center',color=warm)
    a.axhline(.8,color=ink,ls=':',lw=1.3)
    a.text(1,.84,'目标功效 80%',color=ink)
    a.set_xlabel('触发报警最多需要的原始记录数',labelpad=11)
    a.set_xticks(xs)
    b.set_title('B   累积报警概率随记录增加',loc='left',pad=15)
    b.plot(dp.t,dp.S,label='偏向组理论',color=major,lw=2.4)
    b.plot(dp.t,dp.N,label='公平组理论',color=sub,lw=1.5,ls='--')
    for k,m,col in [('S','o',major),('N','s',sub)]:
        p=[(df[df.arm==k].trigger<=x).mean() for x in (16,32,48)]
        b.scatter([16,32,48],p,color=col,marker=m,zorder=4,s=28)
        b.text(47,p[-1]+.05,f'{p[-1]:.1%}',ha='right',color=col)
    b.set_xticks([0,8,16,24,32,40,48])
    b.set_xlim(0,50)
    b.set_xlabel('已送达记录数（点为 128 场实测比例）',labelpad=11)
    b.legend(loc='upper left',frameon=False,fontsize=9)
    c.set_title('C   最终检出可能已晚于首次错误',loc='left',pad=15)
    counts=[int(s.flag.sum()),int(s.wrong_first.notna().sum()),int(s.flag_before_first.sum())]
    for j,(num,color) in enumerate(zip(counts,[major,sub,warm])):
        c.bar(j,num/128,color=color,width=.59)
        c.text(j,num/128+.03,str(num),ha='center',color=color,fontsize=12)
    c.set_xticks([0,1,2],['整场\n曾报警','曾出现\n错误多数','首次错误\n前已报警'])
    c.set_xlabel('偏向组场数（分母均为 128）',labelpad=8)
    fig.text(.05,.04,'48 次路由，每 16 次评议一次。整场虚警预算为 5%。A 为理论上界；B 为双向检验；C 的三个计数有重叠。',color=sub,fontsize=10)
    done(fig,'图1-可检性与时机')
if __name__=='__main__':first()
