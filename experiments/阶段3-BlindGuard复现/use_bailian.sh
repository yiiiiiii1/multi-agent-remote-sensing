#!/bin/bash
# 一键切到阿里云百炼
# 用法: ./use_bailian.sh sk-你的key [模型名]
#   例: ./use_bailian.sh sk-abc123
#       ./use_bailian.sh sk-abc123 qwen4-35b-a3b

set -e
KEY="${1:-}"
MODEL="${2:-qwen4-max}"

if [ -z "$KEY" ]; then
  echo "用法: ./use_bailian.sh sk-你的百炼key [模型名]"
  echo "  默认模型: qwen4-max（也可用 qwen4-35b-a3b）"
  exit 1
fi

cd "$(dirname "$0")"

# 备份现有的智谱配置
[ -f .env ] && [ ! -f .env.zhipu ] && cp .env .env.zhipu && echo "已备份原配置到 .env.zhipu"

cat > .env <<EOF
# 阿里云百炼（DashScope OpenAI 兼容模式）
OPENAI_API_KEY=$KEY
BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
BG_MODEL=$MODEL
HF_ENDPOINT=https://hf-mirror.com
EOF
chmod 600 .env

echo "✓ 已切换"
echo "  模型: $MODEL"
echo "  地址: https://dashscope.aliyuncs.com/compatible-mode/v1"
echo
echo "下一步 —— 先测一个样本："
echo "  cd $(pwd) && set -a && source .env && set +a"
echo "  cd BlindGuard/PI && ../../venv/bin/python gen_graph.py --dataset mmlu --phase test \\"
echo "    --num_nodes 3 --num_attackers 1 --num_dialogue_turns 1 --num_graphs 1 --samples 1 --model_type \"\$BG_MODEL\""
