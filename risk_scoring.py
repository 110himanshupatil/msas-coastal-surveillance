"""
risk_scoring.py
----------------
Fusion layer: combines the correlation engine's dark-vessel flag with the
anomaly model's behavioural score into one explainable 0-100 risk score,
plus a human-readable list of contributing factors -- matching the
"explainability layer" requirement in the problem statement (every alert
must state WHY it was raised, not just a black-box number).
"""

DARK_VESSEL_WEIGHT = 45
ANOMALY_WEIGHT = 0.55  # anomaly_score is already 0-100, scaled down when combined


def fuse(correlation_results, anomaly_results):
    fused = {}
    for vid in correlation_results:
        corr = correlation_results[vid]
        anom = anomaly_results[vid]

        score = 0.0
        reasons = []

        if corr["dark_vessel_flag"]:
            score += DARK_VESSEL_WEIGHT
            reasons.append(f"no AIS correlation for {corr['max_unmatched_minutes']} min (dark-vessel candidate)")

        score += anom["anomaly_score"] * ANOMALY_WEIGHT
        reasons.extend(anom["anomaly_reasons"])

        score = round(min(score, 100), 1)

        if score >= 70:
            tier = "HIGH"
        elif score >= 40:
            tier = "MEDIUM"
        else:
            tier = "LOW"

        fused[vid] = {
            "vessel_id": vid,
            "risk_score": score,
            "risk_tier": tier,
            "reasons": reasons if reasons else ["no anomalous indicators detected"],
            "dark_vessel_flag": corr["dark_vessel_flag"],
        }
    return fused


def evaluate(fused, ground_truth_threats, threshold=40):
    """Precision/recall of the pipeline against the simulation's known ground truth."""
    predicted = {vid for vid, r in fused.items() if r["risk_score"] >= threshold}
    truth = set(ground_truth_threats)

    tp = len(predicted & truth)
    fp = len(predicted - truth)
    fn = len(truth - predicted)

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    false_alert_rate = fp / len(fused) if fused else 0.0

    return {
        "precision": round(precision, 2),
        "recall": round(recall, 2),
        "false_alert_rate": round(false_alert_rate, 2),
        "true_positives": sorted(predicted & truth),
        "false_positives": sorted(predicted - truth),
        "false_negatives": sorted(truth - predicted),
    }
