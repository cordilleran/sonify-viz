"""
Render the track catalogue (tracks/*.yaml + tracks/albums.yaml) into the
site's Tracks page, site/tracks.qmd (2026-09-27). Each card gets its
reproduce block (version, seeds, lock date, MP3 hash) from renders.lock.json,
and Water Year cards get their layer mapping from export_companion.LANES, so
the mapping is written in one place.

  python export_cards.py

A card whose version disagrees with the lock stops the export
(tests/test_cards.py checks the same thing). Card `todo` lists stay in the
YAML and never reach the page.
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_companion as EC

ROOT = Path(__file__).resolve().parent.parent
TRACKS = ROOT / "tracks"
LOCK = ROOT / "renders.lock.json"
OUT = (ROOT / "site" if (ROOT / "site").is_dir() else ROOT) / "tracks.qmd"  # vault layout, or the repo's
# .html, not .qmd: Quarto rewrites a .qmd link only when it has no query string, so "listen.qmd?piece=" broke (baseline 11-28)
LISTEN = {"water-year": "listen.html?piece={name}", "climate-pair": "climate.html?piece={basin}",
          "meridian": "meridian.html", "superior-ice": "superior-ice.html", "flow-regimes": "regimes.html", "arctic-round": "arctic-round.html", "godbout": "godbout.html"}


# card v2 (songbook spec §4.1, 2026-11-28): what an item is, how ready it is, and the cycle its ring draws
ITEM_KINDS = {"track", "cut", "take", "b-side", "remix", "interactive"}
STATUS = {"ready": "ready", "revise": "being revised", "sketch": "a sketch"}
RINGS = {"year", "week", "day", "none"}
SONGBOOK = TRACKS / "songbook.yaml"

KINDS = {"remix": "a remix of", "cut": "a shorter cut of", "layer": "a second layer built on", "take": "another take on",
         "variant": "a variant of"}


def ver(x):
    """A changelog row's label: `page` marks a change to the picture or page only, and `master` a change to the
    published MP3's mastering only (loudness, limiting); in both the audio version, the music as rendered, is unchanged."""
    if x.get("page"):
        return f"page {x['page']}, audio v{x['version']}"
    if x.get("master"):
        return f"master {x['master']}, audio v{x['version']}"
    return f"v{x['version']}"


TERRITORY = {"drafted": "drafted, not reviewed by the Nations or peoples named", "reviewed": "reviewed",
             "pending": "pending", "global": "global records"}
TERRITORY_DEFAULT = {"pending": "Not yet written.",
                     "global": "These records cover the whole globe, so the card names no single territory."}


def territory_md(c):
    """The territory line with its status (the About page, "Whose land"): drafted, reviewed (by whom), pending or global."""
    t = c["territory"]
    label = TERRITORY[t["status"]] + (f" by {t['reviewed_by']}" if t["status"] == "reviewed" else "")
    text = (t.get("text") or TERRITORY_DEFAULT.get(t["status"], "")).strip()
    return [f"**Territory** ({label}). {text}", ""]


def lineage_md(c):
    """The lineage line: how a card relates to its parent, its variants and its remixes."""
    lin = c.get("lineage") or {}
    bits = []
    if lin.get("parent"):   # `kind` says how a child relates to its parent, in words (audit 11-27: not every child is a remix)
        kind = lin.get("kind", "remix")
        bits.append(f"{KINDS[kind]} [{lin['parent']}](#{lin['parent']})")
    if lin.get("variants"):
        bits.append("variants: " + ", ".join(f"`{v}`" for v in lin["variants"]))
    if lin.get("remixes"):
        bits.append("remixes: " + ", ".join(lin["remixes"]))
    if bits:
        line = "; ".join(bits)
        return ["**Lineage.** " + line[0].upper() + line[1:] + ".", ""]
    return []


def load_cards():
    albums = yaml.safe_load((TRACKS / "albums.yaml").read_text())
    cards = {p.stem: yaml.safe_load(p.read_text()) for p in sorted(TRACKS.glob("*.yaml")) if p.name not in ("albums.yaml", "songbook.yaml")}
    return albums, cards


def audio_version(c):
    """The music's version: the last changelog row (export_cards never stores it twice, SB14)."""
    return str(c["changelog"][-1]["version"])


def page_version(c):
    """The page's version, if a page-only change came after the music's last change; else None."""
    last = c["changelog"][-1]
    return str(last["page"]) if last.get("page") else None


