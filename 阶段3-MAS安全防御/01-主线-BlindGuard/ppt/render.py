# -*- coding: utf-8 -*-
"""把 layout 渲染成 PNG 预览(PIL)。中文用 Hiragino Sans GB。"""
from PIL import Image, ImageDraw, ImageFont
import importlib, sys

REG = "/System/Library/Fonts/Hiragino Sans GB.ttc"
BOLD = "/System/Library/Fonts/Hiragino Sans GB.ttc"

def font(size, bold=False, scale=2):
    # Hiragino Sans GB.ttc: index 0 = W3, index 1 = W6
    return ImageFont.truetype(BOLD if bold else REG, int(size*scale), index=1 if bold else 0)

def wrap(draw, text, f, maxw):
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur); cur = ""; continue
        if draw.textlength(cur+ch, font=f) <= maxw:
            cur += ch
        else:
            lines.append(cur); cur = ch
    lines.append(cur)
    return lines

def render(mod, out, scale=2):
    W, H = mod.W*scale, mod.H*scale
    im = Image.new("RGB", (W,H), (255,255,255))
    d = ImageDraw.Draw(im)
    for kind, p in mod.LAYOUT:
        if kind == "rect":
            d.rectangle([p["x"]*scale, p["y"]*scale,
                         (p["x"]+p["w"])*scale, (p["y"]+p["h"])*scale],
                        fill=p["fill"])
        else:
            f = font(p["size"], p["bold"], scale)
            maxw = p["w"]*scale
            lines = wrap(d, p["text"], f, maxw)
            y = p["y"]*scale
            lh = p["size"]*p["ls"]*scale
            for ln in lines:
                x = p["x"]*scale
                if p.get("align") == "r":
                    x = (p["x"]+p["w"])*scale - d.textlength(ln, font=f)
                d.text((x, y), ln, font=f, fill=p["color"])
                y += lh
    im.save(out)
    return im.size

if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv)>1 else "layout_p04"
    mod = importlib.import_module(name)
    print(render(mod, name.replace("layout_","")+".png"))
