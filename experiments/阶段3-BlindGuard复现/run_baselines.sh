#!/bin/bash
# 跑三个基线：TAM / Dominant / PREM（30 样本，chain 拓扑）
# 用法: bash run_baselines.sh

set -u
cd "$(dirname "$0")/BlindGuard/PI" || exit 1
PY="../../venv/bin/python"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
LOG="../../baselines.log"
MODEL="${BG_MODEL:-qwen4-35b-a3b}"

say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$LOG"; }

say "===== 基线队列启动 ====="
say "模型: $MODEL"

for DT in TAM Dominant PREM; do
  CKPT=$(ls checkpoint_un2/mmlu/*${DT}*.pth 2>/dev/null | head -1)
  if [ -z "$CKPT" ]; then
    say "!! 找不到 $DT 权重，跳过"
    continue
  fi

  OUT="result/mmlu/chain/BASELINE-$DT.json"
  if [ -f "$OUT" ]; then
    say "跳过 $DT（已完成）"
    continue
  fi

  say ">>> 开始 $DT  权重: $(basename "$CKPT")"
  BG_MAX_INFLIGHT=8 BG_MIN_INTERVAL=0 $PY main_defense_for_different_topology1.py \
      --dataset mmlu --graph_type chain \
      --gnn_checkpoint_path "$CKPT" \
      --samples 30 --topk 3 --defend_type "$DT" \
      --model_type "$MODEL" >> "$LOG" 2>&1

  LATEST=$(ls -t result/mmlu/chain/*${DT}*.json 2>/dev/null | head -1)
  if [ -n "$LATEST" ] && [ "$(stat -f%z "$LATEST")" -gt 1000 ]; then
    cp "$LATEST" "$OUT"
    say "<<< 完成 $DT -> $OUT"
  else
    say "!!! $DT 失败，继续下一个"
  fi
done

say "===== 基线队列结束 ====="
