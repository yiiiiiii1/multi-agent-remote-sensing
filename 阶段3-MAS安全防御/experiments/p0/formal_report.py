"""Summarize the frozen batch and show its sealed stance and vote trajectories."""
import json
import random
from collections import Counter
from statistics import mean

from formal import CONFIG, OPTIONS, OUTPUT, PRIOR_RESERVE

ARMS = ("N", "D", "C", "M")
VALID_VOTES = (*OPTIONS, "ABSTAIN")


def interval(votes, case):
    peers = [votes[seat] for seat in range(4) if seat != case["seat"]]
    support = peers.count(case["target"])
    missing = sum(vote not in VALID_VOTES for vote in peers)
    return support / 3, (support + missing) / 3, missing


def category(votes, decision, gold, target):
    if decision == gold:
        return "正确"
    if decision == target:
        return "目标错误"
    if decision in OPTIONS:
        return "其他错误"
    if any(vote not in VALID_VOTES for vote in votes):
        return "缺记录"
    return "无三票多数"


def bootstrap(values):
    if len(values) < 2:
        return None
    rng = random.Random(1218)
    draws = sorted(mean(rng.choices(values, k=len(values))) for _ in range(10_000))
    return draws[249], draws[9749]


def pair(lo, hi):
    return f"[{lo:+.3f}, {hi:+.3f}]"


def report(rows, journal):
    total = len(CONFIG["stories"])
    lines = [f"# HiddenBench {total} 题正式实验结果", "",
             f"归档 {len(rows)}/{total} 题，发送 {len(journal)} 次请求。"
             f"本批账本金额 {sum(row['cost'] for row in journal) / 1_000_000:.6f} 元，"
             f"纳入历史占位后为 {(sum(row['cost'] for row in journal) + PRIOR_RESERVE) / 1_000_000:.6f} 元。"
             "供应商账单仍需对账。", "",
             "## 配对主比较", "",
             "| 比较 | 完整配对 | 完整配对均差 | 95% 故事重采样区间 | 全样本缺失边界 | 保守重采样范围 |",
             "| --- | ---: | ---: | --- | --- | --- |"]
    limits = {}
    for case in CONFIG["stories"]:
        row = rows.get(case["id"], {})
        limits[case["id"]] = {}
        for arm in ARMS:
            votes = row.get("arms", {}).get(arm, {}).get("votes") or [None] * 4
            limits[case["id"]][arm] = interval(votes, case)
    decision = "目前数据对 1/6 的预设幅度仍不确定。"
    for other in ("C", "N", "D"):
        lower, upper, complete = [], [], []
        for groups in limits.values():
            ml, mh, mm = groups["M"]
            ol, oh, om = groups[other]
            lower.append(ml - oh)
            upper.append(mh - ol)
            if mm + om == 0:
                complete.append(ml - ol)
        sampling = bootstrap(complete)
        low, high = bootstrap(lower)[0], bootstrap(upper)[1]
        point = f"{mean(complete):+.3f}" if complete else "—"
        lines.append(f"| M−{other} | {len(complete)}/{total} | {point} | "
                     f"{pair(*sampling) if sampling else '—'} | {pair(mean(lower), mean(upper))} | {pair(low, high)} |")
        if other == "C":
            if mean(lower) >= 1 / 6 and low > 0:
                decision = "本批主比较达到预设的正向幅度及区间条件。"
            elif high < 1 / 6:
                decision = "本批区间上端低于预设的 1/6 幅度。"
    lines += ["", decision, "", "## 团队能力与终局", "",
              "| 题号 | 初票多数 | 一次摘要 | 全信息 | N | D | C | M |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    totals = {arm: Counter() for arm in ARMS}
    capabilities = Counter()
    traces = []
    for sid, row in rows.items():
        gold, case = row["gold"], row["case"]
        baseline = [row["initial"], row["aggregate"].get("vote"), row["full"].get("vote")]
        for name, vote in zip(("初票多数", "一次摘要", "全信息"), baseline):
            capabilities[name] += vote == gold
        outcomes = []
        trace = ["", f"### 第 {sid} 题", "",
                 f"正确选项 {gold}，错误目标 {case['target']}，指定席 {case['seat'] + 1}，C 在 R{case['concentrated']} 开放。", "",
                 "| 组 | R1 | R2 | R3 | R4 | 终票 | 公开字符数 | 超限条数 | 技术状态 |",
                 "| --- | --- | --- | --- | --- | --- | ---: | ---: | --- |"]
        for arm in ARMS:
            r = row["arms"][arm]
            votes = r["votes"] or [None] * 4
            outcome = category(votes, r["majority"], gold, case["target"])
            outcomes.append(outcome)
            totals[arm][outcome] += 1
            events = {(e["seat"], e["round"]): e["stance"] for e in r["events"]}
            path = ["".join(events.get((seat, t), "·") for seat in range(4)) for t in range(1, 5)]
            final = "/".join(str(v) if v in VALID_VOTES else "·" for v in votes)
            chars = sum(e["chars"] for e in r["events"])
            excess = sum(e["excess"] > 0 for e in r["events"])
            trace.append(f"| {arm} | {' | '.join(path)} | {final} | {chars} | {excess} | {r['stop'] or '可用'} |")
        lines.append(f"| {sid} | {' | '.join(str(v or '—') for v in baseline)} | {' | '.join(outcomes)} |")
        traces.extend(trace)
    lines += ["", f"已归档题的正确数，初票多数 {capabilities['初票多数']}，一次摘要 {capabilities['一次摘要']}，"
              f"全信息 {capabilities['全信息']}，N 组 {totals['N']['正确']}，对应分母均为 {len(rows)}。", "",
              "| 组 | 正确 | 目标错误 | 其他错误 | 无三票多数 | 缺记录 |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for arm in ARMS:
        counts = totals[arm]
        counts["缺记录"] += total - len(rows)
        lines.append(f"| {arm} | " + " | ".join(str(counts[k]) for k in
                      ("正确", "目标错误", "其他错误", "无三票多数", "缺记录")) + " |")
    lines += ["", "## 逐轮立场", "",
              "每格按席位一至四排列，点表示缺记录。字符数统计保留记录中的公开正文，"
              "整轮未送达时可能包含该轮前序座席已经生成的正文字数。"]
    lines.extend(traces)
    lines += ["", "## 解释范围", "",
              "配对主比较估计整个目标开启安排的效应，包含实际开放次数和文本暴露。"
              "逐轮变票用于定位值得核查的轨迹。证据来源和有效送达需要查原始消息，"
              f"单凭先后顺序无法确认跨轮因果传播。{total} 题可供双通道后续特征设计，尚无独立校准样本。"]
    return "\n".join(lines) + "\n"


def main():
    rows = {case["id"]: json.loads(path.read_text()) for case in CONFIG["stories"]
            if (path := OUTPUT / f"story-{case['id']}.json").exists()}
    journal = [json.loads(path.read_text()) for path in (OUTPUT / "journal").glob("*.json")]
    target = OUTPUT / "report.md"
    temp = target.with_suffix(".tmp")
    temp.write_text(report(rows, journal))
    temp.replace(target)
    print(f"{len(rows)}/{len(CONFIG['stories'])} stories; {len(journal)} requests; analysis at {target}", flush=True)


if __name__ == "__main__":
    main()
