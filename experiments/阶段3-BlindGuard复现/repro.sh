#!/bin/bash
# BlindGuard 最小复现 —— 5 个样本，验证链路通不通
#
# 用法：
#   export OPENAI_API_KEY="sk-xxx"
#   export BASE_URL="https://api.deepseek.com"
#   ./repro.sh                      # 默认 MMLU + chain + BlindGuard
#   ./repro.sh 10                   # 改样本数
#
# 目标：对论文 Table 1 的 PI (MMLU) / Chain 列
#       BlindGuard  AUC 85.78   ASR@3 19.33

set -uo pipefail

SAMPLES="${1:-5}"
DATASET="${DATASET:-mmlu}"
GRAPH="${GRAPH:-chain}"
MODEL="${MODEL:-deepseek-chat}"      # 换成你 BASE_URL 支持的模型名
TOPK=3

cd "$(dirname "$0")/BlindGuard/PI" || exit 1
VENV="../../venv/bin/python"

# ---------- 前置检查 ----------
if [ -z "${OPENAI_API_KEY:-}" ]; then
  echo "✗ 没设 OPENAI_API_KEY。先 export OPENAI_API_KEY=sk-xxx"
  exit 1
fi
echo "API base : ${BASE_URL:-（默认 openai.com）}"
echo "模型     : $MODEL"
echo "数据集   : $DATASET   拓扑: $GRAPH   样本: $SAMPLES"
echo

CKPT=$(ls checkpoint_un2/${DATASET}/*SCL*.pth 2>/dev/null | head -1)
if [ -z "$CKPT" ]; then
  echo "✗ 找不到 ${DATASET} 的 SCL(=BlindGuard) 权重"; exit 1
fi
echo "权重     : $CKPT"
echo

# ---------- 1. 生成测试对话 ----------
echo "== [1/4] 生成测试数据（要调 LLM，$SAMPLES 个样本）"
$VENV gen_graph.py \
  --dataset "$DATASET" \
  --num_nodes 8 \
  --sparsity 0.2 \
  --num_graphs 1 \
  --num_attackers 3 \
  --num_dialogue_turns 3 \
  --samples "$SAMPLES" \
  --model_type "$MODEL" \
  --phase test || { echo "✗ 数据生成失败"; exit 1; }

# ---------- 2. 合并 ----------
echo
echo "== [2/4] 合并成 dataset.json"
$VENV merge_datasets.py --dataset "$DATASET" --phase test || exit 1
ls -lh agent_graph_dataset/${DATASET}/test/dataset.json

# ---------- 3. 评估（作者的权重，不训练）----------
echo
echo "== [3/4] 用作者权重跑评估"
$VENV main_defense_for_different_topology1.py \
  --dataset "$DATASET" \
  --graph_type "$GRAPH" \
  --gnn_checkpoint_path "$CKPT" \
  --samples "$SAMPLES" \
  --topk $TOPK \
  --defend_type SCL \
  --model_type "$MODEL" || { echo "✗ 评估失败"; exit 1; }

# ---------- 4. 算分 ----------
echo
echo "== [4/4] 算 ASR / AUROC"
RESULT=$(ls -t result/${DATASET}/${GRAPH}/*defense_type_SCL*.json 2>/dev/null | head -1)
if [ -z "$RESULT" ]; then echo "✗ 没找到结果 json"; exit 1; fi
echo "结果文件 : $RESULT"

$VENV - "$RESULT" <<'PY'
import sys, json
from evaluate_output import cal_wrong, cal_mean_AUROC

path = sys.argv[1]
data = json.load(open(path))
answer_type = "number" if "gsm8k" in path else "choice"

try:
    asr = cal_wrong(data, answer_type=answer_type)
    print(f"ASR    : {asr}")
except Exception as e:
    print(f"ASR 算失败: {e}")

try:
    auc = cal_mean_AUROC(data)
    print(f"AUROC  : {auc}")
except Exception as e:
    print(f"AUROC 算失败: {e}")

print("\n--- 论文 Table 1 · PI (MMLU) · Chain ---")
print("  BlindGuard   AUC 85.78   ASR@3 19.33")
print("--- 上次同配置的作弊参考（三个结构类基线）---")
print("  DOMINANT 61.33 / 19.33   PREM 44.89 / 25.00   TAM 52.89 / 23.67")
print("\n判定：AUC 落在 75–92、ASR 落在 15–30 → 复现成功；")
print("      数字对不上是正常的（数据是重新生成的，不是作者的 GPT-4o-mini）。")
PY