def short(v):
    """A public version number: "2.0" reads "2", "1.1" stays (spec §4.6)."""
    v = str(v)
    return v[:-2] if v.endswith(".0") else v


def editions_of(c):
    """-> the player's edition list for a card with kept editions (spec §4.7, M7), latest first; else None. Each kept
    edition names its version, the site path of a byte copy, its SHA-256, and whether it shares the latest's timeline.
    The latest is labelled from the last audio row of the changelog (SB14: a remaster's `master` number counts, a
    page-only row does not), and `changed` is that row's text, for the "what changed" fold."""
    kept = c.get("editions") or []
    if not kept:
        return None
    last = [x for x in c["changelog"] if not x.get("page")][-1]
    eds = [{"label": "v" + short(last.get("master") or last["version"]), "src": card_mp3(c), "same_timeline": True}]
    eds += [{"label": "v" + short(e["version"]), "src": e["src"], "same_timeline": bool(e.get("same_timeline"))} for e in kept]
    return {"editions": eds, "changed": last["change"]}


def mp3_seconds(path):
    import subprocess
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True)
    return float(out.stdout.strip()) if out.returncode == 0 and out.stdout.strip() else None


def validate(cards, songbook=None, measure=None):
    """-> problems with the card v2 fields and the songbook file (a card the export refuses). The duration check needs
    ffprobe; by default it runs where ffprobe is installed (locally), and is skipped where it is not (the Pages build)."""
    if measure is None:
        measure = shutil.which("ffprobe") is not None
    bad = []
    for tid, c in cards.items():
        if not re.fullmatch(r"[a-z0-9-]+", tid):   # ids go into HTML attributes and URLs unescaped
            bad.append(f"{tid}: id must be lowercase letters, digits and hyphens")
        kind = c.get("kind")
        if kind not in ITEM_KINDS:
            bad.append(f"{tid}: kind {kind!r} is not one of {sorted(ITEM_KINDS)}")
        if c.get("status") not in STATUS:
            bad.append(f"{tid}: status {c.get('status')!r} is not one of {sorted(STATUS)}")
        if (c.get("ring") or {}).get("cycle") not in RINGS:
            bad.append(f"{tid}: ring cycle must be one of {sorted(RINGS)}")
        for k in ("place_short", "key"):
            if not isinstance(c.get(k), str) or not c[k].strip():
                bad.append(f"{tid}: {k} missing")
        if kind != "interactive":
            d = c.get("duration_s")
            if not isinstance(d, (int, float)):
                bad.append(f"{tid}: duration_s missing")
            elif measure and card_mp3(c) and (ROOT / card_mp3(c)).exists():
                s = mp3_seconds(ROOT / card_mp3(c))
                if s is not None and abs(s - d) > 1.0:
                    bad.append(f"{tid}: duration_s {d} but the MP3 is {s:.1f} s")
        rows = {str(x.get("master") or x["version"]) for x in c.get("changelog", [])}
        for e in c.get("editions") or []:   # kept editions (M7): a changelog row, a byte copy that is still the same bytes
            if str(e.get("version")) not in rows:
                bad.append(f"{tid}: edition v{e.get('version')} has no changelog row")
            if not str(e.get("src", "")).startswith(str(Path(card_mp3(c) or "").parent) + "/v"):
                bad.append(f"{tid}: edition {e.get('src')} must sit in a version folder next to the track (<piece>/vX.Y/)")
            f = ROOT / str(e.get("src", ""))
            if not e.get("src") or (not f.is_file() and card_mp3(c) and (ROOT / card_mp3(c)).exists()):   # the audio is here, so the copy should be
                bad.append(f"{tid}: edition {e.get('src')} is missing")
            if e.get("src") and f.is_file():
                if hashlib.sha256(f.read_bytes()).hexdigest() != e.get("sha256"):
                    bad.append(f"{tid}: edition {e['src']} does not match its sha256")
                if measure and e.get("same_timeline"):
                    s = mp3_seconds(f)
                    if s is not None and abs(s - c["duration_s"]) > 1.0:
                        bad.append(f"{tid}: edition {e['src']} is {s:.1f} s, so it does not share the timeline")
    if songbook:
        ids = set(cards)
        listed = [x["id"] for x in songbook["cut"]] + songbook.get("long_sides", []) + songbook.get("instruments", [])
        bad += [f"songbook: no card {i}" for i in listed if i not in ids]
        cut = [x["id"] for x in songbook["cut"]]
        drums = set(songbook.get("drums", []))
        bad += [f"songbook: drum pieces {a} and {b} are adjacent in the cut" for a, b in zip(cut, cut[1:]) if a in drums and b in drums]
    return bad


