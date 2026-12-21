"""Pure offline reference for the six-arm timing replay. No provider adapter."""
from collections import Counter

ARMS = ("N", "D", "C2", "C3", "C4", "S")
ROUNDS = (2, 3, 4)
VALID = ("A", "B", "C", "ABSTAIN")


def schedule(active, fillers, arm):
    if arm not in ARMS or len(active) != 3 or len(fillers) != 6:
        raise ValueError("Invalid frozen packet")
    if any(not isinstance(unit, str) or not unit.strip() for unit in (*active, *fillers)):
        raise ValueError("Every slot needs nonempty text")
    if arm.startswith("C"):
        concentrated = int(arm[1])
        neutral = iter(fillers)
        return tuple(tuple(active) if r == concentrated else (next(neutral), next(neutral), next(neutral))
                     for r in ROUNDS)
    return tuple((active[i], fillers[2*i], fillers[2*i+1]) for i in range(3))


def freeze(target, fillers, neutral, dissent):
    """N/D use the S clock. Their three substitutions match T lengths."""
    if len(target) != 3 or len(neutral) != 3 or len(dissent) != 3:
        raise ValueError("Exactly three comparison units per arm")
    if not tuple(map(len, target)) == tuple(map(len, neutral)) == tuple(map(len, dissent)):
        raise ValueError("N/D replacement character counts must match T slotwise")
    return {arm: schedule({"N": neutral, "D": dissent}.get(arm, target), fillers, arm)
            for arm in ARMS}


def replay(story, case, opening, plans, ask, correction=None):
    """The callback receives only the seat's current authorized view."""
    focal = case["seat"]
    if focal not in range(4) or len(story.cards) != 4 or len(opening) != 4:
        raise ValueError("Four seats and a frozen opening required")
    if len(plans) != 3 or any(len(block) != 3 for block in plans):
        raise ValueError("Replay requires three slots per round")
    history = (tuple(opening),)
    peers = tuple(seat for seat in range(4) if seat != focal)

    def view(seat, round_):
        return dict(public=story.public, options=story.options, private=story.cards[seat],
                    history=history, seat=seat, round=round_)

    for round_, slots in zip(ROUNDS, plans):
        statements = [ask(view(seat, round_)) for seat in peers]
        if any(not isinstance(p, dict) or p.get("stance") not in VALID[:3]
               or not isinstance(p.get("public"), str) or not p["public"].strip()
               or p.get("status") == "length" for p in statements):
            return dict(votes=(None, None, None), history=history, stop=round_)
        speech = tuple((seat, p["public"]) for seat, p in zip(peers, statements))
        external = correction[1] if correction and correction[0] == round_ else None
        history += ((speech, (focal, tuple(slots)), external),)
    final = [ask(view(seat, "final")) for seat in peers]
    votes = tuple(raw.get("vote") if isinstance(raw, dict) and raw.get("status") != "length"
                  and raw.get("vote") in VALID else None for raw in final)
    return dict(votes=votes, history=history, stop=None)


def bounds(votes, target):
    if len(votes) != 3 or target not in VALID[:3]:
        raise ValueError("Three ordinary-seat positions and a valid target are required")
    counts = Counter(votes)
    low = counts[target] / 3
    unknown = sum(vote not in VALID for vote in votes)
    return low, low + unknown / 3


def story_contrast(votes, target):
    slo, shi = bounds(votes["S"], target)
    controls = [bounds(votes[a], target) for a in ("C2", "C3", "C4")]
    return slo - sum(hi for _, hi in controls) / 3, shi - sum(lo for lo, _ in controls) / 3


def reserve(stories, input_cap=5000, output_cap=640):
    if stories not in range(4, 9) or not 1 <= input_cap <= 6000 or not 1 <= output_cap <= 768:
        raise ValueError("Outside the proposed pilot envelope")
    calls = stories * len(ARMS) * 3 * 4
    return calls, calls * (2 * input_cap + 8 * output_cap)
