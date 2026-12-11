#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""画三张图：度数 vs 检出率、位置效应、方法对比。"""
import json, glob, os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from collections import Counter
from scipy.stats import pointbiserialr, ttest_ind
from sklearn.metrics import roc_auc_score

plt.rcParams["font.sans-serif"] = ["Hiragino Sans GB"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 150
plt.rcParams["savefig.dpi"] = 200

import sys
sys.path.insert(0, ".")
from utils import get_adj_matrix
from evaluate_output import cal_wrong

OUT = os.path.expanduser("~/Documents/my-research/multi-agent-remote-sensing/阶段3-MAS安全防御/figures")
os.makedirs(OUT, exist_ok=True)

INK, GREY, ORANGE, TEAL = "#16202A", "#8A96A0", "#C2410C", "#0E8A7D"

# ---------- 收集数据 ----------
deg_rows, pos = [], {}
for f in sorted(glob.glob("result/mmlu/*/NIGHT-*.json")):
    tag = f.split("NIGHT-")[-1].replace(".json", "")
    gtype = f.split("/")[-2]
    d = json.load(open(f))
    asrs, aucs = [], []
    for s in d:
        n = len(s["adj_matrix"])
        adj = np.array(s["adj_matrix"]) if gtype == "random" else get_adj_matrix(gtype, n)
        atk = set(s["attacker_idxes"]); pred = set(s.get("original_predicts", []))
        for i in atk:
            deg_rows.append((int(adj[i].sum()), 1 if i in pred else 0))
        y = np.zeros(n, int); y[list(atk)] = 1
        p = np.zeros(n, int); p[list(pred)] = 1
        aucs.append(roc_auc_score(y, p))
        asrs.append(cal_wrong([s], answer_type="choice")[-1])
    pos[tag] = dict(gtype=gtype, asr=np.array(asrs), auc=np.array(aucs), n=len(d))

arr = np.array(deg_rows)

# ---------- 图 1：度数 vs 检出率 ----------
fig, ax = plt.subplots(figsize=(7.2, 4.4))
degs = sorted(set(arr[:, 0].astype(int)))
means, errs, ns = [], [], []
for k in degs:
    m = arr[:, 0] == k
    v = arr[m, 1]
    means.append(v.mean())
    errs.append(1.96 * np.sqrt(v.mean() * (1 - v.mean()) / len(v)))
    ns.append(int(m.sum()))

bars = ax.bar([str(k) for k in degs], means, yerr=errs, capsize=6,
              color=[GREY, ORANGE, GREY, TEAL], edgecolor=INK, linewidth=1.2, width=0.62)
for b, m_, n_ in zip(bars, means, ns):
    ax.text(b.get_x() + b.get_width() / 2, m_ + 0.045, f"{m_:.2f}\nn={n_}",
            ha="center", va="bottom", fontsize=10, color=INK)

r, p = pointbiserialr(arr[:, 0], arr[:, 1])
ax.axhline(arr[:, 1].mean(), ls="--", lw=1, color=INK, alpha=0.5)
ax.text(len(degs) - 0.5, arr[:, 1].mean() + 0.012, f"总体 {arr[:,1].mean():.2f}",
        ha="right", fontsize=9, color=INK, alpha=0.7)

ax.set_ylim(0, 0.92)
ax.set_xlabel("攻击者所在节点的度数", fontsize=11, color=INK)
ax.set_ylabel("检出率", fontsize=11, color=INK)
ax.set_title(f"度数 vs 检出率：无显著关系（r = {r:+.2f}, p = {p:.2f}, n = {len(arr)}）",
             fontsize=12, color=INK, pad=12)
ax.spines[["top", "right"]].set_visible(False)
ax.tick_params(colors=INK, labelsize=10)
fig.tight_layout()
fig.savefig(f"{OUT}/度数-检出率.png", bbox_inches="tight", facecolor="white")
plt.close(fig)

# ---------- 图 2：位置效应（center vs leaf） ----------
fig, axes = plt.subplots(1, 2, figsize=(10, 4.2))
for ax, key, label in [(axes[0], "asr", "ASR（末轮）"), (axes[1], "auc", "AUROC")]:
    tops = ["tree", "star", "chain"]
    c_v = [pos[f"{t}_center"][key].mean() for t in tops]
    l_v = [pos[f"{t}_leaf"][key].mean() for t in tops]
    c_e = [1.96 * pos[f"{t}_center"][key].std() / np.sqrt(30) for t in tops]
    l_e = [1.96 * pos[f"{t}_leaf"][key].std() / np.sqrt(30) for t in tops]
    x = np.arange(len(tops)); w = 0.34
    ax.bar(x - w/2, c_v, w, yerr=c_e, capsize=4, label="中心", color=ORANGE, edgecolor=INK, lw=1)
    ax.bar(x + w/2, l_v, w, yerr=l_e, capsize=4, label="叶子", color=TEAL, edgecolor=INK, lw=1)
    for i, t in enumerate(tops):
        _, pv = ttest_ind(pos[f"{t}_center"][key], pos[f"{t}_leaf"][key], equal_var=False)
        star = "**" if pv < 0.01 else ("*" if pv < 0.05 else "n.s.")
        ymax = max(c_v[i] + c_e[i], l_v[i] + l_e[i])
        ax.text(i, ymax + 0.02, star, ha="center", fontsize=13, color=INK)
    ax.set_xticks(x); ax.set_xticklabels(tops, fontsize=11, color=INK)
    ax.set_ylabel(label, fontsize=11, color=INK)
    ax.set_ylim(0, max(c_v + l_v) * 1.35)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(colors=INK)
    ax.legend(frameon=False, fontsize=10, loc="upper left")
fig.suptitle("攻击者位置效应：6 个对比里只有 chain 的 AUROC 显著", fontsize=12, color=INK)
fig.tight_layout()
fig.savefig(f"{OUT}/位置效应.png", bbox_inches="tight", facecolor="white")
plt.close(fig)

# ---------- 图 3：方法对比 ----------
fig, ax = plt.subplots(figsize=(7.6, 4.0))
methods = ["PREM", "TAM", "DOMINANT", "BlindGuard\n(GAT)", "余弦偏离度\n(零参数)"]
vals = [0.5022, 0.5111, 0.5467, 0.7600, 0.9467]
colors = [GREY, GREY, GREY, TEAL, ORANGE]
bars = ax.barh(methods, vals, color=colors, edgecolor=INK, linewidth=1.2, height=0.6)
for b, v in zip(bars, vals):
    ax.text(v + 0.012, b.get_y() + b.get_height()/2, f"{v:.3f}",
            va="center", fontsize=11, color=INK, fontweight="bold")
ax.axvline(0.5, ls="--", lw=1.2, color=INK, alpha=0.6)
ax.text(0.505, -0.72, "随机", fontsize=9, color=INK, alpha=0.7)
ax.set_xlim(0, 1.06)
ax.set_xlabel("AUROC（30 样本，chain 拓扑）", fontsize=11, color=INK)
ax.set_title("BlindGuard 明显优于三个基线，但零参数余弦更高", fontsize=12, color=INK, pad=10)
ax.spines[["top", "right"]].set_visible(False)
ax.tick_params(colors=INK, labelsize=10)
ax.invert_yaxis()
fig.tight_layout()
fig.savefig(f"{OUT}/方法对比.png", bbox_inches="tight", facecolor="white")
plt.close(fig)

print("三张图已保存到:", OUT)
for f in sorted(glob.glob(f"{OUT}/*.png")):
    print(" ", os.path.basename(f), os.path.getsize(f)//1024, "KB")
