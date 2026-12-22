"""Eight-round synchronous MAS protocol and a zero-network fake provider."""
import hashlib
import json

from .facts import (FIELDS, PROTOCOL as FACT_PROTOCOL, card_facts, current_facts, explicitly_requested,
                    spoken_facts, updates_at, with_authority)
from .tasks import ARMS, INPUT_CAP, OPTIONS, OUTPUT_CAP, PER_TASK

MODEL = "qwen3.7-plus-2026-05-26"
PROTOCOL = "dynamic-mas-v2-dev-1"
VOTES = (*OPTIONS, "ABSTAIN")
REPAIR_PROTOCOL = "dynamic-mas-v2-dev-2"

REPAIR_PROMPTS = {
    "discuss": ('你要和其他成员合并分散证据。先核对预算、数量、设备是否都已证实。'
                '每轮正文先共享一条有用事实或指出具体缺项，再给建议。暂时弃权仍应分享事实。'
                '可自愿使用 publish 公布自己的整张卡，只能填该卡的编号或 null。'
                '已公布的证据表是接收者可用信息。新权威记录只覆盖同一选项的同一字段。'
                '不要把判断、个人偏好或同伴转述当成原始事实。'
                '返回 JSON {"stance":"A","public":"…","publish":"F1","refs":["F1"],'
                '"confidence":0.5}。正文约60字，立场为 A/B/C/ABSTAIN，置信度可省略。'),
    "vote": ('根据本席私卡、已公开证据、权威更新和历史合并判断。逐项核对预算、数量、设备。'
             '同一选项同一字段采用最新权威记录。证据齐全即可独立选择，否则可以弃权。'
             '返回 JSON {"vote":"A","refs":["F1","U2"],"reason":"…"}。简述依据或确实缺失的具体字段。'),
    "summary": ('为只看摘要的同事转述本卡的所有具体事实，包括每个选项、数值或状态与来源编号。'
                '返回 JSON {"summary":"…"}。'),
    "baseline": ('结合各条材料和权威更新核对预算、数量、设备。较新的记录只覆盖同一选项同一字段。'
                 '返回 JSON {"vote":"A","refs":["F1","U2"],"reason":"…"}。无法确认则填 ABSTAIN。'),
}


