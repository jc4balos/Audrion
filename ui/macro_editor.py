import copy
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
    QApplication, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QListWidget, QMessageBox,
    QPushButton, QVBoxLayout, QWidget)

from macros.engine import step

# action: (label, target kind, seconds label)
INFO = {
    "play": ("Play", "deck", ""), "pause": ("Pause", "deck", ""), "stop": ("Stop", "deck", ""),
    "restart": ("Restart", "deck", ""), "fade_in": ("Fade in", "deck", "Fade length"),
    "fade_out": ("Fade out (keeps playing silently)", "deck", "Fade length"),
    "fade_out_pause": ("Fade out and pause", "deck", "Fade length"),
    "fade_out_stop": ("Fade out and stop", "deck", "Fade length"),
    "load_play": ("Load a track and play it", "one", "Fade in length"),
    "pad": ("Play a sound pad", "pad", ""), "stop_pad": ("Stop a sound pad", "pad", ""),
    "stop_samples": ("Stop all sound pads", "", ""), "duck": ("Lower the music", "level", "Fade length"),
    "unduck": ("Restore the music", "", "Fade length"), "next_cue": ("Play the next event cue", "", ""),
    "wait": ("Just wait (set the pause below)", "", ""), "emergency": ("Emergency mute", "", "")}


def sentence(s, pads):
    label, kind, seconds = INFO[s["action"]]
    text = f"After {s['delay']:g} s: " if s["delay"] else ""
    text += label
    if kind in ("deck", "one"):
        text += " on both decks" if s["target"] == "Both" else f" on Deck {s['target']}"
    elif kind == "pad":
        n = int(s["target"] or 1)
        text += f": {pads[n - 1]['name'] or f'Pad {n}'}"
    elif kind == "level":
        text += f" to {s['target'] or 30}%"
    if s["action"] == "load_play":
        text += f" ({Path(s['file']).name or 'NO FILE CHOSEN'})"
    if seconds and s["seconds"]:
        text += f" over {s['seconds']:g} s"
    return text + (", then wait" if s["wait"] else "")


from ui.preview import pick
from ui.trim import trim
from audio.engine import SR
from audio.loader import decode


