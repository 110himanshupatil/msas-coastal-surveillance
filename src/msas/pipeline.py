"""End-to-end pipeline: simulate -> correlate -> detect -> fuse -> evaluate."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from .anomaly import AnomalyResult, detect_anomalies
from .config import Config
from .correlation import CorrelationResult, correlate
from .evaluation import evaluate
from .risk import Alert, fuse
from .simulate import Scenario, generate_scenario

log = logging.getLogger(__name__)


@dataclass
class PipelineResult:
    scenario: Scenario
    correlation: dict[str, CorrelationResult]
    anomalies: dict[str, AnomalyResult]
    alerts: dict[str, Alert]
    evaluation: dict


def run(cfg: Config | None = None) -> PipelineResult:
    cfg = cfg or Config()
    scenario = generate_scenario(cfg)
    log.debug("seed=%s vessels=%d", cfg.seed, len(scenario.radar_tracks))
    corr = correlate(scenario)
    anomalies = detect_anomalies(scenario)
    alerts = fuse(corr, anomalies, cfg)
    ev = evaluate(alerts, scenario.ground_truth, cfg.alert_threshold)
    return PipelineResult(scenario, corr, anomalies, alerts, ev)
