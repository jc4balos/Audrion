"""Effect chain controls: add, drag to reorder, bypass, edit, remove."""
import json
import logging
import os
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFileDialog, QFormLayout, QGridLayout,
    QInputDialog, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSlider, QWidget)

from audio.chain import Slot, load_plugin, save_chains
from library.store import ROOT

CONFIG = ROOT / "plugins.json"


from ui.cues import onoff


class ChainList(QListWidget):
    def __init__(self, dropped):
        super().__init__()
        self.dropped = dropped
        self.setDragDropMode(QAbstractItemView.InternalMove)

    def dropEvent(self, event):
        super().dropEvent(event)
        QTimer.singleShot(0, self.dropped)


class ChainWidget(QWidget):
    def __init__(self, engine, key):
        super().__init__()
        self.chains = {"mic": engine.mic.chain, "master": engine.master_chain}
        self.chain, self.editing = self.chains[key], {}
        try:
            if CONFIG.exists():
                self.chain.restore(json.loads(CONFIG.read_text(encoding="utf-8")).get(key, []))
        except Exception:
            logging.exception("plugins.json could not be read")
            os.replace(CONFIG, f"{CONFIG}.bad")
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.addWidget(QLabel("Sound goes top to bottom. Drag to reorder; untick to bypass."), 0, 0, 1, 3)
        self.list = ChainList(self.sync_order)
        self.list.setMinimumHeight(110)
        self.list.itemChanged.connect(self.bypass)
        self.list.itemDoubleClicked.connect(lambda _: self.edit())
        grid.addWidget(self.list, 1, 0, 1, 3)
        for i, (text, slot) in enumerate((
                ("Add VST3 file", lambda: self.add(QFileDialog.getOpenFileName(self, "VST3", "", "VST3 (*.vst3)")[0])),
                ("Add VST3 folder", lambda: self.add(QFileDialog.getExistingDirectory(self, "VST3 bundle"))),
                ("Settings", self.edit), ("Move up", lambda: self.move_slot(-1)),
                ("Move down", lambda: self.move_slot(1)), ("Remove", self.remove))):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, f=slot: f())
            grid.addWidget(b, 2 + i // 3, i % 3)
        self.rebuild()

    def rebuild(self, row=-1):
        self.list.blockSignals(True)
        self.list.clear()
        for s in self.chain.slots:
            note = (" (settings window open)" if s.id in self.editing else
                    " (not loaded)" if s.plugin is None else " (failed)" if s.error else "")
            item = QListWidgetItem(s.name + note, self.list)
            item.setData(Qt.UserRole, s.id)
            item.setToolTip(s.error or s.path)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked if s.bypass else Qt.Checked)
            on = s.plugin is not None and not s.bypass and not s.error
            item.setText(item.text() + ("  [ON]" if on else "  [OFF]"))
            item.setBackground(QColor("#1f7a4a" if on else "#a8262f"))
        self.list.setCurrentRow(row)
        self.list.blockSignals(False)

    def save(self):
        try:
            save_chains(CONFIG, self.chains)
        except OSError as error:
            logging.exception("Could not save the effect chains")
            QMessageBox.warning(self, "Not saved", str(error))

    def current(self):
        item = self.list.currentItem()
        return self.chain.find(item.data(Qt.UserRole)) if item else None

    def bypass(self, item):
        slot = self.chain.find(item.data(Qt.UserRole))
        slot.bypass, slot.error = item.checkState() != Qt.Checked, ""
        self.save()
        QTimer.singleShot(0, lambda: self.rebuild(self.list.currentRow()))

    def sync_order(self):
        self.chain.reorder([self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())])
        self.rebuild(self.list.currentRow())
        self.save()

    def move_slot(self, by):
        row, slots = self.list.currentRow(), list(self.chain.slots)
        if row >= 0 and 0 <= row + by < len(slots):
            slots[row], slots[row + by] = slots[row + by], slots[row]
            self.chain.slots = slots
            self.rebuild(row + by)
            self.save()

    def remove(self):
        slot = self.current()
        if slot:
            self.chain.slots = [s for s in self.chain.slots if s is not slot]
            self.rebuild()
            self.save()

    def add(self, path):
        if not path:
            return
        try:
            import pedalboard
            names = pedalboard.VST3Plugin.get_plugin_names_for_file(path)
            name, ok = names[0], True
            if len(names) > 1:
                name, ok = QInputDialog.getItem(self, "Plug-in", "Choose one", names, 0, False)
            if not ok:
                return
            self.chain.slots = self.chain.slots + [Slot(path, name, load_plugin(path, name))]
            self.rebuild(len(self.chain.slots) - 1)
            self.save()
        except Exception as error:
            logging.exception("Could not load plug-in %s", path)
            QMessageBox.warning(self, "VST3", f"Could not load the plug-in: {error}")

    def edit(self):
        slot = self.current()
        if not slot or slot.plugin is None or slot.id in self.editing:
            return
        self.chain.data()                        # refresh slot.state
        handle, job = tempfile.mkstemp(suffix=".json")
        os.close(handle)
        Path(job).write_text(json.dumps({"path": slot.path, "name": slot.name, "state": slot.state}),
                             encoding="utf-8")
        process = QProcess(self)
        process.finished.connect(lambda *_: self.edited(slot, job))
        args = ["--edit-plugin", job]
        if not getattr(sys, "frozen", False):
            args.insert(0, str(Path(sys.argv[0]).resolve()))
        self.editing[slot.id] = process
        process.start(sys.executable, args)
        if not process.waitForStarted(3000):
            self.edited(slot, job)
        self.rebuild(self.list.currentRow())

    def edited(self, slot, job):
        if self.editing.pop(slot.id, None) is None:
            return
        try:
            data = json.loads(Path(job).read_text(encoding="utf-8"))
            if not data.get("ok"):
                raise RuntimeError(data.get("error", "the settings window closed unexpectedly"))
            if slot in self.chain.slots:
                self.chain.set_state(slot, data["state"])
                self.save()
        except Exception as error:
            logging.exception("Editing %s failed", slot.name)
            QMessageBox.warning(self, "VST3", f"Settings were not applied: {error}")
        finally:
            Path(job).unlink(missing_ok=True)
        self.rebuild(self.list.currentRow())


def add_rack(panel, form):
    mic = panel.engine.mic
    hear = QCheckBox()
    onoff(hear, "Mic to speakers: ON", "Mic to speakers: OFF")
    hear.toggled.connect(lambda on: setattr(mic, "on", on))
    volume = QSlider(Qt.Horizontal)
    volume.setRange(0, 100)
    volume.setValue(80)
    volume.valueChanged.connect(lambda v: setattr(mic, "volume", v / 100))
    form.addRow(hear)
    form.addRow("Mic volume", volume)
    form.addRow(ChainWidget(panel.engine, "mic"))
