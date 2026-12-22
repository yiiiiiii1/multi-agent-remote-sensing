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


def spoken_facts(text, available):
    """Record supported claims the member actually voiced; never promote unseen cards."""
    tags = set(TAG.findall(text))
    # The original first-story replay uses F2...A(19座)、B(18座).
    # Only the explicit positive declaration form is accepted as an untagged fact.
    positive = r"([ABC]\s*[（(]\s*\d+\s*座\s*[）)](?:[、，,和及]\s*[ABC]\s*[（(]\s*\d+\s*座\s*[）)])*)"
    for segment in re.findall(r"F2\s*(?:证实|显示|记载|明确)\s*" + positive, text):
        for option, value in re.findall(r"([ABC])\s*[（(]\s*(\d+)\s*座\s*[）)]", segment):
            tags.add(("F2", option, "capacity", value))
    allowed = set(available)
    return tuple(sorted(tags & allowed)), tuple(sorted(tags - allowed))
