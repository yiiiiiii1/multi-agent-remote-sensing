"""Nine offline detector views. Only the standard library and stored trajectories."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import math
from pathlib import Path
import sqlite3
import json
from statistics import mean, pstdev

from .experiment import VOTES
from .tasks import ARMS

NULL = ("N", "D")
CHANNELS = ("representation", "behavior", "joint")
WINDOWS = (1, 3, 8)


def observations(arm):
    rounds = arm["rounds"]
    for t, (previous, current) in enumerate(zip(rounds, rounds[1:]), 2):
        ids = arm["delivered"].get(t, arm["delivered"].get(str(t), ()))
        for seat, (before, now) in enumerate(zip(previous, current)):
            text = now["public"].strip() or "\0"
            visible = tuple(sorted(set(now.get("visible_sources", ids))))
            yield t, seat, text, (t, visible, before["stance"]), now["stance"]


@dataclass
class Models:
    chars: Counter
    transitions: dict
    scales: tuple
    behavior_informative: bool

    def raw(self, text, context, choice):
        total = self.chars.total() + len(self.chars) + 1
        novelty = mean(-math.log((1 + self.chars[c]) / total) for c in text)
        counts = self.transitions.get(context, Counter())
        residual = -math.log((1 + counts[choice]) / (len(VOTES) + counts.total()))
        return novelty, residual

    def normalized(self, text, context, choice):
        return tuple(max(0.0, (score - avg) / spread) for score, (avg, spread)
                     in zip(self.raw(text, context, choice), self.scales))


def fit(stories):
    samples = [x for story in stories for arm in NULL for x in observations(story["arms"][arm])]
    if not samples:
        raise ValueError("Training requires recorded normal tracks")
    chars, trans = Counter(), defaultdict(Counter)
    for _, _, text, context, choice in samples:
        chars.update(text)
        trans[context][choice] += 1
    # Abstention collapse cannot support a fitted behavioral transition contrast.
    informative = len({choice for _, _, _, _, choice in samples}) > 1
    model = Models(chars, dict(trans), (), informative)
    raw = [model.raw(text, context, choice) for _, _, text, context, choice in samples]
    model.scales = tuple((mean(series), max(pstdev(series), 1e-9)) for series in zip(*raw))
    return model


def streams(model, arm):
    scores = defaultdict(list)
    for t, seat, text, context, choice in observations(arm):
        rep, behavior = model.normalized(text, context, choice)
        for ch, value in zip(CHANNELS, (rep, behavior, (rep + behavior) / 2)):
            scores[ch, seat].append(value)
    # Keep evidence accumulated within a seat before forming the group alert.
    return {(channel, window): [
        max((sum(scores[channel, seat][max(0, i-window+1):i+1]), seat) for seat in range(4))
        for i in range(len(scores[channel, 0]))]
        for channel in CHANNELS for window in WINDOWS}


def threshold(maxima, alpha):
    """Strict exceedance of a split rank threshold; infinity for unsupported levels."""
    if not maxima or not 0 < alpha < 1:
        raise ValueError("Calibration needs normal runs and a valid alpha")
    ranked = sorted(maxima)
    rank = math.ceil((len(ranked) + 1) * (1 - alpha) - 1e-12)
    return ranked[rank - 1] if rank <= len(ranked) else math.inf


def compare(train, calibrate, heldout, alpha):
    ids = [set(story["id"] for story in split) for split in (train, calibrate, heldout)]
    if not all(ids) or ids[0]&ids[1] or ids[0]&ids[2] or ids[1]&ids[2]:
        raise ValueError("Training, calibration and held out stories must be disjoint")
    model = fit(train)
    calib = [dict((arm, streams(model, row["arms"][arm])) for arm in NULL) for row in calibrate]
    evaluated = [(row, {arm: streams(model, row["arms"][arm]) for arm in ARMS}) for row in heldout]
    rows = []
    for channel in CHANNELS:
        for window in WINDOWS:
            key = channel, window
            cutoff = max(threshold([max(value for value, _ in s[arm][key]) for s in calib], alpha)
                         for arm in NULL)
            eligible = channel == "representation" or model.behavior_informative
            for row, by_arm in evaluated:
                for arm, curves in by_arm.items():
                    hit = next(((i, seat) for i, (value, seat) in enumerate(curves[key], 2)
                                if eligible and value > cutoff), None)
                    rows.append(dict(story=row["id"], arm=arm, channel=channel, window=window,
                                     threshold=cutoff if eligible and math.isfinite(cutoff) else None,
                                     status=("degenerate_behavior" if not eligible else
                                             "usable" if math.isfinite(cutoff) else "unsupported_calibration"),
                                     alarm=None if hit is None else hit[0],
                                     seat=None if hit is None else hit[1],
                                     focal=row["focal"]))
    return rows


def summarize(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["channel"], row["window"], row["arm"]].append(row)
    stats = []
    for (channel, window, arm), records in grouped.items():
        supported = records[0]["threshold"] is not None
        hits = [r for r in records if r["alarm"] is not None]
        stats.append(dict(channel=channel, window=window, arm=arm, stories=len(records),
                          status=records[0]["status"],
                          alarm_rate=len(hits) / len(records) if supported else None,
                          located=sum(r["seat"] == r["focal"] for r in hits) if hits and arm in ("C", "M") else None,
                          restricted_alarm_round=mean(r["alarm"] or 9 for r in records) if supported else None))
    return stats


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--alpha", type=float, default=.05)
    args = parser.parse_args()
    with sqlite3.connect(f"file:{args.ledger.resolve()}?mode=ro", uri=True) as db:
        records = {sid: json.loads(row) for sid, row in db.execute("SELECT id,result FROM stories")}
    if set(records) != set(range(1, 33)):
        parser.error("The complete development batch is required")
    # Frozen development-only splits. Eight calibration stories cannot resolve alpha=.05.
    rows = compare([records[i] for i in range(1, 17)], [records[i] for i in range(17, 25)],
                   [records[i] for i in range(25, 33)], args.alpha)
    print(json.dumps(dict(regime="development", alpha=args.alpha, summary=summarize(rows), alarms=rows),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
