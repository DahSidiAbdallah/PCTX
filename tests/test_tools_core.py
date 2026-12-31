"""Shared logic behind the Save Manager, Texture Packs and Big Picture's Tools
screen, plus the garbled-title fix. Everything runs in tmp folders."""
import os
import types

import memcard
import tools_core
from tests.test_new_tools import _save


def _data_dir(tmp_path):
    d = tmp_path / "pcsx2"
    (d / "memcards").mkdir(parents=True)
    return d


def test_cards_are_listed_slot_first_and_unformatted_ones_say_so(tmp_path):
    d = _data_dir(tmp_path)
    memcard.format_card(str(d / "memcards" / "Mcd001.ps2"))
    memcard.open_card(str(d / "memcards" / "Mcd001.ps2")).write_save(_save())
    (d / "memcards" / "a blank card.ps2").write_bytes(b"\xff" * (8192 * 2 * 528))
    cards = tools_core.list_cards(str(d))
    assert [c.name for c in cards] == ["Mcd001.ps2", "a blank card.ps2"]
    assert cards[0].slot == 1 and len(cards[0].saves) == 1 and cards[0].capacity > cards[0].free > 0
    assert cards[1].slot == 0 and cards[1].unformatted


def test_a_deleted_save_can_be_brought_back_from_the_card_copy(tmp_path):
    card, root = str(tmp_path / "Mcd001.ps2"), str(tmp_path / "backups")
    memcard.format_card(card)
    memcard.open_card(card).write_save(_save())
    tools_core.delete_saves(card, ["BASLUS-21134SAVE"], root)
    assert memcard.open_card(card).saves() == []
    found = tools_core.backed_up_saves(root, ["SLUS-21134"])
    assert len(found) == 1 and found[0].label.startswith("Copy of Mcd001.ps2 from ")
    tools_core.restore_save(found[0], card, root)
    assert [s.serial for s in memcard.open_card(card).saves()] == ["SLUS-21134"]
    # the same version kept in several copies is listed once
    tools_core.keep_card_copy(card, root)
    assert len(tools_core.backed_up_saves(root, ["SLUS-21134"])) == 1


def test_copying_saves_between_cards_and_old_copies_are_pruned(tmp_path):
    a, b, root = str(tmp_path / "A.ps2"), str(tmp_path / "B.ps2"), str(tmp_path / "backups")
    memcard.format_card(a)
    memcard.format_card(b)
    memcard.open_card(a).write_save(_save())
    assert tools_core.copy_saves(a, ["BASLUS-21134SAVE"], b, root) == 1
    assert [s.name for s in memcard.open_card(b).saves()] == ["BASLUS-21134SAVE"]
    for _ in range(4):
        tools_core.keep_card_copy(b, root, keep=2)
    assert len(os.listdir(tools_core.card_copies_dir(root, b))) == 2


def test_texture_info_counts_packs_and_dumps(tmp_path):
    tex = tmp_path / "textures"
    (tex / "SLUS-21134" / "replacements").mkdir(parents=True)
    (tex / "SLUS-21134" / "replacements" / "a.png").write_bytes(b"x" * 100)
    (tex / "SLUS-21134" / "dumps").mkdir()
    (tex / "SLUS-21134" / "dumps" / "b.png").write_bytes(b"y" * 10)
    ti = tools_core.texture_info(str(tex), "SLUS-21134")
    assert (ti.pack_files, ti.pack_bytes, ti.dump_files, ti.dump_bytes) == (1, 100, 1, 10)
    assert ti.has_pack and ti.has_dumps and not ti.upscaled
    over = tools_core.texture_overview(str(tex), ["SCES-54552"])
    assert set(over) == {"SCES-54552", "SLUS-21134"} and not over["SCES-54552"].has_pack


def test_titles_from_the_bundled_lists_are_not_garbled():
    import main
    assert main.bundled_lookup_title("SCUS-97353") == "Ratchet & Clank - Up Your Arsenal"
    assert not [t for t in main._bundled_title_index().values() if "\ufffd" in t]


def test_big_picture_tools_list_cards_and_delete_saves(tmp_path):
    import bp_tools
    d = _data_dir(tmp_path)
    card = str(d / "memcards" / "Mcd001.ps2")
    memcard.format_card(card)
    memcard.open_card(card).write_save(_save())
    settings = types.SimpleNamespace(user_dir=types.SimpleNamespace(text=lambda: str(d)))
    lib = types.SimpleNamespace(parent=types.SimpleNamespace(settings_tab=settings), DATA_ROOT=str(tmp_path / "app"),
                                games={}, _running=None, COVER_CACHE_DIR=str(tmp_path / "covers"))
    sync, asynchronous = bp_tools.methods(lib)
    assert {"tools.textures", "tools.storage", "tools.update"} <= set(asynchronous)
    cards = sync["tools.cards"]({})["cards"]
    assert cards[0]["slot"] == 1 and cards[0]["saves"][0]["serial"] == "SLUS-21134"
    r = sync["tools.save_delete"]({"card": card, "names": ["BASLUS-21134SAVE"]})
    assert r.get("ok") and memcard.open_card(card).saves() == []
    backups = sync["tools.save_backups"]({"serials": ["SLUS-21134"]})["backups"]
    assert len(backups) == 1
    assert sync["tools.save_restore"]({"i": 0, "card": card}).get("ok")
    assert len(memcard.open_card(card).saves()) == 1
