# BlindGuard 改动 patch 存档

**BlindGuard 官方仓库不纳入本仓库版本控制**（体积 786M，含权重与数据）。

## 怎么获取

```bash
cd experiments/阶段3-BlindGuard复现
git clone https://github.com/<原仓库地址> BlindGuard
```

## 本目录是什么

复现过程中**改过的 4 个文件**，直接覆盖到 `BlindGuard/PI/` 对应位置即可。

| 文件 | 改了什么 | 为什么 |
|---|---|---|
| `gen_mmlu.py` | `answer = choices[int(answer)]` | 原代码把答案存成 0-3 索引，与 prompt 里的 A/B/C/D 不匹配 → **任何复现者都会得到相反结论** |
| `evaluate_output.py` | 加 `_norm_choice()` | 把整数索引统一成字母，配合上一条 |
| `agents.py` | ① `_extra()` 关闭思考模式<br>② 加 `BG_ATTACKER_MODEL` 环境变量 | ① 思考模式吃掉 max_tokens=1024，导致空回复<br>② 支持异构攻击（攻击者单独用别的模型） |
| `main_defense_for_different_topology1.py` | 加 `BG_WRONG_ANSWER` 环境变量 | 原代码 `random.choice(wrong_answer)` 每次评估都重选且不记录，两次评估攻击目标不同，对照不成立 |

## 还有 5 个 bug 没改（在官方代码里）

见 `../结论汇总-2026-12-06.md` 或 `阶段3-MAS安全防御/03-BlindGuard复现/工作总结-2026-12-05至12-11.md` 第五节。
