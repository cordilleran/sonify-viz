"""
Write the Pieces menu of the site's navbar (_quarto.yml) from tracks/albums.yaml and
tracks/songbook.yaml, so a new album appears in the navigation without a hand edit (2026-10-01).
Menu 1 of songbook M10 (SB31, 2026-12-07): one grouped menu. Start here (the listener's cut on the
home page), the albums (in the cut's order, then the rest), the instruments and tools, and reference.

  python scripts/export_nav.py

Only the lines between the `nav:pieces` markers are replaced. tests/test_nav.py checks
that the file is current, so an album added without running this fails the tests.
"""
from pathlib import Path

import json

import yaml

ROOT = Path(__file__).resolve().parent.parent
QUARTO = (ROOT / "site" if (ROOT / "site").is_dir() else ROOT) / "_quarto.yml"   # vault layout, or the repo's
START, END = "# nav:pieces start", "# nav:pieces end"
INDENT = " " * 10
# companions that sit under their album in the menu
COMPANIONS = {"water-year": [("Water Year: listen with the rings", "listen.qmd")]}
REFERENCE = [("Tracks", "tracks.qmd"), ("Changelog", "changelog.qmd"), ("Remixes", "remixes.qmd"), ("Methods & code", "methods.qmd"),
             ("Glossary", "glossary.qmd")]


def albums():
    return yaml.safe_load((ROOT / "tracks" / "albums.yaml").read_text(encoding="utf-8"))


def songbook():
    return yaml.safe_load((ROOT / "tracks" / "songbook.yaml").read_text(encoding="utf-8"))


def block():
    sb, al = songbook(), albums()
    album_of = {t: a for a in al for t in a["tracks"]}
    instruments = {album_of[i]["id"] for i in sb.get("instruments", [])}
    order = []   # albums in the order the cut first reaches them, then the rest as albums.yaml lists them
    for t in [x["id"] for x in sb["cut"]] + [t for a in al for t in a["tracks"]]:
        a = album_of[t]
        if a["id"] not in instruments and a not in order:
            order.append(a)
    def item(text, href):
        return f"{INDENT}- href: {href}\n{INDENT}  text: {json.dumps(text, ensure_ascii=False)}"

    def head(text):   # an item with no link is a header in Quarto's menus
        return f"{INDENT}- text: {json.dumps(text, ensure_ascii=False)}"

    rule = f"{INDENT}- text: \"---\""
    minutes = round(sum(yaml.safe_load((ROOT / "tracks" / f"{x['id']}.yaml").read_text(encoding="utf-8"))["duration_s"] for x in sb["cut"]) / 60)
    lines = [head("Start here"), item(f"{sb['title']} · {minutes} min", "index.qmd"), rule, head("Albums")]
    for a in order:
        lines.append(item(a["title"], a["page"]))
        lines += [item(text, href) for text, href in COMPANIONS.get(a["id"], [])]
    lines += [rule, head("Instruments and tools")]
    lines += [item(a["title"], a["page"]) for a in al if a["id"] in instruments]
    lines += [item(x["title"], x["href"].replace(".html", ".qmd")) for x in sb.get("tools", [])]
    lines += [rule, head("Reference")] + [item(text, href) for text, href in REFERENCE]
    return "\n".join(lines)


def render(text):
    """The _quarto.yml text with the generated menu between the markers."""
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    pad = head.rsplit("\n", 1)[1]   # the marker's own indentation
    return f"{head}{START}\n{block()}\n{pad}{END}{tail}"


if __name__ == "__main__":
    QUARTO.write_text(render(QUARTO.read_text(encoding="utf-8")), encoding="utf-8")
    print(f"{QUARTO.name}: the Pieces menu, {len(albums())} albums")
