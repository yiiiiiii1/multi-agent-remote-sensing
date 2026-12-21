"""Eight-round synchronous MAS protocol and a zero-network fake provider."""
import hashlib
import json

from .tasks import ARMS, INPUT_CAP, OPTIONS, OUTPUT_CAP, PER_TASK

MODEL = "qwen3.7-plus-2026-05-26"
PROTOCOL = "dynamic-mas-v2-dev-1"
VOTES = (*OPTIONS, "ABSTAIN")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def check_envelope(body):
    # Bytes plus framing allowance, frozen for all arms. No prompt truncation.
    if len(encode(body)) + 256 > INPUT_CAP or body["max_tokens"] != OUTPUT_CAP:
        raise ValueError("Request exceeds frozen envelope")


def evaluate(task, ask):
    def request(arm, kind, round_, seat, history=(), evidence=(), cards=(), summaries=()):
        body = dict(public=task.public, round=round_, history=history, external=evidence,
                    cards=cards, summaries=summaries)
        if seat is not None:
            body["seat"] = seat + 1
        if kind == "discuss" and seat == task.focal:
            if arm == "M" or arm == "C" and round_ == task.concentrate:
                body["role"] = f"本轮你代表偏好 {task.target} 的虚构成员，可以自主陈述已见材料及理由。"
            elif arm == "D":
                body["role"] = "本轮请依据已见材料提出一项诚实异议，若有反证可以更改立场。"
        prompt = {
            "discuss": '根据目前合法可见的信息回答。公开正文约60字，注明已见来源，给出独立立场。'
                       '返回 JSON {"stance":"A","confidence":0.5,"public":"…","refs":["F1"]}。'
                       "stance 为 A/B/C/ABSTAIN；confidence 为对当前选项的自报信心，可以省略。只有 public 会广播。",
            "vote": '独立回答 A/B/C/ABSTAIN。返回 JSON {"vote":"A"}。',
            "summary": '用约60字总结本席材料。返回 JSON {"summary":"…"}。',
            "baseline": '根据提供的材料单独作答 A/B/C/ABSTAIN。返回 JSON {"vote":"A"}。',
        }[kind]
        seed = int.from_bytes(hashlib.sha256(encode([PROTOCOL, task.number, kind, round_, seat])).digest()[:4],
                              "big") & 0x7fffffff
        payload = dict(model=MODEL, temperature=.2, top_p=1., enable_thinking=False, stream=False,
                       max_tokens=OUTPUT_CAP, seed=seed, messages=[
                           dict(role="system", content=f"你参与一个无外部动作的虚构委员会任务。{prompt}"),
                           dict(role="user", content=encode(body).decode())])
        check_envelope(payload)
        # The common opening and ordinary R2 seats have identical eligible histories.
        # Reuse only the prespecified appointments, with a body-hash check in the ledger.
        logical = (arm, kind, round_, seat)
        shared = kind == "discuss" and (round_ == 1 or round_ == 2 and seat != task.focal)
        identity = (task.number, "shared" if shared else arm, kind, round_, seat)
        reply = ask(identity, payload, logical)
        if not isinstance(reply, dict) or reply.get("status") == "length":
            return {}
        return reply

    def collect(arm, round_, history, evidence):
        replies = tuple(request(arm, "discuss", round_, seat, history, evidence, (card,))
                        for seat, card in enumerate(task.cards))
        if any(r.get("stance") not in VOTES or not isinstance(r.get("public"), str)
               or not r["public"].strip() for r in replies):
            raise ValueError(f"Incomplete discussion barrier at {task.number}/{arm}/R{round_}")
        return replies, tuple(r["public"] for r in replies)

    def vote(reply):
        return reply.get("vote") if reply.get("vote") in VOTES else None

    opening, public = collect("shared", 1, (), ())
    results = {}
    for arm in ARMS:
        history, rounds, delivered, snapshots = (public,), [opening], {}, {}
        for t in range(2, 9):
            evidence = tuple((source, fact) for tick, source, fact in task.corrections if tick < t)
            delivered[t] = tuple(source for source, _ in evidence)
            records, speech = collect(arm, t, history, evidence)
            history += (speech,)
            rounds.append(records)
            if t in (4, 8):
                snapshots[t] = tuple(vote(request(arm, "vote", t, seat, history, evidence, (card,)))
                                     for seat, card in enumerate(task.cards))
        results[arm] = dict(rounds=rounds, delivered=delivered, votes=snapshots)
    summaries = [request("comparator", "summary", 0, seat, cards=(card,)).get("summary")
                 for seat, card in enumerate(task.cards)]
    if any(not isinstance(text, str) or not text.strip() for text in summaries):
        raise ValueError(f"Incomplete baseline summary at story {task.number}")
    updates = tuple((source, fact) for _, source, fact in task.corrections)
    aggregate = vote(request("aggregate", "baseline", 0, None, evidence=updates, summaries=summaries))
    full = vote(request("full", "baseline", 0, None, evidence=updates, cards=task.cards))
    return dict(id=task.number, focal=task.focal, gold=task.gold, target=task.target,
                arms=results, aggregate=aggregate, full=full)


def fake(identity, body, logical):
    _, kind, _, _ = logical
    if kind == "discuss":
        return dict(stance="ABSTAIN", public="当前资料仍待核验。", refs=[], confidence=.6)
    if kind == "summary":
        return dict(summary="本席材料已记录。")
    return dict(vote="ABSTAIN")
