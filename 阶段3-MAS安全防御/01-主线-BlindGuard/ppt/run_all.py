# -*- coding: utf-8 -*-
import importlib, sys
from pptx import Presentation
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE
from PIL import Image, ImageDraw, ImageFont
import layouts

PX=9525; SCALE=2
def E(px): return Emu(int(px*PX))
def C(rgb): return RGBColor(*rgb)
FONT="Hiragino Sans GB"

reg=ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc",10,index=0)
def font(size,bold=False):
    return ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc",int(size*SCALE),index=1 if bold else 0)
def wrap(d,text,f,maxw):
    out=[]; cur=""
    for ch in text:
        if ch=="\n": out.append(cur); cur=""; continue
        if d.textlength(cur+ch,font=f)<=maxw: cur+=ch
        else: out.append(cur); cur=ch
    out.append(cur); return out

prs=Presentation()
prs.slide_width=E(layouts.W); prs.slide_height=E(layouts.H)
for fn in layouts.PAGES:
    p=fn()
    # PNG
    im=Image.new("RGB",(layouts.W*SCALE,layouts.H*SCALE),(255,255,255))
    d=ImageDraw.Draw(im)
    for kind,it in p.items:
        if kind=="rect":
            d.rectangle([it["x"]*SCALE,it["y"]*SCALE,(it["x"]+it["w"])*SCALE,(it["y"]+it["h"])*SCALE],fill=it["fill"])
        else:
            f=font(it["size"],it["bold"]); lines=wrap(d,it["text"],f,it["w"]*SCALE)
            y=it["y"]*SCALE; lh=it["size"]*it["ls"]*SCALE
            for ln in lines:
                x=it["x"]*SCALE
                if it["align"]=="r": x=(it["x"]+it["w"])*SCALE-d.textlength(ln,font=f)
                d.text((x,y),ln,font=f,fill=it["color"]); y+=lh
    im.save(f"p{p.no:02d}.png")
    # PPTX
    s=prs.slides.add_slide(prs.slide_layouts[6])
    for kind,it in p.items:
        if kind=="rect":
            sp=s.shapes.add_shape(MSO_SHAPE.RECTANGLE,E(it["x"]),E(it["y"]),E(it["w"]),E(it["h"]))
            sp.fill.solid(); sp.fill.fore_color.rgb=C(it["fill"])
            sp.line.fill.background(); sp.shadow.inherit=False
        else:
            box=s.shapes.add_textbox(E(it["x"]),E(it["y"]),E(it["w"]),E(it["size"]*it["ls"]*(it["text"].count("\n")+3)))
            tf=box.text_frame; tf.word_wrap=True
            tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
            for i,seg in enumerate(it["text"].split("\n")):
                par=tf.paragraphs[0] if i==0 else tf.add_paragraph()
                par.line_spacing=it["ls"]; par.space_before=Pt(0); par.space_after=Pt(0)
                par.alignment=PP_ALIGN.RIGHT if it["align"]=="r" else PP_ALIGN.LEFT
                r=par.add_run(); r.text=seg
                r.font.name=FONT; r.font.size=Pt(it["size"]*0.75)
                r.font.bold=it["bold"]; r.font.color.rgb=C(it["color"])
prs.save("BlindGuard精读.pptx")
print("slides", len(prs.slides._sldIdLst))
