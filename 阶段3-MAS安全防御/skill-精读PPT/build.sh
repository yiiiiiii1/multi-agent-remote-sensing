#!/bin/bash
# 一条命令：质量门 → 导出 PPTX → 渲染预览 PNG
#
# 用法：
#   ./build.sh                      # 用当前目录当项目
#   ./build.sh ~/Documents/ppt-master/projects/xxx_20260101
#
# 前提：中文渲染需要先装字体（见 README）

set -euo pipefail

SKILL_DIR="${PPT_MASTER_SKILL:-$HOME/Documents/ppt-master/skills/ppt-master}"
PROJ="${1:-$(pwd)}"
TOTAL=$(ls "${PROJ}"/svg_output/*.svg 2>/dev/null | wc -l | tr -d ' ')

if [ "${TOTAL}" = "0" ]; then
  echo "✗ ${PROJ}/svg_output/ 里没有 SVG"
  exit 1
fi
echo "== 项目：${PROJ}（${TOTAL} 页）"

# 1) 质量门
echo "== 质量门"
python3 "${SKILL_DIR}/scripts/svg_quality_checker.py" "${PROJ}" \
  --quick-generate --canonical-authoring --stage final --json \
  | grep -E "Fully passed|With warnings|With errors|blocking:|\[ERROR\]" || true

REPORT="${PROJ}/validation/svg_quality_report.json"
if python3 - "${REPORT}" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
bad=[f for f in r.get("files",[]) if f.get("status")=="error" or f.get("blocking")]
sys.exit(0 if bad else 1)
PY
then
  echo "✗ 还有 blocking error，先修上面列出的。"
  exit 1
fi

# 2) 导出
echo "== 导出"
python3 "${SKILL_DIR}/scripts/svg_to_pptx.py" "${PROJ}" --quick-generate --no-notes
LATEST=$(ls -t "${PROJ}"/exports/*.pptx | head -1)
echo "✓ PPTX: ${LATEST}"

# 3) 渲染预览
echo "== 渲染预览"
TMP=$(mktemp -d)
cp "${LATEST}" "${TMP}/deck.pptx"
( cd "${TMP}" && soffice --headless --convert-to pdf --outdir . deck.pptx >/dev/null 2>&1 ) || {
  echo "⚠ soffice 转换失败，跳过预览（PPTX 本身已生成）"; exit 0; }

python3 - "${TMP}/deck.pdf" "${PROJ}/preview.png" "${TOTAL}" <<'PY'
import sys, pymupdf
from PIL import Image
pdf, out, total = sys.argv[1], sys.argv[2], int(sys.argv[3])
d = pymupdf.open(pdf)
imgs = []
for i in range(len(d)):
    p = f"{pdf}.{i}.png"; d[i].get_pixmap(dpi=100).save(p); imgs.append(Image.open(p))
w, h = imgs[0].size; tw, th = int(w*0.38), int(h*0.38)
cols = 3; rows = (len(imgs)+2)//3
sheet = Image.new("RGB", (cols*tw+24, rows*th+6*(rows+1)), (236,238,240))
for i, im in enumerate(imgs):
    r, c = divmod(i, cols)
    sheet.paste(im.resize((tw, th)), (6+c*(tw+6), 6+r*(th+6)))
sheet.save(out)
print(f"✓ 预览: {out}（{len(d)} 页，预期 {total}）")
PY
rm -rf "${TMP}"
