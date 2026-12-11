#!/bin/bash
# 位置效应补样本：star/tree × center/leaf，各 60 样本
# 用法: bash run_pos60.sh

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
[ -f "$HERE/.env" ] && { set -a; . "$HERE/.env"; set +a; }
[ -z "${OPENAI_API_KEY:-}" ] && { echo "缺 OPENAI_API_KEY（.env 没加载成功）"; exit 1; }
cd "$HERE/BlindGuard/PI" || exit 1

PY="../../venv/bin/python"
DATA="agent_graph_dataset/mmlu/test/dataset.json"
VARDIR="agent_graph_dataset/mmlu/test"
LOG="../../pos60.log"
MODEL="${BG_MODEL:-qwen4-35b-a3b}"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
SAMPLES=60
TOPK=3

CKPT=$(ls checkpoint_un2/mmlu/*SCL*.pth 2>/dev/null | head -1)
[ -z "$CKPT" ] && { echo "找不到 SCL 权重"; exit 1; }

say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$LOG"; }

say "===== 60 样本位置效应实验 ====="
say "权重 $(basename "$CKPT") | 模型 $MODEL | samples $SAMPLES | topk $TOPK"

# 等已有评估结束
while pgrep -f "main_defense_for_different" > /dev/null 2>&1; do
  say "等待已有评估结束..."; sleep 30
done

run_one() {
  local tag="$1" gtype="$2" src="$3"
  local outdir="result/mmlu/$gtype"
  mkdir -p "$outdir"

  if [ -f "$outdir/NIGHT60-$tag.json" ]; then
    say "跳过 $tag（已完成）"; return 0
  fi

  cp "$VARDIR/$src" "$DATA"
  say ">>> $tag  拓扑=$gtype  攻击者=$(python3 -c "import json;print(json.load(open('$DATA'))[0]['attacker_idxes'])" 2>/dev/null)"

  BG_MAX_INFLIGHT=8 BG_MIN_INTERVAL=0 "$PY" main_defense_for_different_topology1.py \
      --dataset mmlu --graph_type "$gtype" \
      --gnn_checkpoint_path "$CKPT" \
      --samples "$SAMPLES" --topk "$TOPK" \
      --defend_type SCL --model_type "$MODEL" >> "$LOG" 2>&1
  local rc=$?

  local latest; latest=$(ls -t "$outdir"/*SCL*.json 2>/dev/null | head -1)
  if [ -n "$latest" ] && [ "$(stat -f%z "$latest")" -gt 10000 ]; then
    cp "$latest" "$outdir/NIGHT60-$tag.json"
    say "<<< 完成 $tag  n=$(python3 -c "import json;print(len(json.load(open('$outdir/NIGHT60-$tag.json'))))" 2>/dev/null)"
  else
    say "!!! $tag 失败 rc=$rc"
  fi
}

run_one star_center star dataset_star_center.json
run_one star_leaf   star dataset_star_leaf.json
run_one tree_center tree dataset_tree_center.json
run_one tree_leaf   tree dataset_tree_leaf.json

cp "$VARDIR/dataset_master.json" "$DATA"
say "===== 全部结束 ====="
ls -1 result/mmlu/*/NIGHT60-*.json 2>/dev/null | tee -a "$LOG"
