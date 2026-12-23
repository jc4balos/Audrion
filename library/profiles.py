"""An event profile is one JSON file: lists, pads and mixer positions (not audio)."""
import json


def capture(db, pads_file, controls):
    pads = json.loads(pads_file.read_text(encoding="utf-8")) if pads_file.exists() else None
    rows = db.execute("SELECT kind,name,items FROM lists").fetchall()
    return {"version": 1, "lists": rows, "sampler": pads, "controls": controls}


def apply(db, pads_file, data):
    """Validate everything first, so a bad file changes nothing."""
    if data.get("version") != 1:
        raise ValueError("not a profile file")
    rows = [(str(k), str(n), str(i)) for k, n, i in data["lists"]]
    for row in rows:
        json.loads(row[2])
    with db:
        db.execute("DELETE FROM lists")
        db.executemany("INSERT INTO lists VALUES(?,?,?)", rows)
    if data["sampler"] is None:
        pads_file.unlink(missing_ok=True)
    else:
        pads_file.write_text(json.dumps(data["sampler"]), encoding="utf-8")
