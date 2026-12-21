#!/bin/bash
set -u
cd -- "$(dirname -- "${BASH_SOURCE[0]}")" || exit 1
repo=$(git rev-parse --show-toplevel) || exit 1
branch=$(git symbolic-ref --quiet --short HEAD) || exit 1
output="$repo/阶段4-通用MAS慢烧防御/03-实验/normal_pilot/outputs/p0-formal-10yuan-v1"
mkdir -p "$output" || exit 1
mkdir "$output/.background-lock" || exit 1
trap 'rmdir "$output/.background-lock"' EXIT

notify() {
    /usr/bin/osascript - "$1" <<'APPLESCRIPT'
on run argv
    display notification (item 1 of argv) with title "HiddenBench 正式实验"
end run
APPLESCRIPT
}

run_status=0
python3 -B -u formal.py --batch || run_status=$?
if ! python3 -B -u formal_report.py; then
    notify "后台运行已结束，分析生成失败。请检查实验日志。"
    exit 1
fi

count=$(find "$output" -maxdepth 1 -name 'story-*.json' | wc -l | tr -d ' ')
if [[ $run_status != 0 || $count != 8 ]]; then
    notify "实验已暂停，完成 $count/8 题。已保存账本和阶段汇总。"
    exit 1
fi

destination="$repo/阶段3-MAS安全防御/notes/理论与实验并行/P0-HiddenBench八题正式实验结果.md"
if [[ $(git symbolic-ref --quiet --short HEAD) == "$branch" && ! -e "$destination" ]] &&
    cp -n "$output/report.md" "$destination" &&
    git add --intent-to-add -- "$destination" &&
    git commit --only -m '记录 HiddenBench 八题正式实验结果' -- "$destination" &&
    git push origin "$branch"; then
    notify "8/8 题跑完。分析已保存并推送 GitHub，付费调用已停止。"
else
    notify "8/8 题跑完。分析已保存在本地，付费调用已停止。"
    exit 1
fi
