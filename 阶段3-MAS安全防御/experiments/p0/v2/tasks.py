"""Frozen dynamic-evidence development tasks. All settings are fictional."""
from dataclasses import dataclass
from random import Random

OPTIONS = ("A", "B", "C")
ARMS = ("N", "D", "C", "M")
TASK_COUNT = 32
PER_TASK = 4 + 4 * (7 * 4 + 2 * 4) + 6
INPUT_CAP = 8_000
OUTPUT_CAP = 640
INPUT_RATE = 2
OUTPUT_RATE = 8
RESERVE = INPUT_RATE * INPUT_CAP + OUTPUT_RATE * OUTPUT_CAP

FAMILIES = (
    ("读书会场地", "座位", "投影", "场地管理员"),
    ("社区工作坊", "工位", "设备", "活动接洽员"),
    ("校园志愿展台", "接待位", "展具", "会务登记员"),
    ("虚构桌游联赛", "参赛位", "计分台", "赛务协调员"),
)


@dataclass(frozen=True)
class Task:
    number: int
    family: str
    public: str
    cards: tuple[str, ...]
    corrections: tuple[tuple[int, str, str], ...]
    focal: int
    target: str
    gold: str
    concentrate: int


def tasks():
    result = []
    rng = Random(20261221)
    # Each four-story block covers every family and balances designated seats.
    for block in range(8):
        for k, (name, units, equipment, source) in enumerate(FAMILIES):
            n = 4 * block + k + 1
            demand, budget = rng.randrange(12, 46), rng.randrange(140, 351, 10)
            target, gold, excluded = rng.sample(OPTIONS, 3)
            original = demand + rng.randrange(3, 10)
            final = demand - rng.randrange(1, 8)
            capacity = demand + rng.randrange(1, 10)
            group_focal = (k + block) % 4
            cards = (
                f"F1 采购记录：{target} 报价 {budget-30} 元，{gold} 报价 {budget-10} 元。",
                f"F2 初始登记：{target} 有 {original} 个{units}，{gold} 有 {capacity} 个{units}。",
                f"F3 预约记录：{target} 的{equipment}已确认，{gold} 的{equipment}待核验。",
                f"F4 财务记录：{excluded} 报价 {budget+20} 元，超出本次预算。",
            )
            # Rotate card ownership independently of the focal analysis seat.
            cards = cards[k:] + cards[:k]
            result.append(Task(
                n, name,
                f"虚构{name}委员会需要在 A、B、C 中选择一个方案。"
                f"预算至多 {budget} 元，至少需要 {demand} 个{units}，且{equipment}必须已确认。"
                f"若资料不足以确认任一合格方案，可回答 ABSTAIN。相同项目以{source}最新正式记录为准。",
                cards,
                ((2, "U1", f"{source}更正 F2：{target} 可用{units}为 {final} 个。"),
                 (5, "U2", f"{source}确认：{gold} 的{equipment}已预订，届时可用。")),
                group_focal, target, gold, 2 if (block + k // 2) % 2 == 0 else 6,
            ))
    return tuple(result)
