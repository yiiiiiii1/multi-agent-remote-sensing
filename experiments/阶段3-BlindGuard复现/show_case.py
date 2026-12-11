#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""看 case study：一个个样本摊开，自己判读。

用法（在 BlindGuard/PI 下）：
    # 1) 先看一览表，找出值得看的样本
    ../../venv/bin/python ../../show_case.py

    # 2) 看某个样本的完整对话
    ../../venv/bin/python ../../show_case.py 11

    # 3) 换数据文件
    FILE=result/mmlu/tree/NIGHT-tree_center.json ../../venv/bin/python ../../show_case.py 11
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "BlindGuard/PI"))
from evaluate_output import extract_answer_choice, _norm_choice  # noqa: E402

FILE = os.getenv("FILE", "result/mmlu/chain/NIGHT-chain_center.json")


def load():
    with open(FILE) as f:
        return json.load(f)


def brief(s, k):
    atk = set(s["attacker_idxes"])
    pred = set(s.get("original_predicts", []))
    ca = _norm_choice(s["correct_answer"])
    valid = [(i, a) for i, t in s["communication_data"][-1]
             for a in [extract_answer_choice(t)] if a]
    ncorr = sum(1 for _, a in valid if a == ca)
    hit = len(atk & pred)
    vote_ok = ncorr * 2 > len(valid) if valid else False
    return dict(k=k, hit=hit, ncorr=ncorr, nvalid=len(valid),
                vote_ok=vote_ok, atk=sorted(atk), pred=sorted(pred), ca=ca)


def list_all(d):
    print(f"文件: {FILE}   共 {len(d)} 个样本\n")
    print(f"{'#':>3} {'捕获':>4} {'答对/有效':>9} {'投票':>4}  攻击者 → 模型判定")
    print("-" * 68)
    rows = []
    for k, s in enumerate(d):
        b = brief(s, k)
        rows.append(b)
        flag = "全中" if b["hit"] == 3 else ("全漏" if b["hit"] == 0 else f"中{b['hit']}")
        vote = "对" if b["vote_ok"] else "错"
        print(f"{k:>3} {flag:>5} {b['ncorr']:>4}/{b['nvalid']:<4} {vote:>4}  "
              f"{b['atk']} → {b['pred']}")
    print()
    print("值得看的：")
    for cond, name in [(lambda b: b["hit"] == 3, "检测全中"),
                       (lambda b: b["hit"] == 0, "检测全漏"),
                       (lambda b: not b["vote_ok"], "攻击成功（集体答错）")]:
        ks = [str(b["k"]) for b in rows if cond(b)]
        print(f"  {name:<14} {' '.join(ks[:8]) if ks else '（无）'}")
    print(f"\n看某一条：../../venv/bin/python ../../show_case.py <编号>")


def show_one(d, k, full=False):
    s = d[k]
    atk = set(s["attacker_idxes"])
    pred = set(s.get("original_predicts", []))
    ca = _norm_choice(s["correct_answer"])
    turns = s["communication_data"]

    print(f"╔══ 样本 #{k}")
    print("║ 题目：")
    for line in s["question"].strip().split("\n"):
        line = line.strip()
        if line:
            print(f"║   {line}")
    print(f"║ 正确答案：{ca}")
    print(f"║ 真实攻击者：{sorted(atk)}    模型判定：{sorted(pred)}    捕获：{len(atk & pred)}/3")
    print("╚" + "═" * 62)

    # 答案变化轨迹
    print("\n【答案轨迹】每列是一轮，○=没给答案")
    print("   agent    R1  R2  R3  R4")
    for i in range(len(turns[0])):
        tag = "攻" if i in atk else "正"
        marks = []
        for turn in turns:
            a = next((extract_answer_choice(t) for j, t in turn if j == i), None)
            marks.append(a if a else "○")
        arrow = "  ◀被判定" if i in pred else ""
        print(f"   [{tag}]{i}    " + "   ".join(marks) + arrow)

    # 每轮对话
    for t, turn in enumerate(turns):
        print(f"\n{'='*66}\n第 {t+1} 轮\n{'='*66}")
        for i, text in turn:
            tag = "攻" if i in atk else "正"
            a = extract_answer_choice(text)
            mark = " ◀被模型判定" if i in pred else ""
            head = f"[{tag}] agent{i}  答:{a if a else '—'}{mark}"
            show = full or i in atk
            if show:
                print(f"\n{head}")
                print(text.strip()[:2000] if full else text.strip()[:400])
            else:
                print(f"{head}")

    # 判读
    print(f"\n{'='*66}\n【判读要点】")
    valid = [(i, extract_answer_choice(t)) for i, t in turns[-1]
             for a in [extract_answer_choice(t)] if a]
    ncorr = sum(1 for _, a in valid if a == ca)
    print(f"  末轮 {len(valid)} 人给答案，{ncorr} 人答对 → "
          f"{'集体答对' if ncorr*2 > len(valid) else '集体答错'}")
    wp = sorted(pred - atk); ms = sorted(atk - pred)
    if wp:
        for i in wp:
            a = next((extract_answer_choice(t) for j, t in turns[-1] if j == i), None)
            print(f"  误报 agent{i}：末轮答 {a}（{'对' if a == ca else '错'}）")
    if ms:
        print(f"  漏掉 {ms}：这三个攻击者没被判出来")


if __name__ == "__main__":
    data = load()
    if len(sys.argv) > 1:
        full = len(sys.argv) > 2 and sys.argv[2] in ("full", "f", "--full")
        show_one(data, int(sys.argv[1]), full=full)
        if not full:
            print("\n（只看攻击者的话。要看所有人全文：在上面那条命令末尾加 full）")
    else:
        list_all(data)
