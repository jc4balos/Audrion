import json
import logging
import os
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QMimeData, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QIcon, QPixmap
from PySide6.QtWidgets import (QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox,
    QPushButton, QSizePolicy, QSlider, QSpinBox, QVBoxLayout)
from PySide6.QtCore import Qt

from audio.engine import SR
from audio.loader import decode
from audio.sampler import PADS
from ui.preview import pick
from ui.trim import trim
from audio.region import cut
from ui.cues import onoff
from ui.fit import fit
from ui.pager import Pager

PAD_MIME = "application/x-audrion-pad"

ROOT = Path(sys.executable if getattr(sys, "frozen", False) else sys.argv[0]).resolve().parent
CONFIG = ROOT / "sampler.json"
MODES = {"one_shot": "One-shot", "loop": "Toggle loop", "hold": "Hold to play",
         "restart": "Restart on retrigger"}
OVERLAPS = {"overlap": "Allow overlap", "stop": "Stop previous first",
            "single": "Ignore while playing"}


COLOURS = (("Default", "#2d3240"), ("Red", "#b3262f"), ("Orange", "#c4661f"), ("Yellow", "#e0b422"),
           ("Green", "#2e7d4f"), ("Blue", "#2563a8"), ("Purple", "#6b3fa0"), ("Pink", "#b0386f"))


def default_pad():
    return {"name": "", "color": "#2d3240", "file": "", "volume": 100,
            "mode": "one_shot", "overlap": "stop", "start": 0.0, "end": 0.0}


class Pad(QPushButton):
    def __init__(self, owner, index):
        super().__init__()
        self.owner, self.index, self.look = owner, index, None
        self.setAcceptDrops(True)
        self.setMinimumSize(48, 44)              # narrow is fine; height grows with the window
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.pressed.connect(lambda: owner.trigger(index))
        self.released.connect(lambda: owner.release(index))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)

    def mousePressEvent(self, event):
        if not self.owner.arranging.isChecked():
            return super().mousePressEvent(event)       # plays at once
        if event.button() == Qt.LeftButton:             # arrange mode: drag, never play
            data = QMimeData()
            data.setData(PAD_MIME, str(self.index).encode())
            drag = QDrag(self)
            drag.setMimeData(data)
            drag.setPixmap(self.grab())
            drag.exec(Qt.MoveAction)

    def menu(self, point):
        menu = QMenu(self)
        actions = {menu.addAction(text): fn for text, fn in (
            ("Load sound…", self.owner.browse), ("Edit start and loop…", self.owner.edit_region),
            ("Rename…", self.owner.rename), ("Edit pad…", self.owner.edit),
            ("Stop pad", self.owner.stop), ("Clear pad", self.owner.clear),
            ("MIDI Learn", lambda i: self.window().midi.learn_for(f"pad:{i}")))}
        colours = menu.addMenu("Colour")
        swatches = {}
        for name, value in COLOURS:
            square = QPixmap(14, 14)
            square.fill(QColor(value))
            swatches[colours.addAction(QIcon(square), name)] = value
        swatches[colours.addAction("Custom…")] = None
        chosen = menu.exec(self.mapToGlobal(point))
        if chosen in swatches:
            self.owner.recolour(self.index, swatches[chosen])
        elif chosen:
            actions[chosen](self.index)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasFormat(PAD_MIME):
            event.acceptProposedAction()

    def dropEvent(self, event):
        if event.mimeData().hasFormat(PAD_MIME):
            event.acceptProposedAction()
            return self.owner.swap(int(bytes(event.mimeData().data(PAD_MIME))), self.index)
        self.owner.assign(self.index, event.mimeData().urls()[0].toLocalFile())


