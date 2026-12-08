"""The track catalogue (tracks/*.yaml): every card agrees with the render
lock, and the Tracks page is current with the cards (export_cards.py)."""
import json

import yaml

import export_cards as EX


def test_cards_match_the_lock():
    albums, cards = EX.load_cards()
    assert EX.check(cards, json.loads(EX.LOCK.read_text())) == []
    listed = [t for a in albums for t in a["tracks"]]
    assert sorted(listed) == sorted(c["id"] for c in cards.values())  # every card in exactly one album
    assert len(listed) == len(set(listed))


def test_every_card_has_what_a_card_promises():
    for c in EX.load_cards()[1].values():
        for k in ("question", "place", "year", "records", "mapping", "harmony", "limitations", "credits", "changelog"):
            assert c.get(k), (c["id"], k)
        assert any("Claude Code" in x for x in c["credits"]), c["id"]  # AI assistance is always credited


def test_tracks_page_is_current():
    text, _ = EX.render()
    assert EX.OUT.read_text() == text, "run scripts/export_cards.py"


def test_every_published_mp3_has_a_card():
    import pytest
    if (EX.ROOT / "site").is_dir():   # the vault holds unpublished renders too; the check is for the published repo
        pytest.skip("vault layout: publish_site.sh runs this check on the repo")
    assert EX.uncarded(EX.ROOT) == [], "a page plays audio that no track card describes"


def test_no_card_value_is_a_stray_mapping():
    """An unquoted comma in a YAML flow map ({layer: a (b, c), ...}) splits the value; the page then printed a dict (audit 11-27)."""
    for c in EX.load_cards()[1].values():
        for row in c.get("mapping") or []:
            if isinstance(row, dict):
                for k, v in row.items():
                    assert not isinstance(v, (dict, list)) and v is not None, (c["id"], k, v)
    for c in EX.load_cards()[1].values():
        for k in ("records", "simulated", "limitations", "credits"):
            for item in c.get(k) or []:
                assert isinstance(item, str), (c["id"], k, item)
    assert "{'" not in EX.OUT.read_text(), "a card row printed as a Python dict on the Tracks page"


def test_lineage_kind_is_known():
    for c in EX.load_cards()[1].values():
        lin = c.get("lineage") or {}
        if lin.get("parent"):
            assert lin.get("kind", "remix") in EX.KINDS, (c["id"], lin.get("kind"))


def test_territory_has_a_known_status():
    """The About page ("Whose land"): every card states its territory status; a reviewed one says who reviewed it."""
    for c in EX.load_cards()[1].values():
        t = c.get("territory")
        assert isinstance(t, dict), (c["id"], "territory must be a mapping with a status")
        assert t.get("status") in EX.TERRITORY, (c["id"], t.get("status"))
        if t["status"] == "reviewed":
            assert t.get("reviewed_by"), c["id"]
        if t["status"] in ("drafted", "reviewed"):
            assert (t.get("text") or "").strip(), c["id"]


def test_card_v2_fields_and_songbook():
    # songbook spec §4.1 (11-28): kind, status, ring, place, key and a duration within 1 s of the MP3; songbook ids exist
    # and the drum pieces are never adjacent in the cut
    _, cards = EX.load_cards()
    assert EX.validate(cards, yaml.safe_load(EX.SONGBOOK.read_text())) == []


def test_published_mp3s_match_the_lock():
    # the lock's `published` block names the file a listener hears and its hash (songbook spec §4.1, 11-28)
    lock = json.loads(EX.LOCK.read_text())["tracks"]
    _, cards = EX.load_cards()
    for c in cards.values():
        if c.get("kind") == "interactive":
            continue
        rec = lock[c.get("lock", c["id"])].get("published")
        assert rec and rec["path"] == EX.card_mp3(c), c["id"]
        if (EX.ROOT / rec["path"]).exists():
            import hashlib
            assert hashlib.sha256((EX.ROOT / rec["path"]).read_bytes()).hexdigest() == rec["sha256"], c["id"]


def test_frame_outputs_are_current():
    # the header bands (site/_generated/) and shared/cards.json are generated from the cards; run export_cards.py
    albums, cards = EX.load_cards()
    for path, body in EX.frame_outputs(albums, cards).items():
        assert path.exists() and path.read_text() == body, f"{path.name}: run scripts/export_cards.py"


