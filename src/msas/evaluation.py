"""Metrics against simulated ground truth, for one run or many seeds."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from .config import Config
from .risk import Alert, ranked


def evaluate(alerts: dict[str, Alert], ground_truth: set[str], threshold: float) -> dict:
    """Precision/recall at the alert threshold, plus ranking quality.

    precision@k with k = number of true threats answers the analyst's question:
    "if I work the top of the list, how much of it is real?"
    """
    predicted = {tid for tid, a in alerts.items() if a.risk_score >= threshold}
    tp, fp = predicted & ground_truth, predicted - ground_truth
    fn = ground_truth - predicted
    precision = len(tp) / len(predicted) if predicted else 0.0
    recall = len(tp) / len(ground_truth) if ground_truth else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    k = len(ground_truth)
    top_k = {a.track_id for a in ranked(alerts)[:k]}
    return {
        "threshold": threshold,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "precision_at_k": round(len(top_k & ground_truth) / k, 3) if k else 0.0,
        "k": k,
        "false_alert_rate": round(len(fp) / len(alerts), 3) if alerts else 0.0,
        "true_positives": sorted(tp),
        "false_positives": sorted(fp),
        "false_negatives": sorted(fn),
    }


HELD_OUT_START_SEED = 1000  # weights were tuned on seeds 0-49; report on unseen seeds


def benchmark(base: Config, runs: int, start_seed: int = HELD_OUT_START_SEED) -> dict:
    """Run the pipeline on `runs` unseen seeds; report mean and std of each metric."""
    from .pipeline import run  # local import avoids a cycle

    keys = ("precision", "recall", "f1", "precision_at_k", "false_alert_rate")
    rows = []
    misses: dict[str, int] = {}
    false_alarms: dict[str, int] = {}
    for seed in range(start_seed, start_seed + runs):
        result = run(replace(base, seed=seed))
        ev = result.evaluation
        rows.append([ev[k] for k in keys])
        b = result.scenario.behaviours
        for tid in ev["false_negatives"]:
            misses[b[tid]] = misses.get(b[tid], 0) + 1
        for tid in ev["false_positives"]:
            false_alarms[b[tid]] = false_alarms.get(b[tid], 0) + 1
    arr = np.array(rows)
    return {
        "runs": runs,
        "seeds": f"{start_seed}-{start_seed + runs - 1}",
        "mean": {k: round(float(v), 3) for k, v in zip(keys, arr.mean(axis=0), strict=True)},
        "std": {k: round(float(v), 3) for k, v in zip(keys, arr.std(axis=0), strict=True)},
        "missed_threats_by_behaviour": dict(sorted(misses.items())),
        "false_alarms_by_behaviour": dict(sorted(false_alarms.items())),
    }
