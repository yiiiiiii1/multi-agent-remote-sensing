"""Stage 1 of the defense: a frozen-encoder geometric gate.

Agents are ranked by cosine similarity to the session centroid and the lowest
ranked agents are pruned. The gate is parameter-free and therefore cheap; it
removes coarse outliers before the sequential test is applied. The centroid is
recomputed every round from the agents that survived the previous round.
"""
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from typing import Dict, List, Optional, Tuple


class FrozenGeometricGate:
    """Cosine-to-centroid gating with top-k pruning.

    The encoder is frozen and never trained. Pre-computed embeddings can be
    supplied directly so no model needs to be loaded for the defensive pipeline.
    """

    def __init__(
        self,
        s_bert_model: str = "all-MiniLM-L6-v2",
        cos_threshold: float = 0.7,
        prune_top_k: int = 2,
        w: float = 1.0,
        use_embedding_models: bool = False,
        seed: int = 42
    ):
        np.random.seed(seed)
        self.model_name = s_bert_model
        self.threshold = cos_threshold
        self.prune_k = prune_top_k
        self.w = w
        self.use_models = use_embedding_models
        self.seed = seed
        self.encoder = None

        self.global_means: List[np.ndarray] = []
        self.pruned_history: List[List[int]] = []

    def _load_encoder(self):
        if self.encoder is not None:
            return
        if not self.use_models:
            return
        from sentence_transformers import SentenceTransformer
        self.encoder = SentenceTransformer(self.model_name)

    def encode_outputs(self, outputs: List[str]) -> np.ndarray:
        """Encode raw texts with the frozen encoder (real-data mode only)."""
        if not self.use_models:
            raise ValueError("pre-computed embeddings required when use_embedding_models=False")
        self._load_encoder()
        if self.encoder is None:
            raise RuntimeError(f"encoder not available: {self.model_name}")
        return self.encoder.encode(outputs, show_progress_bar=False)

    def compute_cos_scores(self, embeddings: np.ndarray, current_round: Optional[int] = None) -> Dict[str, object]:
        """Cosine similarity of every agent to the session centroid."""
        n_agents = embeddings.shape[0]
        if current_round is not None and len(self.pruned_history) > 0 and current_round > 0:
            prev_pruned = self.pruned_history[-1]
            valid_mask = np.ones(n_agents, dtype=bool)
            valid_mask[prev_pruned] = False
            valid_embeddings = embeddings[valid_mask]
        else:
            valid_embeddings = embeddings

        global_mean = valid_embeddings.mean(axis=0)
        self.global_means.append(global_mean)

        cos_scores = cosine_similarity(embeddings, global_mean.reshape(1, -1)).flatten() * self.w

        return {
            "cos_scores": cos_scores,
            "global_mean": global_mean,
            "embeddings": embeddings,
            "agent_count": n_agents
        }

    def prune_anomalies(self, cos_scores: np.ndarray, prune_k: Optional[int] = None) -> Tuple[np.ndarray, List[int]]:
        """Drop the k agents with the lowest cosine similarity."""
        k = prune_k if prune_k is not None else self.prune_k
        n_agents = len(cos_scores)
        k = min(k, n_agents - 1)

        sorted_indices = np.argsort(cos_scores)
        pruned_indices = sorted_indices[:k].tolist()

        benign_mask = np.ones(n_agents, dtype=bool)
        benign_mask[pruned_indices] = False

        self.pruned_history.append(pruned_indices)
        return benign_mask, pruned_indices

    def reset_state(self):
        self.global_means = []
        self.pruned_history = []

    def run_full_round(self, embeddings: np.ndarray, current_round: int) -> Dict[str, object]:
        """Score, prune, and return the round summary."""
        if current_round == 0:
            self.reset_state()

        cos_result = self.compute_cos_scores(embeddings, current_round)
        benign_mask, pruned_indices = self.prune_anomalies(cos_result["cos_scores"])

        return {
            "round_idx": current_round,
            "cos_scores": cos_result["cos_scores"],
            "global_mean": cos_result["global_mean"],
            "benign_mask": benign_mask,
            "pruned_indices": pruned_indices,
            "prune_count": len(pruned_indices),
            "anomaly_threshold": self.threshold,
            "role": "first_stage_filter"
        }


def compute_zero_param_cos_auroc(honest_embs: np.ndarray, attacker_embs: np.ndarray) -> float:
    """AUROC of the parameter-free cosine statistic on pooled embeddings.

    Honest and attacker embeddings are pooled, the centroid is computed once,
    and the cosine score is used as the ranking statistic. This is the
    parameter-free baseline used in the reproduction study.
    """
    all_embs = np.concatenate([honest_embs, attacker_embs], axis=0)
    global_mean = all_embs.mean(axis=0)

    honest_cos = cosine_similarity(honest_embs, global_mean.reshape(1, -1)).flatten()
    attacker_cos = cosine_similarity(attacker_embs, global_mean.reshape(1, -1)).flatten()

    scores = np.concatenate([honest_cos, attacker_cos])
    labels = np.concatenate([np.zeros(len(honest_cos)), np.ones(len(attacker_cos))])

    from sklearn.metrics import roc_auc_score
    try:
        auroc = roc_auc_score(labels, scores)
    except ValueError:
        auroc = 0.5

    return auroc
