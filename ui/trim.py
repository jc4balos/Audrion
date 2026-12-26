"""Waveform editor: drag the start and end markers, choose looping, listen on the monitor."""
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox, QHBoxLayout, QLabel,
    QPushButton, QVBoxLayout, QWidget)

from audio.engine import SR
from audio.region import cut
from ui.cues import onoff


class Wave(QWidget):
    def __init__(self, data, start, end, engine):
        super().__init__()
        self.engine = engine
        size = max(len(data) // 800, 1)
        level = np.abs(data[:len(data) // size * size]).max(axis=1)
        self.peaks = np.minimum(level.reshape(-1, size).max(axis=1), 1)
        self.length = len(data) / SR
        self.start, self.end, self.drag = start, end, None
        self.changed = lambda: None
        self.setMinimumSize(640, 180)
        self.setCursor(Qt.SizeHorCursor)

    def paintEvent(self, event):
        p, w, h = QPainter(self), self.width(), self.height()
        x = lambda t: int(t / self.length * (w - 1))
        p.fillRect(self.rect(), QColor("#0a0c10"))
        for i in range(w):
            y = max(int(self.peaks[i * len(self.peaks) // w] * (h - 30) / 2), 1)
            inside = x(self.start) <= i <= x(self.end)
            p.fillRect(i, h // 2 - y, 1, 2 * y, QColor("#9d6bff" if inside else "#2c3342"))
        for time, colour, text in ((self.start, "#46d17f", "START"), (self.end, "#ff5d6c", "END")):
            p.fillRect(x(time) - 1, 0, 3, h, QColor(colour))
            p.setPen(QColor(colour))
            p.drawText(min(x(time) + 6, w - 40), 14 if text == "START" else h - 6, text)
        if self.engine._preview is not None:
            at = self.start + self.engine._preview_pos / SR
            p.fillRect(x(at), 0, 1, h, QColor("white"))

    def set(self, which, time):
        if which == "start":
            self.start = min(max(time, 0.0), self.end - 0.05)
        else:
            self.end = max(min(time, self.length), self.start + 0.05)
        self.changed()
        self.update()

    def mousePressEvent(self, event):
        time = event.position().x() / self.width() * self.length
        self.drag = "start" if abs(time - self.start) <= abs(time - self.end) else "end"
        self.set(self.drag, time)

    def mouseMoveEvent(self, event):
        if self.drag:
            self.set(self.drag, event.position().x() / self.width() * self.length)


def trim(parent, engine, data, title, start=0.0, end=0.0, loop=False):
    """Returns (start, end, loop) in seconds, or None if cancelled. end 0 means the end of the file."""
    length = len(data) / SR
    end = min(end, length) if end else length
    start = min(max(start, 0.0), max(end - 0.05, 0.0))
    dialog = QDialog(parent)
    dialog.setWindowTitle(f"Start and loop: {title}")
    box = QVBoxLayout(dialog)
    hint = QLabel("Drag the green START and red END lines. Looping repeats the highlighted part."
                  + ("" if engine.monitor else "\nMonitor is off: set it in Audio settings to listen."))
    wave = Wave(data, start, end, engine)
    box.addWidget(hint)
    box.addWidget(wave, 1)
    row, spins = QHBoxLayout(), {}
    for which in ("start", "end"):
        spin = QDoubleSpinBox(decimals=2, singleStep=0.05, suffix=" s", maximum=length)
        spin.setValue(getattr(wave, which))
        spins[which] = spin
        row.addWidget(QLabel(which.title()))
        row.addWidget(spin)
    looping = QPushButton(checkable=True, autoDefault=False)
    looping.setChecked(loop)
    onoff(looping, "Loop: ON", "Loop: OFF")
    row.addWidget(looping)
    box.addLayout(row)

    def play():
        engine.post(engine.preview, cut(data, wave.start, wave.end), looping.isChecked())

    def stop():
        engine.post(engine.preview, None)

    def sync():
        for which, spin in spins.items():
            spin.blockSignals(True)
            spin.setValue(getattr(wave, which))
            spin.blockSignals(False)
        stop()                                   # the old selection is no longer what you see
    wave.changed = sync
    for which, spin in spins.items():
        spin.valueChanged.connect(lambda v, which=which: wave.set(which, v))
    controls = QHBoxLayout()
    for text, slot in (("▶ Play selection", play), ("■ Stop", stop),
                       ("Reset", lambda: (wave.set("start", 0), wave.set("end", length)))):
        b = QPushButton(text, autoDefault=False)
        b.clicked.connect(lambda _=False, f=slot: f())
        controls.addWidget(b)
    box.addLayout(controls)
    buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    box.addWidget(buttons)
    timer = QTimer(dialog)
    timer.timeout.connect(wave.update)
    timer.start(50)
    accepted = dialog.exec()
    timer.stop()
    stop()
    result = (round(wave.start, 3), 0.0 if wave.end >= length - 0.01 else round(wave.end, 3),
              looping.isChecked()) if accepted else None
    dialog.deleteLater()
    return result
