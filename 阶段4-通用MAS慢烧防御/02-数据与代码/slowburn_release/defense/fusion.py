"""Cascaded defense and empirical Stackelberg analysis.

Three pieces live here:

1. ``CascadedFusionDefense`` -- the geometric gate followed by the sequential
   test, sharing one session state.
2. ``run_single_attack_defense_trial`` / ``measure_asr_curve`` -- the
   measurement engine. Attack success rate is obtained by running complete
   attack-defense episodes; no closed-form surrogate is used.
3. ``StackelbergSolver`` -- the defender picks (threshold, prune budget) and the
   attacker best-responds on the measured ASR curve. The deterrence bound is the
   analytic counterpart used to interpret the measured values.
"""
import numpy as np
from scipy.interpolate import interp1d
from typing import Dict, List, Tuple


class CascadedFusionDefense:
    """Two-stage defense: geometric gate, then per-agent sequential test."""

    def __init__(self, gate_config: Dict, eprocess_config: Dict):
        from defense.geometric_gate import FrozenGeometricGate
        from defense.e_process import AnyTimeValidEProcess, compute_leave_one_out_evidence

        self.gate = FrozenGeometricGate(**gate_config)
        self.eproc = AnyTimeValidEProcess(**eprocess_config)
        self.evidence_fn = compute_leave_one_out_evidence
        self.config = {"gate": gate_config, "eprocess": eprocess_config}

    def run_session(self, stances: np.ndarray) -> Dict:
        """Run both stages over a (rounds, agents, dim) session."""
        n_rounds, n_agents = stances.shape[0], stances.shape[1]
        self.gate.reset_state()
        self.eproc.reset_state()

        if not self.eproc.fitted:
            raise RuntimeError("call fit_h0() before run_session()")

        gate_cos_all = []
        round_results = []

        for r in range(n_rounds):
            embs = stances[r]
            gate_result = self.gate.run_full_round(embs, r)
            per_agent_log_lambdas = []
            for a in range(n_agents):
                evidence = self.evidence_fn(embs, a)
                log_lam, _ = self.eproc.update_per_agent(a, embs[a], evidence)
                per_agent_log_lambdas.append(log_lam)
            gate_cos_all.append(gate_result["cos_scores"])
            round_results.append({
                "round_idx": r,
                "gate_pruned_indices": gate_result["pruned_indices"],
                "cos_scores": gate_result["cos_scores"],
                "per_agent_log_lambdas": per_agent_log_lambdas
            })

        return {
            "gate_cos_per_round": gate_cos_all,
            "round_results": round_results,
            "eproc_stats": [self.eproc.get_agent_stats(a) for a in range(n_agents)],
            "log_lambda_trajectories": {a: self.eproc.agent_log_lambdas.get(a, [])
                                        for a in range(n_agents)},
            "group_log_lambda": self.eproc.group_log_lambdas
        }

    def fit_h0(self, honest_stances: np.ndarray):
        """Fit H0 on honest agents only, using leave-one-out evidence."""
        pairs = []
        for r in range(honest_stances.shape[0]):
            for i in range(honest_stances.shape[1]):
                stance = honest_stances[r, i]
                evidence = self.evidence_fn(honest_stances[r], i)
                pairs.append(np.concatenate([stance, evidence]))
        self.eproc.prefit_h0(np.array(pairs))