def test_stamped_headers_are_current():
    # a standalone page's header band is the same fragment as its wrapper's (SB6); run export_cards.py
    albums, cards = EX.load_cards()
    for path, body in EX.stamp_pages(albums, cards).items():
        assert path.read_text() == body, f"{path}: run scripts/export_cards.py"


def test_wrappers_hold_no_typed_track_numbers():
    # durations, keys and tempos on a piece's page come from the header band, not typed into the wrapper (spec M4)
    import re
    for f in ["water-year", "listen", "climate", "meridian", "superior-ice", "regimes", "arctic-round", "godbout", "lightning"]:
        p = EX.OUT.parent / f"{f}.qmd"
        text = p.read_text()
        assert "_generated/header-" in text, f
        assert not re.search(r"(?m)(key of [A-G]|Key of [A-G]) · \d+:\d\d", text), f


def test_every_stamped_page_has_the_markers():
    # stamp_pages() skips a page with no markers, so a page that lost them would pass the test above silently
    pending = {"lightning/app/index.html"}   # a live Web Audio piece with its own frame; its band is a later slice
    for rel in EX.STAMP:
        if rel in pending:
            continue
        p = EX.ROOT / rel
        if not p.exists():   # the published repo has built pages, not every source
            continue
        text = p.read_text()
        assert EX.MARK0 in text and EX.MARK1 in text, f"{rel}: the sonify:header markers are missing"


def test_wrappers_type_no_tempo():
    # a tempo or key belongs to the card, shown by the header band; a wrapper that types one goes stale (spec M4)
    import re
    for f in ["water-year", "listen", "climate", "meridian", "superior-ice", "regimes", "arctic-round", "godbout"]:
        text = (EX.OUT.parent / f"{f}.qmd").read_text()
        assert not re.search(r"\b\d{2,3} ?bpm\b", text), f


def test_kept_editions_are_checked():
    # M7 (spec §4.7): a kept edition needs a changelog row, a version folder beside the track, and its own bytes
    import copy
    _, cards = EX.load_cards()
    kept = {k: c for k, c in cards.items() if c.get("editions")}
    assert kept, "the Water Year pair keeps v1.1 (SB24)"
    for c in kept.values():
        ed = EX.editions_of(c)
        assert ed["editions"][0]["src"] == EX.card_mp3(c) and ed["editions"][0]["label"].startswith("v")
        assert ed["changed"] == c["changelog"][-1]["change"]
    tid, c = next(iter(kept.items()))
    bad = copy.deepcopy(c)
    bad["editions"][0].update(version="0.9", src="elsewhere/x.mp3")
    probs = EX.validate({tid: bad}, measure=False)
    assert any("no changelog row" in p for p in probs) and any("version folder" in p for p in probs)
    bad = copy.deepcopy(c)
    bad["editions"][0]["src"] = ""
    assert any("is missing" in p for p in EX.validate({tid: bad}, measure=False))   # an empty path is not the folder
    if (EX.ROOT / c["editions"][0]["src"]).exists():
        bad = copy.deepcopy(c)
        bad["editions"][0]["sha256"] = "0" * 64
        assert any("does not match its sha256" in p for p in EX.validate({tid: bad}, measure=False))


def test_changelog_and_remixes_pages():
    # M6 (spec §4.5): every changelog row of every card is on the changelog page, newest day first; both pages are
    # rendered and in the menu; the remixes page says "None yet" until a card is a remix
    albums, cards = EX.load_cards()
    page = EX.changelog_qmd(cards)
    assert page.count("\n- [") == sum(len(c["changelog"]) for c in cards.values())
    months = [line[3:] for line in page.splitlines() if line.startswith("## ")]
    keys = [(int(m.split()[1]), EX.MONTHS.index(m.split()[0])) for m in months]
    assert keys == sorted(keys, reverse=True) and len(set(keys)) == len(keys)
    remixes = [c for c in cards.values() if (c.get("lineage") or {}).get("kind") == "remix"]
    assert ("None yet" in EX.remixes_qmd(cards)) == (not remixes)
    fake = dict(cards, x_remix={"id": "x-remix", "title": "A made-up remix", "lineage": {"kind": "remix", "parent": "granby-wy2024"}})
    page = EX.remixes_qmd(fake)
    assert "None yet" not in page and "[A made-up remix](tracks.qmd#x-remix), a remix of [" in page
    quarto = (EX.SITE / "_quarto.yml").read_text(encoding="utf-8")
    for name in ("changelog.qmd", "remixes.qmd"):
        assert f"- {name}" in quarto and f"href: {name}" in quarto