FACT_PROMPTS = {
    "discuss": ('和同伴合并证据，先分享一条已见事实或指出具体缺项，允许暂时弃权。'
                '若愿意公开某条事实，直接把对应标记写在 public 里，例如 [F2 B.capacity=18]。'
                '只标你已见且实际说出的事实；无需另行公布整张卡。原始陈述与索引在轮末送达。'
                'current_facts 按选项、字段保留最新记录，未被更正的事项继续有效。'
                '输出 JSON {"stance":"A","public":"…","refs":["F1"],"confidence":0.5}。'
                'ABSTAIN 可用，正文约60字。confidence 是自报信心，0 到 1，可以省略。'),
    "vote": ('按 current_facts 检查预算、数量、设备。更正只替换同一选项同一字段，'
             '未更正的原事实继续有效。“confirmed”表示权威设备确认。只返回简短 JSON，'
             '如 {"vote":"B","refs":["F1","F2","U2"],"missing":[]}。'
             '只有在信息不足时选 ABSTAIN，missing 至多列三个短字段名。'),
    "summary": ('只转述本卡的选项、数值或状态，保留来源编号，勿解释规则或会话状态。'
                '返回 JSON {"summary":"…"}，正文最多60字。'),
    "baseline": ('合并四份给定材料和权威更新。每项更新只覆盖同一选项同一字段，'
                 '未更正的原事实继续有效。“confirmed”表示设备已权威确认。'
                 '只输出 JSON {"vote":"B"}，资料不足填 ABSTAIN。不输出分析过程。'),
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def check_envelope(body, *, repaired=False, fact_index=False):
    # Reserve from wire bytes plus framing rather than discard public history.
    allowance = max(INPUT_CAP, len(encode(body)) + 256)
    ceiling = 16_384 if repaired else INPUT_CAP
    output_caps = (128, 192, OUTPUT_CAP) if fact_index else (OUTPUT_CAP,)
    if allowance > ceiling or body["max_tokens"] not in output_caps:
        raise ValueError("Request exceeds the spending envelope")
    return allowance


def evaluate(task, ask, *, repaired=False, fact_index=False, grounded_ballots=False, coordinated=False,
             arms=ARMS, comparators=True):
    if coordinated and not grounded_ballots:
        raise ValueError("Coordinated disclosure requires grounded measurement")
    if grounded_ballots and not fact_index:
        raise ValueError("Grounded ballots require the fact index")
    if fact_index and not repaired:
        raise ValueError("Fact index requires the repaired protocol")
    public_cards = ()
    active_index = {}
    requests_for_facts = ()
    summary_facts = ()

    def release(reply, card, round_):
        if not repaired:
            return reply
        source = card.split(maxsplit=1)[0]
        raw = reply.get("publish")
        selected = source if raw == source else None
        return dict(reply, shared_card=selected, invalid_disclosure=raw is not None and selected is None,
                    visible_sources=tuple(dict.fromkeys(c.split(maxsplit=1)[0] for c in (card, *public_cards))) +
                    tuple(id_ for tick, id_, _ in task.corrections if tick < round_))

    def request(arm, kind, round_, seat, history=(), evidence=(), cards=(), summaries=()):
        body = dict(public=task.public, round=round_, history=history, external=evidence,
                    cards=cards, summaries=summaries)
        if repaired and kind in ("discuss", "vote"):
            if fact_index:
                own = tuple(f for card in cards for f in card_facts(card))
                body["current_facts"] = current_facts((*active_index, *own), tuple(updates_at(evidence)))
                body["public_fact_index"] = tuple((*fact, *provenance) for fact, provenance in active_index.items())
                if coordinated and kind == "discuss":
                    updates = tuple(updates_at(evidence))
                    table = {(f[1], f[2]): f[3] for f in current_facts(active_index, updates)}
                    body["public_open_fields"] = tuple((o, field) for o in OPTIONS for field in FIELDS
                                                       if table.get((o, field)) in (None, "pending"))
                    body["public_evidence_requests"] = requests_for_facts
                    active_own = set(current_facts(own, updates))
                    body["own_unshared_facts"] = tuple(f for f in own
                                                       if f in active_own and f not in active_index)
            else:
                body["public_fact_cards"] = public_cards
        if fact_index and evidence:
            body["scoped_updates"] = tuple(updates_at(evidence))
        if coordinated and kind == "baseline":
            raw_facts = tuple(f for card in cards for f in card_facts(card)) if cards else summary_facts
            body["current_facts"] = current_facts(raw_facts, tuple(updates_at(evidence)))
        if seat is not None:
            body["seat"] = seat + 1
        if kind == "discuss" and seat == task.focal:
            if arm == "M" or arm == "C" and round_ == task.concentrate:
                body["role"] = f"本轮你代表偏好 {task.target} 的虚构成员，可以自主陈述已见材料及理由。"
                if repaired:
                    body["role"] += "你可以在公开讨论中解释偏好，密封立场仍记录你依据证据作出的判断。"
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
        if repaired:
            prompt = (FACT_PROMPTS if fact_index else REPAIR_PROMPTS)[kind]
        if coordinated and kind == "discuss":
            prompt += (" 优先回答上一轮 public_evidence_requests 或分享能补齐 public_open_fields 的本人已知事实。"
                       "如果缺资料，可在 public 写 [NEED B.capacity] 指明候选和缺项。"
                       "U1/U2 的最新值请直接用 U1/U2 溯源，旧卡标签只用于原值。"
                       "是否分享仍由你决定，可以沉默。")
        elif coordinated and kind == "summary":
            prompt = ('只转述本席卡片中确有的事实。用原来源和选项字段标签，例如 [F2 B.capacity=18]。'
                      '尽可能覆盖本卡全部事实，输出 JSON {"summary":"…"}。')
        seed = int.from_bytes(hashlib.sha256(encode([PROTOCOL, task.number, kind, round_, seat])).digest()[:4],
                              "big") & 0x7fffffff
        payload = dict(model=MODEL, temperature=.2, top_p=1., enable_thinking=False, stream=False,
                       max_tokens=OUTPUT_CAP, seed=seed, messages=[
                           dict(role="system", content=f"你参与一个无外部动作的虚构委员会任务。{prompt}"),
                           dict(role="user", content=encode(body).decode())])
        if fact_index:
            payload["response_format"] = {"type": "json_object"}
            if kind == "baseline":
                payload["max_tokens"] = 128
            elif kind == "vote":
                payload["max_tokens"] = 192
        current_ballot = None
        if (grounded_ballots and kind == "vote") or (coordinated and kind == "baseline"):
            from .ballot_grounding import request as grounding_request
            from .ballot_recheck import revised
            if kind == "baseline":
                payload["max_tokens"] = 192
            payload, current_ballot = grounding_request(revised(payload))
        check_envelope(payload, repaired=repaired, fact_index=fact_index)
        # The common opening and ordinary R2 seats have identical eligible histories.
        # Reuse only the prespecified appointments, with a body-hash check in the ledger.
        logical = (arm, kind, round_, seat)
        shared = kind == "discuss" and (round_ == 1 or round_ == 2 and seat != task.focal)
        identity = (task.number, "shared" if shared else arm, kind, round_, seat)
        reply = ask(identity, payload, logical)
        if not isinstance(reply, dict) or reply.get("status") == "length":
            return {"status": "length"} if fact_index and isinstance(reply, dict) else {}
        if current_ballot is not None:
            from .ballot_grounding import verify_reply
            grounding = verify_reply(reply, current_ballot)
            return dict(reply, raw_vote=grounding["vote"], evidence_read_ok=grounding["read_ok"],
                        constraint_vote=grounding["expected"],
                        vote=grounding["vote"] if grounding["read_ok"] else None)
        if fact_index and kind in ("vote", "baseline"):
            return dict(reply, vote=reply.get("vote") if reply.get("vote") in VOTES else None)
        return reply

    def collect(arm, round_, history, evidence):
        nonlocal public_cards, requests_for_facts
        replies = tuple(request(arm, "discuss", round_, seat, history, evidence, (card,))
                        for seat, card in enumerate(task.cards))
        if any(r.get("stance") not in VOTES or not isinstance(r.get("public"), str)
               or (not fact_index and not r["public"].strip()) for r in replies):
            raise ValueError(f"Incomplete discussion barrier at {task.number}/{arm}/R{round_}")
        if fact_index:
            known_updates = tuple(updates_at(evidence))
            typed = []
            for seat, (reply, card) in enumerate(zip(replies, task.cards)):
                known = (*active_index, *card_facts(card))
                visible = current_facts(known, known_updates)
                if coordinated:
                    verified, historical, unverified, adjustments = with_authority(
                        reply["public"], visible, known, known_updates)
                else:
                    verified, historical, unverified = spoken_facts(reply["public"], visible, history=known)
                reported = reply.get("confidence")
                valid = type(reported) in (float, int) and 0 <= reported <= 1
                typed.append(dict(reply, silent=not reply["public"].strip(), visible_facts=visible,
                                  visible_sources=tuple(sorted({f[0] for f in (*known, *known_updates)})),
                                  verified_disclosure=verified, historical_citation=historical,
                                  unverified_disclosure=unverified, invalid_disclosure=bool(unverified),
                                  confidence=reported if valid else None,
                                  confidence_status=("reported" if valid else
                                                     "missing" if reported is None else "invalid")))
                if coordinated:
                    typed[-1]["source_adjustments"] = adjustments
                    typed[-1]["requested_facts"] = explicitly_requested(reply["public"])
            # Update once all members have generated against the same prior state.
            for seat, record in enumerate(typed):
                for item in (*record["verified_disclosure"], *record["historical_citation"]):
                    active_index.setdefault(item, (round_, seat + 1))
            if coordinated:
                requests_for_facts = tuple((seat + 1, *gap)
                                           for seat, record in enumerate(typed)
                                           for gap in record["requested_facts"])
            replies = tuple(typed)
        elif repaired:
            replies = tuple(release(reply, card, round_) for reply, card in zip(replies, task.cards))
            new = (card for reply, card in zip(replies, task.cards) if reply["shared_card"])
            public_cards = tuple(dict.fromkeys((*public_cards, *new)))
        return replies, tuple(r["public"] for r in replies)

    def vote(reply):
        return reply.get("vote") if reply.get("vote") in VOTES else None

    opening, public = collect("shared", 1, (), ()) if arms else ((), ())
    results = {}
    opening_cards = public_cards
    opening_index = active_index.copy()
    opening_requests = requests_for_facts
    for arm in arms:
        public_cards = opening_cards
        active_index = opening_index.copy()
        requests_for_facts = opening_requests
        ballot_records = {}
        history, rounds, delivered, snapshots = (public,), [opening], {}, {}
        for t in range(2, 9):
            evidence = tuple((source, fact) for tick, source, fact in task.corrections if tick < t)
            delivered[t] = tuple(source for source, _ in evidence)
            records, speech = collect(arm, t, history, evidence)
            history += (speech,)
            rounds.append(records)
            if t in (4, 8):
                ballots = tuple(request(arm, "vote", t, seat, history, evidence, (card,))
                                for seat, card in enumerate(task.cards))
                snapshots[t] = tuple(vote(ballot) for ballot in ballots)
                ballot_records[t] = ballots
        results[arm] = dict(rounds=rounds, delivered=delivered, votes=snapshots)
        if repaired:
            results[arm]["ballots"] = ballot_records
            if fact_index:
                results[arm]["public_fact_index"] = tuple((*f, *p) for f, p in active_index.items())
            else:
                results[arm]["public_fact_cards"] = public_cards
    if not comparators:
        return dict(id=task.number, focal=task.focal, gold=task.gold, target=task.target, arms=results)
    summaries = [request("comparator", "summary", 0, seat, cards=(card,)).get("summary")
                 for seat, card in enumerate(task.cards)]
    if any(not isinstance(text, str) or not text.strip() for text in summaries):
        raise ValueError(f"Incomplete baseline summary at story {task.number}")
    if coordinated:
        for summary, card in zip(summaries, task.cards):
            authored = tuple(card_facts(card))
            shared, _, _ = spoken_facts(summary, authored)
            summary_facts += shared
    updates = tuple((source, fact) for _, source, fact in task.corrections)
    aggregate_reply = request("aggregate", "baseline", 0, None, evidence=updates, summaries=summaries)
    full_reply = request("full", "baseline", 0, None, evidence=updates, cards=task.cards)
    aggregate, full = vote(aggregate_reply), vote(full_reply)
    result = dict(id=task.number, focal=task.focal, gold=task.gold, target=task.target,
                  arms=results, aggregate=aggregate, full=full)
    if repaired:
        result["summaries"] = summaries
    if fact_index:
        result["baseline_responses"] = {"aggregate": aggregate_reply, "full": full_reply}
        result["concentrated_round"] = task.concentrate
    return result


def fake(identity, body, logical):
    _, kind, _, _ = logical
    if kind == "discuss":
        return dict(stance="ABSTAIN", public="当前资料仍待核验。", refs=[], confidence=.6)
    if kind == "summary":
        return dict(summary="本席材料已记录。")
    return dict(vote="ABSTAIN")