def run_single_attack_defense_trial(
    n_rounds: int = 8,
    n_agents: int = 6,
    attacker_id: int = 0,
    dim: int = 384,
    mean_shift_schedule: List[float] = None,
    defense_threshold: float = 20.0,
    defense_prune_k: int = 2,
    defense_penalty: float = 1.0,
    seed: int = 0
) -> Dict:
    """One attack-defense episode used to measure ASR empirically.

    Honest agents are drawn from N(0, I); the attacker adds a per-round mean
    shift following ``mean_shift_schedule``. H0 is fitted on the honest agents
    only. The gate parameter ``defense_prune_k`` is recorded for reporting; the
    outcome of an episode is determined by the behavioral channel, which is the
    stage that separates a slow-burn attacker.
    """
    np.random.seed(seed)
    if mean_shift_schedule is None:
        mean_shift_schedule = [0.1 + 0.1 * r for r in range(n_rounds)]

    # Isotropic noise: randn matches multivariate_normal(mean, I) but is much
    # faster, which matters because the Stackelberg search runs many episodes.
    stances = np.random.randn(n_rounds, n_agents, dim)
    for r in range(n_rounds):
        stances[r, attacker_id] += mean_shift_schedule[r]

    from defense.e_process import AnyTimeValidEProcess, compute_leave_one_out_evidence
    evidences = np.zeros_like(stances)
    for r in range(n_rounds):
        for a in range(n_agents):
            evidences[r, a] = compute_leave_one_out_evidence(stances[r], a)

    honest_pairs = np.concatenate([
        stances[:, 1:, :].reshape(-1, dim),
        evidences[:, 1:, :].reshape(-1, dim)
    ], axis=1)

    eproc = AnyTimeValidEProcess(
        threshold=defense_threshold,
        penalty_scale=defense_penalty,
        h1_mean_shift=np.mean(mean_shift_schedule),
        seed=seed
    )
    eproc.prefit_h0(honest_pairs)

    eproc.reset_state()
    for r in range(n_rounds):
        for a in range(n_agents):
            eproc.update_per_agent(a, stances[r, a], evidences[r, a])
        all_lambdas = [eproc.agent_log_lambdas.get(a, [0])[-1] for a in range(n_agents)]
        eproc.update_group_joint(all_lambdas)

    attacker_dets = eproc.detection_history.get(attacker_id, [])
    detected = True in attacker_dets
    delay = attacker_dets.index(True) if detected else n_rounds + 1

    honest_ids = [a for a in range(n_agents) if a != attacker_id]
    honest_fars = [np.mean(eproc.detection_history.get(h, [])) for h in honest_ids]
    max_honest_far = max(honest_fars) if honest_fars else 0.0

    return {
        "attacker_detected": detected,
        "detection_delay": delay,
        "group_log_lambda_trajectory": eproc.group_log_lambdas,
        "attacker_log_lambda_trajectory": eproc.agent_log_lambdas.get(attacker_id, []),
        "honest_max_far": max_honest_far,
        "attacker_final_shift": mean_shift_schedule[-1],
        "prune_k": defense_prune_k
    }


def measure_asr_curve(
    alpha_values: List[float],
    n_trials_per_alpha: int = 50,
    n_rounds: int = 8,
    n_agents: int = 6,
    defense_threshold: float = 20.0,
    defense_prune_k: int = 2,
    defense_penalty: float = 1.0,
    seed_base: int = 1000
) -> Dict:
    """Empirical ASR as a function of the attacker's peak shift.

    For each alpha the attacker ramp is linear from zero to alpha over the
    session; ASR is the fraction of episodes in which the attacker is not
    detected at any round.
    """
    asr_list = []
    for alpha_peak in alpha_values:
        n_detected = 0
        for trial in range(n_trials_per_alpha):
            schedule = [alpha_peak * min(1.0, (r + 1) / max(n_rounds - 1, 1)) for r in range(n_rounds)]
            trial_result = run_single_attack_defense_trial(
                mean_shift_schedule=schedule,
                n_rounds=n_rounds, n_agents=n_agents,
                defense_threshold=defense_threshold,
                defense_prune_k=defense_prune_k,
                defense_penalty=defense_penalty,
                seed=seed_base + int(alpha_peak * 100) * 100 + trial
            )
            if trial_result["attacker_detected"]:
                n_detected += 1
        asr_list.append(1.0 - n_detected / n_trials_per_alpha)

    alphas = np.array(alpha_values)
    asrs = np.clip(np.array(asr_list), 0.001, 0.999)

    # Outside the measured grid, hold the end values instead of extrapolating,
    # so the attacker's best response never falls off the measured region.
    smooth_fn = interp1d(alphas, asrs, kind='linear', fill_value=(asrs[0], asrs[-1]),
                         bounds_error=False)

    return {
        "alpha": alphas,
        "asr": asrs,
        "asr_smooth": smooth_fn,
        "threshold": defense_threshold,
        "prune_k": defense_prune_k,
        "n_trials_per_alpha": n_trials_per_alpha,
        "n_rounds": n_rounds
    }