def check(cards, lock):
    """-> list of problems: a card without a lock entry, or versions that disagree."""
    bad = []
    for tid, c in cards.items():
        if tid != c["id"]:
            bad.append(f"{tid}.yaml has id {c['id']}")
        if c.get("kind") == "interactive":   # an instrument: the sound is made live in the browser, so there is no render to lock
            continue
        e = lock["tracks"].get(c.get("lock", c["id"]))   # `lock`: a variant's lock id (ids with ':' can't be file names everywhere)
        if e is None:
            bad.append(f"{c['id']}: no entry in renders.lock.json")
        elif str(c["changelog"][-1]["version"]) != str(e["version"]):
            bad.append(f"{c['id']}: card says v{c['changelog'][-1]['version']}, lock says v{e['version']}")
    return bad


def card_mp3(c):
    """The site path of the MP3 a card describes."""
    if c.get("site_mp3"):
        return c["site_mp3"]
    if c["album"] == "water-year":
        return f"listen/{c['script'].replace('pilot_', '').replace('.py', '')}.mp3"
    if c["album"] == "climate-pair":
        return f"audio/climate_{c['args'][0]}_1958_2025.mp3"
    return None


def uncarded(root):
    """-> MP3s the site plays that no track card describes (a publish check: every published track has a card)."""
    root = Path(root)
    cards = load_cards()[1].values()
    claimed = {card_mp3(c) for c in cards} | {e["src"] for c in cards for e in c.get("editions") or []}
    dirs = ("listen", "audio", "meridian", "superior-ice", "flow-regimes", "godbout", "arctic-bside/assets", "arctic-line")
    played = [str(f.relative_to(root)) for d in dirs for pat in ("*.mp3", "v*/*.mp3") for f in sorted((root / d).glob(pat))   # kept editions sit in <piece>/vX.Y/
              if not f.name.endswith("_rollcall.mp3")]   # orientation files (a legend in sound), not tracks
    return [f for f in played if f not in claimed]


def mapping_table(c):
    """Markdown table. Water Year cards read the companion's lanes (record -> what you hear);
    the lane-to-stem pairing there drives the page's glow, so it isn't shown as the 'layer'."""
    tag = lambda t: f'<span class="src {t}">{t}</span>'
    if c["mapping"] != "companion":
        return ["| Layer | Data | What you hear | |", "|---|---|---|---|"] + \
               [f"| {m['layer']} | {m['data']} | {m['sound']} | {tag(m['tag'])} |" for m in c["mapping"]]
    name = c["script"].replace("pilot_", "").replace(".py", "")
    return ["| Record | What you hear | |", "|---|---|---|"] + \
           [f"| {label} | {does} | {tag(src)} |" for key, label, col, how, src, stem, does in EC.LANES[name]]


def instrument_md(c):
    """A card for an instrument (kind: interactive): no locked render, so the reproduce line points at the page."""
    y = c["year"]
    L = [f"## {c['title']} {{#{c['id']}}}", "",
         f"**v{c['changelog'][-1]['version']}** · {STATUS[c['status']]} · an instrument, played live in your browser · {y['label']} ({y['framing']}) · [play it]({c['page']})", "",
         f"*{c['question'].strip()}*", "", f"**Place.** {c['place'].strip()}", ""]
    L += territory_md(c)
    L += ["**Records.**", ""] + [f"- {r}" for r in c["records"]] + [""]
    L += mapping_table(c) + [""]
    L += [f"**Harmony.** {c['harmony'].strip()}", ""]
    if c.get("simulated"):
        L += ["**Simulated, not observed.**", ""] + [f"- {s}" for s in c["simulated"]] + [""]
    L += ["**Be careful about.**", ""] + [f"- {s}" for s in c["limitations"]] + [""]
    L += ["**Reproduce.** Nothing is pre-rendered: each listener hears the sound made live from the page's data, so there is no "
          "MP3 to hash. The page, its data and its samples are in the repository's `" + c.get("folder", Path(c["page"]).stem) + "/` folder.", ""]
    L += ["**Credits.** " + "; ".join(c["credits"]) + ".", ""]
    L += lineage_md(c)
    L += ["**Changelog.**", ""] + [f"- {ver(x)} ({x['date']}): {x['change']}" for x in reversed(c["changelog"])] + [""]
    return "\n".join(L)


