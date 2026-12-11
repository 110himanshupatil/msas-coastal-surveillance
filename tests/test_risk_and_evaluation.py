from msas.anomaly import AnomalyResult
from msas.config import Config
from msas.correlation import CorrelationResult
from msas.evaluation import evaluate
from msas.risk import Alert, fuse, ranked


def _corr(tid, dark):
    return CorrelationResult(tid, None if dark else "123", 0.0 if dark else 1.0, 120 if dark else 0, dark)


def _anom(tid, score):
    return AnomalyResult(tid, {}, None, False, score, ["x"] if score else [])


def test_dark_alone_is_low_but_dark_plus_anomalous_is_high():
    cfg = Config()
    alerts = fuse({"A": _corr("A", True), "B": _corr("B", True)},
                  {"A": _anom("A", 0), "B": _anom("B", 60)}, cfg)
    assert alerts["A"].tier == "LOW"
    assert alerts["B"].tier == "HIGH"


def test_behaviour_outranks_darkness():
    # Bug in v0.1: harmless dark vessels outranked every real threat.
    cfg = Config()
    alerts = fuse({"dark": _corr("dark", True), "odd": _corr("odd", False)},
                  {"dark": _anom("dark", 0), "odd": _anom("odd", 55)}, cfg)
    assert ranked(alerts)[0].track_id == "odd"


def _alert(tid, score):
    return Alert(tid, score, "LOW", False, [])


def test_evaluate_counts():
    alerts = {"a": _alert("a", 90), "b": _alert("b", 50), "c": _alert("c", 10), "d": _alert("d", 5)}
    ev = evaluate(alerts, {"a", "c"}, threshold=35)
    assert (ev["precision"], ev["recall"]) == (0.5, 0.5)
    assert ev["precision_at_k"] == 0.5          # top-2 = a, b
    assert ev["false_positives"] == ["b"] and ev["false_negatives"] == ["c"]


def test_evaluate_handles_no_predictions_and_no_truth():
    alerts = {"a": _alert("a", 1)}
    assert evaluate(alerts, {"a"}, 35)["precision"] == 0.0
    assert evaluate(alerts, set(), 35)["recall"] == 0.0
