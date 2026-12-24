"""Reconcile weekday slots locally. A missing run is not a licence to backdate a post."""
import datetime as dt
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from ..trial import LIFE_START, slot
from ..collection.search_demand import ROOT
from .draft_identity import GITHUB_WEEKDAY_DRAFTS_START
from .run_exit_check import check_run

KST = ZoneInfo("Asia/Seoul")


def read_object(path):
    try:
        obj = json.loads(path.read_text())
        return obj if isinstance(obj, dict) else {}
    except (ValueError, OSError):
        return {}


def audit(root, today):
    """Include full weekends in the lookback. Never count today's work as late."""
    root = Path(root)
    base = root / ".local-drafts"
    records = read_object(base / "followup.json")
    results = []
    for delta in range(14, 0, -1):
        day = today - dt.timedelta(days=delta)
        if day < LIFE_START or not slot(day):
            continue
        date = str(day)
        friday = day.weekday() == 4 and day < GITHUB_WEEKDAY_DRAFTS_START  # later Fridays have an ordinary draft
        expected = date + ("-automation" if friday else "")
        record = read_object(base / f"{date}.run.json")
        recovery = read_object(base / f"{date}.recovery.json")
        plan = recovery.get("draft_id")
        valid_plan = (friday and isinstance(plan, str)
                      and re.fullmatch(r"\d{4}-\d{2}-\d{2}-automation", plan)
                      and date < plan[:10] <= str(today) and recovery.get("approved") is True)
        key = expected
        state = "MISSING_RECORD" if not record else check_run(record, root=root)["status"]
        if record and record.get("draft_id", expected) != expected:
            state = "CHECK_ID"
        if state != "COMPLETE" and valid_plan:
            key = plan
            state = "RECOVERY_PENDING"
            src = read_object(root / "data/automation_cases" / (key[:10] + ".json"))
            if src.get("publication_mode") == "manual_extra" and src.get("draft_id") == key:
                for receipt in (f"{key}.run.json", f"{date}.replacement.json", f"{key[:10]}.run.json"):
                    extra = read_object(base / receipt)
                    if extra.get("draft_id") == key and check_run(extra, root=root)["status"] == "COMPLETE":
                        state = "COMPLETE"
                        break
        if state == "COMPLETE":
            if isinstance(records.get(key), dict) and records[key].get("title"):
                continue
            state = "CHECK_TRACKING"
        ready = read_object(root / "docs/tistory" / f"{key}.json").get("publish_ready") is True
        if state == "RECOVERY_PENDING":
            action = "승인된 추가 원고가 있습니다. 담당 작업의 진행과 배포 기록만 대조하고 중복 제작하지 마세요."
        elif ready or key in records:
            action = "기존 원고의 배포와 추적 기록부터 대조하세요. 중복 제작 금지."
        elif state == "BLOCKED":
            action = "차단 근거와 재개 가능한 단계를 확인하세요. 기한 밖 추가 제작은 승인 후 별도 날짜로 진행하세요."
        else:
            action = "예약 실행 이력과 publish_bundle 재개 검사를 확인하세요. 누락을 보고하고 당일 편성도 계속하세요."
        results.append(dict(day=date, draft=key, status=state, action=action))
    return results


if __name__ == "__main__":
    print(json.dumps(audit(ROOT, dt.datetime.now(KST).date()), ensure_ascii=False, indent=2))