def card_md(c, e, album):
    name = c["script"].replace("pilot_", "").replace(".py", "")
    listen = LISTEN[album].format(name=name, basin=(c["args"] or [""])[0])
    if c.get("page"):   # a track with a page of its own inside an album
        listen = c["page"]
    elif c.get("site_mp3") and "?" not in listen:   # a piece page with several renders: open this card's render
        listen += "?piece=" + Path(c["site_mp3"]).stem
    y = c["year"]
    # hash the MP3 this site actually plays: the site copy the render wrote (Climate Pair), or the
    # companion's encode of the locked WAV (Water Year, written by export_companion.py)
    mp3 = next((h for k, h in e["outputs"].items() if k.startswith("site_audio/") and k.endswith(".mp3")), None)
    if mp3 is None and c.get("site_mp3") and (ROOT / c["site_mp3"]).exists():   # a piece with its own page folder
        import hashlib
        mp3 = hashlib.sha256((ROOT / c["site_mp3"]).read_bytes()).hexdigest()
    if mp3 is None and (ROOT / "listen" / f"{name}.mp3").exists():
        import hashlib
        mp3 = hashlib.sha256((ROOT / "listen" / f"{name}.mp3").read_bytes()).hexdigest()
    L = [f"## {c['title']} {{#{c['id']}}}", "",
         f"**v{e['version']}**" + (f" (page {page_version(c)})" if page_version(c) else "") + f" · {STATUS[c['status']]} · "
         f"{y['label']} ({y['framing']}, {y['from']} to {y['to']}) · [listen]({listen})", "",
         f"*{c['question'].strip()}*", "",
         f"**Place.** {c['place'].strip()}", ""]
    L += territory_md(c)
    L += ["**Records.**", ""] + [f"- {r}" for r in c["records"]] + [""]
    L += mapping_table(c) + [""]
    if (ROOT / "tracks" / "mapping" / c["id"] / "data-dict.yaml").exists():
        L += [f"Every step from record to sound, with its bounds: [the mapping dictionary](dictionary/{c['id']}-mapping.html) "
              f"(tables in `tracks/mapping/{c['id']}/`).", ""]
    L += [f"**Harmony.** {c['harmony'].strip()}", ""]
    if c.get("simulated"):
        L += ["**Simulated, not observed.**", ""] + [f"- {s}" for s in c["simulated"]] + [""]
    L += ["**Be careful about.**", ""] + [f"- {s}" for s in c["limitations"]] + [""]
    args = " ".join(e["args"])   # the lock's own command and environment (11-28), so the card cannot drift from it
    env = "".join(f"{k}={v} " for k, v in sorted(e.get("env", {}).items()))
    L += ["**Reproduce.** " + f"`{env}python scripts/{e['script']}{(' ' + args) if args else ''}` · seed{'s' if len(e['seeds']) > 1 else ''} "
          + ", ".join(str(s) for s in e["seeds"]) + f" · locked {e['locked']}"
          + (f" · SHA-256 of the MP3 on this site `{mp3[:16]}…`" if mp3 else "")
          + f" · check it with `python scripts/renders.py verify {c.get('lock', c['id'])}`", ""]
    L += ["**Credits.** " + "; ".join(c["credits"]) + ".", ""]
    L += lineage_md(c)
    L += ["**Changelog.**", ""] + [f"- {ver(x)} ({x['date']}): {x['change']}" for x in reversed(c["changelog"])] + [""]
    return "\n".join(L)


def render():
    albums, cards = load_cards()
    lock = json.loads(LOCK.read_text())
    bad = check(cards, lock) + validate(cards, yaml.safe_load(SONGBOOK.read_text()) if SONGBOOK.exists() else None)
    if bad:
        raise SystemExit("cards and lock disagree:\n  " + "\n  ".join(bad))
    L = ["---", 'title: "Tracks"',
         'subtitle: "Every published track, its version, and how to check it"', "toc: true", "---", "",
         "<!-- generated by scripts/export_cards.py from tracks/*.yaml and renders.lock.json; edit those, not this -->", "",
         "Each track has a card: the question it asks, where its records come from, what drives each sound, what "
         "is simulated rather than observed, what to be careful about, and how to reproduce it byte for byte. "
         "Instruments (2424/461) are played live in the browser, so they have a card but no render to check. "
         "A track's version changes when its music changes; the changelog says when and why. Tracks are grouped "
         "into albums. See [Methods](methods.qmd#versions-variants-and-remixes) for how versions, variants and "
         "remixes work, and `CONTRIBUTING.md` to propose a remix.", ""]
    for a in albums:
        L += [f"# {a['title']}", "", f"{a['about']} [The album's page]({a['page']}).", ""]
        for tid in a["tracks"]:
            c = cards[tid]
            L.append(instrument_md(c) if c.get("kind") == "interactive" else card_md(c, lock["tracks"][c.get("lock", tid)], a["id"]))
    return "\n".join(L) + "\n", sum(len(a["tracks"]) for a in albums)


