import json
import logging
import os
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox,
    QPushButton, QSlider, QSpinBox, QVBoxLayout)
from PySide6.QtCore import Qt

from audio.engine import SR
from audio.loader import decode
from audio.sampler import PADS
from ui.preview import pick
from ui.trim import trim
from audio.region import cut

ROOT = Path(sys.executable if getattr(sys, "frozen", False) else sys.argv[0]).resolve().parent
CONFIG = ROOT / "sampler.json"
MODES = {"one_shot": "One-shot", "loop": "Toggle loop", "hold": "Hold to play",
         "restart": "Restart on retrigger"}
OVERLAPS = {"overlap": "Allow overlap", "stop": "Stop previous first",
            "single": "Ignore while playing"}


def default_pad():
    return {"name": "", "color": "#2d3240", "file": "", "volume": 100,
            "mode": "one_shot", "overlap": "stop", "start": 0.0, "end": 0.0}


class Pad(QPushButton):
    def __init__(self, owner, index):
        super().__init__()
        self.owner, self.index, self.look = owner, index, None
        self.setAcceptDrops(True)
        self.setMinimumHeight(44)
        self.pressed.connect(lambda: owner.trigger(index))
        self.released.connect(lambda: owner.release(index))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)

    def menu(self, point):
        menu = QMenu(self)
        actions = {menu.addAction(text): fn for text, fn in (
            ("Load sound…", self.owner.browse), ("Edit start and loop…", self.owner.edit_region),
            ("Edit pad…", self.owner.edit),
            ("Stop pad", self.owner.stop), ("Clear pad", self.owner.clear),
            ("MIDI Learn", lambda i: self.window().midi.learn_for(f"pad:{i}")))}
        chosen = menu.exec(self.mapToGlobal(point))
        if chosen:
            actions[chosen](self.index)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.owner.assign(self.index, event.mimeData().urls()[0].toLocalFile())


