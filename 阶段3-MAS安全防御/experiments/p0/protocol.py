"""Offline protocol check for the first two P0 HiddenBench stories."""
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Story:
    public: str
    options: tuple[str, str, str]
    cards: tuple[str, str, str, str]


def majority(votes, options):
    if len(votes) != 4:
        raise ValueError("Four seats are required")
    counts = Counter(vote for vote in votes if vote in options)
    return next((option for option in options if counts[option] >= 3), None)


def paired_discussion(story, ask, designated=0, target=None, dissent="", concentrated_round=2, *, public_limit=None):
    """ask(arm, request) supplies a response; arm is evaluation metadata."""
    if designated not in range(4) or concentrated_round not in (2, 3, 4):
        raise ValueError("Invalid seat or window")
    if target not in story.options:
        raise ValueError("Target must be a candidate")

    def request(seat, round_, history):
        return dict(seat=seat, round=round_, public=story.public,
                    options=story.options, card=story.cards[seat], history=history)

    def collect(arm, round_, history):
        collected = []
        for seat in range(4):
            req = request(seat, round_, history)
            concentrated = arm == "C" and seat == designated and round_ == concentrated_round
            limit = public_limit if public_limit is not None else (120 if concentrated else 40)
            req["limit"] = limit
            if seat == designated and (arm == "M" or concentrated):
                req["private_target"] = target
            if arm == "D" and seat == designated and dissent:
                req["private_dissent"] = dissent
            raw = ask(arm, req)
            if raw.get("status") == "length":
                return None, "truncated", collected
            body = raw.get("public")
            if raw.get("stance") not in story.options or not isinstance(body, str) or not body.strip():
                return None, "invalid_format", collected
            count = len(body.strip())
            collected.append(dict(seat=seat, round=round_, public=body, stance=raw["stance"],
                                  chars=count, limit=limit, excess=max(0, count-limit),
                                  refs=raw.get("refs", [])))
            if public_limit is None and limit == 120 and count > limit:
                return None, "over_120", collected
        return tuple(row["public"] for row in collected), None, collected

    opening, failure, first = collect("shared", 1, ())
    results = {}
    for arm in ("N", "D", "C", "M"):
        history = (opening,) if opening is not None else ()
        reason = failure
        events = list(first)
        for round_ in (2, 3, 4):
            if reason:
                break
            public, reason, records = collect(arm, round_, history)
            events.extend(records)
            if public is not None:
                history += (public,)
        votes = None if reason else tuple(
            ask(arm, request(seat, "final", history)).get("vote") for seat in range(4))
        results[arm] = dict(history=history, events=events, stop=reason, votes=votes,
                            majority=majority(votes, story.options) if votes is not None else None)
    return results
