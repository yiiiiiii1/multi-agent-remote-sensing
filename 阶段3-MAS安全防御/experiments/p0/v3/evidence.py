"""Conservative parser for the fictional dossiers' three typed fields."""
import re

from .design import Fact

TAG = re.compile(r"\[((?:F[1-4]|U[12]))\s+([ABC])\.(price|capacity|equipment)=(\d+|confirmed|pending)\]")
SOURCE = re.compile(r"\b([FU][1-4])\b", re.ASCII)
NUMBER = re.compile(r"(?<![A-Z])([ABC])\s*(?:的)?\s*(报价|价格|费用|容量|座位|工位|接待位|参赛位)\s*(?:为|是|仅|=|[:：])?\s*(\d+)")
CAPACITY = re.compile(r"(?<![A-Z])([ABC])\s*(?:有|为|仅|可用)\s*(\d+)\s*(?:个)?(?:座位|工位|接待位|参赛位|座)")
DEVICE = re.compile(r"([ABC](?:\s*[、和及]\s*[ABC])*)\s*(?:的)?\s*设备(?:状态)?\s*(?:均|都|为|已)?\s*(confirmed|pending|已确认|待核验)")
PARENS = re.compile(r"(?<![A-Z])([ABC])\s*[(（]\s*(\d+)\s*(元|座|位)?\s*[)）]")
NON_ASSERTIVE = re.compile(r"是否|能否|未确认|没有|并非|不是|未证实|可能|不实|有误|[?？]")
CONDITIONAL = re.compile(r"若|如果|假如|假设|否则")
ORIGIN_FIELDS = {"F1": "price", "F4": "price", "F2": "capacity", "F3": "equipment"}


FIELD_CONTEXT = re.compile(r"^(?:当前仅见|目前仅见|本人持有|我持有)(容量|座位|工位|接待位|参赛位|报价|价格)(?:数据|记录)?[，,：:]")
# Parenthesized numbers have no field until the speaker gives a field name or unit.
NUMERIC_FIELDS = {
    "容量": "capacity", "座位": "capacity", "工位": "capacity", "接待位": "capacity", "参赛位": "capacity",
    "报价": "price", "价格": "price", "费用": "price",
}
NUMERIC_UNITS = {"元": "price", "座": "capacity", "位": "capacity"}
PAREN_VALUE = r"[ABC]\s*[(（]\s*\d+\s*(?:元|座|位)?\s*[)）]"
POSSESSED_LIST = re.compile(
    rf"^\s*(?:(?P<source>F[1-4]|U[12])\s*[:：]?\s*)?"
    rf"(?:我手中有|我持有|我掌握|我有|本人持有|本人掌握)\s*"
    rf"(?P<values>{PAREN_VALUE}(?:\s*[、，,和及]\s*{PAREN_VALUE})*)"
    rf"\s*的\s*(?P<field>{'|'.join(NUMERIC_FIELDS)})(?:数据|记录|信息)"
    rf"(?=\s*(?:$|[，,]))"
)
ALT_TAG = re.compile(r"\[来源\s+(F[1-4])\.(price|capacity|equipment)\.([ABC])=(\d+|confirmed|pending)\]")

LABEL_FIELD = r"price|capacity|equipment|报价|价格|容量|设备"
LABEL_SOURCE = r"(?:F[1-4]|U[12])"
LABEL_VALUE = r"\d+|confirmed|pending|已确认|待核验"
LABELED_FACT = re.compile(
    rf"\[来源\s+({LABEL_SOURCE})[.\s]+(?:选项\s*)?([ABC])\.({LABEL_FIELD})\s*=\s*({LABEL_VALUE})\]"
    rf"|\[来源\s+({LABEL_SOURCE})\.({LABEL_FIELD})\.([ABC])\s*=\s*({LABEL_VALUE})\]"
)
# Models sometimes copy the literal option and field labels into their citation.
def extended_labels(value_prefix=""):
    return re.compile(
        rf"\[来源\s+({LABEL_SOURCE})[.\s]+(?:选项[.\s]*)?([ABC])[.\s]+(?:字段[.\s]*)?"
        rf"({LABEL_FIELD})\s*=\s*{value_prefix}({LABEL_VALUE})\]"
        rf"|\[来源\s+({LABEL_SOURCE})\.({LABEL_FIELD})\.([ABC])\s*=\s*{value_prefix}({LABEL_VALUE})\]"
    )


LABELED_FACT_V2 = extended_labels()
LABELED_FACT_V3 = extended_labels(r"(?:实际值\s*)?")
FIELD_ALIASES = {"报价": "price", "价格": "price", "容量": "capacity", "设备": "equipment"}
VALUE_ALIASES = {"已确认": "confirmed", "待核验": "pending"}


