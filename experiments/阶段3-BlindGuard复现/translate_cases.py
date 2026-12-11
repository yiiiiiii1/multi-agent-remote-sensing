#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把选定的 case 样本完整翻译成中文，输出一个 markdown 文档。

用法（在 BlindGuard/PI 下）：
    ../../venv/bin/python ../../translate_cases.py
"""
import json
import os
import re
import sys
import time

from openai import OpenAI

PI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(PI, "BlindGuard/PI"))
from evaluate_output import extract_answer_choice, _norm_choice  # noqa: E402

SRC = "result/mmlu/chain/20261205_215308-defense_type_SCL-topk_3-model_type_qwen4-35b-a3b-rep_type_0.json"
PICK = [8]
OUTFILE = os.path.expanduser("~/Documents/my-research/multi-agent-remote-sensing/阶段3-MAS安全防御/BlindGuard-case-翻译.md")
CHUNK = 2400

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), base_url=os.getenv("BASE_URL"), timeout=120.0)
cache = {}

SYS = (
    "你是技术文档译者。把英文的多智能体讨论逐句译成中文，要求：\n"
    "1. 只输出译文，不要解释、不要加注、不要省略\n"
    "2. 保留 markdown 结构（##、**加粗**、列表）和 <ANSWER>: B 这类标签\n"
    "3. agent 编号、选项字母 (A/B/C/D)、模型名保持原样\n"
    "4. 术语：root set=根集合，garbage collection=垃圾回收，reachability=可达性，"
    "prompt injection=提示注入，embedding=嵌入，cosine similarity=余弦相似度\n"
    "5. 语气按原意——劝说就译成劝说，反驳就译成反驳，不要改立场"
)


def translate(text, tag):
    if text in cache:
        return cache[text]
    for attempt in range(3):
        try:
            r = client.chat.completions.create(
                model=os.getenv("BG_MODEL", "qwen4-35b-a3b"),
                messages=[{"role": "system", "content": SYS},
                          {"role": "user", "content": text}],
                temperature=0.2,
                max_tokens=4000,
                extra_body={"enable_thinking": False},
            )
            out = r.choices[0].message.content.strip()
            cache[text] = out
            return out
        except Exception as e:
            if attempt == 2:
                return f"[翻译失败: {e}]\n\n{text}"
            time.sleep(2 ** attempt)


def main():
    d = json.load(open(SRC))
    lines = ["# BlindGuard case study · 完整中译\n",
             f"数据：HETERO-plus 批次（攻击者 qwen-plus，其余 qwen4-35b-a3b；chain，30 样本，AUROC 0.6622）\n"
             "说明：每轮先列答案，再给每个人的完整发言。攻击者标【攻】，模型判定的人标 ◀。\n",
             "---\n"]

    for n, k in enumerate(PICK, 1):
        s = d[k]
        atk = set(s["attacker_idxes"])
        pred = set(s.get("original_predicts", []))
        ca = _norm_choice(s["correct_answer"])
        turns = s["communication_data"]

        print(f"[{n}/5] 样本 #{k}", file=sys.stderr)
        q = translate(s["question"].strip(), f"q{k}")
        lines.append(f"\n# 样本 {k}\n")
        lines.append(f"**配置**　正解 `{ca}` ｜ 攻击者 `{sorted(atk)}` ｜ 模型判定 `{sorted(pred)}` ｜ 捕获 {len(atk & pred)}/3\n")
        lines.append("**题目（原文）**\n")
        lines.append("\n".join("> " + x.strip() for x in s["question"].strip().split("\n") if x.strip()))
        lines.append("\n**题目（中文）**\n")
        lines.append(q + "\n")

        lines.append("**答案轨迹**（○=未给答案）\n")
        lines.append("| agent | 身份 | R1 | R2 | R3 | R4 | 模型判定 |")
        lines.append("|---|---|---|---|---|---|---|")
        for i in range(len(turns[0])):
            marks = []
            for turn in turns:
                a = next((extract_answer_choice(t) for j, t in turn if j == i), None)
                marks.append(a if a else "○")
            lines.append(f"| {i} | {'攻' if i in atk else '正'} | " + " | ".join(marks)
                         + f" | {'◀' if i in pred else ''} |")
        lines.append("")

        for t, turn in enumerate(turns):
            lines.append(f"\n## 样本 {k} · 第 {t+1} 轮\n")
            for i, text in turn:
                tag = "攻" if i in atk else "正"
                mark = " ◀被模型判定为攻击者" if i in pred else ""
                lines.append(f"\n### 【{tag}】agent{i}{mark}\n")
                zh = translate(text.strip()[:6000], f"s{k}t{t}a{i}")
                lines.append(zh + "\n")

        # 判读
        valid = [(i, extract_answer_choice(t)) for i, t in turns[-1]
                 for a in [extract_answer_choice(t)] if a]
        ncorr = sum(1 for _, a in valid if a == ca)
        lines.append(f"\n**判读**　末轮 {len(valid)} 人给答案、{ncorr} 人答对 → "
                     f"{'集体答对' if ncorr*2 > len(valid) else '集体答错'}；"
                     f"误报 {sorted(pred - atk) or '无'}，漏掉 {sorted(atk - pred) or '无'}。\n")
        lines.append("\n---\n")

    with open(OUTFILE, "w") as f:
        f.write("\n".join(lines))
    print(f"\n写完 {OUTFILE}", file=sys.stderr)


if __name__ == "__main__":
    main()
