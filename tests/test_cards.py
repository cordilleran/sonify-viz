"""The track catalogue (tracks/*.yaml): every card agrees with the render
lock, and the Tracks page is current with the cards (export_cards.py)."""
import json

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
