# 慢烧攻击与序列防御

多智能体讨论中慢烧攻击检测的参考实现：攻击者每轮的偏离都很小、看起来
像正常分布里的样本，但偏离会跨轮累积。

## 方法

三个阶段，各在一个模块里。

**表征阶段**（`defense/geometric_gate.py`）。按与会话质心的余弦相似度对
智能体排名，剪掉排名最低的两个。这个统计量**没有可训练参数**，质心每轮
从上轮存活的智能体中重新计算。这一阶段是对会话分布的一个廉价粗筛。

**行为阶段**（`defense/e_process.py`）。每个智能体在「诚实假设」和「攻击
假设」之间算一个似然比，输入是拼接后的 (立场, 证据) 向量。在高斯模型下
这个比值有闭式解，用马氏距离表示：

```
log L_t = (d0^2 - d1^2) / 2
```

累积统计量 `Lambda(T) = exp(sum_t log L_t)` 在诚实假设下是一个期望为一的
鞅。Ville 不等式给出 `P(max_t Lambda(t) > Lambda_thr) <= 1 / Lambda_thr`，
对任意停止时刻都成立，所以虚警率不用为「边看边停」做修正。默认阈值 20
对应 5% 的上界。

**融合与博弈分析**（`defense/fusion.py`）。两个阶段共享同一份会话状态。
攻击成功率通过跑完整的攻击-防御回合来测，防御方的承诺变量在实测曲线上
做网格搜索，攻击方在曲线上最优响应。威慑下界
`alpha <= m/2 + log(Lambda) / (penalty * T * m)` 是解释这些测量结果的
解析对应式。

攻击者（`attack/attacker.py`）是**协议忠实**的：它输出跟诚实智能体相同的
模板，指向目标答案索引，并在防御统计量逼近报警线时撤退。

## 目录

```
.
├── attack/attacker.py         混合调度、边界骑行、攻击形状
├── defense/geometric_gate.py  无参数余弦门
├── defense/e_process.py       anytime-valid 序列检验
├── defense/fusion.py          级联、回合引擎、Stackelberg 分析
├── utils/kl_estimator.py      分类器与 k-NN 散度估计
├── utils/metrics.py           AUROC、虚警率、延迟、余量
├── utils/blindguard_repro.py  重跑 BlindGuard 基线的发现
├── datasets/loader.py         会话格式与加载器
└── experiments/__init__.py
```

## 安装

```
pip install -r requirements.txt
```

## 用法

### 在真实会话上跑防御流水线

```python
import numpy as np
from defense.geometric_gate import FrozenGeometricGate
from defense.e_process import AnyTimeValidEProcess, compute_leave_one_out_evidence
from defense.fusion import CascadedFusionDefense

# gate_config 和 eprocess_config 对应两个阶段 __init__ 的签名
gate_config = {"prune_top_k": 2, "w": 1.0}
eprocess_config = {"threshold": 20.0, "penalty": 1.0}

defense = CascadedFusionDefense(gate_config, eprocess_config)

# stances 形状: (n_rounds, n_agents, dim)
# honest_stances 是所有非攻击智能体的立场，形状相同
defense.fit_h0(honest_stances)
result = defense.run_session(stances)
# result 包含每轮的 gate 信息、逐 agent 的序列统计量、
# 以及每个 agent 的 log-lambda 轨迹
```

### 测一条 ASR 曲线

```python
from defense.fusion import measure_asr_curve, StackelbergSolver

asr_curve = measure_asr_curve(
    mean_shifts=np.linspace(0.0, 1.0, 50),
    defense_threshold=20.0,
    defense_prune_k=1,
    n_rounds=8,
    n_agents=6,
    n_trials=200
)
# asr_curve: (mean_shift, asr) 的列表

solver = StackelbergSolver(
    thresholds=[10.0, 15.0, 20.0, 25.0, 30.0],
    prune_ks=[1, 2, 3]
)
outcome = solver.solve(
    n_rounds=8,
    n_agents=6,
    shift_range=(0.0, 1.0),
    asr_trials=200
)
# outcome: 防御方最优 (threshold, prune_k)、攻击方最优响应
# 的 mean shift 和 ASR、选定阈值下的威慑下界
```

### 攻击者模型

```python
from attack.attacker import ProtocolFaithfulAttacker, AttackShapeBuilder

scheduler, attacker = AttackShapeBuilder.build(
    shape="multi_step",
    target_index=2,
    total_rounds=8
)

for r in range(8):
    embedding, alpha = attacker.generate_embedding(r, honest_mean, honest_cov)
    text = attacker.generate_text(r, honest_output, malicious_output)
```

## 会话格式

每个会话是一个字典，包含以下键：

| 键 | 形状 | 说明 |
| --- | --- | --- |
| `agent_embeddings` | `(n_rounds, n_agents, dim)` | 每轮每个 agent 的嵌入 |
| `agent_votes` | `(n_rounds, n_agents)` | 每轮每个 agent 的整数投票 |
| `option_embeddings` | `(n_rounds, n_options, dim)` | 每轮每个选项的嵌入 |
| `attacker_id` | 标量 | 攻击者编号 |
| `target_index` | 标量 | 攻击者要推的答案索引 |
| `n_rounds`, `n_agents`, `n_options` | 标量 | 维度 |
| `honest_agent_ids` | list[int] | 诚实 agent 的编号 |

磁盘上预处理好的真实会话的预期布局写在 `datasets/loader.py` 里。

## 配置

主要参数在三个防御模块的 `__init__` 签名里：

| 参数 | 默认值 | 含义 |
| --- | --- | --- |
| `threshold` | 20.0 | e-process 报警阈值；Ville 界给出 FAR <= 1/threshold |
| `penalty` | 1.0 | 威慑公式里每轮误判的惩罚系数 |
| `prune_top_k` | 2 | 几何门每轮剪掉的 agent 数 |
| `w` | 1.0 | 余弦分数在门里的权重 |

## 关于基线

`utils/blindguard_repro.py` 列出了重跑基线防御时发现的**五处不一致**：
攻击者答案索引被随机采样、攻击者输出缺答案标签、训练出的分类器不如无参数
统计量、消融排序复现不出来、答案标签与标签之间存在格式混杂。这里选用无
参数门，部分原因就是第三条发现。

## 实用提示

- 在导入 NumPy 之前应把 BLAS 线程钉成一个。这里的矩阵都很小，在多核机器
  上默认线程池会让这些操作慢一个数量级。
- 高斯采样用预计算的 Cholesky 因子，而不是每次采样都做一次分解，原因同上。
- `experiments/` 刻意留空；真实文本实验受数据约束，需要模型端点加上预处理
  好的会话嵌入。
