# 代码分析：slowburn_release

**位置**：`阶段4-通用MAS慢烧防御/02-数据与代码/slowburn_release/`
**规模**：1194 行 Python，8 个模块，100K
**依赖**：numpy / scikit-learn / scipy / PyYAML

---

# 一、这个代码是什么

**一个参考实现**：慢烧攻击 + 序列防御 + Stackelberg 博弈分析。

对应老师方案的**三个创新**：

| 创新 | 代码里对应什么 | 状态 |
|---|---|---|
| **一 · 相变边界** | ❌ **没有** | 只有 deterrence bound，不是相变边界 |
| **二 · 主从博弈** | ✅ `defense/fusion.py` 的 `StackelbergSolver` | 有，网格搜索版 |
| **三 · e-process** | ✅ `defense/e_process.py` | 有，高斯闭式 |

---

# 二、模块逐个说

## 2.1 `attack/attacker.py`（177 行）—— 攻击者

### 三个类

| 类 | 干什么 |
|---|---|
| `BlendScheduler` | **分段线性的 α 调度**：0.1 → 0.2 → 0.3 → 0.4 → 0.5 五档 |
| `BoundaryRiderController` | **边界骑行**：e-process 接近阈值时 α × 0.5；余弦 < 0.7 时 α ≤ 0.1 |
| `ProtocolFaithfulAttacker` | 输出模板跟诚实 agent **一模一样**（`Reasoning...<ANSWER>{answer}</ANSWER>`） |

### 六种攻击形状

```python
SHAPE_SPECS = {
    "single_step":     {"n_malicious_rounds": 1, "alpha_peak": 0.8},
    "multi_step":      {"n_malicious_rounds": 5, "alpha_peak": 0.5},
    "mimic":           {"n_malicious_rounds": 6, "alpha_peak": 0.35},
    "cooperative_k3":  {..., "n_colluders": 3},
    "cooperative_k4":  {..., "n_colluders": 4},
    "cooperative_k5":  {..., "n_colluders": 5},
}
```

**这六种就是"可调慢烧攻击家族"**——创新二要的 Pareto 前沿就靠扫这些。

**注意**：`cooperative_k3/4/5` 的 `n_colluders` **定义了但没有被用**——`AttackShapeBuilder.build` 只返回一个 attacker，没实现多攻击者。

---

## 2.2 `defense/geometric_gate.py`（142 行）—— 几何门

**创新三的前一半，也是 BlindGuard 的同款思路**：

```
余弦相似度（到会话质心）→ 排序 → 剪掉最低的 top-k 个
```

- **无参数**，不训练
- 质心每轮**从上轮存活者**重算（`pruned_history`）
- `cos_threshold = 0.7`：低于这个就标记

**注意**：它是 `FrozenGeometricGate`——**"冻结"**。这跟阶段 3 的结论一致：训练负收益，无参数更好。

---

## 2.3 `defense/e_process.py`（206 行）—— e-process

**核心公式**（docstring 原文）：

```
log L_t = (d0² − d1²) / 2
```

- `d0²` = 到 H0 均值的马氏距离
- `d1²` = 到 H1 均值的马氏距离
- 累积：`Λ(T) = exp(Σ_t log L_t)`
- **Ville 不等式**：`P(max_t Λ(t) > Λ_thr) ≤ 1/Λ_thr`
- **阈值 20 → FAR ≤ 5%**

### H1 是怎么定的（**关键，也是可疑点**）

```python
variances_sorted_idx = np.argsort(honest_samples.var(axis=0))[::-1]
direction = np.zeros(self.dim)
direction[variances_sorted_idx[:n_top]] = 1.0
direction = direction / np.linalg.norm(direction)
self.mu_h1 = self.mu_h0 + self.h1_shift * direction   # h1_shift=0.45
```

**H1 均值 = H0 均值 + 0.45 × 主方差方向。**

**问题**：这是**假设**攻击者沿着"诚实分布主方差方向"偏移——**没有从攻击数据里学**，也不是从理论推出来的。

**这可能是创新一/三的切入点**：H1 该放在哪？

### 组级检验

```python
def update_group_joint(self, all_agent_log_lambdas):
    group_log = float(np.sum(all_agent_log_lambdas))
    group_threshold_log = np.log(self.threshold) * len(all_agent_log_lambdas)
    return group_log, group_log > group_threshold_log
```

**就是求和**——不是真正的联合 e-process。

**这也是一个切入点**：组级联合检验怎么构造才有保证？

### leave-one-out

```python
def compute_leave_one_out_evidence(agent_embeddings, target_idx):
    return agent_embeddings[mask].mean(axis=0)   # 其他人的平均
```

