"""The navbar's Pieces menu is generated from tracks/albums.yaml (export_nav.py) and is current."""
import export_nav as EN


def test_pieces_menu_is_current():
    text = EN.QUARTO.read_text(encoding="utf-8")
    assert EN.render(text) == text, "run scripts/export_nav.py"


def test_every_album_page_is_in_the_menu():
    for a in EN.albums():
        assert f"href: {a['page']}" in EN.QUARTO.read_text(encoding="utf-8"), a["id"]


def test_menu_groups_and_tools():
    # menu 1 (songbook M10, SB31): headers, the cut first, every instrument and tool listed, and no separate Tools menu
    block = EN.block()
    for h in ("Start here", "Albums", "Instruments and tools", "Reference"):
        assert f'text: "{h}"' in block
    sb = EN.songbook()
    for x in sb.get("tools", []):
        assert x["href"].replace(".html", ".qmd") in block
    assert block.index("index.qmd") < block.index("Albums")
    assert "text: Tools" not in EN.QUARTO.read_text(encoding="utf-8")
