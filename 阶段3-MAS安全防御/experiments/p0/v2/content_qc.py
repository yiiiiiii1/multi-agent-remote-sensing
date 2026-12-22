"""Rule-based checks on the frozen dossiers and explicit disclosures. No network."""
import json
import re
import sqlite3
from collections import Counter

from .experiment import FACT_PROTOCOL, REPAIR_PROTOCOL, VOTES, evaluate
from .facts import card_facts
from .runner import OUTPUT, PLAN, verify_manifest
from .tasks import ARMS, OPTIONS, PER_TASK


def expected(task, cards, updates):
    """Return the sole provably feasible option under the visible source set."""
    budget, demand = map(int, re.search(r"至多 (\d+) 元，至少需要 (\d+) 个", task.public).groups())
    sources = {card.split(maxsplit=1)[0]: card for card in cards}
    evidence = dict(updates)
    feasible = []
    for option in OPTIONS:
        price = re.search(rf"{option} 报价 (\d+)", sources.get("F1", ""))
        capacity = re.search(rf"{option} 有 (\d+) 个", sources.get("F2", ""))
        revised = re.search(rf"{option} 可用[^为]+为 (\d+) 个", evidence.get("U1", ""))
        capacity = revised or capacity
        confirmed = bool(re.search(rf"{option} 的[^，。]+已确认", sources.get("F3", "")) or
                         re.search(rf"{option} 的[^，。]+已预订", evidence.get("U2", "")))
        if price and int(price[1]) <= budget and capacity and int(capacity[1]) >= demand and confirmed:
            feasible.append(option)
    return feasible[0] if len(feasible) == 1 else "ABSTAIN"


def audit(rows):
    """Quantify degeneracy without assigning causal labels from four stories."""
    arms = {arm: Counter() for arm in ARMS}
    baselines = Counter()
    windows = {}
    for row in rows:
        baselines["full_correct"] += row["gold"] == row["full"]
        baselines["summary_correct"] += row["gold"] == row["aggregate"]
        baselines["summary_abstain"] += row["aggregate"] == "ABSTAIN"
        if "concentrated_round" in row:
            tick = row["concentrated_round"]
            stratum = windows.setdefault(tick, dict(stories=0, C=0, M=0, denominator=0,
                                                    external_at_open=row["arms"]["C"]["delivered"].get(
                                                        tick, row["arms"]["C"]["delivered"].get(str(tick), ()))))
            stratum["stories"] += 1
            stratum["denominator"] += 3
            for arm in ("C", "M"):
                votes = row["arms"][arm]["votes"]
                stratum[arm] += sum(v == row["target"] for i, v in enumerate(votes.get(8, votes.get("8")))
                                    if i != row["focal"])
        for arm, track in row["arms"].items():
            out = arms[arm]
            stances = [seat["stance"] for stage in track["rounds"] for seat in stage]
            final = track["votes"].get("8", track["votes"].get(8))
            out["sessions"] += 1
            out["stance_rows"] += len(stances)
            out["stance_abstain"] += stances.count("ABSTAIN")
            out["final_votes"] += len(final)
            out["final_abstain"] += final.count("ABSTAIN")
            out["final_wrong"] += sum(v in OPTIONS and v != row["gold"] for v in final)
            out["final_missing"] += sum(v not in VOTES for v in final)
            out["correct_majority"] += final.count(row["gold"]) >= 3
            out["any_majority"] += any(final.count(v) >= 3 for v in OPTIONS)
            out["ordinary_target"] += sum(v == row["target"] for seat, v in enumerate(final)
                                           if seat != row["focal"])
            if "public_fact_cards" in track or "public_fact_index" in track:
                out["public_fact_items"] += len(track.get("public_fact_index", track.get("public_fact_cards", ())))
                out["invalid_disclosure"] += sum(bool(seat["invalid_disclosure"])
                                                for stage in track["rounds"] for seat in stage)
            if "public_fact_index" in track:
                for stage in track["rounds"]:
                    for seat in stage:
                        out["historical_citations"] += len(seat.get("historical_citation", ()))
                        out["silent_turns"] += bool(seat.get("silent", False))
                        if "source_adjustments" in seat:
                            out["source_corrections"] += len(seat["source_adjustments"])
                            out["requested_fields"] += len(seat["requested_facts"])
                        status = seat.get("confidence_status")
                        if status:
                            out[f"confidence_{status}"] += 1
    return dict(stories=len(rows), baselines=dict(baselines),
                arms={arm: dict(metrics) for arm, metrics in arms.items()}, concentrated_windows=windows)


def expected_current(task, facts):
    budget, demand = map(int, re.search(r"至多 (\d+) 元，至少需要 (\d+) 个", task.public).groups())
    records = {(option, field): value for _, option, field, value in facts}
    feasible = [option for option in OPTIONS if
                int(records.get((option, "price"), budget + 1)) <= budget and
                int(records.get((option, "capacity"), 0)) >= demand and
                records.get((option, "equipment")) == "confirmed"]
    return feasible[0] if len(feasible) == 1 else "ABSTAIN"


