import logging
import threading
from time import monotonic
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFileDialog, QGridLayout,
    QGroupBox, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QProgressBar,
    QPushButton, QScrollArea, QSlider, QSplitter, QVBoxLayout, QWidget)

from audio.engine import SR
from audio.loader import decode
from ui.sampler_widget import SamplerPanel
from ui.music_widget import MusicPanel
from library.store import Store
from ui.actions_widget import ActionsPanel
from ui.midi_widget import MidiPanel
from ui.responsive import Responsive
from ui.library_dock import attach
from ui.profiles_widget import ProfilePanel
from ui.monitor import MonitorPanel
from ui.mic_fx import ChainWidget
from ui.preview import pick
from ui.cues import STYLE as CUE_STYLE, mark, onoff, state as lamp
from ui.extras import MicPanel, Waveform, add_transition, deck_tabs

STYLE = """
QWidget { background:#1b1e26; color:#e8eaf0; font-size:14px; }
QPushButton { background:#2d3240; border:1px solid #454c60; border-radius:4px; min-height:40px; padding:0 10px; }
QPushButton:hover { border-color:#7fb4ff; }
QPushButton:checked, QPushButton#emergency:checked { background:#d92d3a; color:white; }
QGroupBox { border:1px solid #454c60; margin-top:18px; padding-top:8px; }
QProgressBar { background:#101218; border:0; max-height:10px; }
QProgressBar::chunk { background:#46d17f; }
"""


def clock(frames):
    m, s = divmod(int(frames / SR), 60)
    return f"{m:02}:{s:02}"


def button(text, slot, tip=""):
    b = QPushButton(text)
    b.clicked.connect(lambda _=False: slot())
    b.setToolTip(tip)
    return b


def slider(value, slot, orientation=Qt.Horizontal):
    s = QSlider(orientation)
    s.setRange(0, 100)
    s.setValue(value)
    s.valueChanged.connect(lambda v: slot(v / 100))
    return s


def meter():
    m = QProgressBar()
    m.setRange(0, 100)
    m.setTextVisible(False)
    return m


