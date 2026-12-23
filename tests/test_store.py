from library.store import Store


def test_saves_lists_and_relative_paths(tmp_path):
    db = tmp_path / "console.db"
    s = Store(db, tmp_path)
    s.add_tracks([(tmp_path / "music" / "a.mp3", "A", "", 3.0)])
    s.put("cues", "Graduation", [{"id": 1, "path": "a.mp3", "type": "music"}])
    s.rename("cues", "Graduation", "Recognition")
    s.db.close()
    s = Store(db, tmp_path)
    assert s.names("cues") == ["Recognition"]
    assert s.get("cues", "Recognition")[0]["id"] == 1
    assert not s.full(s.tracks()[0][0]).exists()
    assert s.tracks()[0][0].startswith("music")


def test_recovers_from_damaged_database(tmp_path):
    db = tmp_path / "console.db"
    db.write_bytes(b"not a database" * 100)
    assert Store(db, tmp_path).recovered
