"""Atomic local snapshots. Never pass off yesterday's leads as today's."""
import json
from pathlib import Path
from tempfile import NamedTemporaryFile


def save(target, data):
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, mode="w", encoding="utf-8", delete=False) as tmp:
        json.dump(data, tmp, ensure_ascii=False, indent=2)
        tmp.write("\n")
    Path(tmp.name).replace(target)


def previous(target, day):
    try:
        data = json.loads(target.read_text())
        if isinstance(data, dict) and data.get("day") == str(day):
            return data
    except (OSError, ValueError):
        pass
    return {}
