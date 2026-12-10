"""Favorites, collections and play time storage (no Qt)."""
import library_meta as L


def test_pcsx2_playtime_file_is_read(tmp_path):
    (tmp_path / "inis").mkdir()
    (tmp_path / "inis" / "playtime.dat").write_text(
        f"{'SLUS-21441':<32} {1527:<20} {1762549597:<20}\nbroken line\n", encoding="utf-8")
    assert L.read_pcsx2_playtime(str(tmp_path)) == {"SLUS-21441": (1527, 1762549597)}
    assert L.read_pcsx2_playtime(str(tmp_path / "missing")) == {}


def test_meta_round_trip_and_migration(tmp_path):
    path = str(tmp_path / "meta.json")
    m = L.LibraryMeta(path)
    m.migrate({"SLUS-1"}, {"SLUS-2": 1000.0})
    m.migrate({"SLUS-3"}, {})                       # runs once only
    assert m.favorites == {"SLUS-1"} and m.sessions["SLUS-2"] == [[1000.0, 1000.0]]
    assert m.create_collection("RPGs") is None and m.create_collection(" rpgs ")
    m.set_collections("SLUS-1", ["RPGs"])
    m.record_session("SLUS-1", 100.0, 103.0)        # too short to count
    m.record_session("SLUS-1", 100.0, 700.0)
    m.mark_added(["SLUS-1"], when=5.0)
    again = L.LibraryMeta(path)
    assert again.collections == {"RPGs": ["SLUS-1"]} and again.sessions["SLUS-1"] == [[100.0, 700.0]]
    assert again.added == {"SLUS-1": 5.0}
    stats = again.play_stats("SLUS-1", {"SLUS-1": (50, 50)})
    assert stats["total"] == 600 and stats["last"] == 700.0     # own log is longer than PCSX2's count here
    again.forget("SLUS-1")
    assert "SLUS-1" not in again.favorites and again.collections["RPGs"] == []


def test_format_duration():
    assert L.format_duration(0) == "never"
    assert L.format_duration(30) == "under a minute"
    assert L.format_duration(125 * 60) == "2 h 05 min"
    assert L.format_duration(3600) == "1 h"