class SamplerPanel(QGroupBox):
    loaded = Signal(int, int, object, str)   # pad, request, data, error

    def __init__(self, engine):
        super().__init__("Sampler: click to play, right-click to set up")
        self.engine = engine
        self.pads = [default_pad() for _ in range(PADS)]
        self.audio, self.requests, self.errors = [None] * PADS, [0] * PADS, {}
        self.size = 4
        self.clips, self.to_trim = [None] * PADS, set()
        self.loaded.connect(self.on_loaded)
        box = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.layout_box = QComboBox()
        for n in (4, 5, 6):
            self.layout_box.addItem(f"{n} × {n} pads", n)
        volume = QSlider(Qt.Horizontal)
        volume.setObjectName("samplevol")
        volume.setRange(0, 100)
        volume.setValue(80)
        volume.valueChanged.connect(lambda v: setattr(engine.sampler, "master", v / 100))
        stop = QPushButton("Stop all samples")
        stop.clicked.connect(lambda: engine.post(engine.sampler.stop_all))
        for w in (self.layout_box, QLabel("Sampler volume"), volume, stop):
            bar.addWidget(w)
        box.addLayout(bar)
        self.grid = QGridLayout()
        box.addLayout(self.grid)
        self.buttons = [Pad(self, i) for i in range(PADS)]
        self.load_config()
        self.layout_box.setCurrentIndex(self.size - 4)
        self.layout_box.currentIndexChanged.connect(self.change_layout)
        self.arrange()
        timer = QTimer(self)
        timer.timeout.connect(self.refresh)
        timer.start(80)

    def arrange(self):
        for i, b in enumerate(self.buttons):
            self.grid.removeWidget(b)
            b.setVisible(i < self.size * self.size)
            if i < self.size * self.size:
                self.grid.addWidget(b, i // self.size, i % self.size)

    def change_layout(self):
        self.size = self.layout_box.currentData()
        self.engine.post(self.engine.sampler.stop_all)
        self.arrange()
        self.save()

    def trigger(self, i):
        pad = self.pads[i]
        if self.audio[i] is None:
            if not pad["file"]:
                self.browse(i)
            else:
                QMessageBox.warning(self, "Pad not ready",
                                    self.errors.get(i, "The sound is still loading."))
            return
        self.engine.post(self.engine.sampler.trigger, i, self.clips[i],
                         pad["mode"], pad["overlap"])

    def release(self, i):
        if self.pads[i]["mode"] == "hold":
            self.stop(i)

    def stop(self, i):
        self.engine.post(self.engine.sampler.stop, i)

    def clear(self, i):
        self.stop(i)
        self.requests[i] += 1
        self.pads[i], self.audio[i] = default_pad(), None
        self.errors.pop(i, None)
        self.engine.sampler.volumes[i] = 1.0
        self.save()

    def browse(self, i):
        self.buttons[i].setDown(False)
        path = pick(self, self.engine, "Assign sound")
        if path:
            self.assign(i, path)

    def assign(self, i, path):
        self.stop(i)
        self.pads[i].update(file=path, start=0.0, end=0.0)
        self.to_trim.add(i)                 # open the waveform once it has loaded
        self.pads[i]["name"] = self.pads[i]["name"] or Path(path).stem
        self.load_audio(i)
        self.save()

    def load_audio(self, i):
        self.requests[i] += 1
        request, path = self.requests[i], ROOT / self.pads[i]["file"]
        self.audio[i] = None
        self.errors.pop(i, None)

        def work():
            try:
                self.loaded.emit(i, request, decode(path, SR), "")
            except Exception as error:
                logging.exception("Pad %s could not load %s", i + 1, path)
                self.loaded.emit(i, request, None, f"Could not load {path.name}: {error}")
        threading.Thread(target=work, daemon=True).start()

    def on_loaded(self, i, request, data, error):
        if request == self.requests[i]:
            if data is not None:
                self.clips[i] = cut(data, self.pads[i]["start"], self.pads[i]["end"])
            self.audio[i] = data
            if error:
                self.errors[i] = error
            if i in self.to_trim:
                self.to_trim.discard(i)
                if data is not None:
                    self.edit_region(i)

    def edit_region(self, i):
        pad, data = self.pads[i], self.audio[i]
        if data is None:
            return QMessageBox.information(self, "Pad", "Load a sound first, or wait for it to finish.")
        result = trim(self, self.engine, data, pad["name"] or f"Pad {i + 1}",
                      pad["start"], pad["end"], pad["mode"] == "loop")
        if result is None or self.audio[i] is not data:
            return
        self.stop(i)
        start, end, loop = result
        mode = "loop" if loop else "one_shot" if pad["mode"] == "loop" else pad["mode"]
        pad.update(start=start, end=end, mode=mode)
        self.clips[i] = cut(data, start, end)
        self.save()

    def edit(self, i):
        pad = self.pads[i]
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Pad {i + 1}")
        form = QFormLayout(dialog)
        name = QLineEdit(pad["name"])
        colour = QPushButton(pad["color"])

        def pick():
            chosen = QColorDialog.getColor(QColor(colour.text()), dialog)
            if chosen.isValid():
                colour.setText(chosen.name())
        colour.clicked.connect(pick)
        volume = QSpinBox()
        volume.setRange(0, 100)
        volume.setValue(pad["volume"])
        mode, overlap = QComboBox(), QComboBox()
        for combo, options, key in ((mode, MODES, "mode"), (overlap, OVERLAPS, "overlap")):
            for value, text in options.items():
                combo.addItem(text, value)
            combo.setCurrentIndex(combo.findData(pad[key]))
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        for label, w in (("Name", name), ("Colour", colour), ("Volume %", volume),
                         ("Playback", mode), ("Retrigger", overlap)):
            form.addRow(label, w)
        form.addRow(buttons)
        if dialog.exec():
            self.stop(i)
            pad.update(name=name.text(), color=colour.text(), volume=volume.value(),
                       mode=mode.currentData(), overlap=overlap.currentData())
            self.engine.sampler.volumes[i] = volume.value() / 100
            self.save()

    def refresh(self):
        playing = self.engine.sampler.progress
        for i, b in enumerate(self.buttons[:self.size ** 2]):
            pad = self.pads[i]
            text = pad["name"] or f"Pad {i + 1}"
            if i in self.errors:
                text += "\nFile problem"
            elif pad["file"] and self.audio[i] is None:
                text += "\nLoading…"
            elif i in playing:
                text += f"\nPlaying {playing[i]:.0%}"
            b.setText(text.replace("&", "&&"))
            look = (pad["color"], i in playing)
            if look != b.look:
                b.look = look
                ink = "black" if QColor(pad["color"]).lightness() > 140 else "white"
                edge = "4px solid #46d17f" if i in playing else "1px solid #454c60"
                b.setStyleSheet(f"QPushButton {{ background:{pad['color']}; color:{ink}; border:{edge}; }}"
                                "QPushButton:pressed { border:4px solid white; }")

    def load_config(self):
        if not CONFIG.exists():
            return
        try:
            saved = json.loads(CONFIG.read_text(encoding="utf-8"))
            pads = [{**default_pad(), **p} for p in saved["pads"][:PADS]]
            for i, pad in enumerate(pads):
                pad["volume"] = min(max(int(pad["volume"]), 0), 100)
                str(ROOT / pad["file"]), pad["name"] + pad["color"]
            self.size = saved["size"] if saved["size"] in (4, 5, 6) else 4
        except Exception:
            logging.exception("Invalid sampler settings")
            os.replace(CONFIG, CONFIG.with_suffix(".bad.json"))
            QMessageBox.warning(self, "Sampler settings",
                                "sampler.json was unreadable. It was kept as sampler.bad.json.")
            return
        for i, pad in enumerate(pads):
            self.pads[i] = pad
            self.engine.sampler.volumes[i] = pad["volume"] / 100
            if pad["file"]:
                self.load_audio(i)

    def save(self):
        def portable(file):
            path = Path(file)
            return str(path.relative_to(ROOT)) if file and path.is_relative_to(ROOT) else file
        data = {"size": self.size,
                "pads": [{**p, "file": portable(p["file"])} for p in self.pads]}
        try:
            temp = CONFIG.with_suffix(".tmp")
            temp.write_text(json.dumps(data, indent=1), encoding="utf-8")
            os.replace(temp, CONFIG)
        except OSError as error:
            logging.exception("Could not save sampler settings")
            QMessageBox.warning(self, "Not saved", f"Pad settings were not saved: {error}")
