#!/bin/bash
set -u
cd -- "$(dirname -- "${BASH_SOURCE[0]}")" || exit 1
repo=$(git rev-parse --show-toplevel) || exit 1
branch=$(git symbolic-ref --quiet --short HEAD) || exit 1
export P0_MANIFEST=formal_manifest-extension.json
export P0_PRIOR_RESERVE=1668012
export P0_BUDGET=10000000
output="$repo/阶段4-通用MAS慢烧防御/03-实验/normal_pilot/outputs/p0-formal-10yuan-v2-extension"
mkdir -p "$output" || exit 1
mkdir "$output/.background-lock" || exit 1
trap 'rmdir "$output/.background-lock"' EXIT

notify() {
    /usr/bin/osascript - "$1" <<'APPLESCRIPT'
on run argv
    display notification (item 1 of argv) with title "HiddenBench 扩展24题"
end run
APPLESCRIPT
}

log="$output/background.log"
{
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] start extension batch"
    python3 -B -u formal.py --batch
    run_status=$?
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] batch exit=$run_status"
    python3 -B -u formal_report.py
    report_status=$?
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] report exit=$report_status"
} >> "$log" 2>&1

count=$(find "$output" -maxdepth 1 -name 'story-*.json' | wc -l | tr -d ' ')
if [[ ${run_status:-1} != 0 || ${report_status:-1} != 0 || $count != 24 ]]; then
    notify "扩展实验未完整结束，完成 $count/24 题。请检查日志。"
    exit 1
fi

dest="$repo/阶段3-MAS安全防御/notes/理论与实验并行/P0-HiddenBench扩展24题正式实验结果.md"
if [[ $(git symbolic-ref --quiet --short HEAD) == "$branch" ]]; then
    cp "$output/report.md" "$dest"
    git add -- "$dest"
    git commit -m "记录 HiddenBench 扩展24题正式实验结果" -- "$dest" 2>/dev/null || true
    git push origin "$branch" 2>/dev/null || true
fi
notify "24/24 题跑完，分析已保存。"
