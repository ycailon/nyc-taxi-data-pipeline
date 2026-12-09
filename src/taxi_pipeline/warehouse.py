from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from taxi_pipeline.transform import CANONICAL_COLUMNS


def connect(path: str | Path) -> sqlite3.Connection:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(destination)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def execute_sql_file(connection: sqlite3.Connection, path: str | Path) -> None:
    connection.executescript(Path(path).read_text(encoding="utf-8"))


def load_zones(connection: sqlite3.Connection, zone_path: str | Path) -> int:
    zones = pd.read_csv(zone_path)
    zones = zones.rename(columns={"LocationID": "location_id", "Borough": "borough", "Zone": "zone", "service_zone": "service_zone"})
    zones.to_sql("dim_zone", connection, if_exists="replace", index=False)
    connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_dim_zone_location ON dim_zone(location_id)")
    connection.commit()
    return len(zones)


def _insert_trips(connection: sqlite3.Connection, frame: pd.DataFrame) -> int:
    """Insert without an implicit pandas commit, so deletion + insertion can roll back."""
    if frame.empty:
        return 0
    missing = [col for col in CANONICAL_COLUMNS if col not in frame.columns]
    if missing:
        raise ValueError("Trip columns missing: " + ", ".join(missing))
    payload = frame[CANONICAL_COLUMNS].copy()
    for column in ("pickup_datetime", "dropoff_datetime"):
        payload[column] = payload[column].astype(str)
    # Python-native scalar types (and None) rather than numpy scalars that SQLite
    # may otherwise store as BLOBs.
    payload = payload.astype(object).where(pd.notna(payload), None)
    records = [tuple(row) for row in payload.itertuples(index=False, name=None)]
    placeholders = ",".join("?" for _ in CANONICAL_COLUMNS)
    columns = ",".join(CANONICAL_COLUMNS)
    connection.executemany(
        f"INSERT INTO fact_trip ({columns}) VALUES ({placeholders})", records
    )
    return len(records)


def append_trips(connection: sqlite3.Connection, frame: pd.DataFrame) -> int:
    with connection:
        return _insert_trips(connection, frame)


def replace_month(connection: sqlite3.Connection, year: int, month: int, frame: pd.DataFrame) -> int:
    """Replace one month atomically; insertion errors restore its old fact rows."""
    with connection:
        connection.execute("DELETE FROM fact_trip WHERE source_year = ? AND source_month = ?", (year, month))
        return _insert_trips(connection, frame)
