# 04 · 数据集调研

**时间**：2026-12-11
**目的**：为「换数据集」找候选。筛选标准：① 卫星相关 ② 支持多步说服（答案非二值、可篡改中间环节）③ 开源可跑。

---

## 先读哪份

| 顺序 | 文件 | 用途 |
|---|---|---|
| **1** | `数据集总清单.md` | **24 个数据集的完整清单**，按五组分类，含链接 |
| 2 | `三候选数据集对比.md` | 三个候选的深度对比（AstroAgentBench / AgentEOS / TAMAS） |
| 3 | `数据集调研-全网清单.md` | 第一轮调研，含 TAMAS 详解 |
| 4 | `数据集调研-论文所用与候选.md` | 论文用的 5 个 + AstroMind + GSM8K |

---

## 核心结论

### 三个条件的覆盖情况

| 条件 | 满足个数 |
|---|---|
| 卫星场景 | 10 个 |
| 多智能体 | 8 个 |
| 安全对抗 | 7 个 |
| **三者兼备** | **0 个** |

### 最接近的两个

| 数据集 | 有什么 | 缺什么 |
|---|---|---|
| **SatCom Debate**（Springer JIIS 2026） | 卫星通信 + 3 agent 辩论 + 213 查询 + 开源 | 没有攻击设定 |
| **TAMAS**（ACL 2026） | 4 agent + 6 种攻击 + ARIA 指标 + 开源 | 不是卫星场景 |

### 为什么会断层

**「多智能体」在两个社区里不是一个意思：**

| 社区 | 多智能体指什么 | 代表 |
|---|---|---|
| 传统航天 / 控制 | **MARL：多个卫星各出一个动作向量** | OrbitZoo、AMCATS |
| LLM 社区 | **MAS：多个 LLM 用自然语言讨论** | TAMAS、SatCom Debate |

**卫星领域的主流是前者，而「多步说服」只存在于后者。**

---

## 推荐的自建方案（素材全开源）

```
场景与查询   ←  SatCom Debate（213 个 SatCom 查询）
约束验证     ←  AstroAgentBench（schema / timing / geometry / resources / value）
多智能体框架 ←  SatCom Debate（moderator + 专家）或 TAMAS（4 agent）
攻击类型     ←  TAMAS 的 6 种（Colluding / Contradicting / Impersonation）
背景数据     ←  OrbitZoo / 国家空间科学数据中心
```

**这五个素材全部开源可取。**

---

## 仓库在哪

```
02-数据集调研/repos/
├── TAMAS/                 69 文件  6 类攻击 × 5 场景 × 10 条 = 300 实例
└── multi-agent-debate/    32 文件  topics/topics.txt 是 213 个 SatCom 查询
```

## 关键链接

| 名称 | 链接 |
|---|---|
| SatCom Debate | https://github.com/amozo-es/multi-agent-debate |
| TAMAS | https://github.com/microsoft/TAMAS |
| AstroAgentBench | https://github.com/Mtrya/AstroAgentBench |
| AgentEOS-Bench | https://github.com/YYan99/AgentEOS-Bench |
| OrbitZoo | https://arxiv.org/abs/2504.04160 |
| AstroMind（未开源） | https://arxiv.org/abs/2605.24573 |
| 国家空间科学数据中心 | https://vsso.nssdc.ac.cn |