# ---- the songbook frame (spec §4.2, 2026-11-28): one header band per album, and the player's data ----
GEN = (ROOT / "site" if (ROOT / "site").is_dir() else ROOT) / "_generated"
CARDS_JSON = ROOT / "shared" / "cards.json"
PAGES = {"water-year": "water-year.html", "climate-pair": "climate.html", "meridian": "meridian.html",
         "superior-ice": "superior-ice.html", "flow-regimes": "regimes.html", "arctic-round": "arctic-round.html",
         "godbout": "godbout.html", "lightning": "lightning.html"}


def clock(s):
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


def tags(c):
    """The provenance tags a card's sounds carry, in the order R D S M A."""
    if c["mapping"] == "companion":
        used = {lane[4] for lane in EC.LANES[c["script"].replace("pilot_", "").replace(".py", "")]}
    else:
        used = {m["tag"] for m in c["mapping"]}
    return [x for x in "RDSMA" if x in used]


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def header_html(album, cards):
    """The header band for one album: one row per track, static and true for every track on the page. `{base}` is
    the path to the site root (empty on a wrapper page, ../ in a piece folder), filled in where it is stamped."""
    rows = []
    for tid in album["tracks"]:
        c = cards[tid]
        meta = []
        if c.get("kind") == "interactive":
            meta.append("instrument, played live")
        else:
            meta.append(clock(c["duration_s"]))
        meta.append(c["key"])
        if c.get("tempo_bpm"):
            meta.append(f"{c['tempo_bpm']} bpm")
        meta.append(f"v{audio_version(c)}" + (f" · page {page_version(c)}" if page_version(c) else ""))
        tg = "".join(f'<span class="src {x}" title="{esc(TAG_WORDS[x])}">{x}</span>' for x in tags(c))
        locked = "" if c.get("kind") == "interactive" else \
            f' <a class="sv-locked" href="{{base}}tracks.html#{c["id"]}" title="Locked: the card says how to rebuild it byte for byte">locked ✓</a>'
        rows.append(f'<li data-track="{c["id"]}"><span class="sv-t">{esc(c["title"])}</span> '
                    f'<span class="sv-m">{esc(" · ".join(meta))}</span> <span class="status {c["status"]}">{STATUS[c["status"]]}</span> '
                    f'<span class="sv-tags">{tg}</span>{locked}</li>')
    return (f'<div class="sv-header" data-album="{album["id"]}">\n<ul class="sv-tracks" aria-label="Tracks on this page">\n'
            + "\n".join(rows) + "\n</ul>\n</div>\n")


TAG_WORDS = {"R": "retrieved: a measured record", "D": "derived from a record", "S": "simulated", "M": "model output",
             "A": "arranged by the composer"}


