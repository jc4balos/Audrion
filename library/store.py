"""SQLite storage for tracks, playlists, the queue and cue lists."""
import json
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(sys.executable if getattr(sys, "frozen", False) else sys.argv[0]).resolve().parent
FORMATS = {".mp3", ".wav", ".flac", ".ogg"}


class Store:
    def __init__(self, path=ROOT / "console.db", root=ROOT):
        self.root, self.recovered = Path(root), False
        try:
            self._open(path)
        except sqlite3.DatabaseError:
            self.db.close()
            os.replace(path, f"{path}.bad")
            self._open(path)
            self.recovered = True

    def _open(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS tracks(path TEXT PRIMARY KEY, title TEXT, artist TEXT, seconds REAL);
            CREATE TABLE IF NOT EXISTS lists(kind TEXT, name TEXT, items TEXT, PRIMARY KEY(kind, name));""")

    def relative(self, path):
        path = Path(path)
        return str(path.relative_to(self.root)) if path.is_relative_to(self.root) else str(path)

    def full(self, path):
        return self.root / path

    def add_tracks(self, rows):
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO tracks VALUES(?,?,?,?)",
                                [(self.relative(p), t, a, s) for p, t, a, s in rows])

    def remove_track(self, path):
        with self.db:
            self.db.execute("DELETE FROM tracks WHERE path=?", (path,))

    def tracks(self):
        return self.db.execute("SELECT * FROM tracks ORDER BY title COLLATE NOCASE").fetchall()

    def names(self, kind):
        return [r[0] for r in self.db.execute("SELECT name FROM lists WHERE kind=? ORDER BY name", (kind,))]

    def get(self, kind, name):
        row = self.db.execute("SELECT items FROM lists WHERE kind=? AND name=?", (kind, name)).fetchone()
        return json.loads(row[0]) if row else []

    def put(self, kind, name, items):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO lists VALUES(?,?,?)", (kind, name, json.dumps(items)))

    def rename(self, kind, old, new):
        with self.db:
            self.db.execute("UPDATE lists SET name=? WHERE kind=? AND name=?", (new, kind, old))

    def delete(self, kind, name):
        with self.db:
            self.db.execute("DELETE FROM lists WHERE kind=? AND name=?", (kind, name))
