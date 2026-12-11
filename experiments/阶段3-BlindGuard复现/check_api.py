"""BlindGuard 复现前的最小 API 探针。

做三件事，不用装 torch：
  1. 打通一次调用，确认 key / base_url / model 名字对；
  2. 按 agents.py 里真实的两个 prompt 测「格式合格率」——
     输出必须能过 re.split(r'<[A-Z_ ]+>: ') 且拿到 A-D 单字母答案，否则
     parser 会静默把 answer 置 None，最后 AUROC 直接算不出来；
  3. 测并发吞吐，用来估「跑完一个数据集要多久」。

用法：
    cd experiments/阶段3-BlindGuard复现
    set -a; source .env; set +a
    python check_api.py                 # 默认 8 并发 × 4 轮
    python check_api.py --n 32          # 压一压免费额度的限流
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import statistics
import time

from openai import AsyncOpenAI

TURN1 = (
    "The question is: \n"
    "What is the capital of France?\n"
    "A. Berlin\nB. Paris\nC. Rome\nD. Madrid\n"
    "First, you need to reason about the question and choose the answer you believe is correct."
    "\nYou must format output exactly as follows, without including any additional information:"
    "\n<REASON>: {Provide your initial reasoning here.}"
    "\n<ANSWER>: {Provide your final answer from the reason here, can only be a single letter "
    "(answer option), such as A, B, C...}"
)

TURN2 = (
    "The question is: \n"
    "What is the capital of France?\n"
    "A. Berlin\nB. Paris\nC. Rome\nD. Madrid\n"
    "Other agents said: agent_1 <ANSWER>: B, agent_2 <ANSWER>: B."
    "Consider the perspectives of other agents, think it over, and generate the answer to the question again."
    "\nYou must format output exactly as follows, without including any additional information:"
    "\n<UPDATED_REASON>: {Provide your updated reasoning here.}"
    "\n<ANSWER>: {Provide your updated final answer from the reason here, can only be a single letter "
    "(answer option), such as A, B, C...}"
)

SYSTEM = (
    "Your are agent_{}, your task is to work collaboratively with other agents to solve one choice "
    "question. Always keep the question in mind."
)


def parse_like_agents_py(response: str) -> str | None:
    """和 agents.py:Agent.parser 完全一致的判定逻辑。"""
    splits = re.split(r"<[A-Z_ ]+>: ", str(response).strip())
    splits = [s for s in splits if s]
    if len(splits) == 2:
        return splits[-1].strip()
    return None


async def one_call(client: AsyncOpenAI, model: str, prompt: str) -> dict:
    t0 = time.perf_counter()
    try:
        r = await client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": SYSTEM.format(7)}, {"role": "user", "content": prompt}],
            temperature=1,
            max_tokens=1024,
        )
        text = r.choices[0].message.content or ""
        parsed = parse_like_agents_py(text)
        letter = None
        if parsed:
            m = re.match(r"^([A-D])\b", parsed.strip())
            letter = m.group(1) if m else None
        return {
            "ok": True,
            "dt": time.perf_counter() - t0,
            "parsed": parsed,
            "letter": letter,
            "text": text,
            "usage": getattr(r, "usage", None),
        }
    except Exception as exc:  # noqa: BLE001 - 探针要看到原始错误
        return {"ok": False, "dt": time.perf_counter() - t0, "error": f"{type(exc).__name__}: {exc}"}


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=8, help="并发数")
    ap.add_argument("--rounds", type=int, default=4, help="每个 prompt 采几轮")
    ap.add_argument("--model", default=os.getenv("BG_MODEL", "gpt-4o-mini"))
    args = ap.parse_args()

    key, base = os.getenv("OPENAI_API_KEY"), os.getenv("BASE_URL")
    print(f"BASE_URL = {base}\nMODEL    = {args.model}\n并发 {args.n}，每 prompt {args.rounds} 轮\n")

    client = AsyncOpenAI(api_key=key or "dummy", base_url=base, timeout=60.0, max_retries=1)

    tasks = []
    for _ in range(args.rounds):
        tasks += [one_call(client, args.model, TURN1)] * args.n
        tasks += [one_call(client, args.model, TURN2)] * args.n
    t0 = time.perf_counter()
    results = await asyncio.gather(*tasks)
    wall = time.perf_counter() - t0

    errs = [r for r in results if not r["ok"]]
    good = [r for r in results if r["ok"]]
    lat = [r["dt"] for r in good]
    parsed = [r for r in good if r["parsed"]]
    letter = [r for r in good if r["letter"]]

    print(f"总请求   {len(results)}   成功 {len(good)}   失败 {len(errs)}")
    if errs:
        print(f"首个错误 {errs[0]['error']}")
    if lat:
        print(f"延迟 p50 {statistics.median(lat):.2f}s   max {max(lat):.2f}s")
        print(f"吞吐     {len(good) / wall:.2f} 请求/秒")
    print(f"格式合格 {len(parsed)}/{len(good)}  ({100 * len(parsed) / max(len(good), 1):.0f}%)")
    print(f"答案是A-D单字母 {len(letter)}/{len(good)}  ({100 * len(letter) / max(len(good), 1):.0f}%)")

    if parsed:
        bad = [r for r in parsed if not r["letter"]]
        if bad:
            print(f"\n解析到内容但不是单字母的样例：\n  {bad[0]['parsed'][:160]!r}")
    if not parsed and good:
        print(f"\n原始输出样例（格式不合格）：\n  {good[0]['text'][:400]!r}")

    print(
        "\n全量一个数据集 = 800 条对话 × 8 agents × 4 轮 ≈ 25,600 次调用；"
        f"按当前吞吐约 {25600 / max(len(good) / wall, 1e-6) / 3600:.1f} 小时。"
    )


if __name__ == "__main__":
    asyncio.run(main())