class DeckPanel(QGroupBox):
    loaded = Signal(int, object, str, str)  # request id, data, title, error

    def __init__(self, engine, index):
        super().__init__(f"Deck {'AB'[index]}")
        self.engine, self.deck, self.request = engine, engine.decks[index], 0
        self.loading, self.autoplay = False, False
        self.title_letter = 'AB'[index]
        self.setAcceptDrops(True)
        self.loaded.connect(self.on_loaded)
        box = QVBoxLayout(self)
        self.title, self.status, self.time = QLabel(), QLabel(), QLabel()
        self.title.setStyleSheet("font-size:15px; font-weight:bold;")
        self.wave = Waveform(engine, self.deck)
        self.wave.setMinimumHeight(40)
        box.addWidget(self.title)
        box.addWidget(self.wave, 1)              # the waveform takes any spare height
        info = QHBoxLayout()
        info.addWidget(self.status)
        info.addStretch()
        info.addWidget(self.time)
        box.addLayout(info)
        post = lambda fn: lambda: engine.post(fn)
        row = QHBoxLayout()
        row.addWidget(button("Load", self.browse))
        self.transport = {}
        for name in ("play", "pause", "stop", "restart"):
            self.transport[name] = button(name.title(), post(getattr(self.deck, name)))
            row.addWidget(self.transport[name], 2 if name == "play" else 1)
        box.addLayout(row)
        opts = QHBoxLayout()
        self.seconds = QComboBox()
        self.seconds.addItems(["1", "3", "5", "10", "15"])
        self.seconds.setEditable(True)   # custom duration
        self.seconds.setCurrentText("3")
        self.shape = QComboBox()
        self.shape.addItem("Equal power", "power")
        self.shape.addItem("Linear", "linear")
        for w in (QLabel("Fade seconds"), self.seconds, self.shape):
            opts.addWidget(w)
        fades = QGridLayout()
        for i, (name, then) in enumerate([("Fade in and play", "in"), ("Fade out", None),
                                          ("Fade out and pause", "pause"),
                                          ("Fade out and stop", "stop")]):
            fades.addWidget(button(name, lambda t=then: self.fade(t)), i // 2, i % 2)
        box.addWidget(deck_tabs(self, index, opts, fades))

    def fade(self, then):
        try:
            seconds = min(max(float(self.seconds.currentText()), 0.1), 600)
        except ValueError:
            QMessageBox.warning(self, "Fade", "Enter the fade time in seconds, such as 4.")
            return
        curve = self.shape.currentData()
        if then == "in":
            self.engine.post(self.deck.fade_in, seconds, curve)
        else:
            self.engine.post(self.deck.fade_out, seconds, curve, then)

    def browse(self):
        path = pick(self, self.engine, "Load track")
        if path:
            self.load(path)

    def load(self, path, autoplay=False, region=None):
        if self.deck.state == "playing":
            QMessageBox.information(self, "Deck is playing", "Stop or pause this deck first.")
            return False
        self.loading, self.autoplay, self.region = True, autoplay, region
        self.request += 1
        request = self.request
        self.title.setText(f"Loading {Path(path).name}…")

        def work():
            try:
                self.loaded.emit(request, decode(path, SR), Path(path).stem, "")
            except Exception as error:
                logging.exception("Could not load %s", path)
                self.loaded.emit(request, None, "", f"Could not load {Path(path).name}: {error}")
        threading.Thread(target=work, daemon=True).start()
        return True

    def on_loaded(self, request, data, title, error):
        if request != self.request:
            return
        self.loading = False
        if error:
            QMessageBox.warning(self, "Load failed", error)
        elif self.deck.state != "playing":
            self.engine.post(self.deck.load, data, title)
            if self.region:
                self.engine.post(self.deck.set_region, *self.region)
            if self.autoplay:
                if type(self.autoplay) is float:
                    self.engine.post(self.deck.fade_in, self.autoplay, "power")
                else:
                    self.engine.post(self.deck.play)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.load(event.mimeData().urls()[0].toLocalFile())

    def refresh(self):
        d = self.deck
        total = len(d.data) if d.data is not None else 0
        self.title.setText(d.title) if not self.title.text().startswith("Loading") or total else None
        fade = d.fade_progress()
        self.status.setText(d.state.title() + (f", fading {fade:.0%}" if fade is not None else
                            ", faded to silence" if d.state == "playing" and d.gain == 0 else ""))
        self.time.setText(f"{clock(d.pos)} / {clock(total)}   remaining {clock(total - d.pos)}")
        self.wave.update()
        for name, state in (("play", "playing"), ("pause", "paused"), ("stop", "stopped")):
            mark(self.transport[name], d.state == state)
        n = "AB".index(self.title_letter)
        for i, mark_at in enumerate(d.hot):
            mark(self.findChild(QPushButton, f"hot:{n}:{i}"), mark_at is not None)
        loop = self.findChild(QPushButton, f"loop:{n}")
        if loop is not None:
            loop.setText("Loop: ON" if d.looping else "Loop: OFF")
            lamp(loop, d.looping)


class MainWindow(QMainWindow):
    def __init__(self, engine):
        super().__init__()
        self.engine = engine
        self.setWindowTitle("Audrion")
        self.setStyleSheet(STYLE + CUE_STYLE)
        root = QWidget()
        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(root)
        self.setCentralWidget(scroll)
        page = QVBoxLayout(root)

        top = QHBoxLayout()
        self.device = QComboBox()
        self.buffer = QComboBox()
        for size in (256, 512, 1024, 2048):
            self.buffer.addItem(f"{size} samples", size)
        self.buffer.setCurrentIndex(2)
        self.buffer.setToolTip("Smaller responds faster. Larger is less likely to drop out.")
        self.info = QLabel()
        for w in (self.device, self.buffer, button("Connect audio", self.connect_audio), self.info):
            top.addWidget(w)
        monitor = MonitorPanel(engine)
        toggle = QPushButton("Audio settings")
        toggle.setCheckable(True)
        toggle.setChecked(True)
        toggle.setStyleSheet("QPushButton:checked { background:#2d3240; border-color:#7fb4ff; }")
        toggle.toggled.connect(monitor.setVisible)
        top.addWidget(toggle)
        self.audio_toggle, self.size_class = toggle, None
        settings = QVBoxLayout()
        settings.addLayout(top)
        settings.addWidget(monitor)
        page.addLayout(settings)

        middle = QHBoxLayout()
        self.decks = [DeckPanel(engine, 0), DeckPanel(engine, 1)]
        mixer = QGroupBox("Mixer")
        grid = QGridLayout(mixer)
        self.meters = [meter(), meter(), meter()]
        for i, name in enumerate(("Deck A", "Deck B", "Master")):
            grid.addWidget(QLabel(name), 0, i, Qt.AlignHCenter)
            grid.setColumnStretch(i, 1)
            setter = ((lambda v: setattr(engine, "master", v)) if i == 2
                      else (lambda v, i=i: engine.volumes.__setitem__(i, v)))
            fader = slider(80, setter, Qt.Vertical)
            fader.setMinimumHeight(50)
            fader.setObjectName(("vol0", "vol1", "master")[i])
            grid.addWidget(fader, 1, i, Qt.AlignHCenter)
            grid.addWidget(self.meters[i], 2, i)
            if i < 2:
                mute = QPushButton("Mute")
                mute.setCheckable(True)
                onoff(mute, "MUTED", "Sound ON", green_when_on=False)
                mute.toggled.connect(lambda on, i=i: engine.mutes.__setitem__(i, on))
                grid.addWidget(mute, 3, i)
        grid.addWidget(QLabel("A  ◀  crossfader  ▶  B"), 4, 0, 1, 3, Qt.AlignHCenter)
        grid.setRowStretch(1, 1)
        cross = slider(50, lambda v: setattr(engine, "crossfade", v))
        cross.setObjectName("xfade")
        grid.addWidget(cross, 5, 0, 1, 3)
        curve = QComboBox()
        curve.addItems(["power", "linear"])
        curve.currentTextChanged.connect(lambda v: setattr(engine, "curve", v))
        grid.addWidget(curve, 6, 0)
        add_transition(engine, cross, grid)
        for w, stretch in ((self.decks[0], 3), (mixer, 2), (self.decks[1], 3)):
            middle.addWidget(w, stretch)
        page.addLayout(middle)
        lower = QSplitter()
        sampler = SamplerPanel(engine)
        self.sampler = sampler
        sampler.setObjectName("sampler")
        lower.addWidget(sampler)
        store = Store()
        music = MusicPanel(store, engine, self.decks)
        lower.addWidget(music)
        page.addWidget(lower, 1)
        if store.recovered:
            QMessageBox.warning(self, "Library", "console.db was unreadable and was kept as console.db.bad.")

        bottom = QHBoxLayout()
        bottom.addWidget(button("Stop all", self.stop_all))
        emergency = QPushButton("Emergency mute")
        emergency.setObjectName("emergency")
        emergency.setCheckable(True)
        emergency.toggled.connect(lambda on: (
            setattr(engine, "emergency", on),
            emergency.setText("MUTED. Click to restore" if on else "Emergency mute")))
        bottom.addWidget(emergency)
        page.addLayout(bottom)
        self.actions = ActionsPanel(store, engine, self.decks, music, emergency)
        music.insertTab(0, self.actions, "Actions")
        music.setCurrentIndex(0)
        music.addTab(MicPanel(engine), "Mic")
        music.addTab(ChainWidget(engine, "master"), "Master FX")
        self.midi = MidiPanel(store, self)
        music.addTab(self.midi, "MIDI")
        self.midi.attach_all()
        self.profiles = ProfilePanel(store, self)
        music.addTab(self.profiles, "Profiles")
        emergency.toggled.connect(lambda on: on and self.actions.runner.cancel_all())

        try:
            for index, name in engine.devices():
                self.device.addItem(name, index)
        except Exception:
            logging.exception("Listing audio devices failed")
        self.responsive = Responsive(self, settings, mixer, lower, bottom)
        self.library_dock = attach(self, music, bottom)
        self.connect_audio(use_default=True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(50)

    def stop_all(self):
        self.actions.runner.cancel_all()
        for panel in self.decks:
            panel.autoplay = False   # a track still loading must not start
        self.engine.stop_all()

    def recover(self):
        if not getattr(self, "wanted", None) or monotonic() < self.retry:
            return
        self.retry = monotonic() + 3
        if self.engine.stream is not None:     # first notice: nothing may resume by itself
            self.stop_all()
            for deck in self.engine.decks:
                self.engine.post(deck.pause)
        try:
            import sounddevice as sd
            for box in self.findChildren(MicPanel):
                box.enable.setChecked(False)
            self.engine.stop()
            sd._terminate()                    # rescan hardware
            sd._initialize()
            found = {name: i for i, name in self.engine.devices()}
            if self.wanted in found:
                self.engine.start(found[self.wanted], self.buffer.currentData())
                self.device.clear()
                for name, i in found.items():
                    self.device.addItem(name, i)
                self.device.setCurrentText(self.wanted)
        except Exception:
            logging.exception("Reconnect failed")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "responsive"):
            # fold side panels when the size class changes, so the user's own choice otherwise stays
            size = (event.size().width() >= 1300, event.size().height() >= 900)
            if size != self.size_class:
                self.size_class = size
                self.library_dock.toggle.setChecked(size[0])
                self.audio_toggle.setChecked(size[1])
            dock = getattr(self, "library_dock", None)
            used = dock.width() if dock is not None and not dock.isHidden() else 0
            self.responsive.apply(event.size().width() - used, event.size().height())

    def closeEvent(self, event):
        playing = any(d.state == "playing" for d in self.engine.decks)
        if playing and QMessageBox.question(self, "Exit", "Audio is playing. Exit?") != QMessageBox.Yes:
            return event.ignore()
        self.profiles.safely(self.profiles.autosave)
        event.accept()

    def connect_audio(self, use_default=False):
        try:
            self.engine.start(None if use_default else self.device.currentData(),
                              self.buffer.currentData())
            self.wanted, self.retry = None, 0
            if use_default:
                import sounddevice as sd
                self.device.setCurrentIndex(self.device.findData(sd.default.device[1]))
            self.wanted = self.device.currentText()
        except Exception as error:
            logging.exception("Audio start failed")
            QMessageBox.warning(self, "Audio output",
                                f"Could not open the output. Choose another device.\n\n{error}")

    def refresh(self):
        for panel in self.decks:
            panel.refresh()
        self.responsive.summary.setText("     ".join(
            f"Deck {n}: {d.state}, {max(len(d.data) - d.pos, 0) / 48000:.0f} s left" if d.data is not None
            else f"Deck {n}: empty" for n, d in zip("AB", self.engine.decks)))
        for bar, peak in zip(self.meters, self.engine.peaks):
            bar.setValue(int(min(peak, 1) * 100))
        stream = self.engine.stream
        lost = stream is None or not stream.active or monotonic() - self.engine.last_callback > 2
        if lost:
            self.info.setText("Audio disconnected. Reconnecting to the same device…")
            self.recover()
        else:
            self.info.setText("Clipping: lower the volume" if self.engine.clipped else "Audio ready")
