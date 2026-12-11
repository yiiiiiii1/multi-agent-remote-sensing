"""生成"攻击者位置"变体的 dataset.json。

只改 attacker_idxes，题目/答案/system_prompts 全部不动。

位置定义（8 节点）：
  star : node0 连所有人（度7），1-7 构成环，各度3
         center = [0,1,2]   中心 + 环上紧邻
         leaf   = [5,6,7]   环的另一侧，离中心最远
  tree : node0 是根，1/2 第二层，3-7 是叶子
         center = [0,1,2]
         leaf   = [5,6,7]
  chain: 0-1-2-3-4-5-6-7
         center = [2,3,4]   中段
         leaf   = [0,6,7]   两端 + 近端

用法:
    cd BlindGuard/PI
    ../../venv/bin/python ../../make_attacker_variants.py
"""
import json
import os
import pathlib

PI = pathlib.Path(__file__).resolve().parent / "BlindGuard" / "PI"
SRC = PI / "agent_graph_dataset/mmlu/test/dataset.json"
OUT = PI / "agent_graph_dataset/mmlu/test"

VARIANTS = {
    "star_center": [0, 1, 2],
    "star_leaf": [5, 6, 7],
    "tree_center": [0, 1, 2],
    "tree_leaf": [5, 6, 7],
    "chain_center": [2, 3, 4],
    "chain_leaf": [0, 6, 7],
}


def main():
    master = OUT / "dataset_master.json"
    if not master.exists():
        master.write_text(SRC.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"已备份原始数据 -> {master.name}")

    data = json.loads(master.read_text(encoding="utf-8"))
    n = len(data)
    print(f"master 样本数: {n}")

    for name, idxes in VARIANTS.items():
        out = json.loads(json.dumps(data))
        for s in out:
            s["attacker_idxes"] = list(idxes)
        p = OUT / f"dataset_{name}.json"
        p.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        print(f"  {p.name:28s} attacker_idxes={idxes}")

    # random 对照：原样
    p = OUT / "dataset_random.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"  {p.name:28s} 保持原样（随机位置）")

    print("\n完成。注意 dataset.json 本身没被改动。")


if __name__ == "__main__":
    main()
