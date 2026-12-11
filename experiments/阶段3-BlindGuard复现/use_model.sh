#!/usr/bin/env bash
# 把 BlindGuard 脚本里写死的 gpt-4o-mini 换成 .env 里的 BG_MODEL。
# 用法：
#   cd experiments/阶段3-BlindGuard复现
#   set -a; source .env; set +a
#   bash use_model.sh              # 预览要改哪些行
#   bash use_model.sh --apply      # 真改（先 git stash 或备份）
set -euo pipefail

MODEL="${BG_MODEL:?先在 .env 里设 BG_MODEL}"
ROOT="$(cd "$(dirname "$0")" && pwd)/BlindGuard"
FILES=$(grep -rl "gpt-4o-mini" "$ROOT" --include="*.py" --include="*.sh" || true)

echo "目标模型：$MODEL"
echo "命中文件："
echo "$FILES" | sed "s|$ROOT/||"
echo

if [[ "${1:-}" != "--apply" ]]; then
  echo "预览（未改）。加 --apply 执行替换。"
  echo "gpt-4o-mini 出现次数：$(grep -ro 'gpt-4o-mini' "$ROOT" --include='*.py' --include='*.sh' | wc -l | tr -d ' ')"
  exit 0
fi

while IFS= read -r f; do
  [[ -z "$f" ]] && continue
  perl -pi -e "s/gpt-4o-mini/\Q$MODEL\E/g" "$f"
  echo "改：${f#$ROOT/}"
done <<< "$FILES"

echo "完成。检查一下：grep -rn '$MODEL' \"$ROOT/PI/scripts\" | head"
