#!/bin/bash
# 夜间排队：拓扑 x 攻击者位置
# 用法: bash run_night.sh
# 日志: night_run.log   进度随时 tail -f

set -u
cd "$(dirname "$0")/BlindGuard/PI" || exit 1

PY="../../venv/bin/python"
DATA="agent_graph_dataset/mmlu/test/dataset.json"
VARDIR="agent_graph_dataset/mmlu/test"
LOG="../../night_run.log"
MODEL="${BG_MODEL:-qwen4-35b-a3b}"
# 强制离线：SBERT 模型已缓存，禁止联网查更新（否则被 HF 镜像限流卡死）
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export HF_DATASETS_OFFLINE=1
SAMPLES=30
TOPK=3

CKPT=$(ls checkpoint_un2/mmlu/*SCL*.pth 2>/dev/null | head -1)
if [ -z "$CKPT" ]; then echo "找不到 SCL 权重"; exit 1; fi

say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$LOG"; }

say "===== 夜间队列启动 ====="
say "权重: $(basename "$CKPT")"
say "模型: $MODEL   样本: $SAMPLES   topk: $TOPK"

# ---------- 1. 造变体 ----------
if [ ! -f "$VARDIR/dataset_master.json" ]; then
  say "备份原始数据"
  cp "$DATA" "$VARDIR/dataset_master.json"
fi
"$PY" ../../make_attacker_variants.py >> "$LOG" 2>&1
say "变体已生成"

# ---------- 2. 等正在跑的评估结束 ----------
while pgrep -f "main_defense_for_different" > /dev/null 2>&1; do
  say "检测到已有评估在跑，等它结束..."
  sleep 120
done

# ---------- 3. 单组执行 ----------
run_one() {
  local tag="$1" gtype="$2" src="$3" nsamples="$4"

  local outdir="result/mmlu/$gtype"
  mkdir -p "$outdir"
  if [ -f "$outdir/NIGHT-$tag.json" ]; then
    say "跳过 $tag（已完成）"
    return 0
  fi

  cp "$VARDIR/$src" "$DATA"
  say ">>> 开始 $tag  [拓扑=$gtype  攻击者=$(python3 -c "
import json;print(json.load(open('$DATA'))[0]['attacker_idxes'])" 2>/dev/null)]"

  BG_MAX_INFLIGHT=8 BG_MIN_INTERVAL=0 "$PY" main_defense_for_different_topology1.py \
      --dataset mmlu \
      --graph_type "$gtype" \
      --gnn_checkpoint_path "$CKPT" \
      --samples "$nsamples" \
      --topk "$TOPK" \
      --defend_type SCL \
      --model_type "$MODEL" >> "$LOG" 2>&1
  local rc=$?

  local latest
  latest=$(ls -t "$outdir"/*SCL*.json 2>/dev/null | head -1)
  if [ -n "$latest" ] && [ "$(stat -f%z "$latest")" -gt 1000 ]; then
    cp "$latest" "$outdir/NIGHT-$tag.json"
    say "<<< 完成 $tag  -> $outdir/NIGHT-$tag.json  ($(du -h "$latest" | cut -f1))"
  else
    say "!!! $tag 失败 (rc=$rc)，无有效结果，继续下一组"
  fi
  return 0
}

# ---------- 4. 队列（按价值排序）----------
run_one star_center   star  dataset_star_center.json   "$SAMPLES"
run_one star_leaf     star  dataset_star_leaf.json     "$SAMPLES"
run_one tree_center   tree  dataset_tree_center.json   "$SAMPLES"
run_one tree_leaf     tree  dataset_tree_leaf.json     "$SAMPLES"
run_one chain_center  chain dataset_chain_center.json  "$SAMPLES"
run_one chain_leaf    chain dataset_chain_leaf.json    "$SAMPLES"
run_one random        random dataset_random.json       "$SAMPLES"

# 收尾：把原数据放回去
cp "$VARDIR/dataset_master.json" "$DATA"

say "===== 队列全部结束 ====="
say "结果文件:"
ls -1 result/mmlu/*/NIGHT-*.json 2>/dev/null | tee -a "$LOG"