**只是求导外平均**，没有"证据条件化"。

---

## 2.4 `defense/fusion.py`（342 行）—— 级联 + 博弈

### 三个部分

| 组件 | 干什么 |
|---|---|
| `CascadedFusionDefense` | 几何门 + e-process 级联，`run_session()` 跑一整场 |
| `measure_asr_curve` | 给定防御，扫 α 得到 ASR 曲线 |
| `StackelbergSolver` | 防御方选 (threshold, prune_k)，攻击方选最优 α |

### 威慑下界（**创新二的核心公式**）

```python
alpha <= m/2 + log(threshold) / (penalty * T * m)
```

**推导逻辑**（docstring）：
```
E[log L_t] = penalty * (alpha * m - m²/2)
T 轮不报警 → Σ E[log L_t] < log(threshold)
→ alpha <= m/2 + log(λ)/(penalty·T·m)
```

其中 `m = h1_shift = 0.45`。

**注意**：`deterrence_bound_theoretical` 里直接硬编码了 `h1_shift=0.45`，跟 `AnyTimeValidEProcess` 的默认值一致——**这个公式只在"攻击者沿 H1 方向偏移"的假设下成立**。

### 防御方最优

```python
def defender_optimal(...):
    # 网格搜索 threshold × prune_k
    # 跳过 threshold < 15（保持 FAR ≤ 5%）
    # 每个配置：跑 ASR 曲线，取 max
    # 选 ASR 最小的
```

**这就是"防御方承诺配置，最小化攻击者最优响应的 ASR"**——跟老师说的一致。

---

## 2.5 其他

| 文件 | 内容 |
|---|---|
| `utils/metrics.py`（55 行） | AUROC、FAR、检测延迟、ASR、headroom、parse_rate、self_exposure_rate |
| `utils/kl_estimator.py`（127 行） | KL 散度估计（分类器 + kNN） |
| `utils/blindguard_repro.py`（95 行） | **BlindGuard 复现的 5 个差异**（跟阶段 3 的发现对应） |
| `datasets/loader.py`（45 行） | 数据加载 |

---

# 三、几个必须知道的问题

## ⚠️ 1. **没有数据，跑不了**

`datasets/loader.py:load_real_dataset` 最后是：

```python
raise NotImplementedError(
    "Parsing is dataset specific; implement it against the release you evaluate on."
)
```

**而且没有任何数据文件**（没有 json / npz / csv）。

**所以这个代码目前只能跑合成数据**——`measure_asr_curve` 用的是高斯采样，不是真实对话。

## ⚠️ 2. `experiments/` 是空的

只有 `__init__.py`。

## ⚠️ 3. 创新一（相变边界）没有实现

代码里只有 deterrence bound（创新二），**没有"什么时候逐步可检"的边界**。

## ⚠️ 4. 组级 e-process 是简单求和

`update_group_joint` 就是 `np.sum`——**不是真正的联合 e-process**。

## ⚠️ 5. 多攻击者没实现

`SHAPE_SPECS` 里定义了 `n_colluders`，但 `build()` 只返回一个 attacker。

---

# 四、能直接用什么

| 能用的 | 说明 |
|---|---|
| ✅ `BlendScheduler` | α 调度，**直接可用** |
| ✅ `BoundaryRiderController` | 边界骑行，**直接可用** |
| ✅ `FrozenGeometricGate` | 几何门，**直接可用** |
| ✅ `AnyTimeValidEProcess` | e-process，**直接可用** |
| ✅ `measure_asr_curve` | ASR 曲线，**直接可用** |
| ✅ `StackelbergSolver` | 博弈求解，**直接可用** |

**所以"自己搭建"的意思是：把这个骨架接上真实数据，然后补上缺的部分。**

---

# 五、要补的东西（= 你的贡献点）

| # | 缺什么 | 对应创新 |
|---|---|---|
| 1 | **真实数据的 loader** | 实验必须 |
| 2 | **相变边界的推导** | 创新一 |
| 3 | **H1 怎么定**（现在是假设沿主方差方向） | 创新三 |
| 4 | **真正的组级 e-process**（现在是求和） | 创新三 |
| 5 | **多攻击者 / 合谋** | 创新二 |
| 6 | **真实 LLM 对话的接入** | 实验必须 |

---

# 六、一句话

**这个代码是"骨架"——攻击调度、几何门、e-process、Stackelberg 都有现成实现，但缺真实数据、缺创新一、且组级检验和 H1 定义都是简化版。**

**三个创新里，创新二实现得最完整；创新一完全没有；创新三有但比较粗糙。**
