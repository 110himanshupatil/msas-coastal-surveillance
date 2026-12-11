"""Command-line entry point.

    msas run [--seed 7] [--out output/]       one scenario -> alerts.json + dashboard.html
    msas benchmark [--runs 50]                metrics averaged over unseen seeds
"""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import replace
from pathlib import Path

from . import dashboard
from .config import Config
from .evaluation import benchmark
from .pipeline import run
from .risk import ranked

log = logging.getLogger("msas")


def _cmd_run(args: argparse.Namespace, cfg: Config) -> None:
    result = run(replace(cfg, seed=args.seed))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    log.info("Tracks: %d | ground-truth threats: %s",
             len(result.scenario.radar_tracks), sorted(result.scenario.ground_truth))
    for a in ranked(result.alerts):
        log.info("%s %5.1f %-6s %s", a.track_id, a.risk_score, a.tier, "; ".join(a.reasons))
    log.info("Evaluation: %s", json.dumps(result.evaluation))

    (out / "alerts.json").write_text(json.dumps({
        "alerts": [a.to_dict() for a in ranked(result.alerts)],
        "evaluation": result.evaluation,
    }, indent=2))
    page = dashboard.write(result, out / "dashboard.html")
    log.info("Wrote %s and %s", out / "alerts.json", page)


def _cmd_benchmark(args: argparse.Namespace, cfg: Config) -> None:
    report = benchmark(cfg, args.runs)
    print(json.dumps(report, indent=2))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="msas", description="Maritime security analytics prototype")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="run one scenario and build the dashboard")
    p_run.add_argument("--seed", type=int, default=42)
    p_run.add_argument("--out", default="output")
    p_run.set_defaults(func=_cmd_run)

    p_bench = sub.add_parser("benchmark", help="average metrics over many unseen seeds")
    p_bench.add_argument("--runs", type=int, default=50)
    p_bench.set_defaults(func=_cmd_benchmark)

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(message)s")
    args.func(args, Config())


if __name__ == "__main__":
    main()