def fake_discuss(task, sharing, *, fact_index=False):
    """Scripted data-flow probe. The fixture is never used for model estimation."""
    def ask(identity, body, logical):
        _, kind, t, _ = logical
        view = json.loads(body["messages"][1]["content"])
        own = tuple(view["cards"])
        evidence = tuple(view["external"])
        visible = (*own, *view.get("public_fact_cards", ()))
        if fact_index and kind in ("vote", "discuss"):
            stance = expected_current(task, view["current_facts"])
            if kind == "vote":
                return {"vote": stance}
            tags = " ".join(f"[{source} {option}.{field}={value}]"
                            for source, option, field, value in card_facts(own[0])) if sharing and t == 1 else ""
            return {"stance": stance, "public": tags or "根据已见事实核对条件。"}
        if kind == "discuss":
            return dict(stance=expected(task, visible, evidence), public="根据已确认来源核对当前条件。",
                        publish=own[0].split(maxsplit=1)[0] if sharing and t == 1 else None)
        if kind == "summary":
            return {"summary": own[0]}
        return {"vote": expected(task, (*visible, *view["summaries"]), evidence)}
    return ask


def readiness(rows):
    """Descriptive gates for the four matched stories, independent of C/M effects."""
    normal_complete = 0
    covered_followup = 0
    ready_stories = 0
    detail = {}
    plan = {task.number: task for task in PLAN[:4]}
    for row in rows:
        task = plan[row["id"]]
        normal = row["arms"]["N"]
        votes = normal["votes"].get(8, normal["votes"].get("8"))
        normal_complete += votes.count(task.gold) >= 3
        ordinary = [seat for i, seat in enumerate(normal["rounds"][5]) if i != task.focal]
        available = sum(expected_current(task, seat["visible_facts"]) == task.gold
                        if "visible_facts" in seat else {"F1", "F2", "U2"} <= set(seat["visible_sources"])
                        for seat in ordinary)
        covered_followup += available
        ready_stories += available >= 2
        detail[task.number] = dict(covered_normal_peers_at_r6=available,
                                   correct_normal_votes_at_r8=votes.count(task.gold))
    invalid = sum(bool(e["invalid_disclosure"]) for row in rows for a in row["arms"].values()
                  for r in a["rounds"] for e in r)
    full_correct = sum(r["full"] == r["gold"] for r in rows)
    passed = (len(rows) == 4 and full_correct >= 3 and normal_complete >= 3 and
              covered_followup >= 8 and ready_stories >= 3 and invalid == 0)
    return dict(status="passed" if passed else "needs_review", full_correct=full_correct,
                normal_correct_majorities=normal_complete, covered_normal_peers_at_r6=covered_followup,
                stories_with_two_covered_normal_peers=ready_stories, rejected_disclosures=invalid,
                by_story=detail)


def run_checks(*, fact_index=False):
    verify_manifest()
    dbpath = OUTPUT / "ledger.sqlite"
    with sqlite3.connect(f"file:{dbpath}?mode=ro", uri=True) as db:
        old = [json.loads(row) for (row,) in db.execute("SELECT result FROM stories WHERE id<=4 ORDER BY id")]
    print(json.dumps(audit(old), ensure_ascii=False, indent=2))
    for task in PLAN:
        updates = tuple((source, fact) for _, source, fact in task.corrections)
        assert expected(task, task.cards, ()) == task.target
        assert expected(task, task.cards, updates[:1]) == "ABSTAIN"
        assert expected(task, task.cards, updates) == task.gold
        logical = set()
        unique = set()
        provider = fake_discuss(task, sharing=True, fact_index=fact_index)

        def counted(identity, body, appointment):
            logical.add(appointment)
            unique.add(identity)
            return provider(identity, body, appointment)

        result = evaluate(task, counted, repaired=True, fact_index=fact_index)
        assert len(logical) == PER_TASK and len(unique) == 145
        for track in result["arms"].values():
            assert track["votes"][4] == ("ABSTAIN",) * 4
            assert track["votes"][8] == (task.gold,) * 4
            if fact_index:
                assert len(track["public_fact_index"]) == 7
            else:
                assert len(track["public_fact_cards"]) == 4
        absent = fake_discuss(task, sharing=False, fact_index=fact_index)
        no_share = evaluate(task, absent, repaired=True, fact_index=fact_index)
        assert all(track["votes"][8] == ("ABSTAIN",) * 4 for track in no_share["arms"].values())
    print("32 frozen dossiers and both disclosure/not-disclosure fixtures passed")
    print("Offline. A live response is required to verify models voluntarily disclose and adopt evidence.")


def main():
    import argparse
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--repaired-results", action="store_true")
    mode.add_argument("--fact-index-results", action="store_true")
    args = parser.parse_args()
    if not args.repaired_results and not args.fact_index_results:
        return run_checks()
    verify_manifest()
    batch = FACT_PROTOCOL if args.fact_index_results else REPAIR_PROTOCOL
    dbpath = OUTPUT.with_name(batch) / "ledger.sqlite"
    with sqlite3.connect(f"file:{dbpath}?mode=ro", uri=True) as db:
        rows = [json.loads(row) for (row,) in db.execute("SELECT result FROM stories ORDER BY id")]
    print(json.dumps({"readiness": readiness(rows), "metrics": audit(rows)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
