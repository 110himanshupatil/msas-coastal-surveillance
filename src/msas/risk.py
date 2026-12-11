"""
Fuses the dark-vessel signal with the behavioural score into one explainable
0-100 risk score.

A dark flag on its own is weak evidence (fishing boats switch AIS off all the
time), so it carries a small weight. Dark *and* behaving anomalously is the
pattern that matters, so that combination earns a bonus.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .anomaly import AnomalyResult
from .config import Config
from .correlation import CorrelationResult


@dataclass
class Alert:
    track_id: str
    risk_score: float
    tier: str
    dark: bool
    reasons: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def tier_for(score: float, cfg: Config) -> str:
    if score >= cfg.tier_high:
        return "HIGH"
    if score >= cfg.tier_medium:
        return "MEDIUM"
    return "LOW"


def fuse(corr: dict[str, CorrelationResult], anom: dict[str, AnomalyResult],
         cfg: Config) -> dict[str, Alert]:
    alerts = {}
    for tid, c in corr.items():
        a = anom[tid]
        s = a.anomaly_score * cfg.anomaly_weight
        reasons = []
        if c.dark_flag:
            s += cfg.dark_weight
            reasons.append(f"no AIS match for {c.max_unmatched_minutes} min (dark vessel)")
            if a.anomaly_score >= cfg.dark_anomaly_min:
                s += cfg.dark_and_anomalous_bonus
                reasons.append("dark AND behaving anomalously")
        reasons.extend(a.reasons)
        s = round(min(s, 100.0), 1)
        alerts[tid] = Alert(tid, s, tier_for(s, cfg), c.dark_flag,
                            reasons or ["no anomalous indicators"])
    return alerts


def ranked(alerts: dict[str, Alert]) -> list[Alert]:
    return sorted(alerts.values(), key=lambda a: (-a.risk_score, a.track_id))
