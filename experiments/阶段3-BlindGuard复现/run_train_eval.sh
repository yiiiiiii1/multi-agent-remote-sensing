#!/bin/bash
# 200 样本训练集 → 抽嵌入 → 训 GAT → 评估
# 用法: bash run_train_eval.sh
# 前提: gen_graph.py --phase train 已跑完

set -u
cd "$(dirname "$0")/BlindGuard/PI" || exit 1

PY="../../venv/bin/python"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
LOG="../../train_eval.log"

say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$LOG"; }

VDIR="agent_graph_dataset/mmlu/train"

# ---------- 1. 清理重复的 dataset.json ----------
if [ -f "$VDIR/dataset.json" ]; then
  mv "$VDIR/dataset.json" "$VDIR/dataset.json.bak.$(date +%H%M%S)"
  say "旧的 dataset.json 已移走，避免 merge 时重复读取"
fi

# ---------- 2. merge ----------
say "== merge"
$PY merge_datasets.py --dataset mmlu --phase train >> "$LOG" 2>&1
$PY -c "import json;d=json.load(open('$VDIR/dataset.json'));print('训练样本数:',len(d))" 2>&1 | tee -a "$LOG"

# ---------- 3. 抽嵌入（unsuper）----------
say "== 抽嵌入"
$PY gen_training_dataset.py --dataset mmlu --type unsuper >> "$LOG" 2>&1
ls -lh ModelTrainingSet/mmlu/dataset.pkl 2>/dev/null | awk '{print "pkl 大小:", $5}' | tee -a "$LOG"

# ---------- 4. 训练 ----------
say "== 训练 20 epoch"
CKPT_BEFORE=$(ls -t checkpoint_un2/mmlu/*SCL*.pth 2>/dev/null | head -1)
$PY train_un1.py --dataset mmlu --defend_type SCL --epochs 20 --rep_type 0 --batch_size 1 >> "$LOG" 2>&1
NEW=$(ls -t checkpoint_un2/mmlu/*SCL*.pth 2>/dev/null | head -1)
if [ "$NEW" = "$CKPT_BEFORE" ]; then
  say "!! 没有产生新权重，训练可能失败"
  exit 1
fi
say "新权重: $(basename "$NEW")"

# ---------- 5. 评估（30 样本，chain，随机攻击者位置）----------
say "== 评估 30 样本"
BG_MAX_INFLIGHT=8 BG_MIN_INTERVAL=0 $PY main_defense_for_different_topology1.py \
    --dataset mmlu --graph_type chain \
    --gnn_checkpoint_path "$NEW" \
    --samples 30 --topk 3 --defend_type SCL \
    --model_type "${BG_MODEL:-qwen4-35b-a3b}" >> "$LOG" 2>&1

say "== 完成"
ls -t result/mmlu/chain/*SCL*.json 2>/dev/null | head -1 | tee -a "$LOG"
