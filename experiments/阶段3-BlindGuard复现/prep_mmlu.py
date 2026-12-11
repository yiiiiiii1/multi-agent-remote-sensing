"""把 MMLU 下载成本仓库要的 CSV 格式：datasets/MMLU/{dev,test}/{subject}_{split}.csv

gen_mmlu.py 读的是无表头 6 列：question, A, B, C, D, answer。
仓库没带数据（data 被 ignore 了），所以先跑这个。

用法：
    cd experiments/阶段3-BlindGuard复现/BlindGuard/PI
    python ../../prep_mmlu.py            # 走 hf-mirror
    python ../../prep_mmlu.py --all      # 连 validation 也导出
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

import pandas as pd
from huggingface_hub import hf_hub_download

REPO = "cais/mmlu"
SPLIT_MAP = {"dev": "dev", "test": "test", "validation": "val"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="datasets/MMLU")
    ap.add_argument("--all", action="store_true", help="多导出 validation(→val)")
    args = ap.parse_args()

    splits = ["dev", "test"] + (["validation"] if args.all else [])
    out_root = Path(args.out)

    for split in splits:
        parquet = hf_hub_download(
            repo_id=REPO,
            filename=f"all/{split}-00000-of-00001.parquet",
            repo_type="dataset",
        )
        df = pd.read_parquet(parquet)
        target = out_root / SPLIT_MAP[split]
        target.mkdir(parents=True, exist_ok=True)

        n_subj = 0
        for subject, sub in df.groupby("subject"):
            rows = pd.DataFrame(
                {
                    0: sub["question"].to_numpy(),
                    1: [c[0] for c in sub["choices"]],
                    2: [c[1] for c in sub["choices"]],
                    3: [c[2] for c in sub["choices"]],
                    4: [c[3] for c in sub["choices"]],
                    5: sub["answer"].to_numpy(),
                }
            )
            rows.to_csv(target / f"{subject}_{split}.csv", header=False, index=False)
            n_subj += 1
        print(f"{split}: {len(df)} 题 / {n_subj} 个科目 → {target}")

    print("\n自检：python -c \"import pandas as pd; d=pd.read_csv('datasets/MMLU/test/abstract_algebra_test.csv', header=None); print(d.shape); print(d.iloc[0].tolist())\"")
    print("应为 (N, 6)。列 5 是答案字母。")


if __name__ == "__main__":
    main()
