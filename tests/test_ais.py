import json
import pytest

from datetime import datetime, timezone
from io import StringIO

from msas.ais import import_ais_csv, normalize_row


HEADER = "MMSI,BaseDateTime,LAT,LON,SOG,COG,Heading,VesselName,VesselType,Status,IMO\n"
ROW = "477220100,2025-01-02T03:04:05,15.2,73.4,8.5,180,179,TEST SHIP,70,0,IMO1234567\n"


def test_normalizes_noaa_legacy_columns():
    item = normalize_row(dict(zip(HEADER.strip().split(","), ROW.strip().split(","), strict=True)))
    assert item["mmsi"] == "477220100"
    assert item["timestamp"] == "2025-01-02T03:04:05Z"
    assert item["speed_knots"] == 8.5
    assert item["source"] == "ais_csv"


def test_supports_2025_lowercase_column_names():
    row = {"mmsi": "477220100", "base_date_time": "2025-01-02T03:04:05Z",
           "latitude": "15.2", "longitude": "73.4", "sog": "", "cog": "511"}
    item = normalize_row(row)
    assert item["speed_knots"] is None
    assert item["course_deg"] is None


def test_import_streams_and_filters_bbox_and_time(tmp_path):
    out = tmp_path / "ais.jsonl"
    csv_data = HEADER + ROW + "477220101,2025-01-02T03:04:05,25.2,73.4,8,180,180,,,,\n"
    report = import_ais_csv(StringIO(csv_data), out,
                            bbox=(73.0, 14.0, 74.0, 16.0),
                            start=datetime(2025, 1, 1, tzinfo=timezone.utc))
    records = [json.loads(line) for line in out.read_text().splitlines()]
    assert report.rows_read == 2
    assert report.rows_written == 1
    assert report.outside_bbox == 1
    assert records[0]["mmsi"] == "477220100"


def test_invalid_mmsi_is_rejected():
    with pytest.raises(ValueError, match="MMSI"):
        normalize_row({"mmsi": "123", "base_date_time": "2025-01-01T00:00:00Z",
                       "latitude": "15", "longitude": "73"})


def test_invalid_rows_are_counted_and_skipped(tmp_path):
    out = tmp_path / "ais.jsonl"
    report = import_ais_csv(StringIO(HEADER + ROW + "bad,row\n"), out)
    assert report.rows_written == 1
    assert report.invalid_rows == 1
