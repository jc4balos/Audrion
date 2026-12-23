import copy

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from audio.engine import SR
from ui.macro_editor import Editor
from macros.engine import TEMPLATES, Runner, step, touched


def push(text, slot):
    b = QPushButton(text)
    b.clicked.connect(lambda _=False: slot())
    return b


from ui.cues import onoff


class ActionsPanel(QWidget):
    def __init__(self, store, engine, decks, music, emergency):
        super().__init__()
        self.store, self.engine, self.decks = store, engine, decks
        self.music, self.emergency = music, emergency
        self.macros = store.get("macro", "all") or copy.deepcopy(TEMPLATES)
        box = QVBoxLayout(self)
        self.status = QLabel("Click to run. Turn on Edit buttons to change one.")
        self.status.setWordWrap(True)
        self.runner = Runner(self.execute, self.status.setText)
        self.editing = QCheckBox()
        onoff(self.editing, "Edit mode ON (click opens the editor)", "Edit mode OFF")
        box.addWidget(self.editing)
        self.grid = QGridLayout()
        box.addLayout(self.grid)
        box.addStretch()
        box.addWidget(self.status)
        row = QHBoxLayout()
        for text, slot in (("New button", self.new), ("Cancel all macros", self.runner.cancel_all),
                           ("Restore music volume", lambda: engine.set_duck(1.0, 1))):
            row.addWidget(push(text, slot))
        box.addLayout(row)
        self.buttons = []
        self.build()
        timer = QTimer(self)
        timer.timeout.connect(self.tick)
        timer.start(50)

    def build(self):
        for b in self.buttons:
            self.grid.removeWidget(b)
            b.deleteLater()
        self.buttons = []
        for i, m in enumerate(self.macros):
            b = push("", lambda i=i: self.edit(i) if self.editing.isChecked() else self.run(i))
            b.setMinimumHeight(56)
            b.setStyleSheet(f"background:{m['color']}; color:white;")
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda _, i=i: self.menu(i))
            self.grid.addWidget(b, i // 3, i % 3)
            self.buttons.append(b)
        self.tick()

    def tick(self):
        self.runner.tick()
        for m, b in zip(self.macros, self.buttons):
            running = m["name"] in self.runner.runs
            b.setText(m["name"].replace("&", "&&") + ("\nRunning: click to cancel" if running else ""))
            b.setEnabled(m["enabled"] or running or self.editing.isChecked())
            look = f"QPushButton {{ background:{m['color']}; color:white;{' border:4px solid #7dffb0;' if running else ''} }}" \
                "QPushButton:pressed { border:4px solid white; }"
            if b.styleSheet() != look:
                b.setStyleSheet(look)
            b.setToolTip("Affects: " + (", ".join(sorted(touched(m["steps"]))) or "master"))

    def run(self, i):
        m = self.macros[i]
        if m["name"] in self.runner.runs:
            return self.runner.cancel(m["name"])
        is_emergency = any(s["action"] == "emergency" for s in m["steps"])
        if self.engine.emergency and not is_emergency:
            return self.status.setText("Emergency mute is on. Restore it before running macros.")
        if m["confirm"] and QMessageBox.question(self, "Run", f"Run “{m['name']}”?") != QMessageBox.Yes:
            return
        if is_emergency or not self.engine.emergency:
            self.runner.start(m["name"], m["steps"])

    def execute(self, s):
        action, target, seconds = s["action"], s["target"], s["seconds"]
        engine = self.engine
        if action == "wait":
            return None
        if action == "emergency":
            return self.emergency.setChecked(True)
        if action == "next_cue":
            return self.music.go()
        if action == "stop_samples":
            return engine.post(engine.sampler.stop_all)
        if action in ("duck", "unduck"):
            level = 1.0 if action == "unduck" else min(max(float(target or 30), 0), 100) / 100
            engine.set_duck(level, seconds)
            return seconds
        if action in ("pad", "stop_pad"):
            sampler = self.music.window().findChild(QWidget, "sampler")
            i = int(target) - 1
            if not 0 <= i < 36:
                raise ValueError("pad number must be 1 to 36")
            if action == "stop_pad":
                return engine.post(engine.sampler.stop, i)
            if sampler.audio[i] is None:
                raise ValueError(f"pad {i + 1} has no sound ready")
            sampler.trigger(i)
            return len(sampler.audio[i]) / SR
        if target not in ("A", "B", "Both"):
            raise ValueError("target must be A, B or Both")
        panels = self.decks if target == "Both" else [self.decks["AB".index(target)]]
        if action == "load_play":
            path = self.store.full(s["file"])
            if len(panels) != 1 or not s["file"] or not path.is_file():
                raise ValueError("choose one deck and an existing file")
            panel = panels[0]
            if panel.deck.state == "playing" or panel.loading:
                raise ValueError(f"Deck {target} is busy")
            region = (s.get("start", 0), s.get("end", 0), s.get("loop", False))
            panel.load(str(path), seconds or True, region)
            return lambda: not panel.loading
        for panel in panels:
            deck = panel.deck
            if action == "fade_in":
                engine.post(deck.fade_in, seconds, "power")
            elif action.startswith("fade_out"):
                then = action.removeprefix("fade_out").strip("_") or None
                engine.post(deck.fade_out, seconds, "power", then)
            else:
                engine.post(getattr(deck, action))
        return seconds if action.startswith("fade") else None

    # Editing
    def save(self):
        self.store.put("macro", "all", self.macros)
        self.build()

    def edit(self, i, macro=None):
        dialog = Editor(self, self.store, macro or self.macros[i],
                        self.music.window().findChild(QWidget, "sampler").pads)
        if dialog.exec():
            new = dialog.macro
            if any(m["name"] == new["name"] for j, m in enumerate(self.macros) if j != i):
                return QMessageBox.warning(self, "Name", "That name is already used.")
            self.runner.cancel_all()
            if i < len(self.macros):
                self.window().midi.rename(f"macro:{self.macros[i]['name']}", f"macro:{new['name']}")
            self.macros[i:i + 1] = [new]
            self.save()

    def new(self):
        blank = dict(name="New button", color="#2d3240", steps=[step("stop", "Both")],
                     confirm=False, enabled=True)
        self.edit(len(self.macros), blank)

    def menu(self, i):
        menu = QMenu(self)
        picks = {menu.addAction(t): t for t in ("Edit", "Duplicate", "Move earlier", "Move later", "Delete", "MIDI Learn")}
        pick = picks.get(menu.exec(self.cursor().pos()))
        if pick == "Edit":
            return self.edit(i)
        if not pick:
            return
        if pick == "MIDI Learn":
            return self.window().midi.learn_for(f"macro:{self.macros[i]['name']}")
        self.runner.cancel_all()
        m = self.macros
        if pick == "Duplicate":
            m.insert(i + 1, {**copy.deepcopy(m[i]), "name": f"{m[i]['name']} copy {len(m)}"})
        elif pick == "Delete":
            if QMessageBox.question(self, "Delete", f"Delete “{m[i]['name']}”?") != QMessageBox.Yes:
                return
            del m[i]
        else:
            j = min(max(i + (-1 if pick == "Move earlier" else 1), 0), len(m) - 1)
            m[i], m[j] = m[j], m[i]
        self.save()