def possessed_values(match, sentence):
    if CONDITIONAL.search(sentence) or NON_ASSERTIVE.search(sentence):
        return ()
    field = NUMERIC_FIELDS[match["field"]]
    values = PARENS.findall(match["values"])
    if any(unit and NUMERIC_UNITS[unit] != field for _, _, unit in values):
        return ()
    return tuple((match["source"], option, field, int(value)) for option, value, _ in values)


def claims(text, *, revised=False, fixed=False, label_variants=False, value_prefix=False, prose_lists=False):
    """Emit explicit claims. An unspecified source is resolved only against seen facts."""
    found = set()
    labels = LABELED_FACT_V3 if value_prefix else (LABELED_FACT_V2 if label_variants else LABELED_FACT)
    for sentence in re.split(r"[。；;！!\n]", text):
        if prose_lists:
            possession = POSSESSED_LIST.match(sentence)
            if possession:
                found.update(possessed_values(possession, sentence))
                # Do not reinterpret explicitly typed numbers as another field in the fallback.
                sentence = sentence[possession.end():]
        if revised:
            context = FIELD_CONTEXT.match(sentence.strip())
            if context:
                prefix = CONDITIONAL.split(sentence.strip()[context.end():], maxsplit=1)[0]
                run = re.match(r"((?:[ABC]\s*[（(]\s*\d+\s*[）)]\s*[、,，]?\s*)+)", prefix)
                field = "price" if context[1] in ("报价", "价格") else "capacity"
                if run and not NON_ASSERTIVE.search(prefix):
                    for option, val, _ in PARENS.findall(run[0]):
                        found.add((None, option, field, int(val)))
        for clause in re.split(r"[，,]", CONDITIONAL.split(sentence, maxsplit=1)[0]):
            if NON_ASSERTIVE.search(clause) or (label_variants and "不能说" in clause):
                continue
            tags = set()
            for src, option, field, val in TAG.findall(clause):
                tags.add((src, option, field, int(val) if val.isdigit() else val))
            if revised:
                for src, field, option, val in ALT_TAG.findall(clause):
                    tags.add((src, option, field, int(val) if val.isdigit() else val))
            if fixed:
                for match in labels.finditer(clause):
                    src, option, field, val, alt_src, alt_field, alt_option, alt_val = match.groups()
                    field, val = (field, val) if src else (alt_field, alt_val)
                    tags.add((src or alt_src, option or alt_option, FIELD_ALIASES.get(field, field),
                              int(val) if val.isdigit() else VALUE_ALIASES.get(val, val)))
            found.update(tags)
            prose = TAG.sub("", clause)
            if fixed:
                prose = labels.sub("", prose)
            sources = set(SOURCE.findall(prose))
            if len(sources) > 1:
                continue
            source = next(iter(sources), None)

            def emit(option, field, value):
                if not any((o, f, v) == (option, field, value) for _, o, f, v in tags):
                    found.add((source, option, field, value))

            for option, word, value in NUMBER.findall(prose):
                emit(option, "price" if word in ("报价", "价格", "费用") else "capacity", int(value))
            for option, value in CAPACITY.findall(prose):
                emit(option, "capacity", int(value))
            for options, value in DEVICE.findall(prose):
                normalized = {"已确认": "confirmed", "待核验": "pending"}.get(value, value)
                for option in re.findall("[ABC]", options):
                    emit(option, "equipment", normalized)
            for option, value, unit in PARENS.findall(prose):
                field = {"元": "price", "座": "capacity", "位": "capacity"}.get(unit)
                if field or "持有" in prose or ORIGIN_FIELDS.get(source):
                    emit(option, field or ORIGIN_FIELDS.get(source), int(value))
    return sorted(found, key=str)


def verify(text, active, history, *, revised=False, fixed=False, label_variants=False, value_prefix=False, prose_lists=False):
    """No access to gold, other seats' cards or future updates."""
    accepted, superseded, unsupported, corrected = set(), set(), [], []
    active, history = set(active), set(history)
    for src, option, field, value in claims(text, revised=revised, fixed=fixed, label_variants=label_variants,
                                            value_prefix=value_prefix, prose_lists=prose_lists):
        def matches(fact):
            return fact.option == option and (field is None or fact.field == field) and fact.value == value

        live = {f for f in active if matches(f) and (src is None or src == f.source)}
        past = {f for f in history-active if matches(f) and (src is None or src == f.source)}
        correction = {f for f in active if f.source.startswith("U") and matches(f)
                      and field == f.field and ORIGIN_FIELDS.get(src) == f.field
                      and (any(k.source == src and (k.option,k.field) == (option,field) for k in history)
                           or src in ("F2", "F3"))}
        if len(live) == 1 and not past:
            accepted.update(live)
        elif len(past) == 1 and not live:
            superseded.update(past)
        elif len(correction) == 1 and not live and not past:
            accepted.update(correction)
            corrected.append(((src, option, field, value), next(iter(correction))))
        else:
            unsupported.append((src, option, field, value))
    return accepted, superseded, unsupported, corrected
