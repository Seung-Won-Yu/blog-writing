"""Representative-only art. Never replace images in the article HTML."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_covers(root=ROOT):
    by_post, by_draft = {}, {}
    for entry in json.loads((root / "config/tistory_covers.json").read_text(encoding="utf-8")):
        post_id, alt = entry["id"], entry["alt"]
        draft_id = entry.get("draft_id")
        path = f"tistory/assets/haru-covers/{post_id}.webp"
        if (type(post_id) is not int or post_id <= 0 or post_id in by_post
                or not isinstance(alt, str) or not alt.strip()
                or not (root / "docs" / path).is_file() or draft_id in by_draft):
            raise ValueError(f"티스토리 대표 이미지 설정 확인 필요 ({post_id})")
        asset = {"kind": "cover", "alt": alt, "preview_src": path,
                 "url": "https://seung-won-yu.github.io/blog-writing/" + path}
        by_post[post_id] = asset
        if draft_id:
            by_draft[draft_id] = asset
    return by_post, by_draft
