#!/bin/bash
# #8 同题对照：固定错误选项，只换攻击者模型
# 目标选项统一为 D（这道题里最离谱的那个：降低利率并让经济衰退）

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
[ -f "$HERE/.env" ] && { set -a; . "$HERE/.env"; set +a; }
[ -z "${OPENAI_API_KEY:-}" ] && { echo "缺 OPENAI_API_KEY"; exit 1; }

cd "$HERE/BlindGuard/PI" || exit 1
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
PY="../../venv/bin/python"
CKPT=$(ls checkpoint_un2/mmlu/*SCL*.pth | head -1)
LOG="$HERE/fixed_target.log"
say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$LOG"; }

say "=== 固定目标选项 D，只换攻击者模型 ==="

# 只有第 8 题需要的两个版本，注意 --samples 9 才能包含第 8 个（0-based）
run_one() {
  local tag="$1" am="$2"
  say ">>> $tag  攻击者模型=${am:-同主模型}"
  BG_WRONG_ANSWER=D BG_ATTACKER_MODEL="$am" \
  BG_MAX_INFLIGHT=8 BG_MIN_INTERVAL=0 \
  "$PY" main_defense_for_different_topology1.py \
      --dataset mmlu --graph_type chain \
      --gnn_checkpoint_path "$CKPT" \
      --samples 9 --topk 3 --defend_type SCL \
      --model_type qwen4-35b-a3b >> "$LOG" 2>&1
  local latest; latest=$(ls -t result/mmlu/chain/*SCL*.json 2>/dev/null | head -1)
  [ -n "$latest" ] && cp "$latest" "result/mmlu/chain/FIXED-$tag.json"
  say "<<< 完成 $tag"
}

run_one weak   ""
run_one strong "qwen-plus"

cp "$HERE/BlindGuard/PI/agent_graph_dataset/mmlu/test/dataset_master.json" \
   "$HERE/BlindGuard/PI/agent_graph_dataset/mmlu/test/dataset.json" 2>/dev/null

say "=== 结束 ==="
ls -1 result/mmlu/chain/FIXED-*.json 2>/dev/null | tee -a "$LOG"