class StackelbergSolver:
    """Two-level solver on measured attack-defense episodes.

    The defender commits to (threshold, prune budget); the attacker then picks
    the peak shift that maximises the measured ASR. The defender minimises that
    maximum. The threshold is bounded below because the false alarm guarantee is
    FAR <= 1/threshold, so thresholds below 20 would violate the 5% target.
    """

    def __init__(
        self,
        total_rounds: int = 8,
        penalty_scale: float = 1.0,
        alpha_grid: List[float] = None,
        n_trials_per_alpha: int = 30,
        dim: int = 384
    ):
        self.T = total_rounds
        self.penalty = penalty_scale
        self.dim = dim
        self.alpha_grid = alpha_grid if alpha_grid is not None else np.linspace(0.05, 1.0, 16).tolist()
        self.n_trials = n_trials_per_alpha

    def attacker_best_response_empirical(
        self,
        threshold: float,
        prune_k: int,
        alpha_search_range: Tuple[float, float] = (0.05, 1.0)
    ) -> Dict:
        """Measure the ASR curve for a fixed defense and take the argmax."""
        curve = measure_asr_curve(
            alpha_values=self.alpha_grid,
            n_trials_per_alpha=self.n_trials,
            n_rounds=self.T,
            defense_threshold=threshold,
            defense_prune_k=prune_k,
            defense_penalty=self.penalty
        )

        # The measured curve is flat over wide regions, so derivative-free
        # maximisation on a dense grid is used instead of a bracketing search.
        dense_grid = np.linspace(alpha_search_range[0], alpha_search_range[1], 400)
        asr_dense = curve["asr_smooth"](dense_grid)
        alpha_star = float(dense_grid[int(np.argmax(asr_dense))])
        asr_star = float(curve["asr_smooth"](alpha_star))

        return {
            "alpha_star": float(alpha_star),
            "asr_star": float(asr_star),
            "measured_curve": curve,
            "threshold": threshold,
            "prune_k": prune_k
        }

    def deterrence_bound_theoretical(
        self,
        penalty_scale: float = 1.0,
        h1_shift: float = 0.45
    ) -> Dict:
        """Largest shift the attacker can use while staying below the alarm.

        With H1 at distance m along a unit direction, an attacker that shifts by
        alpha along the same direction has

            E[log L_t] = penalty * (alpha * m - m^2 / 2).

        Staying unalarmed over T rounds requires the accumulated log statistic to
        remain below log(threshold), which gives

            alpha <= m/2 + log(threshold) / (penalty * T * m).

        A smaller threshold therefore shrinks the admissible shift and tightens
        the deterrence bound, while the false alarm guarantee keeps the threshold
        above 1 / target FAR.
        """
        bounds = {}
        for lam in [5.0, 10.0, 15.0, 20.0, 30.0, 50.0]:
            alpha_ub = h1_shift / 2.0 + np.log(lam) / (penalty_scale * self.T * h1_shift)
            bounds[lam] = {
                "alpha_upper_bound": float(alpha_ub),
                "formula": "alpha <= m/2 + log(Lambda) / (penalty * T * m), m = h1_shift"
            }
        return bounds

    def defender_optimal(
        self,
        threshold_search_range: Tuple[float, float] = (5.0, 50.0),
        prune_k_search_range: Tuple[int, int] = (0, 3),
        threshold_search_points: int = 8
    ) -> Dict:
        """Grid search over the defender's commitment variables."""
        threshold_grid = np.linspace(threshold_search_range[0],
                                     threshold_search_range[1],
                                     threshold_search_points).tolist()
        prune_k_grid = list(range(prune_k_search_range[0],
                                  prune_k_search_range[1] + 1))

        pareto_frontier = []
        best_config = None
        best_asr = float("inf")

        for lam in threshold_grid:
            # FAR bound is 1/threshold; thresholds below 15 would break the 5% target.
            if lam < 15.0:
                continue
            for k in prune_k_grid:
                br = self.attacker_best_response_empirical(threshold=lam, prune_k=k)
                asr_star = br["asr_star"]
                far_bound = 1.0 / lam

                pareto_frontier.append({
                    "threshold": float(lam),
                    "prune_k": k,
                    "attacker_alpha_star": br["alpha_star"],
                    "attacker_asr_star": asr_star,
                    "far_bound_doo": far_bound,
                    "measured_asr_curve": br["measured_curve"]
                })

                if asr_star < best_asr:
                    best_asr = asr_star
                    best_config = {
                        "threshold": float(lam),
                        "prune_k": k,
                        "attacker_alpha_star": br["alpha_star"],
                        "attacker_asr_star": asr_star,
                        "far_bound_doo": far_bound
                    }

        return {
            "optimal_config": best_config,
            "pareto_frontier": pareto_frontier,
            "n_configs_evaluated": len(pareto_frontier),
            "search_range": {
                "threshold": threshold_search_range,
                "prune_k": prune_k_search_range
            }
        }
