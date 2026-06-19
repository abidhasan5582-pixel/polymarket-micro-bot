from __future__ import annotations

from pathlib import Path
from typing import Any


def load_csv(filepath: str | Path) -> list[dict[str, Any]]:
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"Data file not found: {path}")
    with open(path) as f:
        lines = f.readlines()
    if not lines:
        return []
    headers = [h.strip().lower() for h in lines[0].strip().split(",")]
    records: list[dict[str, Any]] = []
    for line in lines[1:]:
        line = line.strip()
        if not line:
            continue
        values = line.split(",")
        record = {}
        for i, header in enumerate(headers):
            raw = values[i].strip() if i < len(values) else ""
            try:
                record[header] = float(raw)
            except ValueError:
                record[header] = raw
        records.append(record)
    return records
