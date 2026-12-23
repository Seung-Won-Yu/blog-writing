"""Keep the body that readers see now, one file per public post.

Drafts under data/days are what we meant to publish. Posts are rewritten in the Tistory
editor afterwards, so this folder is the reference for "what is live". It reads pages
that were already saved to disk; it never opens the blog.

    python3 -m blog_pipeline.collection.save_published_posts <folder with {id}.html>
"""
import argparse
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = "data/published"
BODY = re.compile(r'<div class="tt_article_useless_p_margin contents_style">')
AD = "<!-- AD -->"
# Tistory turns the editor's ad figure into this block on the public page.
AD_UNIT = re.compile(r'<div class="revenue_unit_wrap[^"]*">\s*<div class="revenue_unit_item[^"]*">\s*'
                     r'(?:<div class="revenue_unit_info">[^<]*</div>\s*)?</div>\s*</div>')


def article_body(page):
    """Return the post body without ad code or scripts."""
    start = BODY.search(page)
    if not start:
        raise ValueError("본문 자리를 찾지 못했습니다.")
    text = re.sub(r"<script\b.*?</script>", "", page[start.end():], flags=re.S | re.I)
    depth = 1
    for tag in re.finditer(r"<(/?)div\b[^>]*>", text, flags=re.I):
        depth += -1 if tag[1] else 1
        if not depth:
            text = text[:tag.start()]
            break
    else:
        raise ValueError("본문 끝을 찾지 못했습니다.")
    text = re.sub(r"<ins\b.*?</ins>", "", text, flags=re.S | re.I)
    text = AD_UNIT.sub(AD, text)
    return re.sub(r"\n\s*\n+", "\n", text).strip() + "\n"


def meta(page, name):
    found = re.search(rf'<meta property="{name}" content="([^"]*)"', page)
    return html.unescape(found[1]) if found else ""


def save(source, root=ROOT):
    root, source = Path(root), Path(source)
    public = {p["id"]: p for p in json.loads((root / "config/tistory_public_posts.json").read_text(encoding="utf-8"))["posts"]}
    folder = root / OUT
    folder.mkdir(parents=True, exist_ok=True)
    listing = folder / "index.json"
    index = {p["id"]: p for p in json.loads(listing.read_text(encoding="utf-8"))} if listing.is_file() else {}
    saved = []
    for path in sorted(source.glob("*.html")):
        number = int(path.stem) if path.stem.isdigit() else None
        if number not in public:
            continue
        page = path.read_text(encoding="utf-8")
        body, modified = article_body(page), meta(page, "article:modified_time")
        if number in index and modified < index[number]["modified"]:
            continue  # an older copy must not replace a newer one
        (folder / f"{number}.html").write_text(body, encoding="utf-8")
        index[number] = {"id": number, "url": public[number]["url"], "title": meta(page, "og:title") or public[number]["title"],
                         "published": meta(page, "article:published_time"), "modified": modified}
        saved.append(number)
    listing.write_text(json.dumps([index[n] for n in sorted(index)], ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return {"saved": len(saved), "missing": sorted(set(public) - set(index))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path, help="저장해 둔 공개 글 HTML 폴더")
    print(json.dumps(save(parser.parse_args(argv).source), ensure_ascii=False))


if __name__ == "__main__":
    main()