class Editor(QDialog):
    def __init__(self, parent, store, macro, pads):
        super().__init__(parent)
        self.store, self.pads, self.macro = store, pads, copy.deepcopy(macro)
        self.filling = False
        self.setWindowTitle("Edit action button")
        self.resize(820, 440)
        box = QVBoxLayout(self)
        top = QHBoxLayout()
        self.name = QLineEdit(macro["name"], placeholderText="Button name")
        colour = QPushButton("Button colour")
        colour.clicked.connect(self.colour)
        self.confirm = QCheckBox("Ask before running", checked=macro["confirm"])
        self.enabled = QCheckBox("Enabled", checked=macro["enabled"])
        for w in (self.name, colour, self.confirm, self.enabled):
            top.addWidget(w)
        box.addLayout(top)

        middle = QHBoxLayout()
        left = QVBoxLayout()
        self.list = QListWidget()
        left.addWidget(self.list)
        row = QHBoxLayout()
        for text, slot in (("Add step", self.add), ("Copy", self.duplicate), ("Remove", self.remove),
                           ("Up", lambda: self.move_step(-1)), ("Down", lambda: self.move_step(1))):
            b = QPushButton(text, autoDefault=False)
            b.clicked.connect(lambda _=False, f=slot: f())
            row.addWidget(b)
        left.addLayout(row)
        middle.addLayout(left, 3)

        side = QWidget()
        self.form = QFormLayout(side)
        self.action, self.target = QComboBox(), QComboBox()
        for key, info in INFO.items():
            self.action.addItem(info[0], key)
        self.seconds, self.delay = QDoubleSpinBox(), QDoubleSpinBox()
        for spin in (self.seconds, self.delay):
            spin.setRange(0, 600)
            spin.setSuffix(" s")
        self.wait = QCheckBox("Finish this before the next step")
        self.file = QPushButton(autoDefault=False)
        self.file.clicked.connect(self.choose)
        for label, w in (("What to do", self.action), ("Where", self.target), ("Track", self.file),
                         ("Length", self.seconds), ("Pause before", self.delay), ("", self.wait)):
            self.form.addRow(label, w)
        middle.addWidget(side, 2)
        box.addLayout(middle)

        ok = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        ok.accepted.connect(self.save)
        ok.rejected.connect(self.reject)
        region = QPushButton("Edit track start and loop (waveform)…", autoDefault=False)
        region.clicked.connect(lambda _=False: self.edit_region())
        box.addWidget(region)
        box.addWidget(ok)
        self.list.currentRowChanged.connect(self.show_step)
        self.action.currentIndexChanged.connect(self.change_action)
        self.target.currentIndexChanged.connect(self.change)
        self.seconds.valueChanged.connect(self.change)
        self.delay.valueChanged.connect(self.change)
        self.wait.toggled.connect(self.change)
        self.refresh(0)

    def refresh(self, row):
        steps = self.macro["steps"]
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItems([f"{i + 1}. {sentence(s, self.pads)}" for i, s in enumerate(steps)])
        self.list.blockSignals(False)
        row = min(max(row, 0), len(steps) - 1)
        self.list.setCurrentRow(row)
        self.show_step(row)

    def show_step(self, row):
        if not 0 <= row < len(self.macro["steps"]):
            return
        s = self.macro["steps"][row]
        _, kind, seconds = INFO[s["action"]]
        self.filling = True
        self.action.setCurrentIndex(self.action.findData(s["action"]))
        choices = {"deck": [("Deck A", "A"), ("Deck B", "B"), ("Both decks", "Both")],
                   "one": [("Deck A", "A"), ("Deck B", "B")],
                   "pad": [(f"{i + 1}. {p['name'] or 'empty pad'}", str(i + 1)) for i, p in enumerate(self.pads)],
                   "level": [(f"{v}% volume", str(v)) for v in (10, 20, 25, 30, 40, 50, 75)]}.get(kind, [])
        self.target.clear()
        for text, value in choices:
            self.target.addItem(text, value)
        self.target.setCurrentIndex(max(self.target.findData(s["target"]), 0))
        self.seconds.setValue(s["seconds"])
        self.delay.setValue(s["delay"])
        self.wait.setChecked(s["wait"])
        self.file.setText(Path(s["file"]).name or "Choose file…")
        self.form.setRowVisible(self.target, bool(choices))
        self.form.setRowVisible(self.file, s["action"] == "load_play")
        self.form.setRowVisible(self.seconds, bool(seconds))
        self.form.labelForField(self.seconds).setText(seconds)
        self.filling = False

    def change_action(self):
        if not self.filling and self.list.currentRow() >= 0:
            s = self.macro["steps"][self.list.currentRow()]
            s["action"] = self.action.currentData()
            kind = INFO[s["action"]][1]
            s["target"] = {"deck": "A", "one": "A", "pad": "1", "level": "30"}.get(kind, "")
            s["seconds"] = 3 if INFO[s["action"]][2] else 0
            self.refresh(self.list.currentRow())

    def change(self):
        row = self.list.currentRow()
        if not self.filling and row >= 0:
            self.macro["steps"][row].update(target=self.target.currentData() or "",
                seconds=self.seconds.value(), delay=self.delay.value(), wait=self.wait.isChecked())
            self.list.item(row).setText(f"{row + 1}. {sentence(self.macro['steps'][row], self.pads)}")

    def add(self):
        self.macro["steps"].append(step("play", "A"))
        self.refresh(len(self.macro["steps"]))

    def duplicate(self):
        row = self.list.currentRow()
        if row >= 0:
            self.macro["steps"].insert(row + 1, dict(self.macro["steps"][row]))
            self.refresh(row + 1)

    def remove(self):
        row = self.list.currentRow()
        if row >= 0:
            del self.macro["steps"][row]
            self.refresh(row)

    def move_step(self, by):
        steps, row = self.macro["steps"], self.list.currentRow()
        if row >= 0 and 0 <= row + by < len(steps):
            steps[row], steps[row + by] = steps[row + by], steps[row]
            self.refresh(row + by)

    def choose(self):
        path = pick(self, self.parent().engine, "Track")
        row = self.list.currentRow()
        if path and row >= 0:
            self.macro["steps"][row].update(file=self.store.relative(path), start=0.0, end=0.0, loop=False)
            self.refresh(row)
            self.edit_region()

    def edit_region(self):
        row = self.list.currentRow()
        step = self.macro["steps"][row] if row >= 0 else None
        if not step or step["action"] != "load_play" or not step["file"]:
            return QMessageBox.information(self, "Start and loop", "Pick a load-and-play step with a track first.")
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                path = self.store.full(step["file"])
                data = decode(str(path), SR)
            finally:
                QApplication.restoreOverrideCursor()
        except Exception as error:
            return QMessageBox.warning(self, "Start and loop", f"Could not open the track: {error}")
        result = trim(self, self.parent().engine, data, path.stem, step.get("start", 0),
                      step.get("end", 0), step.get("loop", False))
        if result:
            step["start"], step["end"], step["loop"] = result

    def colour(self):
        chosen = QColorDialog.getColor(parent=self)
        if chosen.isValid():
            self.macro["color"] = chosen.name()

    def save(self):
        if not self.name.text().strip() or not self.macro["steps"]:
            return QMessageBox.warning(self, "Not saved", "Give the button a name and at least one step.")
        self.macro.update(name=self.name.text().strip(), confirm=self.confirm.isChecked(),
                          enabled=self.enabled.isChecked())
        self.accept()