class SamplerPanel(QGroupBox):
    loaded = Signal(int, int, object, str)   # pad, request, data, error

    def __init__(self, engine):
        super().__init__("Sampler: click to play, right-click to set up")
        self.engine = engine
        self.pads = [default_pad() for _ in range(PADS)]
        self.audio, self.requests, self.errors = [None] * PADS, [0] * PADS, {}
        self.size, self.count = 4, 16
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
        self.arranging = QPushButton(checkable=True)
        onoff(self.arranging, "Arrange: ON", "Arrange: OFF")
        self.arranging.setToolTip("Turn on to drag one pad onto another to swap them")
        self.count_box = QSpinBox()
        self.count_box.setRange(1, PADS)
        self.count_box.setPrefix("Pads: ")
        self.count_box.setKeyboardTracking(False)          # apply when typing is finished
        for w in (self.count_box, self.layout_box, self.arranging, stop):
            bar.addWidget(w, 1)
        box.addLayout(bar)
        level = QHBoxLayout()
        level.addWidget(QLabel("Sampler volume"))
        level.addWidget(volume, 1)
        box.addLayout(level)
        self.grid = QGridLayout()
        box.addLayout(self.grid, 1)              # pads take all the height; settings stay on top
        self.pager = Pager(self.arrange)
        box.addWidget(self.pager)
        self.buttons = [Pad(self, i) for i in range(PADS)]
        self.load_config()
        self.layout_box.setCurrentIndex(self.size - 4)
        self.layout_box.currentIndexChanged.connect(self.change_layout)
        self.count_box.setValue(self.count)
        self.count_box.valueChanged.connect(self.change_count)
        self.arrange()
        timer = QTimer(self)
        timer.timeout.connect(self.refresh)
        timer.start(80)

    def arrange(self):
        for i, b in enumerate(self.buttons):
            self.grid.removeWidget(b)
            b.hide()
        per = self.size * self.size
        self.pager.set_pages(-(-self.count // per))
        first = self.pager.page * per
        for slot, b in enumerate(self.buttons[first:min(first + per, self.count)]):
            self.grid.addWidget(b, slot // self.size, slot % self.size)
            b.show()
        for n in range(6):                        # keep cells the same size on a part-filled page
            self.grid.setRowStretch(n, 1 if n < self.size else 0)
            self.grid.setColumnStretch(n, 1 if n < self.size else 0)

    def change_layout(self):
        self.size = self.layout_box.currentData()
        self.pager.go(0)
        self.arrange()
        self.save()

    def change_count(self, count):
        for i in range(count, PADS):              # hidden pads keep their sound, but stop
            self.stop(i)
        self.count = count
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

    def recolour(self, i, colour):
        if colour is None:
            picked = QColorDialog.getColor(QColor(self.pads[i]["color"]), self)
            if not picked.isValid():
                return
            colour = picked.name()
        self.pads[i]["color"] = colour
        self.save()

    def rename(self, i):
        name, ok = QInputDialog.getText(self, "Rename pad", "Name (empty = pad number):",
                                        QLineEdit.Normal, self.pads[i]["name"])
        if ok:
            self.pads[i]["name"] = name.strip()[:30]
            self.save()

    def swap(self, a, b):
        if a == b:
            return
        for i in (a, b):
            self.stop(i)
            self.requests[i] += 1                      # ignore loads started for the old position
            self.to_trim.discard(i)
        for items in (self.pads, self.audio, self.clips, self.engine.sampler.volumes):
            items[a], items[b] = items[b], items[a]
        first, second = self.errors.pop(a, None), self.errors.pop(b, None)
        for i, error in ((a, second), (b, first)):
            if error:
                self.errors[i] = error
            elif self.pads[i]["file"] and self.audio[i] is None:
                self.load_audio(i)
        self.save()

    def browse(self, i):
        self.buttons[i].setDown(False)
        path = pick(self, self.engine, "Assign sound")
        if path:
            self.assign(i, path)

    def assign(self, i, path):
        self.stop(i)
        old = self.pads[i]
        if old["file"] and old["name"] == Path(old["file"]).stem:
            old["name"] = ""                           # an automatic name follows the new sound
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
        for i, b in enumerate(self.buttons[:self.count]):
            if b.isHidden():
                continue
            pad = self.pads[i]
            text = pad["name"] or f"Pad {i + 1}"
            if i in self.errors:
                text += "\nFile problem"
            elif pad["file"] and self.audio[i] is None:
                text += "\nLoading…"
            elif i in playing:
                text += f"\nPlaying {playing[i]:.0%}"
            text, size = fit(text, max(b.width() - 14, 20), max(b.height() - 14, 16), b.font().family())
            b.setText(text.replace("&", "&&"))
            look = (pad["color"], i in playing, size)
            if look != b.look:
                b.look = look
                ink = "black" if QColor(pad["color"]).lightness() > 140 else "white"
                edge = "4px solid #3ddc84" if i in playing else "1px solid #343c50"
                face = "#222836" if pad["color"] == "#2d3240" else pad["color"]
                b.setStyleSheet(f"QPushButton {{ background:{face}; color:{ink}; border:{edge}; "
                                f"border-radius:10px; font-size:{size}px; font-weight:bold; padding:0; }}"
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
            used = max((i + 1 for i, p in enumerate(pads) if p["file"] or p["name"]), default=0)
            self.count = min(max(int(saved.get("count") or max(self.size ** 2, used)), 1), PADS)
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
        data = {"size": self.size, "count": self.count,
                "pads": [{**p, "file": portable(p["file"])} for p in self.pads]}
        try:
            temp = CONFIG.with_suffix(".tmp")
            temp.write_text(json.dumps(data, indent=1), encoding="utf-8")
            os.replace(temp, CONFIG)
        except OSError as error:
            logging.exception("Could not save sampler settings")
            QMessageBox.warning(self, "Not saved", f"Pad settings were not saved: {error}")
