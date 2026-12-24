import copy
import json
import logging
import re
import zipfile
from pathlib import Path

from PySide6.QtWidgets import (QAbstractSlider, QComboBox, QFileDialog, QLabel, QMessageBox,
    QPushButton, QVBoxLayout, QWidget)

from library import profiles
from library.store import ROOT
from macros.engine import TEMPLATES
from ui.sampler_widget import CONFIG, default_pad

FOLDER = ROOT / "profiles"
ACTIVE = FOLDER / "active.txt"
NAMES = ["Graduation Ceremony", "Recognition Day", "Foundation Day", "Sports Festival",
         "Seminar", "General School Event"]


class ProfilePanel(QWidget):
    def __init__(self, store, window):
        super().__init__()
        self.store, self.app = store, window
        FOLDER.mkdir(exist_ok=True)
        self.active = ACTIVE.read_text(encoding="utf-8") if ACTIVE.exists() else ""
        box = QVBoxLayout(self)
        self.label = QLabel()
        self.pick = QComboBox(editable=True)
        box.addWidget(self.label)
        box.addWidget(self.pick)
        for text, slot in (("Save as this name", self.save_as), ("Load", self.load),
                           ("Delete", self.delete), ("Export", self.export), ("Import", self.imports),
                           ("Back up all profiles", self.backup), ("Restore backup", self.restore)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, f=slot: self.safely(f))
            box.addWidget(b)
        box.addStretch()
        self.fill()

    def safely(self, action):
        try:
            action()
        except Exception as error:
            logging.exception("Profile action failed")
            QMessageBox.warning(self, "Profiles", f"That did not work: {error}")

    def path(self, name=None):
        name = re.sub(r'[\\/:*?"<>|]', "", name or self.pick.currentText()).strip()
        if not name:
            raise ValueError("enter a profile name")
        return FOLDER / f"{name}.json"

    def fill(self):
        saved = [p.stem for p in FOLDER.glob("*.json")]
        self.pick.clear()
        self.pick.addItems(sorted(set(NAMES + saved)))
        self.pick.setCurrentText(self.active or NAMES[0])
        self.label.setText(f"Active profile: {self.active or 'none'} (saved on switch and exit)")

    def activate(self, name):
        self.active = name
        ACTIVE.write_text(name, encoding="utf-8")
        self.fill()

    def write(self, name):
        controls = {s.objectName(): s.value() for s in self.app.findChildren(QAbstractSlider)
                    if re.match(r"(vol\d|master|xfade|samplevol|eq:)", s.objectName())}
        data = profiles.capture(self.store.db, CONFIG, controls)
        self.path(name).write_text(json.dumps(data), encoding="utf-8")

    def autosave(self):
        if self.active:
            self.write(self.active)

    def save_as(self):
        target = self.path()
        if target.exists() and target.stem != self.active and QMessageBox.question(
                self, "Replace", f"Replace “{target.stem}”?") != QMessageBox.Yes:
            return
        self.write(target.stem)
        self.activate(target.stem)

    def load(self):
        target = self.path()
        if not target.exists():
            raise ValueError("that profile has not been saved yet")
        if QMessageBox.question(self, "Load profile", "Stop all audio and load it?") != QMessageBox.Yes:
            return
        data = json.loads(target.read_text(encoding="utf-8"))
        self.app.stop_all()
        self.autosave()
        profiles.apply(self.store.db, CONFIG, data)
        self.reload(data["controls"])
        self.activate(target.stem)

    def reload(self, controls):
        app, sampler, actions = self.app, self.app.sampler, self.app.actions
        for i in range(len(sampler.pads)):
            sampler.requests[i] += 1
            sampler.pads[i], sampler.audio[i] = default_pad(), None
            app.engine.sampler.volumes[i] = 1.0
        sampler.errors.clear()
        sampler.load_config()
        sampler.layout_box.setCurrentIndex(sampler.size - 4)
        sampler.count_box.setValue(sampler.count)
        sampler.arrange()
        music = actions.music
        music.played.clear()
        music.refill("playlist")
        music.refill("cues")
        music.show_list("queue")
        actions.macros = self.store.get("macro", "all") or copy.deepcopy(TEMPLATES)
        actions.build()
        app.midi.map = self.store.get("midi", "all") or {}
        app.midi.fill()
        for name, value in controls.items():
            control = app.findChild(QAbstractSlider, name)
            if control:
                control.setValue(int(value))

    def delete(self):
        target = self.path()
        if target.exists() and QMessageBox.question(
                self, "Delete", f"Delete “{target.stem}”?") == QMessageBox.Yes:
            target.unlink()
            self.activate("" if target.stem == self.active else self.active)

    def export(self):
        source = self.path()
        path, _ = QFileDialog.getSaveFileName(self, "Export", source.name, "Profile (*.json)")
        if path:
            Path(path).write_bytes(source.read_bytes())

    def imports(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import", "", "Profile (*.json)")
        if path:
            target = self.path(Path(path).stem)
            if target.exists():
                raise ValueError("a profile with that name already exists")
            target.write_bytes(Path(path).read_bytes())
            self.fill()

    def backup(self):
        self.autosave()
        path, _ = QFileDialog.getSaveFileName(self, "Back up", "console-backup.zip", "Zip (*.zip)")
        if path:
            with zipfile.ZipFile(path, "w") as z:
                for p in FOLDER.glob("*.json"):
                    z.write(p, p.name)

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "Restore", "", "Zip (*.zip)")
        if path and QMessageBox.question(
                self, "Restore", "Replace saved profiles that have the same names?") == QMessageBox.Yes:
            with zipfile.ZipFile(path) as z:
                for n in z.namelist():
                    if n.endswith(".json"):
                        self.path(Path(n).stem).write_bytes(z.read(n))
            self.active = ""   # do not overwrite restored files with the current state
            self.activate("")
