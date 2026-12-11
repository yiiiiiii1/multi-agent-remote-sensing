# -*- coding: utf-8 -*-
"""把 layout 渲染成 PPTX。与 render.py 共用同一套坐标。"""
import importlib, sys
from pptx import Presentation
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE

PX = 9525
def E(px): return Emu(int(px * PX))
def C(rgb): return RGBColor(*rgb)

FONT = "Hiragino Sans GB"

def build(mod, out):
    prs = Presentation()
    prs.slide_width, prs.slide_height = E(mod.W), E(mod.H)
    s = prs.slides.add_slide(prs.slide_layouts[6])

    for kind, p in mod.LAYOUT:
        if kind == "rect":
            sp = s.shapes.add_shape(MSO_SHAPE.RECTANGLE,
                                    E(p["x"]), E(p["y"]), E(p["w"]), E(p["h"]))
            sp.fill.solid(); sp.fill.fore_color.rgb = C(p["fill"])
            sp.line.fill.background(); sp.shadow.inherit = False
        else:
            box = s.shapes.add_textbox(E(p["x"]), E(p["y"]), E(p["w"]), E(400))
            tf = box.text_frame
            tf.word_wrap = True
            tf.margin_left = tf.margin_right = 0
            tf.margin_top = tf.margin_bottom = 0
            for i, seg in enumerate(p["text"].split("\n")):
                par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                par.line_spacing = p["ls"]
                par.space_before = Pt(0); par.space_after = Pt(0)
                par.alignment = PP_ALIGN.RIGHT if p["align"] == "r" else PP_ALIGN.LEFT
                r = par.add_run(); r.text = seg
                f = r.font
                f.name = FONT; f.size = Pt(p["size"] * 0.75)
                f.bold = p["bold"]; f.color.rgb = C(p["color"])
    prs.save(out)

if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "layout_p04"
    mod = importlib.import_module(name)
    build(mod, "BlindGuard精读.pptx")
    # 回读校验
    chk = Presentation("BlindGuard精读.pptx")
    print("slides:", len(chk.slides), "shapes:", len(chk.slides[0].shapes))