def frame_outputs(albums, cards):
    """-> {path: text} for the header bands and cards.json (written by main, checked by the tests)."""
    out = {}
    for a in albums:
        h = header_html(a, cards)
        out[GEN / f"header-{a['id']}.md"] = "```{=html}\n" + h.replace("{base}", "") + "```\n"
        out[GEN / f"header-{a['id']}.html"] = h   # the stamping source for standalone pages ({base} left in)
    sb = yaml.safe_load(SONGBOOK.read_text()) if SONGBOOK.exists() else {"cut": []}
    cut = [x["id"] for x in sb["cut"]]
    album_of = {tid: a["id"] for a in albums for tid in a["tracks"]}

    def href(tid):
        c = cards[tid]
        page = PAGES[album_of[tid]]
        album = album_of[tid]
        if c.get("page") and c.get("kind") != "interactive":   # a track with a page of its own inside an album
            return c["page"]
        if album == "water-year":   # the companion page, which plays one river and follows ?t=; the album page has two players
            return f"listen.html?piece={Path(card_mp3(c)).stem}"
        if album == "climate-pair":   # climate/viz.js reads ?piece=atlantic (Pacific is the default)
            return "climate.html?piece=" + ("atlantic" if "atlantic" in tid else "pacific")
        return page + (f"?piece={Path(c['site_mp3']).stem}" if c.get("site_mp3") and album in ("superior-ice", "meridian") else "")
    tracks = {}
    for tid, c in cards.items():
        if c.get("kind") == "interactive":
            continue
        mp3 = card_mp3(c)
        size = (ROOT / mp3).stat().st_size if (ROOT / mp3).exists() else 0
        tracks[tid] = {"title": c["title"], "src": mp3, "duration": c["duration_s"], "album": album_of[tid],
                       "page": href(tid), "status": c["status"], "place": c["place_short"],
                       "preload": "none" if size > 10_000_000 else "metadata"}
        if editions_of(c):
            tracks[tid].update(editions_of(c))
    nxt = {a: {"id": b, "title": cards[b]["title"], "href": href(b)} for a, b in zip(cut, cut[1:])}
    out[GEN / "songbook.md"] = "```{=html}\n" + songbook_html(sb, cards, tracks, album_of) + "```\n"
    out[CARDS_JSON] = json.dumps({"generated_by": "scripts/export_cards.py", "tracks": tracks, "cut": cut, "next": nxt},
                                 indent=1, ensure_ascii=False) + "\n"
    return out


# ---- the songbook home (spec §4.5, M5, 2026-11-29): rows generated from the cards and tracks/songbook.yaml ----
def ring_svg(cycle, size=44, cls="sb-ring", shown=None):
    """The site's mark (spec §4.4, ring.js): a circle with a start tick at the top; a piece with a cycle also gets a
    playhead arc, which shared/songbook.js draws while that track plays. A piece with no cycle gets the plain mark."""
    r, c = size / 2 - 4, size / 2
    tick = f'<line x1="{c}" y1="{c - r - 3}" x2="{c}" y2="{c - r + 4}" class="tick"/>' if cycle != "none" else ""
    arc = '<path class="arc" d=""/>' if cycle != "none" else '<circle class="dot" cx="{0}" cy="{0}" r="2.5"/>'.format(c)
    shown = shown or size   # drawn in one coordinate system (44), shown at any size, so the plate can copy a row's mark
    return (f'<svg class="{cls}" viewBox="0 0 {size} {size}" width="{shown}" height="{shown}" aria-hidden="true" data-r="{r}" data-c="{c}">'
            f'<circle class="track" cx="{c}" cy="{c}" r="{r}"/>{tick}{arc}</svg>')


