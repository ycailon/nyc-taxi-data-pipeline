"""Offline regressions using real SQLite and synthetic fixtures only."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
import requests

from taxi_pipeline.config import load_config
from taxi_pipeline.demo import make_demo_trips
from taxi_pipeline.manifest import Manifest, ManifestEntry
from taxi_pipeline.quality import classify_rows
from taxi_pipeline.source import download_file
from taxi_pipeline.transform import normalize_schema
from taxi_pipeline.warehouse import connect, execute_sql_file, replace_month

ROOT = Path(__file__).resolve().parents[1]


def _config():
    return load_config(ROOT / "config/pipeline.yaml")


def _valid_frame():
    data = make_demo_trips(2)
    return normalize_schema(data, _config(), 2025, 1)


@pytest.mark.parametrize("field", ["trip_distance", "fare_amount", "total_amount", "trip_minutes"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_required_measure_rejected(field, value):
    frame = _valid_frame()
    frame.loc[0, field] = value
    valid, bad = classify_rows(frame, _config().quality)
    assert len(valid) == 1
    assert len(bad) == 1
    assert "invalid" in bad.iloc[0]["rejection_reason"]


def test_missing_numeric_value_rejected():
    data = make_demo_trips(2)
    data.loc[0, "fare_amount"] = None
    frame = normalize_schema(data, _config(), 2025, 1)
    _, rejected = classify_rows(frame, _config().quality)
    assert len(rejected) == 1
    assert "invalid" in rejected.iloc[0]["rejection_reason"]


def test_zero_filled_optional_fields_remain_accepted():
    raw = make_demo_trips(2).drop(columns=["tip_amount", "Airport_fee", "cbd_congestion_fee"])
    normalized = normalize_schema(raw, _config(), 2024, 12)
    valid, rejected = classify_rows(normalized, _config().quality)
    assert len(valid) == 2 and rejected.empty
    assert valid["cbd_congestion_fee"].eq(0).all()


def test_failed_month_insert_restores_existing_rows(tmp_path):
    connection = connect(tmp_path / "taxi.db")
    try:
        execute_sql_file(connection, ROOT / "sql/schema.sql")
        original = _valid_frame()
        assert replace_month(connection, 2025, 1, original) == 2
        before = connection.execute("SELECT trip_id, total_amount FROM fact_trip ORDER BY trip_id").fetchall()
        broken = original.copy()
        broken.loc[1, "trip_id"] = broken.loc[0, "trip_id"]
        with pytest.raises(sqlite3.IntegrityError):
            replace_month(connection, 2025, 1, broken)
        after = connection.execute("SELECT trip_id, total_amount FROM fact_trip ORDER BY trip_id").fetchall()
        assert after == before
    finally:
        connection.close()


def test_empty_month_replaces_old_rows(tmp_path):
    connection = connect(tmp_path / "taxi.db")
    try:
        execute_sql_file(connection, ROOT / "sql/schema.sql")
        frame = _valid_frame()
        assert replace_month(connection, 2025, 1, frame) == 2
        assert replace_month(connection, 2025, 1, frame.iloc[0:0]) == 0
        assert connection.execute("SELECT COUNT(*) FROM fact_trip").fetchone()[0] == 0
    finally:
        connection.close()


def test_interrupted_download_keeps_prior_file(tmp_path, monkeypatch):
    path = tmp_path / "trip.parquet"
    path.write_bytes(b"previous-good-data")
    class BrokenResponse:
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def raise_for_status(self): pass
        def iter_content(self, chunk_size):
            yield b"partial"
            raise requests.ConnectionError("synthetic interruption")
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: BrokenResponse())
    with pytest.raises(requests.ConnectionError):
        download_file("https://example.org/only-mocked", path)
    assert path.read_bytes() == b"previous-good-data"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["trip.parquet"]


def test_successful_mock_download_replaces_prior_file(tmp_path, monkeypatch):
    path = tmp_path / "trip.parquet"
    path.write_bytes(b"previous-good-data")
    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def raise_for_status(self): pass
        def iter_content(self, chunk_size): return iter([b"new", b"-data"])
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: Response())
    assert download_file("https://example.org/only-mocked", path) == path
    assert path.read_bytes() == b"new-data"


@pytest.mark.parametrize("data", [{}, {"oops": 1}, ["bad"], "invalid"])
def test_manifest_rejects_invalid_json_structure(tmp_path, data):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="manifest"):
        Manifest(path)


def test_manifest_write_preserves_old_file_if_replace_fails(tmp_path, monkeypatch):
    path = tmp_path / "manifest.json"
    manifest = Manifest(path)
    manifest.upsert(ManifestEntry("yellow", 2025, 1, "a.parquet", "complete", 2))
    before = path.read_bytes()
    import taxi_pipeline.manifest as module
    def broken_replace(*args, **kwargs):
        raise OSError("synthetic rename failed")
    monkeypatch.setattr(module.os, "replace", broken_replace)
    with pytest.raises(OSError, match="rename failed"):
        manifest.upsert(ManifestEntry("yellow", 2025, 2, "b.parquet", "complete", 3))
    assert path.read_bytes() == before
    assert len(Manifest(path).entries) == 1


def test_route_mart_keeps_distinct_location_ids_with_same_names(tmp_path):
    connection = connect(tmp_path / "taxi.db")
    try:
        execute_sql_file(connection, ROOT / "sql/schema.sql")
        pd.DataFrame([
            {"location_id":1,"borough":"Demo","zone":"Same","service_zone":"Yellow"},
            {"location_id":2,"borough":"Demo","zone":"Same","service_zone":"Yellow"},
            {"location_id":3,"borough":"Demo","zone":"Destination","service_zone":"Yellow"},
        ]).to_sql("dim_zone", connection, index=False, if_exists="replace")
        frame = _valid_frame()
        frame.loc[0,"pickup_location_id"] = 1
        frame.loc[1,"pickup_location_id"] = 2
        frame["dropoff_location_id"] = 3
        replace_month(connection, 2025, 1, frame)
        execute_sql_file(connection, ROOT / "sql/marts.sql")
        rows = connection.execute("SELECT pickup_location_id, dropoff_location_id, trip_count FROM mart_route_performance ORDER BY pickup_location_id").fetchall()
        assert rows == [(1,3,1), (2,3,1)]
        assert connection.execute("SELECT SUM(trip_count) FROM mart_route_performance").fetchone()[0] == 2
    finally:
        connection.close()


def test_configuration_prevents_invalid_bounds(tmp_path):
    yaml_text = (ROOT / "config/pipeline.yaml").read_text(encoding="utf-8")
    p = tmp_path / "config.yaml"
    p.write_text(yaml_text.replace("max_trip_hours: 12", "max_trip_hours: -3"), encoding="utf-8")
    with pytest.raises(ValueError, match="max_trip_hours"):
        load_config(p)


def test_corrupt_manifest_before_processing_fails_without_downloads(tmp_path, monkeypatch):
    from taxi_pipeline import pipeline
    (tmp_path / "data").mkdir()
    (tmp_path / "data/manifest.json").write_text("bad manifest", encoding="utf-8")
    counter=Mock(side_effect=AssertionError("No downloads expected"))
    monkeypatch.setattr(pipeline, "download_file", counter)
    with pytest.raises(ValueError, match="manifest"):
        pipeline.run_live_month(tmp_path, _config(), 2025, 1)
    counter.assert_not_called()


def _prepare_demo_root(root):
    (root / "config").mkdir(parents=True, exist_ok=True)
    (root / "sql").mkdir(parents=True, exist_ok=True)
    (root / "config/pipeline.yaml").write_bytes((ROOT / "config/pipeline.yaml").read_bytes())
    for sql in ("schema.sql", "marts.sql"):
        (root / "sql" / sql).write_bytes((ROOT / "sql" / sql).read_bytes())


def test_manifest_verified_month_skips_without_download(tmp_path, monkeypatch):
    from taxi_pipeline import pipeline
    _prepare_demo_root(tmp_path)
    summary = pipeline.run_demo(tmp_path, _config(), rows=30)
    source_path = tmp_path / "data/generated/yellow_demo.csv"
    manifest = Manifest(tmp_path / "data/manifest.json")
    manifest.upsert(ManifestEntry("yellow", 2025, 1, str(source_path), "complete", summary["rows_loaded"]))
    counter = Mock(side_effect=AssertionError("No downloads expected"))
    monkeypatch.setattr(pipeline, "download_file", counter)
    result = pipeline.run_live_month(tmp_path, _config(), 2025, 1)
    assert result["status"] == "skipped"
    counter.assert_not_called()


def test_manifest_does_not_skip_when_warehouse_missing(tmp_path, monkeypatch):
    from taxi_pipeline import pipeline
    (tmp_path / "data").mkdir()
    source_path = tmp_path / "existing.parquet"
    source_path.write_bytes(b"local fixture placeholder only")
    manifest = Manifest(tmp_path / "data/manifest.json")
    manifest.upsert(ManifestEntry("yellow", 2025, 1, str(source_path), "complete", 12))
    mocked_download = Mock()
    monkeypatch.setattr(pipeline, "download_file", mocked_download)
    monkeypatch.setattr(pipeline, "process_month", Mock(return_value={"rows_loaded": 12}))
    result = pipeline.run_live_month(tmp_path, _config(), 2025, 1)
    assert result["rows_loaded"] == 12
    assert mocked_download.call_count == 2


def test_manifest_does_not_skip_mismatched_warehouse_count(tmp_path, monkeypatch):
    from taxi_pipeline import pipeline
    _prepare_demo_root(tmp_path)
    summary = pipeline.run_demo(tmp_path, _config(), rows=30)
    source_path = tmp_path / "data/generated/yellow_demo.csv"
    Manifest(tmp_path / "data/manifest.json").upsert(
        ManifestEntry("yellow", 2025, 1, str(source_path), "complete", summary["rows_loaded"] + 1)
    )
    mocked_download = Mock()
    monkeypatch.setattr(pipeline, "download_file", mocked_download)
    monkeypatch.setattr(pipeline, "process_month", Mock(return_value={"rows_loaded": 27}))
    result = pipeline.run_live_month(tmp_path, _config(), 2025, 1)
    assert result["rows_loaded"] == 27
    assert mocked_download.call_count == 2


def test_empty_download_rejected_without_overwriting_old(tmp_path, monkeypatch):
    path = tmp_path / "trip.parquet"
    path.write_bytes(b"existing")
    class Empty:
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def raise_for_status(self): pass
        def iter_content(self, chunk_size): return iter([])
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: Empty())
    with pytest.raises(ValueError, match="empty"):
        download_file("https://example.org/mocked", path)
    assert path.read_bytes() == b"existing"


def test_demo_sql_marts_reconcile_with_fact_counts(tmp_path):
    from taxi_pipeline.pipeline import run_demo
    _prepare_demo_root(tmp_path)
    summary = run_demo(tmp_path, _config(), rows=500)
    assert (summary["source_rows"], summary["valid_rows"], summary["rejected_rows"]) == (500, 497, 3)
    with sqlite3.connect(tmp_path / "data/warehouse/taxi.db") as con:
        facts = con.execute("SELECT COUNT(*) FROM fact_trip").fetchone()[0]
        daily = con.execute("SELECT SUM(trip_count) FROM mart_daily_kpis").fetchone()[0]
        hourly = con.execute("SELECT SUM(trip_count) FROM mart_hourly_demand").fetchone()[0]
        zone = con.execute("SELECT SUM(trip_count) FROM mart_zone_performance").fetchone()[0]
        route = con.execute("SELECT SUM(trip_count) FROM mart_route_performance").fetchone()[0]
        assert (facts, daily, hourly, zone, route) == (497,) * 5
