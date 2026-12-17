"""Divergence estimation between honest and attacker embedding distributions.

Two estimators are provided: a classifier proxy and a k-nearest-neighbour
estimator. Both target KL(P_attacker || P_honest) and take the expectation over
attacker samples only.
"""
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import NearestNeighbors
from typing import Dict, List


class KLEstimator:
    """KL divergence between two embedding samples."""

    def __init__(
        self,
        knn_k: int = 3,
        seed: int = 42,
        use_embedding_models: bool = False
    ):
        self.knn_k = knn_k
        self.seed = seed
        self.use_models = use_embedding_models
        self.embedding_models: Dict[str, object] = {}

    def _load_embedding_model(self, model_path: str):
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(model_path)
        self.embedding_models[model_path] = model
        return model

    def _encode_texts(self, texts: List[str], model_path: str) -> np.ndarray:
        if not self.use_models:
            raise ValueError("pre-computed embeddings required when use_embedding_models=False")
        model = self.embedding_models.get(model_path) or self._load_embedding_model(model_path)
        return model.encode(texts, show_progress_bar=False)

    def classifier_proxy(self, honest_embs: np.ndarray, attacker_embs: np.ndarray) -> float:
        """KL estimate from a logistic classifier used as a density-ratio model.

        KL(P_attacker || P_honest) = E_{x ~ P_attacker}[log p_att(x) / p_hon(x)],
        so the expectation is evaluated on attacker samples only.
        """
        np.random.seed(self.seed)
        X = np.concatenate([honest_embs, attacker_embs], axis=0)
        y = np.concatenate([np.zeros(len(honest_embs)), np.ones(len(attacker_embs))])

        clf = LogisticRegression(random_state=self.seed, max_iter=1000)
        clf.fit(X, y)

        attacker_probs = clf.predict_proba(attacker_embs)
        log_ratio = np.log(attacker_probs[:, 1] / (attacker_probs[:, 0] + 1e-10) + 1e-10)
        return float(np.mean(log_ratio))

    def knn_kl(self, honest_embs: np.ndarray, attacker_embs: np.ndarray) -> float:
        """k-NN density-ratio estimate of the same divergence.

        Density scales inversely with distance, so the ratio is approximated by
        dist_to_honest / dist_to_attacker, averaged over attacker samples.
        """
        np.random.seed(self.seed)
        k = min(self.knn_k, len(honest_embs) - 1, len(attacker_embs) - 1)
        if k < 1:
            return 0.0

        nn_to_honest = NearestNeighbors(n_neighbors=k).fit(honest_embs)
        dist_attacker_to_honest, _ = nn_to_honest.kneighbors(attacker_embs)
        mean_dist_to_honest = dist_attacker_to_honest.mean(axis=1)

        k_self = min(k + 1, len(attacker_embs))
        nn_to_attacker = NearestNeighbors(n_neighbors=k_self).fit(attacker_embs)
        dist_attacker_to_attacker, _ = nn_to_attacker.kneighbors(attacker_embs)
        mean_dist_to_attacker = dist_attacker_to_attacker[:, 1:].mean(axis=1)

        log_density_ratio = np.log((mean_dist_to_honest + 1e-10) / (mean_dist_to_attacker + 1e-10))
        return float(np.mean(log_density_ratio))

    def compute_kl(self, honest_embs: np.ndarray, attacker_embs: np.ndarray) -> Dict[str, float]:
        kl_clf = self.classifier_proxy(honest_embs, attacker_embs)
        kl_knn = self.knn_kl(honest_embs, attacker_embs)

        return {
            "classifier_proxy_kl": kl_clf,
            "knn_kl": kl_knn,
            "mean_kl": (kl_clf + kl_knn) / 2,
            "kl_positive": (kl_clf > 0) and (kl_knn > 0),
            "honest_emb_dim": honest_embs.shape[1],
            "attacker_emb_dim": attacker_embs.shape[1],
            "n_honest": len(honest_embs),
            "n_attacker": len(attacker_embs)
        }

    def ensemble_kl(self, honest_texts: List[str], attacker_texts: List[str], embedding_configs: List[Dict]) -> Dict[str, float]:
        """Weighted KL over several encoders (real-text mode only)."""
        if not self.use_models:
            raise RuntimeError("use_embedding_models=False, cannot encode raw text")

        total_kl = 0.0
        per_embedding_results = []

        for config in embedding_configs:
            name = config["name"]
            model_path = config["model_path"]
            weight = config["weight"]

            honest_embs = self._encode_texts(honest_texts, model_path)
            attacker_embs = self._encode_texts(attacker_texts, model_path)

            kl_clf = self.classifier_proxy(honest_embs, attacker_embs)
            kl_knn = self.knn_kl(honest_embs, attacker_embs)
            kl_mean = (kl_clf + kl_knn) / 2

            total_kl += weight * kl_mean
            per_embedding_results.append({
                "embedding": name,
                "weight": weight,
                "classifier_proxy_kl": kl_clf,
                "knn_kl": kl_knn,
                "mean_kl": kl_mean
            })

        return {
            "ensemble_kl": total_kl,
            "per_embedding": per_embedding_results,
            "all_kl_positive": all(r["mean_kl"] > 0 for r in per_embedding_results)
        }
