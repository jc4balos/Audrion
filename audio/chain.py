"""An ordered, bypassable VST3 effect chain that is saved between runs."""
import base64
import json
import logging
import os
from itertools import count
from pathlib import Path
from threading import Lock

import numpy as np

_ids = count(1)


def load_plugin(path, name):
    import pedalboard
    plugin = pedalboard.load_plugin(path, plugin_name=name)
    if not plugin.is_effect:
        raise ValueError("this is an instrument, not an effect")
    return plugin


class Slot:
    def __init__(self, path, name, plugin=None, bypass=False, state="", error=""):
        self.id, self.path, self.name, self.plugin = next(_ids), path, name, plugin
        self.bypass, self.state, self.error = bypass, state, error


class Chain:
    def __init__(self):
        self.slots, self.lock = [], Lock()

    def process(self, x, sr):
        """x: (frames, 2). Never waits: while a setting is loading, audio passes through dry."""
        if not self.slots or not self.lock.acquire(blocking=False):
            return x
        try:
            for slot in list(self.slots):
                if slot.bypass or slot.plugin is None:
                    continue
                try:
                    y = slot.plugin(np.ascontiguousarray(x.T, np.float32), sr, reset=False).T
                    out = np.zeros_like(x)
                    n = min(len(y), len(x))
                    if n:                       # a plug-in with latency returns less at first
                        out[-n:] = y[-n:]
                    x = out
                except Exception as error:
                    logging.exception("Effect %s failed; bypassed", slot.name)
                    slot.bypass, slot.error = True, str(error)
            return x
        finally:
            self.lock.release()

    def find(self, slot_id):
        return next((s for s in self.slots if s.id == slot_id), None)

    def reorder(self, ids):
        self.slots = sorted(self.slots, key=lambda s: ids.index(s.id))

    def set_state(self, slot, state):
        with self.lock:
            slot.plugin.raw_state = base64.b64decode(state)
        slot.state = state

    def data(self):
        rows = []
        for s in self.slots:
            if s.plugin is not None:
                try:
                    s.state = base64.b64encode(s.plugin.raw_state).decode()
                except Exception:
                    logging.exception("Could not read the settings of %s", s.name)
            rows.append({"path": s.path, "name": s.name, "bypass": s.bypass, "state": s.state})
        return rows

    def restore(self, rows, loader=load_plugin):
        for row in rows:
            slot = Slot(row["path"], row["name"], bypass=row["bypass"], state=row["state"])
            try:
                slot.plugin = loader(slot.path, slot.name)
                if slot.state:
                    self.set_state(slot, slot.state)
            except Exception as error:          # keep the entry, so the settings are not lost
                logging.exception("Could not restore %s", slot.name)
                slot.plugin, slot.error = None, str(error)
            self.slots.append(slot)


def save_chains(path, chains):
    temp = Path(path).with_suffix(".tmp")
    temp.write_text(json.dumps({k: c.data() for k, c in chains.items()}), encoding="utf-8")
    os.replace(temp, path)


def run_editor(job):
    """Runs in its own process, so the console keeps working while the window is open."""
    from ui.winpos import centred
    data = json.loads(Path(job).read_text(encoding="utf-8"))
    try:
        plugin = load_plugin(data["path"], data["name"])
        if data["state"]:
            plugin.raw_state = base64.b64decode(data["state"])
        with centred():
            plugin.show_editor()
        data["state"] = base64.b64encode(plugin.raw_state).decode()
        data["ok"] = True
    except Exception as error:
        data["error"] = str(error)
    Path(job).write_text(json.dumps(data), encoding="utf-8")
