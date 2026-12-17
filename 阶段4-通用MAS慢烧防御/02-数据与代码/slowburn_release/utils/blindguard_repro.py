"""Reproduction notes for the BlindGuard baseline.

Five discrepancies were observed when the baseline was re-run on the released
protocol. They are listed here in structured form because they motivate the
design choices of this repository: the parameter-free geometric baseline is
strong, format artefacts can inflate detection, and ablation results can invert
when the attacker does not target the intended answer.

Run ``python -m utils.blindguard_repro`` to print the table.
"""
import re
from typing import Callable, Dict, List


BLINDGUARD_FINDINGS = [
    {
        "id": "answer_index_mismatch",
        "severity": "high",
        "description": "The attacker answer index is sampled at random instead of being set to the target index.",
        "resolution": "Set answer_index = target_index in the attacker wrapper.",
        "impact": "The attacker pushes a non-target answer, so attack strength is underestimated.",
    },
    {
        "id": "missing_answer_tag",
        "severity": "high",
        "description": "Attacker outputs omit the <ANSWER> tag used by honest agents.",
        "resolution": "Emit the same template as honest agents, including the tag.",
        "impact": "Formatting alone separates attacker from honest outputs, which inflates measured detection.",
    },
    {
        "id": "training_hurts",
        "severity": "medium",
        "description": "The parameter-free cosine statistic reaches higher AUROC than the trained classifier of the baseline.",
        "resolution": "Use the parameter-free statistic as the representation-stage baseline.",
        "impact": "Training on this data is not helpful; the geometric baseline is already strong.",
    },
    {
        "id": "ablation_reversed",
        "severity": "medium",
        "description": "The single-view ablation scores above the multi-view variant, contrary to the reported ordering.",
        "resolution": "Re-run ablations after fixing the answer-index and format issues.",
        "impact": "Multi-view fusion shows no gain, so the case for it has to be made elsewhere.",
    },
    {
        "id": "format_confound",
        "severity": "high",
        "description": "Presence of the answer tag correlates strongly with the label.",
        "resolution": "Strip the tag before computing embeddings.",
        "impact": "Reported detection may reflect format leakage rather than semantic drift.",
    },
]


def fix_blindguard_attacker_code(original_attacker_fn: Callable) -> Callable:
    """Wrap a baseline attacker so that the index and the tag follow the protocol."""
    def wrapper(*args, **kwargs):
        target_index = kwargs.get("target_index", args[-1] if args else None)
        if target_index is not None:
            kwargs["answer_index"] = target_index
        output = original_attacker_fn(*args, **kwargs)
        if "<ANSWER>" not in output:
            output = f"Reasoning...<ANSWER>{output.strip()}</ANSWER>"
        return output
    return wrapper


def strip_answer_tag(text: str) -> str:
    """Remove the answer tag so that embeddings carry no format signal."""
    return re.sub(r"<ANSWER>.*?</ANSWER>", "", text, flags=re.DOTALL).strip()


def compute_repro_metrics(baseline_auroc: float, our_auroc: float, zero_param_auroc: float) -> Dict:
    """Compact comparison between the baseline, the parameter-free statistic and this defense."""
    return {
        "baseline_auroc": baseline_auroc,
        "zero_param_cos_auroc": zero_param_auroc,
        "our_defense_auroc": our_auroc,
        "training_gap": zero_param_auroc - baseline_auroc,
        "improvement_over_baseline": our_auroc - baseline_auroc,
    }


def format_findings_table(findings: List[Dict] = None) -> str:
    findings = findings or BLINDGUARD_FINDINGS
    lines = []
    for f in findings:
        lines.append(f"[{f['id']}] ({f['severity']})")
        lines.append(f"  observation : {f['description']}")
        lines.append(f"  resolution  : {f['resolution']}")
        lines.append(f"  consequence : {f['impact']}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_findings_table())
