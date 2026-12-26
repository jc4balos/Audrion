"""Phase 6 widgets: waveform, deck tools, auto crossfade and microphone ducking."""
import logging

import numpy as np
from PySide6.QtCore import Qt, QTimer
from ui.mic_fx import add_rack
from ui.cues import onoff
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDial, QFormLayout, QGridLayout, QHBoxLayout, QLabel,
    QProgressBar, QPushButton, QSlider, QTabWidget, QVBoxLayout, QWidget)


def push(text, slot, name=""):
    b = QPushButton(text)
    b.setObjectName(name)
    b.clicked.connect(lambda _=False: slot())
    return b


def knob(low, high, value, slot):
    s = QSlider(Qt.Horizontal)
    s.setRange(low, high)
    s.setValue(value)
    s.valueChanged.connect(slot)
    return s


class Waveform(QWidget):
    def __init__(self, engine, deck):
        super().__init__()
        self.engine, self.deck, self.data, self.peaks = engine, deck, None, []
        self.setMinimumHeight(64)
        self.setToolTip("Click or drag to seek")

    def paintEvent(self, event):
        d, p = self.deck, QPainter(self)
        p.fillRect(self.rect(), QColor("#0a0c10"))
        if d.data is None:
            p.setPen(QColor("#929bae"))
            p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, "Drop a track here, or press Load")
            return
        if d.data is not self.data:
            self.data = d.data
            size = max(len(d.data) // 600, 1)
            level = np.abs(d.data[:len(d.data) // size * size]).max(axis=1)
            self.peaks = np.minimum(level.reshape(-1, size).max(axis=1), 1)
        w, h, total = self.width(), self.height(), len(d.data)
        x = lambda frame: int(frame / total * w)
        if d.loop_start is not None and d.loop_end is not None:
            p.fillRect(x(d.loop_start), 0, x(d.loop_end - d.loop_start), h,
                       QColor("#4a3d10" if d.looping else "#24262e"))
        for i in range(w):
            y = int(self.peaks[i * len(self.peaks) // w] * h / 2)
            p.fillRect(i, h // 2 - y, 1, 2 * y + 1, QColor("#9d6bff" if i < x(d.pos) else "#3d4761"))
        for n, mark in enumerate(d.hot):
            if mark is not None:
                p.fillRect(x(mark), 0, 2, h, QColor("#ffb020"))
                p.drawText(x(mark) + 4, 12, str(n + 1))
        p.fillRect(x(d.pos), 0, 2, h, QColor("white"))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.engine.post(self.deck.seek, event.position().x() / max(self.width(), 1))

    mouseMoveEvent = lambda self, e: e.buttons() & Qt.LeftButton and self.engine.post(
        self.deck.seek, e.position().x() / max(self.width(), 1))


def deck_tabs(panel, index, fade_options, fade_buttons):
    engine, deck = panel.engine, panel.deck
    tabs = QTabWidget()
    fades, cues, tone = QWidget(), QWidget(), QWidget()
    box = QGridLayout(fades)
    box.addLayout(fade_options, 0, 0)
    box.addLayout(fade_buttons, 1, 0)
    grid = QGridLayout(cues)
    for i in range(4):
        grid.addWidget(push(f"Hot cue {i + 1}", lambda i=i: engine.post(deck.hot_cue, i),
                            f"hot:{index}:{i}"), 0, i)
    grid.addWidget(push("Loop start", lambda: engine.post(deck.set_loop_start)), 1, 0)
    grid.addWidget(push("Loop end", lambda: engine.post(deck.set_loop_end)), 1, 1)
    grid.addWidget(push("Loop on/off", lambda: engine.post(deck.toggle_loop), f"loop:{index}"), 1, 2)
    grid.addWidget(push("Clear cues", lambda: engine.post(deck.clear_marks)), 1, 3)
    form = QFormLayout(tone)
    speed_label = QLabel("Speed 100%")

    def speed(v):
        deck.rate = v / 100
        speed_label.setText(f"Speed {v}%")
    speed_slider = knob(80, 120, 100, speed)
    speed_slider.setToolTip("Changes pitch and tempo together")
    form.addRow(speed_label, speed_slider)
    sliders = [speed_slider]
    row = QHBoxLayout()
    for band, name in enumerate(("Bass", "Mid", "Treble")):
        dial = QDial(minimum=0, maximum=200, value=100, notchesVisible=True)
        dial.setObjectName(f"eq:{index}:{band}")
        dial.setFixedSize(44, 44)
        dial.setToolTip(f"{name}: right-click for MIDI Learn")
        dial.valueChanged.connect(lambda v, b=band: engine.eq[index].__setitem__(b, v / 100))
        column = QVBoxLayout()
        column.addWidget(dial)
        column.addWidget(QLabel(name), 0, Qt.AlignHCenter)
        row.addLayout(column)
        sliders.append(dial)
    row.addWidget(push("Reset", lambda: [s.setValue(100) for s in sliders]))
    form.addRow(row)
    for widget, title in ((fades, "Fades"), (cues, "Cues and loop"), (tone, "EQ and speed")):
        tabs.addTab(widget, title)
    return tabs


def add_transition(engine, fader, grid):
    """Automatic crossfade; it moves the visible crossfader."""
    seconds = QComboBox()
    for text, value in (("Instant", 0), ("Quick, 2 s", 2), ("Smooth, 5 s", 5), ("Dramatic, 10 s", 10)):
        seconds.addItem(text, value)
    seconds.setCurrentIndex(2)
    timer, job = QTimer(fader), {}

    def step():
        job["n"] += 1
        t = min(job["n"] / job["total"], 1)
        fader.setValue(round(job["start"] + (job["end"] - job["start"]) * t))
        if t >= 1:
            timer.stop()

    def go(side):
        engine.post(engine.decks[side].play)
        total = max(int(seconds.currentData() / 0.03), 1)
        job.update(start=fader.value(), end=side * 100, n=0, total=total)
        timer.start(30)
    timer.timeout.connect(step)
    fader.sliderPressed.connect(timer.stop)
    grid.addWidget(seconds, 6, 1, 1, 2)
    row = QHBoxLayout()
    row.addWidget(push("Auto to A", lambda: go(0)))
    row.addWidget(push("Auto to B", lambda: go(1)))
    grid.addLayout(row, 8, 0, 1, 3)


class MicPanel(QWidget):
    def __init__(self, engine):
        super().__init__()
        self.engine, self.stream = engine, None
        form = QFormLayout(self)
        self.layout().setVerticalSpacing(2)
        self.layout().setContentsMargins(6, 4, 6, 4)
        self.device = QComboBox()
        try:
            import sounddevice as sd
            for i, d in enumerate(sd.query_devices()):
                if d["max_input_channels"] > 0:
                    api = sd.query_hostapis(d["hostapi"])["name"]
                    self.device.addItem(f"{d['name']} ({api})", i)
        except Exception:
            logging.exception("Listing microphones failed")
        self.enable = QCheckBox()
        onoff(self.enable, "Mic input ON (music lowers when you speak)", "Mic input OFF")
        self.enable.toggled.connect(self.toggle)
        self.level = QProgressBar(maximum=100, textVisible=False)
        self.status = QLabel("Off. Use headphones or keep the mic away from the speakers.")
        self.status.setWordWrap(True)
        form.addRow("Microphone", self.device)
        form.addRow(self.enable)
        form.addRow("Mic level", self.level)
        for label, low, high, value, attr, scale in (
                ("Trigger level", 1, 50, 8, "mic_threshold", 100),
                ("Music volume while speaking %", 0, 100, 30, "mic_floor", 100),
                ("Recovery, tenths of a second", 2, 50, 15, "mic_release", 10)):
            form.addRow(label, knob(low, high, value,
                                    lambda v, a=attr, s=scale: setattr(engine, a, v / s)))
        form.addRow(self.status)
        add_rack(self, form)
        timer = QTimer(self)
        timer.timeout.connect(self.watch)
        timer.start(100)

    def toggle(self, on):
        if self.stream:
            self.stream.close()
            self.stream = None
        self.engine.mic_level = 0.0
        if not on:
            return self.status.setText("Off.")
        try:
            import sounddevice as sd

            def heard(data, frames, time, status):
                self.engine.mic_level = float(np.sqrt(np.mean(data ** 2)))
                self.engine.mic.feed(data)
            self.stream = sd.InputStream(device=self.device.currentData(), channels=1,
                                         dtype="float32", callback=heard, samplerate=48000,
                                         blocksize=256, extra_settings=sd.WasapiSettings(auto_convert=True)
                                         if "WASAPI" in self.device.currentText() else None)
            self.stream.start()
            self.status.setText("Listening.")
        except Exception as error:
            logging.exception("Microphone failed")
            self.enable.setChecked(False)
            self.status.setText(f"Could not open the microphone: {error}")

    def watch(self):
        if self.stream and not self.stream.active:
            self.enable.setChecked(False)
            self.status.setText("Microphone disconnected.")
        self.level.setValue(min(int(self.engine.mic_level * 200), 100))
