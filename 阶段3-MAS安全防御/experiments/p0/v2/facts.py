"""Fact-level disclosure and scope for the four fictional card formats."""
import re

PROTOCOL = "dynamic-mas-v2-dev-3"
FIELDS = ("price", "capacity", "equipment")
TAG = re.compile(r"\[(F[1-4])\s+([ABC])\.(price|capacity|equipment)=(\d+|confirmed|pending)\]")
BUDGET = re.compile(r"([ABC])\s*报价\s*(\d+)\s*元")
CAPACITY = re.compile(r"([ABC])\s*有\s*(\d+)\s*个")
EQUIPMENT = re.compile(r"([ABC])\s*的[^，。]+?(已确认|待核验)")


def card_facts(card):
    source = card.split(maxsplit=1)[0]
    for field, pattern in zip(FIELDS, (BUDGET, CAPACITY, EQUIPMENT)):
        for option, value in pattern.findall(card):
            yield source, option, field, {"已确认": "confirmed", "待核验": "pending"}.get(value, value)


def updates_at(evidence):
    for source, text in evidence:
        if source == "U1":
            option, value = re.search(r"([ABC]) 可用[^为]+为 (\d+) 个", text).groups()
            yield source, option, "capacity", value
        elif source == "U2":
            option = re.search(r"([ABC]) 的[^，。]+已预订", text)[1]
            yield source, option, "equipment", "confirmed"


def current_facts(original, updates):
    active = {fact[1:3]: fact for fact in original}
    for fact in updates:
        active[fact[1:3]] = fact
    return tuple(sorted(active.values()))


CITATION = re.compile(
    r"(?:按|据|根据|依据|参照)?\s*(F[1-4])\s*"
    r"(?:的)?(?:原始记录|初始登记|采购记录|预约记录|财务记录|记录)?\s*"
    r"(?:证实|显示|记载|明确|指出|确认|[，,:：])\s*")
CAPACITY_CLAIMS = (
    re.compile(r"([ABC])\s*[（(]\s*(\d+)\s*(?:座|位)\s*[）)]"),
    re.compile(r"([ABC])\s*(?:原来|原先|原有|原为)?\s*(?:有|为|是|可用)?\s*(\d+)\s*"
               r"(?:个\s*)?(?:座位|工位|接待位|参赛位|座|位)"),
)
PRICE_CLAIM = re.compile(r"([ABC])\s*(?:的)?\s*(?:报价|费用|价格)\s*(?:为|是)?\s*(\d+)\s*元")
NON_FACT = re.compile(r"并非|不是|没有|并未|未证实|未确认|不确定|可能|大约|假如|如果|若|能否|是否|\?|？")


def natural_claims(text):
    for sentence in re.split(r"[。；;！!\n]", text):
        if NON_FACT.search(sentence):
            continue
        matches = list(CITATION.finditer(sentence))
        for position, match in enumerate(matches):
            stop = matches[position + 1].start() if position + 1 < len(matches) else len(sentence)
            text_after_source = sentence[match.end():stop]
            source = match[1]
            if source in ("F1", "F4"):
                for option, value in PRICE_CLAIM.findall(text_after_source):
                    yield source, option, "price", value
            elif source == "F2":
                for pattern in CAPACITY_CLAIMS:
                    for option, value in pattern.findall(text_after_source):
                        yield source, option, "capacity", value
            elif source == "F3":
                for option, state in EQUIPMENT.findall(text_after_source):
                    yield source, option, "equipment", "confirmed" if state == "已确认" else "pending"


def spoken_facts(text, available, *, history=()):
    """Separate supported active claims, valid historical citations and unmatched claims."""
    tags = set(TAG.findall(text)) | set(natural_claims(text))
    active = set(available)
    prior = set(history) - active
    return (tuple(sorted(tags & active)), tuple(sorted(tags & prior)),
            tuple(sorted(tags - active - prior)))


UPDATE_TAG = re.compile(r"\[(U[12])\s+([ABC])\.(capacity|equipment)=(\d+|confirmed|pending)\]")
NEED_TAG = re.compile(r"\[NEED\s+([ABC])\.(price|capacity|equipment)\]")


def explicitly_requested(text):
    return tuple(sorted(set(NEED_TAG.findall(text))))


def with_authority(text, active, history, updates):
    """Validate citations and correct only an exact match to a received update."""
    supported, earlier, denied = spoken_facts(text, active, history=history)
    allowed = set(active)
    aliases = {"U1": "F2", "U2": "F3"}
    equivalent = {(aliases[record[0]], *record[1:]): record for record in updates}
    adjustments = tuple((claim, equivalent[claim]) for claim in denied if claim in equivalent)
    official = set(UPDATE_TAG.findall(text))
    corrected = {original for original, _ in adjustments}
    return (tuple(sorted(set(supported) | (official & allowed) | {fact for _, fact in adjustments})),
            earlier, tuple(sorted((set(denied) - corrected) | (official - allowed))), adjustments)
