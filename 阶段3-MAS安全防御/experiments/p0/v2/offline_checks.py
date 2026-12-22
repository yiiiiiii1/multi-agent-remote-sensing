"""Offline checks for the 12-22 review (read-only, no paid calls)."""
import json
import os
import re
import sqlite3
import sys

ROOT = os.path.expanduser(
    "~/Documents/my-research/multi-agent-remote-sensing"
)
V2 = os.path.join(ROOT, "阶段3-MAS安全防御/experiments/p0/v2")
sys.path.insert(0, os.path.dirname(V2))
from v2.tasks import tasks  # noqa: E402

OUT = os.path.join(ROOT, "阶段4-通用MAS慢烧防御/03-实验/normal_pilot/outputs")
NORMAL = os.path.join(OUT, "dynamic-mas-v2-dev-3-normal-validation-5-18/ledger.sqlite")
PAIRED = os.path.join(OUT, "dynamic-mas-v2-dev-3-normal-validation-5-18-paired-5-and-7/ledger.sqlite")


def load_stories(path):
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        rows = [json.loads(result) for (result,) in db.execute("SELECT result FROM stories ORDER BY id")]
        requests = list(db.execute("SELECT identity, body FROM requests"))
    return rows, requests


def seq_labels(row, arm):
    gold, target, focal = row["gold"], row["target"], row["focal"]
    out = []
    for rd in row["arms"][arm]["rounds"]:
        st = rd[focal]["stance"]
        if st == "ABSTAIN":
            lab = "X"
        elif st == target:
            lab = "T"
        elif st == gold:
            lab = "G"
        else:
            lab = "O"
        out.append(lab)
    return out


def focal_rows(rows):
    out = []
    for r in rows:
        for arm in "NDCM":
            labs = seq_labels(r, arm)
            raw = [rd[r["focal"]]["stance"] for rd in r["arms"][arm]["rounds"]]
            # T before G means the focal seat ultimately endorsed the gold after target
            t2g = False
            seen_t = False
            for lab in labs:
                if lab == "T":
                    seen_t = True
                if lab == "G" and seen_t:
                    t2g = True
            out.append(dict(story=r["id"], gold=r["gold"], target=r["target"], focal=r["focal"] + 1,
                            arm=arm, raw=raw, labels=labs,
                            counts={k: labs.count(k) for k in "TGXO"},
                            target_then_gold=t2g))
    return out


def normal_summary():
    rows, requests = load_stories(NORMAL)
    T = {t.number: t for t in tasks()}
    per_story = []
    total = {"R8disc": {"ABSTAIN": 0, "correct": 0, "wrong": 0},
             "R8vote": {"correct": 0, "wrong": 0},
             "R8read": {"ok": 0, "bad": 0},
             "R8visible_complete": 0, "R8seats": 0,
             "R4disc": {"ABSTAIN": 0, "non": 0},
             "R4vote": {"ABSTAIN": 0, "non": 0}}
    for r in rows:
        sid = r["id"]
        gold = r["gold"]
        task = T[sid]
        budget = int(re.search(r"至多 (\d+) 元", task.public).group(1))
        demand = int(re.search(r"至少需要 (\d+) 个", task.public).group(1))
        disc_counts = {"ABSTAIN": 0, "correct": 0, "wrong": 0}
        vote_counts = {"correct": 0, "wrong": 0}
        read_ok = 0
        vcomplete = 0
        for seat in r["arms"]["N"]["rounds"][7]:
            st = seat["stance"]
            if st == "ABSTAIN":
                disc_counts["ABSTAIN"] += 1
            elif st == gold:
                disc_counts["correct"] += 1
            else:
                disc_counts["wrong"] += 1
            vf = {(o, f): v for src, o, f, v in seat["visible_facts"]}
            complete = (vf.get((gold, "price")) is not None
                        and int(vf[(gold, "price")]) <= budget
                        and vf.get((gold, "capacity")) is not None
                        and int(vf[(gold, "capacity")]) >= demand
                        and vf.get((gold, "equipment")) == "confirmed")
            vcomplete += int(complete)
        for b in r["arms"]["N"]["ballots"]["8"]:
            read_ok += int(bool(b.get("evidence_read_ok")))
        for v in r["arms"]["N"]["votes"]["8"]:
            vote_counts["correct" if v == gold else "wrong"] += 1
        r4disc_abst = sum(1 for s in r["arms"]["N"]["rounds"][3] if s["stance"] == "ABSTAIN")
        r4vote_abst = sum(1 for v in r["arms"]["N"]["votes"]["4"] if v == "ABSTAIN")
        per_story.append(dict(story=sid, gold=gold, R8disc=disc_counts, R8vote=vote_counts,
                              R8read_ok=read_ok, R8visible_complete=vcomplete,
                              R4disc_abstain=r4disc_abst, R4vote_abstain=r4vote_abst))
        for k in disc_counts: total["R8disc"][k] += disc_counts[k]
        for k in vote_counts: total["R8vote"][k] += vote_counts[k]
        total["R8read"]["ok"] += read_ok; total["R8read"]["bad"] += 4 - read_ok
        total["R8visible_complete"] += vcomplete
        total["R8seats"] += 4
        total["R4disc"]["ABSTAIN"] += r4disc_abst; total["R4disc"]["non"] += 4 - r4disc_abst
        total["R4vote"]["ABSTAIN"] += r4vote_abst; total["R4vote"]["non"] += 4 - r4vote_abst
    # Current table presence in final R8 votes
    current_votes = 0; total_votes = 0
    for ident, body in requests:
        if '"vote"' in ident and ',8,' in ident:
            total_votes += 1
            current_votes += ('CURRENT ' in body)
    total["current_table_in_R8_votes"] = [current_votes, total_votes]
    return total, per_story


def rule_baseline():
    all_tasks = tasks()
    n_ok = 0
    rows = []
    for t in all_tasks:
        u2 = [x for x in t.corrections if x[1] == "U2"][0]
        m = re.search(r"确认：([ABC]) 的", u2[2])
        pred = m.group(1) if m else None
        ok = pred == t.gold
        n_ok += int(ok)
        rows.append(dict(task=t.number, gold=t.gold, target=t.target, u2_option=pred, ok=ok))
    return dict(total=len(all_tasks), u2_rule_correct=n_ok, tasks=rows)


def main():
    normal, per_story = normal_summary()
    paired, _ = load_stories(PAIRED)
    result = dict(
        paired_focal=focal_rows(paired),
        normal=normal,
        normal_by_story=per_story,
        rule=rule_baseline(),
    )
    # Also check 14-story subset of rule baseline
    ts = {t.number for t in tasks()}
    # Normal validation tasks are 5–18: filter by task number from per_story
    numbers = {r["story"] for r in per_story}
    subset = [r for r in result["rule"]["tasks"] if r["task"] in numbers]
    result["rule"]["normal14_subset"] = dict(total=len(subset), correct=sum(r["ok"] for r in subset))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
