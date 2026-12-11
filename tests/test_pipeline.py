from dataclasses import replace

from msas import dashboard
from msas.config import Config
from msas.evaluation import benchmark
from msas.pipeline import run
from msas.risk import ranked


def test_evaluation_uses_the_dashboard_alert_threshold(result):
    # Bug in v0.1: metrics were computed at 20 while the dashboard's tiers started at 40.
    assert result.evaluation["threshold"] == result.scenario.config.tier_medium


def test_top_of_list_is_real_threats(result):
    k = len(result.scenario.ground_truth)
    top = {a.track_id for a in ranked(result.alerts)[:k]}
    assert len(top & result.scenario.ground_truth) >= k - 1


def test_dark_but_harmless_vessels_are_not_alerts(result):
    for tid, beh in result.scenario.behaviours.items():
        if beh == "dark_normal":
            assert result.alerts[tid].tier == "LOW"


def test_every_alert_explains_itself(result):
    for a in result.alerts.values():
        assert a.reasons


def test_benchmark_on_unseen_seeds_meets_floor():
    report = benchmark(Config(), runs=10)
    assert report["mean"]["precision_at_k"] >= 0.9
    assert report["mean"]["recall"] >= 0.9


def test_dashboard_escapes_script_breaking_text(result):
    alert = next(iter(result.alerts.values()))
    alert.reasons.append("</script><script>alert(1)</script>")
    html = dashboard.render(result)
    assert html.count("</script>") == 2  # only the two real closing tags
    alert.reasons.pop()


def test_run_is_deterministic():
    a, b = run(Config(seed=7)), run(replace(Config(), seed=7))
    assert {k: v.risk_score for k, v in a.alerts.items()} == {k: v.risk_score for k, v in b.alerts.items()}
