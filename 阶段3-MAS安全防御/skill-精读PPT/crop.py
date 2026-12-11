#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
裁论文里的图 / 表 / 公式，600dpi，自动去掉白边。

用法一 —— 按锚点定位（推荐，公式和表格都这样裁）：
  python3 crop.py paper.pdf --page 6 --anchor "(7)" --out eq7.png
  python3 crop.py paper.pdf --page 17 --anchor "Table 9:" --out tbl9.png --above 110

用法二 —— 给死坐标（知道准确框的时候）：
  python3 crop.py paper.pdf --page 1 --box 308 194 532 358 --out fig1.png

选项：
  --page    PDF 页码，从 1 开始（不是论文印刷页码）
  --anchor  用来定位的文字，比如公式编号 "(7)"、表图注 "Table 9:"
  --above   锚点上方多少 pt 是要裁的表（表在图注上方时用）
  --box     x0 y0 x1 y1，直接给坐标时用，优先于 anchor
  --dpi     默认 600（公式和表格），示意图 400 够
  --pad     锚点模式的上下余量，默认 12pt（公式编号的基线上下）
  --x       只裁某一竖栏：--x 72 516（左栏）或 --x 300 545（右栏）
  --list    不裁，只打印所有能找到的锚点位置，用来挑坐标
"""
import argparse, os, sys

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--page", type=int)
    ap.add_argument("--anchor")
    ap.add_argument("--above", type=float, default=None)
    ap.add_argument("--box", nargs=4, type=float)
    ap.add_argument("--dpi", type=int, default=600)
    ap.add_argument("--pad", type=float, default=12)
    ap.add_argument("--x", nargs=2, type=float)
    ap.add_argument("--out")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()

    try:
        import pymupdf
    except ImportError:
        sys.exit("需要 pymupdf：pip install pymupdf")
    from PIL import Image, ImageChops

    d = pymupdf.open(a.pdf)

    if a.list:
        for i, p in enumerate(d):
            print(f"--- page {i+1}")
            for b in p.get_text("blocks"):
                t = b[4].strip().replace("\n", " ")[:50]
                if t:
                    print(f"  ({b[0]:.0f},{b[1]:.0f})-({b[2]:.0f},{b[3]:.0f})  {t}")
        return

    if not a.page or not a.out:
        sys.exit("至少要给 --page 和 --out")

    page = d[a.page - 1]

    # 1) 定裁剪框
    if a.box:
        rect = pymupdf.Rect(*a.box)
    elif a.anchor:
        hits = page.search_for(a.anchor)
        if not hits:
            sys.exit(f"找不到锚点 {a.anchor!r}。先跑 --list 看看这页有哪些文字块。")
        r = hits[0]
        if a.above:
            # 表在图注上方
            top = r.y0 - a.above
            rect = pymupdf.Rect(a.x[0] if a.x else r.x0 - 6, top,
                                a.x[1] if a.x else r.x1 + 6, r.y0 - 2)
        else:
            # 公式：编号基线上下留余量
            x0 = a.x[0] if a.x else r.x0 - 240
            x1 = a.x[1] if a.x else r.x1 + 6
            rect = pymupdf.Rect(x0, r.y0 - a.pad, x1, r.y1 + a.pad * 0.5)
    else:
        sys.exit("要么给 --box，要么给 --anchor")

    # 2) 渲染
    z = a.dpi / 72
    pix = page.get_pixmap(matrix=pymupdf.Matrix(z, z), clip=rect)
    tmp = a.out + ".tmp.png"
    pix.save(tmp)

    # 3) 去白边
    im = Image.open(tmp).convert("RGB")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    diff = ImageChops.difference(im, bg).convert("L").point(lambda v: 255 if v > 8 else 0)
    bb = diff.getbbox()
    if bb:
        im = im.crop(bb)
    im.save(a.out)
    os.remove(tmp)
    print(f"{a.out}  {im.size[0]}x{im.size[1]}  （原框 {rect.width:.0f}x{rect.height:.0f}pt）")
    print("⚠ 打开看一眼：顶部有没有混进正文、底部有没有切掉编号或最后一行。")

if __name__ == "__main__":
    main()
