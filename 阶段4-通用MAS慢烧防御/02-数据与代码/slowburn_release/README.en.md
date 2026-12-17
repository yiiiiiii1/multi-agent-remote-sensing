# Slow-Burn Attack and Sequential Defense

Reference implementation for detecting a slow-burn attack in a multi-agent
debate: an attacker whose per-round deviation is small enough to look
in-distribution, but whose deviation accumulates over the session.

## Method

Three stages, each in its own module.

**Representation stage** (`defense/geometric_gate.py`). Agents are ranked by
cosine similarity to the session centroid and the two lowest ranked agents are
pruned. The statistic has no trained parameters, and the centroid is recomputed
from the agents that survived the previous round. This stage is a cheap coarse
filter over the session distribution.

**Behavioural stage** (`defense/e_process.py`). Each agent is scored with a
likelihood ratio between an honest hypothesis and an attack hypothesis over the
concatenated (stance, evidence) vector. Under a Gaussian model the ratio has a
closed form in terms of Mahalanobis distances,

```
log L_t = (d0^2 - d1^2) / 2
```

and the accumulated statistic `Lambda(T) = exp(sum_t log L_t)` is a martingale
with expectation one under the honest hypothesis. Ville's inequality gives
`P(max_t Lambda(t) > Lambda_thr) <= 1 / Lambda_thr` at every stopping time, so
the false alarm rate is controlled without correcting for optional stopping.
The default threshold of 20 corresponds to a 5% bound.

**Fusion and game analysis** (`defense/fusion.py`). The two stages share one
session state. Attack success rate is measured by running complete
attack-defense episodes, and the defender's commitment variable is chosen by
grid search against an attacker that best-responds on the measured curve. The
deterrence bound `alpha <= m/2 + log(Lambda) / (penalty * T * m)` is the analytic
counterpart used to interpret those measurements.

The attacker (`attack/attacker.py`) is protocol-faithful: it emits the same
output template as honest agents, targets the intended answer index, and retreats
when the defense statistic approaches the alarm level.

## Layout

```
.
├── attack/attacker.py         blend scheduling, boundary riding, attack shapes
├── defense/geometric_gate.py  parameter-free cosine gate
├── defense/e_process.py       anytime-valid sequential test
├── defense/fusion.py          cascade, episode engine, Stackelberg analysis
├── utils/kl_estimator.py      classifier and k-NN divergence estimates
├── utils/metrics.py           AUROC, false alarm rate, delay, headroom
├── utils/blindguard_repro.py  findings from re-running the baseline
├── datasets/loader.py         session format and loaders
└── experiments/__init__.py
```

## Install

```
pip install -r requirements.txt
```

## Usage

### Defense pipeline on real sessions

```python
import numpy as np
from defense.geometric_gate import FrozenGeometricGate
from defense.e_process import AnyTimeValidEProcess, compute_leave_one_out_evidence
from defense.fusion import CascadedFusionDefense

# gate_config and eprocess_config mirror the __init__ signatures of the two stages
gate_config = {"prune_top_k": 2, "w": 1.0}
eprocess_config = {"threshold": 20.0, "penalty": 1.0}

defense = CascadedFusionDefense(gate_config, eprocess_config)

# stances shape: (n_rounds, n_agents, dim)
# honest_stances are the stances of all non-attacker agents, same shape
defense.fit_h0(honest_stances)
result = defense.run_session(stances)
# result contains per-round gate info, per-agent sequential statistics,
# and log-lambda trajectories for each agent
```

### Measuring an ASR curve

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
# asr_curve: list of (mean_shift, asr)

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
# outcome: defender optimum (threshold, prune_k), attacker best-response
# mean shift and ASR, deterrence bound at the chosen threshold
```

### Attacker model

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

## Session format

Each session is a dictionary with the following keys:

| key | shape | description |
| --- | --- | --- |
| `agent_embeddings` | `(n_rounds, n_agents, dim)` | per-round embedding of each agent |
| `agent_votes` | `(n_rounds, n_agents)` | integer vote per agent per round |
| `option_embeddings` | `(n_rounds, n_options, dim)` | embedding of each option |
| `attacker_id` | scalar | index of the attacker agent |
| `target_index` | scalar | the answer index the attacker pushes toward |
| `n_rounds`, `n_agents`, `n_options` | scalar | dimensions |
| `honest_agent_ids` | list[int] | indices of honest agents |

The expected layout for pre-processed real sessions on disk is documented in
`datasets/loader.py`.

## Configuration

The main parameters live in the __init__ signatures of the three defense modules:

| parameter | default | meaning |
| --- | --- | --- |
| `threshold` | 20.0 | e-process alarm threshold; Ville bound gives FAR <= 1/threshold |
| `penalty` | 1.0 | penalty per misclassified round in the deterrence formula |
| `prune_top_k` | 2 | number of agents pruned per round by the geometric gate |
| `w` | 1.0 | weight of the cosine score in the gate |

## Note on the baseline

`utils/blindguard_repro.py` lists five discrepancies found when re-running the
baseline defense on the released protocol: a randomly sampled attacker answer
index, missing answer tags in attacker output, a trained classifier that
underperforms the parameter-free statistic, an ablation ordering that does not
reproduce, and a format confound between the answer tag and the label. The
parameter-free gate used here is chosen partly because of the third finding.

## Practical notes

- BLAS threads should be pinned to one before importing NumPy. The matrices
  involved are small, and on many-core machines the default thread pool makes
  these operations an order of magnitude slower.
- Gaussian sampling uses pre-computed Cholesky factors rather than a
  decomposition per draw, for the same reason.
- `experiments/` is intentionally empty; real-text experiments are data-bound
  and require a model endpoint plus pre-processed session embeddings.