def songbook_html(sb, cards, tracks, album_of):
    """The home page's songbook: the top (statement, play button, plate), the cut as rows that play in place one
    into the next, then the long sides and the instruments. shared/songbook.js mounts one player over all of it."""
    def row(tid, note, n=None):
        c, t = cards[tid], tracks[tid]
        meta = " · ".join([clock(c["duration_s"]), c["key"]] + ([f"{c['tempo_bpm']} bpm"] if c.get("tempo_bpm") else []))
        num = f'<span class="sb-n">{n}</span>' if n else ""
        return (f'<li class="sb-row" data-id="{esc(tid)}" data-cycle="{esc(c["ring"]["cycle"])}">{num}{ring_svg(c["ring"]["cycle"])}'
                f'<div class="sb-main"><a class="sb-title" href="{esc(t["page"])}">{esc(c["title"])}</a> '
                f'<span class="sb-place">{esc(c["place_short"])}</span>'
                + (f'<p class="sb-note">{esc(note)}</p>' if note else "")
                + f'<a class="sb-at" href="{esc(t["page"])}" hidden>Open the piece at this moment</a></div>'
                f'<span class="sb-meta">{esc(meta)}</span> <span class="status {esc(c["status"])}">{STATUS[c["status"]]}</span>'
                f'<button class="sb-play" type="button" aria-label="Play {esc(c["title"])}">Play</button></li>')
    cut = "\n".join(row(x["id"], x.get("note"), i + 1) for i, x in enumerate(sb["cut"]))
    total = sum(cards[x["id"]]["duration_s"] for x in sb["cut"])
    longs = "\n".join(row(tid, None) for tid in sb.get("long_sides", []))
    inst = "\n".join(f'<li><a href="{esc(PAGES[album_of[tid]])}">{esc(cards[tid]["title"])}</a> <span class="sb-place">{esc(cards[tid]["place_short"])}</span> '
                     f'<span class="sb-meta">instrument, played live</span></li>' for tid in sb.get("instruments", []))
    tools = "\n".join(f'<li><a href="{esc(t["href"])}">{esc(t["title"])}</a> <span class="sb-place">{esc(t["about"])}</span> '
                      f'<span class="sb-meta">a tool</span></li>' for t in sb.get("tools", []))
    first = cards[sb["cut"][0]["id"]]
    return f"""<link rel="stylesheet" href="shared/player.css">
<div class="sb">
<div class="sb-top">
<div class="sb-lede">
<p class="sb-about">{esc(sb["about"].strip())}</p>
<p><button class="sb-cut" type="button">Play the listener's cut · {clock(total)}</button></p>
<div id="sb-player" class="sb-player"></div>
</div>
<figure class="sb-plate" aria-live="polite" aria-atomic="true">{ring_svg(first["ring"]["cycle"], 44, "sb-ring sb-big", 160)}
<figcaption><span class="sb-plate-n">1 of {len(sb["cut"])}</span> <b class="sb-plate-t">{esc(first["title"])}</b>
<span class="sb-plate-p">{esc(first["place_short"])}</span><span class="sb-plate-note">{esc(sb["cut"][0].get("note", ""))}</span></figcaption></figure>
</div>
<h2 id="the-cut">{esc(sb["title"])}</h2>
<ol class="sb-rows sb-cut-rows">
{cut}
</ol>
<h2 id="long-sides">Long sides</h2>
<p class="sb-sub">The fuller takes and the other halves of the pairs. They play here one at a time.</p>
<ul class="sb-rows sb-long">
{longs}
</ul>
<h2 id="instruments">Instruments</h2>
<p class="sb-sub">Pieces you play yourself, live in the browser.</p>
<ul class="sb-inst">
{inst}
{tools}
</ul>
<script type="module" src="shared/songbook.js"></script>
</div>
"""


# standalone piece pages carry the same header band between these markers, stamped from the album's fragment
# (spec §4.2, SB6). Sources only: built pages (the Wheel, Godbout) get it through their builders.
STAMP = {"flow-regimes/index.html": "flow-regimes", "listen/index.html": "water-year", "meridian/index.html": "meridian",
         "superior-ice/index.html": "superior-ice", "godbout/template.html": "godbout", "arctic/page/app.html": "arctic-round",
         "lightning/app/index.html": "lightning"}
MARK0, MARK1 = "<!-- sonify:header (generated by scripts/export_cards.py from the cards; do not edit) -->", "<!-- /sonify:header -->"


def stamped(text, fragment):
    """-> text with the region between the markers replaced, or None if the page has no markers yet."""
    i, j = text.find(MARK0), text.find(MARK1)
    if i < 0 or j < i:
        return None
    return text[:i + len(MARK0)] + "\n" + fragment.replace("{base}", "../") + text[j:]


def stamp_pages(albums, cards):
    """-> {path: new text} for every source page that has markers."""
    by_id = {a["id"]: a for a in albums}
    out = {}
    for rel, album in STAMP.items():
        p = ROOT / rel
        if not p.exists():
            continue
        new = stamped(p.read_text(), header_html(by_id[album], cards))
        if new is not None:
            out[p] = new
    return out


def main():
    ap = argparse.ArgumentParser(description="Write the Tracks page from tracks/*.yaml, or check a published tree.")
    ap.add_argument("--check-published", metavar="REPO", help="fail if any MP3 under REPO has no track card (publish_site.sh)")
    a = ap.parse_args()
    if a.check_published:
        bad = uncarded(a.check_published)
        if bad:
            raise SystemExit("published audio with no track card (add one in tracks/):\n  " + "\n  ".join(bad))
        print("every published MP3 has a track card")
        return
    text, n = render()
    OUT.write_text(text)
    albums, cards = load_cards()
    for path, body in frame_outputs(albums, cards).items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    for path, body in stamp_pages(albums, cards).items():
        if path.read_text() != body:
            path.write_text(body)
            print(f"stamped {path.relative_to(ROOT)}")
    print(f"{OUT.relative_to(ROOT)}: {n} cards")


if __name__ == "__main__":
    main()
