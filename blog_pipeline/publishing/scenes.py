"""Give a new article its one-line answer and cover colours on the blog.

The skin knows the articles that existed when it was uploaded. For any newer one it
reads docs/scenes.json from GitHub Pages and looks the article up by title, because
the Tistory number does not exist until a person has posted the draft.

    {"posts": {"<title>": [answer, wall colour, desk colour or 0, edge % or 0, white text 0 or 1]}}
"""
import json
import re
from pathlib import Path

from PIL import Image

PATH = Path("docs/scenes.json")
KEEP = 60  # titles; two per article
INK, WHITE = "#14211f", "#ffffff"
READABLE = 4.5  # WCAG AA


def light(colour):
    parts = [x / 255 for x in bytes.fromhex(colour[1:])]
    return sum(w * (x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4) for w, x in zip((.2126, .7152, .0722), parts))


def contrast(a, b):
    high, low = sorted((light(a), light(b)), reverse=True)
    return (high + .05) / (low + .05)


def widest(area):
    """The colour that covers most of an area."""
    few = area.quantize(5, kmeans=3)
    index = max(few.getcolors())[1] * 3
    return tuple(few.getpalette()[index:index + 3])


def ink(*walls):
    """(contrast, 0 dark text or 1 white text) of the text colour that reads better on every wall."""
    return max((min(contrast(wall, text) for wall in walls), i) for i, text in enumerate((INK, WHITE)))


def tone(picture):
    """Colours that continue the left edge of a cover to the edge of the screen."""
    name = lambda c: "#%02x%02x%02x" % c
    apart = lambda a, b: sum(abs(x - y) for x, y in zip(a, b))
    with Image.open(picture) as image:
        edge = image.convert("RGB").resize((400, 210)).crop((22, 0, 58, 210))
    wall, desk, cut = widest(edge.crop((0, 20, 36, 95))), widest(edge.crop((0, 160, 36, 206))), 0
    if apart(wall, desk) > 120:
        rows = [widest(edge.crop((0, y, 36, y + 6))) for y in range(0, 210, 6)]
        row = min(range(10, 30), key=lambda n: sum(apart(r, wall) for r in rows[4:n]) + sum(apart(r, desk) for r in rows[n:33]))
        cut = round(row * 6 / 210 * 100)
    if not 48 <= cut <= 76:
        wall, cut = widest(edge.crop((0, 20, 36, 200))), 0
        desk = wall
    wall, desk = name(wall), name(desk)
    score, white = ink(wall, desk)
    if score < READABLE and wall != desk:
        wall = desk = max((wall, desk), key=lambda c: ink(c)[0])
        score, white = ink(wall)
    if score < READABLE:
        base = bytes.fromhex(wall[1:])
        shades = (name(tuple(round(v * (1 - n * .02)) for v in base)) for n in range(1, 50))
        wall = desk = next(c for c in shades if contrast(c, WHITE) >= READABLE)
        white = 1
    return [wall, 0, 0, white] if wall == desk else [wall, desk, cut, white]


def line(source):
    """The first sentence of the opening that is not a question. It is never rewritten."""
    sentences = re.split(r"(?<=[.!?])\s+", source["editorial"].get("opening", "").strip())
    return next((s for s in sentences if s and not s.endswith("?")), "")


def add(root, source):
    """Record one draft under both of its possible titles."""
    answer = line(source)
    if not answer:
        return None
    path = Path(root) / PATH
    posts = json.loads(path.read_text(encoding="utf-8"))["posts"] if path.exists() else {}
    scene = [answer, *tone(Path(root) / source["images"]["cover"]["path"])]
    for key in ("headline", "alternate_headline"):
        title = source["editorial"].get(key)
        if title:
            posts.pop(title, None)
            posts[title] = scene
    rows = [f"{json.dumps(t, ensure_ascii=False)}: {json.dumps(s, ensure_ascii=False)}" for t, s in list(posts.items())[-KEEP:]]
    path.write_text('{"posts": {\n' + ",\n".join(rows) + "\n}}\n", encoding="utf-8")
    return scene
