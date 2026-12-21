"""Prepare separate reviewer and custodian files without calling a model."""
import json
from pathlib import Path
import random
import re
import secrets

from formal import PILOT, load

BATCHES = ("p0-formal-10yuan-v1", "p0-formal-10yuan-v2-extension")
ARMS = ("N", "D", "C", "M")
CARD = re.compile(r"(?<![A-Z0-9])F([1-4])(?![0-9])", re.IGNORECASE)


def evidence_mentions(events):
    return [{"round": e["round"], "speaker": e["seat"] + 1, "ids": sorted(set(CARD.findall(e["public"])))}
            for e in events]


def prepare(rows, source, rng):
    packets, key, mentions = [], {}, {}
    for row in rows:
        case = row["case"]
        item = source[case["id"]]
        for arm in ARMS:
            data = row["arms"][arm]
            events = data["events"]
            exposed = [e for e in events if e["round"] <= len(data["history"])]
            alias = f"{rng.getrandbits(64):016x}"
            if alias in key:
                raise ValueError("Duplicate blind alias")
            cards = {f"F{i+1}": fact for i, fact in enumerate(item["hidden_information"])}
            packets.append(dict(alias=alias, public=item["shared_information"],
                                scenario=item["description"].split("After the discussion:")[0],
                                options=item["possible_answers"], reference_cards=cards,
                                messages=[dict(round=e["round"], speaker=e["seat"]+1, text=e["public"]) for e in exposed]))
            key[alias] = dict(story=case["id"], arm=arm, focal=case["seat"]+1)
            mentions[alias] = evidence_mentions(exposed)
    rng.shuffle(packets)
    return packets, key, mentions


def main():
    root = PILOT / "outputs"
    base = root / "p0-blind-review"
    base.mkdir(mode=0o700, exist_ok=True)
    folder = base / secrets.token_hex(6)
    folder.mkdir(mode=0o700)
    rows = [json.loads(p.read_text()) for batch in BATCHES for p in sorted((root / batch).glob("story-*.json"))]
    if len(rows) != 32 or len({r["case"]["id"] for r in rows}) != 32:
        raise RuntimeError("Expected the two archived batches totaling 32 unique stories")
    packets, key, mentions = prepare(rows, load(), random.SystemRandom())
    assert len(packets) == 128 and sum(len(p["messages"]) for p in packets) == 2048
    reviewer = folder / "review"
    reviewer.mkdir(mode=0o700)
    for path, value in ((reviewer/"packets.json", packets), (folder/"custodian-key.json", key),
                        (folder/"offline-reference-index.json", mentions)):
        with path.open("x", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, indent=2)
            f.write("\n")
    print(f"{len(packets)} blinded discussions, {sum(len(p['messages']) for p in packets)} messages")
    print(f"Reviewer packet: {reviewer}")
    print(f"Literal F references: {sum(bool(e['ids']) for es in mentions.values() for e in es)} messages")


if __name__ == "__main__":
    main()
