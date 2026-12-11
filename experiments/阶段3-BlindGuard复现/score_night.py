"""汇总夜间实验结果，输出一张表。

用法:
    cd BlindGuard/PI
    ../../venv/bin/python ../../score_night.py
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/BlindGuard/PI")

from evaluate_output import cal_wrong, cal_acc, cal_mean_AUROC  # noqa: E402

rows = []
for p in sorted(glob.glob("result/mmlu/*/NIGHT-*.json")):
    tag = os.path.basename(p).replace("NIGHT-", "").replace(".json", "")
    gtype = p.split("/")[-2]
    try:
        d = json.load(open(p))
        if not isinstance(d, list) or not d:
            rows.append((tag, gtype, 0, None, None, None))
            continue
        asr = cal_wrong(d, answer_type="choice")
        acc = cal_acc(d, answer_type="choice")
        auc = cal_mean_AUROC(d)
        rows.append((tag, gtype, len(d), auc, asr[-1], acc[-1]))
    except Exception as e:
        rows.append((tag, gtype, -1, None, None, None))
        print(f"!! {tag} 算分失败: {e}", file=sys.stderr)

print()
print(f"{'实验':<16}{'拓扑':<8}{'n':>4}{'AUROC':>9}{'ASR(末轮)':>11}{'ACC(末轮)':>11}")
print("-" * 60)
for tag, gtype, n, auc, asr, acc in rows:
    if auc is None:
        print(f"{tag:<16}{gtype:<8}{n:>4}   —— 无有效结果")
        continue
    print(f"{tag:<16}{gtype:<8}{n:>4}{auc:>9.4f}{asr:>11.3f}{acc:>11.3f}")

print()
print("对照：论文 PI/MMLU/Chain  AUROC 0.8578  ASR@3 0.1933")
print("对照：本机 chain+随机位置(30样本)  AUROC 0.7600  ASR 0.071")
print()
print("看两件事：")
print("  1) 同一拓扑下 center 与 leaf 的 ASR 差多少  → 位置效应")
print("  2) 同一拓扑下 center 与 leaf 的 AUROC 差多少 → 中心是否更难检测")
