"""Command-line entry point.

    msas run [--seed 7] [--out output/]       simulated scenario -> dashboard
    msas benchmark [--runs 50]                metrics over unseen simulated seeds
    msas import-ais --csv data.csv --out ais.jsonl
"""
from __future__ import annotations

import argparse
import json
import logging
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from . import dashboard
from .ais import import_ais_csv, report_dict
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
    (out / "alerts.json").write_text(json.dumps({
        "alerts": [a.to_dict() for a in ranked(result.alerts)],
        "evaluation": result.evaluation,
    }, indent=2))
    page = dashboard.write(result, out / "dashboard.html")
    log.info("Wrote %s and %s", out / "alerts.json", page)


def _cmd_benchmark(args: argparse.Namespace, cfg: Config) -> None:
    print(json.dumps(benchmark(cfg, args.runs), indent=2))


def _parse_iso(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use ISO-8601, e.g. 2025-01-01T00:00:00Z") from exc
    return parsed.replace(tzinfo=parsed.tzinfo or timezone.utc)


def _cmd_import_ais(args: argparse.Namespace, cfg: Config) -> None:
    bbox = tuple(args.bbox) if args.bbox else None
    report = import_ais_csv(args.csv, args.out, bbox=bbox, start=args.start,
                            end=args.end, max_rows=args.max_rows)
    report_path = Path(args.report) if args.report else Path(str(args.out) + ".report.json")
    report_path.write_text(json.dumps(report_dict(report), indent=2), encoding="utf-8")
    log.info("Imported %d/%d AIS rows; invalid=%d, outside bbox=%d, outside time=%d",
             report.rows_written, report.rows_read, report.invalid_rows,
             report.outside_bbox, report.outside_time_range)
    log.info("Normalized observations: %s | report: %s", args.out, report_path)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="msas", description="Maritime security analytics prototype")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    p_run = sub.add_parser("run", help="run one simulated scenario and build the dashboard")
    p_run.add_argument("--seed", type=int, default=42)
    p_run.add_argument("--out", default="output")
    p_run.set_defaults(func=_cmd_run)
    p_bench = sub.add_parser("benchmark", help="average metrics over many unseen simulated seeds")
    p_bench.add_argument("--runs", type=int, default=50)
    p_bench.set_defaults(func=_cmd_benchmark)
    p_ais = sub.add_parser("import-ais", help="normalize a NOAA/common AIS broadcast CSV to JSONL")
    p_ais.add_argument("--csv", required=True, help="path to source AIS CSV")
    p_ais.add_argument("--out", required=True, help="normalized JSONL output path")
    p_ais.add_argument("--bbox", nargs=4, type=float, metavar=("MIN_LON", "MIN_LAT", "MAX_LON", "MAX_LAT"))
    p_ais.add_argument("--start", type=_parse_iso, help="inclusive ISO-8601 timestamp")
    p_ais.add_argument("--end", type=_parse_iso, help="inclusive ISO-8601 timestamp")
    p_ais.add_argument("--max-rows", type=int, help="optional row cap for large files")
    p_ais.add_argument("--report", help="optional report JSON path")
    p_ais.set_defaults(func=_cmd_import_ais)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(message)s")
    args.func(args, Config())


if ( __name__ == "__main__"):
    main()
