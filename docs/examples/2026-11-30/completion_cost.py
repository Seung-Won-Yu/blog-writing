"""Summarize recorded AI attempts, including failed attempts. No network or API keys.

Usage: python3 completion_cost.py completion-cost-example.csv
Costs must already use one billing unit and plan. This does not fetch prices,
verify answers, or infer which model is best. accepted is a user-supplied judgment.
seconds is summed attempt time, not wall-clock duration of parallel work.
"""
import argparse
import csv
import json
import sys
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path

COLUMNS = ["case_id", "candidate", "attempt", "cost", "seconds", "accepted", "unit"]


def amount(raw):
    if not raw or len(raw) > 40:
        raise ValueError("Missing or overlong number")
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError("Invalid decimal number") from exc
    if not value.is_finite() or value < 0 or abs(value.adjusted()) > 12:
        raise ValueError("Numbers must be finite nonnegative values")
    return value


def summarize(path):
    groups, seen, units = {}, set(), set()
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != COLUMNS:
            raise ValueError("Expected columns: " + ",".join(COLUMNS))
        for index, row in enumerate(reader):
            if index >= 10000 or set(row) != set(COLUMNS):
                raise ValueError("Too many or malformed rows")
            case_id, candidate, unit = (str(row.get(k) or "").strip()
                                        for k in ("case_id", "candidate", "unit"))
            if any(not value or len(value) > 80 for value in (case_id, candidate, unit)):
                raise ValueError("Case, candidate and billing unit are required")
            attempt = row.get("attempt") or ""
            if not attempt.isascii() or not attempt.isdecimal() or not 1 <= int(attempt) <= 1000000000:
                raise ValueError("attempt must be a positive integer")
            key = (case_id, candidate, int(attempt))
            if key in seen:
                raise ValueError("Duplicate case/candidate/attempt")
            seen.add(key)
            units.add(unit)
            if len(units) > 1:
                raise ValueError("Use one billing unit; do not mix USD and credits or different credit plans")
            if row.get("accepted") not in ("yes", "no"):
                raise ValueError("accepted must be yes or no")
            group = groups.setdefault(candidate, {"cases": set(), "completed": set(),
                                                  "costs": [], "seconds": []})
            group["cases"].add(case_id)
            if row["accepted"] == "yes":
                group["completed"].add(case_id)
            group["costs"].append(amount(row.get("cost")))
            group["seconds"].append(amount(row.get("seconds")))
    if not seen:
        raise ValueError("At least one recorded attempt is required")
    all_cases = set().union(*(g["cases"] for g in groups.values()))
    same_cases = all(g["cases"] == all_cases for g in groups.values())
    results = []
    with localcontext() as context:
        context.prec = 64
        for candidate, group in sorted(groups.items()):
            total = sum(group["costs"], Decimal(0))
            completed = len(group["completed"])
            results.append({
                "candidate": candidate,
                "attempts": len(group["costs"]),
                "cases_seen": len(group["cases"]),
                "cases_completed": completed,
                "missing_cases": sorted(all_cases - group["cases"]),
                "all_cases_completed": group["completed"] == all_cases,
                "total_cost": str(total),
                "sum_attempt_seconds": str(sum(group["seconds"], Decimal(0))),
                "cost_per_completed_case": str(total / completed) if completed else None,
            })
    return {"unit": next(iter(units)), "same_cases": same_cases, "candidates": results,
            "note": "No ranking. accepted is user-supplied; compare the same tasks and acceptance criteria."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path", type=Path)
    args = parser.parse_args(argv)
    try:
        result = summarize(args.csv_path)
    except (ValueError, OSError, csv.Error, UnicodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
