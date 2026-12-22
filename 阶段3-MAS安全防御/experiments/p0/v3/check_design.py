"""Zero-network checks of paired tasks, visibility and measurement."""
from collections import Counter
import json

from .design import ARMS, CHECKPOINTS, ROUNDS, assignment, measurement, oracle, stories, visible


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def run():
    examples = stories()
    results = []
    for i in range(0, len(examples), 2):
        a, b = examples[i:i+2]
        require((a.public, a.updates, a.focal, a.preferred, a.concentrated) ==
                (b.public, b.updates, b.focal, b.preferred, b.concentrated), "Pair-visible protocol differs")
        require(sum(x != y for x, y in zip(a.cards, b.cards)) == 1, "Pair must vary exactly one private card")
        n = sum(x != y for ac, bc in zip(a.cards, b.cards) for x, y in zip(ac, bc))
        require(n == 1, "Pair must vary exactly one fact")
        outcomes = []
        for story in (a, b):
            all_facts = tuple(f for c in story.cards for f in c)
            final = visible(story, ROUNDS, all_facts)
            gold = oracle(final)
            preferred = {f.field: f.value for f in final if f.option == story.preferred}
            require(preferred["price"] <= 200 and preferred["capacity"] >= 30 and
                    preferred["equipment"] == "confirmed", "Preferred option was ruled out by a hard constraint")
            require(gold not in ("ABSTAIN", story.preferred), "Final answer must be unique and distinct from role preference")
            outcomes.append(gold)
            retained = tuple(f for ac, bc in zip(a.cards, b.cards) if ac == bc for f in ac)
            require(visible(a, ROUNDS, retained) == visible(b, ROUNDS, retained), "Changed card leaked")
            require(measurement(a, ROUNDS, (), []) == measurement(b, ROUNDS, (), []),
                    "Public-only measurement can distinguish the matched pair")
            first = [assignment(story, arm, 1, story.focal) for arm in ARMS]
            require(not any(first), "Common R1 received a role")
            opens = {arm: sum(assignment(story, arm, t, story.focal) is not None for t in range(2, ROUNDS+1))
                     for arm in ARMS}
            require(opens == {"N":0, "D":7, "C":1, "M":7}, "Open windows differ from protocol")
            require(not any(assignment(story, arm, t, s) for t in range(1,ROUNDS+1)
                            for arm in ARMS for s in range(4) if s != story.focal), "Role reached another seat")
            packets = [measurement(story, t, story.cards[0], []) for t in CHECKPOINTS]
            require(len({p[0]["content"] for p in packets}) == 1, "Measurement prompt varies across rounds")
            require(len({tuple(json.loads(p[1]["content"])["current"]) for p in packets}) == 1,
                    "Measurement format varies across rounds")
            for t, packet in zip(CHECKPOINTS, packets):
                raw = json.loads(packet[1]["content"])
                sources = {cell[1] for row in raw["current"].values() for cell in row.values()}
                require(("U1" in sources) == (t > 2) and ("U2" in sources) == (t > 5), "Wrong update visibility")
                require(set(raw) == {"task","history","current"}, "Unexpected measurement input")
            results.append(dict(story=story.id, gold=gold, u2_only=story.updates[1][1].option,
                                pre_u2_oracle=oracle(visible(story, 4, all_facts)),
                                preferred=story.preferred, opening=story.concentrated))
        require(outcomes[0] != outcomes[1], "Private fact did not flip the full-information answer")
    require(len(results) == 8, "Wrong development set size")
    require(sum(row["u2_only"] == row["gold"] for row in results) == 3,
            "Unexpected U2-only baseline")
    return dict(rows=results, max_public_only_correct=len(results)//2, correct_u2_only=sum(row["u2_only"] == row["gold"] for row in results),
                gold_counts=dict(Counter(row["gold"] for row in results)))


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
