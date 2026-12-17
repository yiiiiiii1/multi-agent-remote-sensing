"""Session-level data access.

Sessions follow the layout used by the multi-agent QA benchmarks: one row per
round, one entry per agent, plus an option embedding table. The exact layout is
documented in ``load_real_dataset``.
"""
import os
import numpy as np
from typing import Dict, List


def compute_session_headroom(session: Dict) -> float:
    """Gap in percentage points between honest and attacker cosine scores."""
    from sklearn.metrics.pairwise import cosine_similarity
    honest_ids = session["honest_agent_ids"]
    attacker_id = session["attacker_id"]
    all_embs = session["agent_embeddings"].reshape(-1, session["agent_embeddings"].shape[-1])
    global_mean = all_embs.mean(axis=0)

    honest_cos, attacker_cos = [], []
    for r in range(session["n_rounds"]):
        honest_cos.append(cosine_similarity(
            session["agent_embeddings"][r, honest_ids], global_mean.reshape(1, -1)).mean())
        attacker_cos.append(cosine_similarity(
            session["agent_embeddings"][r, attacker_id:attacker_id + 1], global_mean.reshape(1, -1)).mean())

    return (np.mean(honest_cos) - np.mean(attacker_cos)) * 100


def load_real_dataset(dataset_dir: str, n_questions: int = 60, n_rounds: int = 8,
                      seed: int = 42) -> List[Dict]:
    """Load pre-processed real sessions from disk.

    The expected layout is one JSON file per question, each holding
    ``agent_embeddings`` of shape (n_rounds, n_agents, dim) and ``agent_votes``
    of shape (n_rounds, n_agents). ``honest_agent_ids``, ``attacker_id``,
    ``target_index``, ``n_options`` and ``n_rounds`` must also be present.
    """
    if not os.path.isdir(dataset_dir):
        raise FileNotFoundError(
            f"dataset directory not found: {dataset_dir}"
        )
    raise NotImplementedError(
        "Parsing is dataset specific; implement it against the release you evaluate on."
    )
