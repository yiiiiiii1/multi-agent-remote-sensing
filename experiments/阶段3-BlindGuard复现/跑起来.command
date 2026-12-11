#!/bin/bash
# 双击这个文件就会打开终端开始跑。不用记命令。
# 第一次：会让你填 key；填完再双击一次。
cd "$(dirname "$0")" || exit 1

echo "== BlindGuard 最小链路 =="
echo

# 1. 找 python：优先用本目录的 venv
PY="python3"
if [ -x "./venv/bin/python" ] && ./venv/bin/python -c "import torch" >/dev/null 2>&1; then
  PY="./venv/bin/python"
  echo "用 venv"
else
  echo "用系统 python3（没检测到装好 torch 的 venv）"
fi
echo

# 2. 没有 .env 就生成一份并打开让你填
if [ ! -f .env ]; then
  cp .env.example .env
  echo "第一次跑，已经生成 .env，现在帮你打开。"
  echo "把 OPENAI_API_KEY 换成你的智谱 key，保存，然后重新双击本文件。"
  open -a TextEdit .env
  read -r -p "按回车关闭这个窗口…" _
  exit 0
fi

set -a; source .env; set +a

if [ -z "${OPENAI_API_KEY:-}" ] || [ "${OPENAI_API_KEY}" = "sk-你的硅基流动key" ]; then
  echo ".env 里的 OPENAI_API_KEY 还没填真 key。"
  open -a TextEdit .env
  exit 1
fi

echo "BASE_URL = ${BASE_URL:-（空）}"
echo "MODEL    = ${BG_MODEL:-（空）}"
echo

# 3. 依赖检查
if ! "$PY" -c "import openai" >/dev/null 2>&1; then
  echo "这个 python 里没有 openai 库。先让负责环境的那边装："
  echo "  $PY -m pip install openai"
  read -r -p "按回车关闭…" _
  exit 1
fi

# 4. 先探针：几条请求，看格式合不合格
echo "== 第 1 步：测 API（几条请求）=="
"$PY" check_api.py --n 4 || true
echo
read -r -p "看完上面结果，回车继续跑最小链路（要中断就按 Ctrl+C）… " _

# 5. 最小链路
echo "== 第 2 步：跑最小链路（约 220 次调用）=="
bash run_mini.sh

echo
echo "跑完了。结果在 BlindGuard/PI/result/mmlu/chain/"
read -r -p "按回车关闭窗口…" _
