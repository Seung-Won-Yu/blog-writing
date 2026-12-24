"""Keep two weeks of drafts on the handoff desk.

A posted article is edited on Tistory, so an old page here is a stale copy that someone could paste back.
The source in data/ and docs/tistory/<id>.json stay, because the duplicate checks read them.
`export_tistory --draft-id ID` and then `build_copy_page` bring one page back.
"""
import argparse
import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KEEP_DAYS = 14


def day_of(draft_id):
    return dt.date.fromisoformat(draft_id[:10])


def pages(root, draft_id):
    copies = [root / "docs/tistory" / f"{draft_id}{part}.html" for part in ("", "-before-ad", "-after-ad", "-adfit")]
    return [*copies, root / "docs/preview" / f"{draft_id}.html"]


def is_old(draft_id, newest):
    return day_of(draft_id) < newest - dt.timedelta(days=KEEP_DAYS)


def put_away(root, draft_id, newest):
    """True for an old draft with no page left. One leftover page still counts as a broken draft."""
    root = Path(root)
    return (is_old(draft_id, newest) and (root / "docs/tistory" / f"{draft_id}.json").is_file()
            and not any(page.exists() for page in pages(root, draft_id)))


def put_old_away(root, newest):
    done = []
    for meta in sorted((root / "docs/tistory").glob("20*.json")):
        left = [page for page in pages(root, meta.stem) if page.exists()] if is_old(meta.stem, newest) else []
        for page in left:
            page.unlink()
        if left:
            done.append(meta.stem)
    return done


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--day", required=True, help="the newest draft; pages from more than two weeks before it go")
    args = parser.parse_args(argv)
    done = put_old_away(ROOT, dt.date.fromisoformat(args.day))
    print(f"put away: {len(done)} {' '.join(done)}")


if __name__ == "__main__":
    main()
