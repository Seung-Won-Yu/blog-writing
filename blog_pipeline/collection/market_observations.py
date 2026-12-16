"""Local market observations, independent of the blog's own search analytics."""
import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from .search_demand import evidence_host


def normalize_term(term):
    return re.sub(r"\s+", "", term).casefold()


def google_kr_chart(url):
    if evidence_host(url) != "trends.google.com":
        return False
    params = parse_qs(urlsplit(url).query)
    return params.get("geo") == ["KR"] and not params.get("gprop")


def volume_range(pc, mobile):
    # A masked cell is in [0, 9]. Never substitute a midpoint.
    cells = (pc, mobile)
    if any(v != "<10" and (type(v) is not int or v < 10) for v in cells):
        raise ValueError("expected integer search counts or <10")
    low = sum(v for v in cells if v != "<10")
    return [low, low + 9 * cells.count("<10")]


def observations(base, day):
    """Combine only exact terms. Keep each chart on its own scale and retain provenance."""
    terms, invalid = {}, []
    for path in sorted((Path(base) / "market/demand").glob("????-??-??.json"), reverse=True):
        try:
            observed = dt.date.fromisoformat(path.stem)
            if not 0 <= (day - observed).days <= 62:
                continue
            data = json.loads(path.read_text())
            if data["observed_on"] != path.stem:
                raise ValueError
        except (ValueError, KeyError, OSError, TypeError):
            invalid.append(path.name)
            continue
        for kind in ("volume", "annual"):
            groups = data.get(kind, [])
            if not isinstance(groups, list):
                invalid.append(f"{path.name}/{kind}")
                continue
            for group in groups:
                try:
                    url = group["url"]
                    if not evidence_host(url) or not isinstance(group["series"], dict):
                        raise ValueError
                    if kind == "volume":
                        if evidence_host(url) not in {"app.mgunexcel.com", "keywordcloud.co.kr", "manage.searchad.naver.com", "searchad.naver.com", "ads.naver.com"}:
                            raise ValueError
                        if (day - observed).days > 30:
                            continue
                    else:
                        if evidence_host(url) not in {"datalab.naver.com", "trends.google.com"}:
                            raise ValueError
                        last = dt.date.fromisoformat(group["end_month"] + "-01")
                        if last >= observed.replace(day=1):
                            raise ValueError
                        if (day.year-last.year)*12 + day.month-last.month > 2:
                            continue
                except (KeyError, ValueError, TypeError):
                    invalid.append(f"{path.name}/{kind}")
                    continue
                for term, values in group["series"].items():
                    try:
                        if not term.strip() or not isinstance(values, list):
                            raise ValueError
                        info = dict(observed_on=path.stem, url=url)
                        if kind == "volume":
                            info["naver_30d"] = volume_range(*values)
                        else:
                            if len(values) != 12 or any(type(v) not in (int, float) or not 0 <= v <= 100 for v in values):
                                raise ValueError
                            # Guard against a peak hiding near-zero demand throughout the year.
                            info.update(end_month=group["end_month"], low=min(values), peak=max(values),
                                        months_at_half_peak=sum(0 < max(values) <= 2*v for v in values))
                        entry = terms.setdefault(normalize_term(term), dict(keyword=term))
                        if kind == "annual" and google_kr_chart(url):
                            entry.setdefault("google_annual", info)
                        elif kind == "volume" or evidence_host(url) == "datalab.naver.com":
                            entry.setdefault(kind, info)
                        else:
                            invalid.append(f"{path.name}/{kind}/{term}")
                    except (ValueError, TypeError):
                        invalid.append(f"{path.name}/{kind}/{term}")
    return {"keywords": terms, "invalid": invalid}


def technical_leads(root, day):
    """Never silently reuse a stale inbox or substitute lifestyle news on Friday."""
    for folder in (".local-drafts/it-inbox", "docs/automation-inbox"):
        try:
            data = json.loads((Path(root) / folder / "latest.json").read_text())
            if data["day"] != str(day):
                continue
            leads = []
            seen = set()
            for row in data["selected"] + data["candidates"]:
                if row.get("recently_used") or not evidence_host(row.get("url")) or row["url"] in seen:
                    continue
                seen.add(row["url"])
                leads.append(dict(title=row["title"], url=row["url"], signal="technical_lead"))
            if leads:
                return leads[:18]
        except (OSError, KeyError, TypeError, ValueError, AttributeError):
            continue
    return []
