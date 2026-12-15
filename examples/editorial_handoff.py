"""Reproduce three handoff decisions with synthetic inputs and no network."""

import json
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from blog_pipeline.collection.inbox_guard import inspect_inbox, write_collection_status
from blog_pipeline.publishing.run_exit_check import check_run


def demonstrate(root: Path) -> None:
    # The status belongs to Wednesday, but the last good file is from Monday.
    now = datetime(2026, 9, 2, 9, tzinfo=ZoneInfo("Asia/Seoul"))
    today = now.date().isoformat()
    inbox = root / "docs/inbox"
    inbox.mkdir(parents=True)
    latest = inbox / "latest.json"
    latest.write_text(json.dumps({"day": "2026-08-31", "selected": [{"title": "A"}]}))

    for state in ("BLOCKED", "READY"):
        if state == "READY":
            latest.write_text(json.dumps({"day": today, "selected": [{"title": "B"}]}))
        write_collection_status(
            inbox, kind="news", day_id=today, generated_at=now.isoformat(), state=state,
            reasons=["insufficient_candidates"] if state == "BLOCKED" else [],
        )
        result = inspect_inbox(kind="news", day_id=today, root=root, now=now)
        print(f"{state:7} -> {result['state']}", ", ".join(result["reasons"]))

    # An eligible topic and a saved draft still do not prove publication.
    draft = {"draft_id": today, "stage": "SELECTED_TEXT_DRAFT", "status": "INCOMPLETE"}
    result = check_run(draft, root=root)
    print(f"TEXT    -> {result['status']} {result['reason']}")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        demonstrate(Path(directory))
