"""Import real AIS broadcast-point CSV files into a normalized JSONL stream.

Supports NOAA Marine Cadastre column names (both legacy uppercase and 2025+
lowercase variants) and common AIS CSV exports. This importer deliberately
does not label vessels as threats or pretend AIS is radar: it preserves AIS
observations as a separate input source for later fusion.
"""
from __future__ import annotations

import csv
import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TextIO


ALIASES = {
    "mmsi": ("mmsi", "MMSI"),
    "timestamp": ("base_date_time", "BaseDateTime", "timestamp", "Timestamp", "time"),
    "latitude": ("latitude", "LAT", "lat"),
    "longitude": ("longitude", "LON", "lon", "longitude"),
    "sog": ("sog", "SOG", "speed", "speed_over_ground"),
    "cog": ("cog", "COG", "course", "course_over_ground"),
    "heading": ("heading", "Heading", "true_heading"),
    "vessel_name": ("vessel_name", "VesselName", "name"),
    "vessel_type": ("vessel_type", "VesselType", "type"),
    "navigation_status": ("status", "Status", "navigation_status"),
    "imo": ("imo", "IMO"),
}


@dataclass
class ImportReport:
    source: str
    rows_read: int = 0
    rows_written: int = 0
    invalid_rows: int = 0
    outside_bbox: int = 0
    outside_time_range: int = 0
    missing_optional_values: int = 0


def _field(row: dict[str, str], name: str, required: bool = False) -> str | None:
    for alias in ALIASES[name]:
        value = row.get(alias)
        if value is not None and value.strip() != "":
            return value.strip()
    if required:
        raise ValueError(f"missing required field: {name}")
    return None


def _number(value: str | None, field: str) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid {field}: {value!r}") from exc
    if not math.isfinite(result):
        raise ValueError(f"non-finite {field}")
    return result


def _timestamp(value: str) -> datetime:
    raw = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"invalid timestamp: {value!r}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def normalize_row(row: dict[str, str]) -> dict:
    """Normalize one NOAA-style or common AIS CSV row."""
    mmsi = _field(row, "mmsi", required=True)
    # CSV readers may expose integer identifiers as strings ending in .0.
    if mmsi.endswith(".0") and mmsi[:-2].isdigit():
        mmsi = mmsi[:-2]
    if not mmsi.isdigit() or len(mmsi) != 9:
        raise ValueError(f"invalid MMSI: {mmsi!r}")

    timestamp = _timestamp(_field(row, "timestamp", required=True))
    lat = _number(_field(row, "latitude", required=True), "latitude")
    lon = _number(_field(row, "longitude", required=True), "longitude")
    if lat is None or not -90 <= lat <= 90:
        raise ValueError("latitude outside [-90, 90]")
    if lon is None or not -180 <= lon <= 180:
        raise ValueError("longitude outside [-180, 180]")

    sog = _number(_field(row, "sog"), "sog")
    cog = _number(_field(row, "cog"), "cog")
    heading = _number(_field(row, "heading"), "heading")
    if sog is not None and not 0 <= sog <= 102.2:
        sog = None  # AIS unavailable/sentinel values are not valid speed.
    if cog is not None and not 0 <= cog < 360:
        cog = None
    if heading is not None and not 0 <= heading <= 359:
        heading = None

    optional = {
        "vessel_name": _field(row, "vessel_name"),
        "vessel_type": _field(row, "vessel_type"),
        "navigation_status": _field(row, "navigation_status"),
        "imo": _field(row, "imo"),
    }
    return {
        "source": "ais_csv",
        "mmsi": mmsi,
        "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
        "latitude": lat,
        "longitude": lon,
        "speed_knots": sog,
        "course_deg": cog,
        "heading_deg": heading,
        **optional,
    }


def import_ais_csv(
    source: str | Path | TextIO,
    destination: str | Path,
    *,
    bbox: tuple[float, float, float, float] | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    max_rows: int | None = None,
) -> ImportReport:
    """Stream CSV rows to normalized JSONL.

    bbox is (min_lon, min_lat, max_lon, max_lat). Naive start/end values are
    interpreted as UTC. Invalid records are counted and skipped, not fatal.
    """
    if bbox is not None:
        min_lon, min_lat, max_lon, max_lat = bbox
        if not (-180 <= min_lon < max_lon <= 180 and -90 <= min_lat < max_lat <= 90):
            raise ValueError("bbox must be (min_lon, min_lat, max_lon, max_lat)")
    if start and start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end and end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    if start and end and start > end:
        raise ValueError("start must be <= end")
    if max_rows is not None and max_rows < 1:
        raise ValueError("max_rows must be positive")

    source_name = str(source) if isinstance(source, (str, Path)) else "<stream>"
    report = ImportReport(source=source_name)
    close_source = not hasattr(source, "read")
    handle = open(source, encoding="utf-8-sig", newline="") if close_source else source
    try:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("CSV is empty or has no header")
        header_names = {h.strip() for h in reader.fieldnames if h}
        for required in ("mmsi", "timestamp", "latitude", "longitude"):
            if not any(alias in header_names for alias in ALIASES[required]):
                raise ValueError(f"CSV missing required column: {required}")
        with open(destination, "w", encoding="utf-8", newline="") as out:
            for row in reader:
                if max_rows is not None and report.rows_read >= max_rows:
                    break
                report.rows_read += 1
                try:
                    item = normalize_row(row)
                except (ValueError, TypeError):
                    report.invalid_rows += 1
                    continue
                point_time = _timestamp(item["timestamp"])
                if bbox:
                    min_lon, min_lat, max_lon, max_lat = bbox
                    if not (
                        min_lon <= item["longitude"] <= max_lon
                        and min_lat <= item["latitude"] <= max_lat
                    ):
                        report.outside_bbox += 1
                        continue
                if (start and point_time < start) or (end and point_time > end):
                    report.outside_time_range += 1
                    continue
                if any(item[k] is None for k in ("speed_knots", "course_deg", "heading_deg")):
                    report.missing_optional_values += 1
                out.write(json.dumps(item, ensure_ascii=False) + "\n")
                report.rows_written += 1
    finally:
        if close_source:
            handle.close()
    return report


def report_dict(report: ImportReport) -> dict:
    return asdict(report)
