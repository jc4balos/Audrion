"""Monitor settings: main output mode, monitor device and channel, deck cue and mic monitoring."""
import json
import logging
import os
import sys
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QComboBox, QGridLayout, QLabel, QPushButton, QSlider, QWidget

CONFIG = Path(sys.executable if getattr(sys, "frozen", False) else sys.argv[0]).resolve().parent / "routing.json"


class MonitorPanel(QWidget):
    def __init__(self, engine):
        super().__init__()
        self.engine = engine
        saved = {}
        try:
            saved = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
        except Exception:
            logging.exception("Invalid routing.json; using defaults")
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        for column in range(4):
            grid.setColumnStretch(column, 1)
        self.mode, self.device, self.channel = QComboBox(), QComboBox(), QComboBox()
        for text, value in (("Stereo", "stereo"), ("Left only (mono)", "left"), ("Right only (mono)", "right")):
            self.mode.addItem(text, value)
        self.device.addItem("Off", None)
        self.outputs = {}
        try:
            self.outputs = engine.outputs()
        except Exception:
            logging.exception("Listing monitor devices failed")
        for name, (_, count) in self.outputs.items():
            self.device.addItem(name, count)
        self.device.currentIndexChanged.connect(lambda _: self.fill_channels())
        self.mode.setCurrentIndex(max(self.mode.findData(saved.get("mode")), 0))
        self.device.setCurrentIndex(max(self.device.findText(saved.get("device") or "Off"), 0))
        self.fill_channels()
        for i in range(self.channel.count()):
            if list(self.channel.itemData(i)) == saved.get("channels"):
                self.channel.setCurrentIndex(i)
        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(min(max(int(saved.get("volume", 80)), 0), 100))
        self.volume.valueChanged.connect(self.set_volume)
        self.status = QLabel()
        self.status.setWordWrap(True)
        apply = QPushButton("Apply routing")
        apply.setToolTip("Audio restarts briefly")
        apply.clicked.connect(lambda _=False: self.apply())
        test = QPushButton("Test beep")
        test.clicked.connect(lambda _=False: engine.post(engine.beep))
        for column, (text, widget) in enumerate((("Main output", self.mode), ("Monitor device", self.device),
                                                 ("Monitor channel", self.channel))):
            grid.addWidget(QLabel(text), 0, column)
            grid.addWidget(widget, 1, column)
        grid.addWidget(apply, 1, 3)
        toggles = [(f"Cue deck {n}", lambda on, i=i: engine.cue.__setitem__(i, on)) for i, n in enumerate("AB")]
        toggles.append(("Mic in monitor", lambda on: setattr(engine.mic, "monitor", on)))
        for column, (text, slot) in enumerate(toggles):
            box = QPushButton(text)
            box.setCheckable(True)
            box.setStyleSheet("QPushButton:checked { background:#1f7a4a; border:2px solid #7dffb0; }")
            box.toggled.connect(slot)
            grid.addWidget(box, 2, column)
        grid.addWidget(test, 2, 3)
        grid.addWidget(QLabel("Monitor volume"), 3, 0)
        grid.addWidget(self.volume, 3, 1)
        grid.addWidget(self.status, 3, 2, 1, 2)
        self.set_volume(self.volume.value())
        self.configure()
        timer = QTimer(self)
        timer.timeout.connect(lambda: self.status.setText(self.engine.monitor_status))
        timer.start(500)

    def fill_channels(self):
        self.channel.clear()
        count = self.device.currentData() or 0
        for c in range(count):
            side = {0: " (left)", 1: " (right)"}.get(c, "")
            self.channel.addItem(f"Channel {c + 1}{side}", [c])
        for c in range(0, count - 1, 2):
            self.channel.addItem(f"Channels {c + 1} + {c + 2}", [c, c + 1])

    def set_volume(self, value):
        self.engine.monitor_volume = value / 100

    def configure(self):
        self.engine.main_mode = self.mode.currentData()
        name = self.device.currentText() if self.device.currentData() else None
        channels = tuple(self.channel.currentData() or ())
        self.engine.monitor = (name, channels) if name and channels else None

    def apply(self):
        self.configure()
        try:
            self.engine.restart()
        except Exception as error:
            logging.exception("Applying routing failed")
            self.engine.monitor_status = f"Could not restart audio: {error}"
        data = {"mode": self.engine.main_mode, "device": self.device.currentText(),
                "channels": self.channel.currentData(), "volume": self.volume.value()}
        try:
            temp = CONFIG.with_suffix(".tmp")
            temp.write_text(json.dumps(data), encoding="utf-8")
            os.replace(temp, CONFIG)
        except OSError as error:
            logging.exception("Could not save routing")
            self.engine.monitor_status = f"Routing not saved: {error}"
