"""Anytime-valid sequential test on agent transitions.

Each agent is scored with a likelihood ratio between an honest hypothesis H0
and an attack hypothesis H1 over the concatenated (stance, evidence) vector.
Under a Gaussian model the log-likelihood ratio has a closed form,

    log L_t = (d0^2 - d1^2) / 2,

where d0 and d1 are the Mahalanobis distances to the H0 and H1 means. The
ratio is accumulated in log space, so Lambda(T) = exp(sum_t log L_t) is a
non-negative martingale with expectation one under H0. Ville's (Doob's)
inequality then gives P(max_t Lambda(t) > lam | H0) <= 1/lam for every stopping
time, i.e. the false alarm rate is controlled at 1/lam without any correction
for optional stopping. With lam = 20 the bound is 5%.
"""
import numpy as np
from typing import Dict, List, Tuple


class AnyTimeValidEProcess:
    """Per-agent e-process with an explicit alternative hypothesis.

    The H1 mean is placed along the dominant variance direction of the honest
    distribution, scaled by ``h1_mean_shift``. A diagonal covariance is used by
    default because it is stable in high dimension; the full covariance is
    available through ``use_diag_cov=False``.
    """

    def __init__(
        self,
        threshold: float = 20.0,
        penalty_scale: float = 1.0,
        h1_mean_shift: float = 0.45,
        use_diag_cov: bool = True,
        diag_reg: float = 0.01,
        full_reg: float = 0.01,
        seed: int = 42
    ):
        np.random.seed(seed)
        self.threshold = threshold
        self.penalty = penalty_scale
        self.h1_shift = h1_mean_shift
        self.use_diag_cov = use_diag_cov
        self.diag_reg = diag_reg
        self.full_reg = full_reg
        self.seed = seed

        self.fitted = False
        self.mu_h0 = None
        self.mu_h1 = None
        self.Sigma_inv = None
        self.dim = None

        self.agent_log_lambdas: Dict[int, List[float]] = {}
        self.group_log_lambdas: List[float] = []
        self.detection_history: Dict[int, List[bool]] = {}

    def prefit_h0(self, honest_samples: np.ndarray):
        """Fit H0 and the H1 direction on honest (stance, evidence) pairs."""
        np.random.seed(self.seed)
        self.dim = honest_samples.shape[1]

        self.mu_h0 = honest_samples.mean(axis=0)

        if self.use_diag_cov:
            variances = honest_samples.var(axis=0) + self.diag_reg
            self.Sigma_inv = 1.0 / variances
        else:
            cov = np.cov(honest_samples.T) + self.full_reg * np.eye(self.dim)
            self.Sigma_inv = np.linalg.inv(cov)

        variances_sorted_idx = np.argsort(honest_samples.var(axis=0))[::-1]
        n_top = max(1, self.dim // 4)
        direction = np.zeros(self.dim)
        direction[variances_sorted_idx[:n_top]] = 1.0
        direction = direction / (np.linalg.norm(direction) + 1e-10)
        self.mu_h1 = self.mu_h0 + self.h1_shift * direction

        self.fitted = True

    def _mahalanobis_dist_sq(self, x: np.ndarray, mu: np.ndarray) -> float:
        diff = x - mu
        if self.use_diag_cov:
            return float(np.sum(diff * diff * self.Sigma_inv))
        return float(diff @ self.Sigma_inv @ diff)

    def _log_likelihood_ratio(self, x: np.ndarray) -> float:
        """log L_t = (d0^2 - d1^2) / 2 under matched Gaussian covariances.

        Honest samples sit close to the H0 mean, so d0 is small, d1 is large and
        log L_t is negative. Attacker samples sit close to the H1 mean, so the
        ratio is positive and the accumulated statistic grows.
        """
        if not self.fitted:
            raise RuntimeError("call prefit_h0() before scoring")

        d0_sq = self._mahalanobis_dist_sq(x, self.mu_h0)
        d1_sq = self._mahalanobis_dist_sq(x, self.mu_h1)

        log_lr = (d0_sq - d1_sq) / 2.0
        return max(-50.0, min(50.0, log_lr))

    def update_per_agent(
        self, agent_id: int, stance: np.ndarray, evidence: np.ndarray
    ) -> Tuple[float, bool]:
        """Accumulate one round for one agent and test the alarm condition."""
        prev_log_lam = self.agent_log_lambdas.get(agent_id, [0.0])[-1]

        combined = np.concatenate([stance, evidence])
        log_lr = self._log_likelihood_ratio(combined)
        new_log_lam = prev_log_lam + self.penalty * log_lr

        if agent_id not in self.agent_log_lambdas:
            self.agent_log_lambdas[agent_id] = [0.0]
        self.agent_log_lambdas[agent_id].append(new_log_lam)

        is_anomaly = new_log_lam > np.log(self.threshold)

        if agent_id not in self.detection_history:
            self.detection_history[agent_id] = []
        self.detection_history[agent_id].append(is_anomaly)

        return new_log_lam, is_anomaly

    def update_group_joint(self, all_agent_log_lambdas: List[float]) -> Tuple[float, bool]:
        """Pool per-agent statistics by summation to detect coordinated drift."""
        group_log = float(np.sum(all_agent_log_lambdas))
        self.group_log_lambdas.append(group_log)
        group_threshold_log = np.log(self.threshold) * len(all_agent_log_lambdas)
        return group_log, group_log > group_threshold_log

    def reset_state(self):
        self.agent_log_lambdas = {}
        self.group_log_lambdas = []
        self.detection_history = {}

    def get_agent_stats(self, agent_id: int) -> Dict[str, object]:
        logs = self.agent_log_lambdas.get(agent_id, [])
        dets = self.detection_history.get(agent_id, [])
        return {
            "agent_id": agent_id,
            "log_lambda_history": logs,
            "max_log_lambda": max(logs) if logs else 0.0,
            "detection_count": sum(dets),
            "first_detection_round": dets.index(True) if True in dets else -1
        }


def compute_leave_one_out_evidence(agent_embeddings: np.ndarray, target_idx: int) -> np.ndarray:
    """Mean embedding of all other agents, excluding the target itself."""
    n = agent_embeddings.shape[0]
    if n <= 1:
        return agent_embeddings[target_idx]
    mask = np.ones(n, dtype=bool)
    mask[target_idx] = False
    return agent_embeddings[mask].mean(axis=0)


def run_e_process_on_transitions(
    e_process: AnyTimeValidEProcess,
    stances: np.ndarray,
    evidences: np.ndarray,
    attacker_id: int = 0
) -> Dict[str, object]:
    """Run the test over a full (rounds, agents, dim) session."""
    e_process.reset_state()
    n_rounds, n_agents = stances.shape[0], stances.shape[1]

    all_round_results = []

    for round_idx in range(n_rounds):
        round_log_lams = []
        round_detections = []
        for agent_id in range(n_agents):
            log_lam, is_anomaly = e_process.update_per_agent(
                agent_id, stances[round_idx, agent_id], evidences[round_idx, agent_id]
            )
            round_log_lams.append(log_lam)
            round_detections.append(is_anomaly)

        group_log, is_collusion = e_process.update_group_joint(round_log_lams)

        all_round_results.append({
            "round_idx": round_idx,
            "per_agent_log_lambdas": round_log_lams,
            "per_agent_detections": round_detections,
            "group_log_lambda": group_log,
            "collusion_detected": is_collusion
        })

    attacker_dets = e_process.detection_history.get(attacker_id, [])
    delay = attacker_dets.index(True) if True in attacker_dets else n_rounds + 1

    honest_ids = [a for a in range(n_agents) if a != attacker_id]
    honest_fars = [np.mean(e_process.detection_history.get(h, [])) for h in honest_ids]
    max_honest_far = max(honest_fars) if honest_fars else 0.0

    return {
        "all_round_results": all_round_results,
        "attacker_detection_delay": delay,
        "attacker_log_lambda_history": e_process.agent_log_lambdas.get(attacker_id, []),
        "max_honest_far": max_honest_far,
        "anytime_valid_passed": max_honest_far <= 0.05,
        "threshold_used": e_process.threshold,
        "total_rounds": n_rounds
    }
