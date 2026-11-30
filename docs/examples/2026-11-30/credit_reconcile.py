"""Reconcile a hypothetical single-currency credit ledger; not a billing API.

Usage: python3 credit_reconcile.py credit-example.csv
Exit: 0 matched, 1 mismatch, 2 invalid input. Does not connect to any service.
Keep API keys and real invoices out of the sample file.
"""
import argparse
import csv
import json
import sys
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path

KINDS = {"opening", "purchased", "granted", "used", "expired", "refunded", "closing"}


def reconcile(path):
    values = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != ["kind", "amount"]:
            raise ValueError("Expected columns kind,amount")
        for row in reader:
            kind, raw = row.get("kind"), row.get("amount")
            if set(row) != {"kind", "amount"} or kind not in KINDS or kind in values:
                raise ValueError("Unknown, duplicate or malformed row")
            if not raw or len(raw) > 50:
                raise ValueError("Missing or overlong amount")
            try:
                value = Decimal(raw)
            except InvalidOperation as exc:
                raise ValueError("Amounts must be decimal numbers") from exc
            if not value.is_finite() or value < 0 or abs(value.adjusted()) > 12:
                raise ValueError("Amounts must be finite nonnegative ledger totals")
            values[kind] = value
    if set(values) != KINDS:
        raise ValueError("All seven ledger kinds are required, including explicit zeros")
    with localcontext() as context:
        context.prec = 64  # Seven bounded input totals, without binary float rounding.
        expected = (values["opening"] + values["purchased"] + values["granted"]
                    - values["used"] - values["expired"] - values["refunded"])
        difference = values["closing"] - expected
    return {"expected_closing": str(expected), "reported_closing": str(values["closing"]),
            "difference": str(difference), "matches": difference == 0}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path", type=Path)
    args = parser.parse_args(argv)
    try:
        result = reconcile(args.csv_path)
    except (ValueError, OSError, csv.Error, UnicodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["matches"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
