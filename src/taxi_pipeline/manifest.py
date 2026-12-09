from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class ManifestEntry:
    dataset: str
    year: int
    month: int
    source_file: str
    status: str
    rows_loaded: int


class Manifest:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.entries = self._read()

    def _read(self) -> list[dict]:
        if not self.path.exists():
            return []
        try:
            obj = json.loads(self.path.read_text(encoding="utf-8"))
        except (ValueError, UnicodeError) as exc:
            raise ValueError("Invalid manifest JSON; review before a new load") from exc
        required = {"dataset", "year", "month", "source_file", "status", "rows_loaded"}
        if not isinstance(obj, list) or any(not isinstance(entry, dict) or
            not required.issubset(entry) or
            not isinstance(entry["dataset"], str) or
            type(entry["year"]) is not int or
            type(entry["month"]) is not int or
            not isinstance(entry["source_file"], str) or
            entry["status"] not in ("complete", "failed") or
            type(entry["rows_loaded"]) is not int or entry["rows_loaded"] < 0
            for entry in obj):
            raise ValueError("Invalid manifest structure; expected a list of completed month entries")
        return obj

    def is_complete(self, dataset: str, year: int, month: int) -> bool:
        return any(
            entry["dataset"] == dataset
            and entry["year"] == year
            and entry["month"] == month
            and entry["status"] == "complete"
            for entry in self.entries
        )

    def get_entry(self, dataset: str, year: int, month: int) -> dict | None:
        return next((entry for entry in self.entries if entry["dataset"] == dataset
                     and entry["year"] == year and entry["month"] == month), None)

    def upsert(self, entry: ManifestEntry) -> None:
        new_entries = [
            item for item in self.entries if not (
                item["dataset"] == entry.dataset
                and item["year"] == entry.year
                and item["month"] == entry.month
            )
        ] + [asdict(entry)]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temp_name = tempfile.mkstemp(prefix=".manifest-", suffix=".tmp", dir=self.path.parent)
        temp_path = Path(temp_name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as output:
                output.write(json.dumps(new_entries, indent=2))
            os.replace(temp_path, self.path)
            self.entries = new_entries
        finally:
            temp_path.unlink(missing_ok=True)
