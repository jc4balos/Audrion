import copy
import textwrap

from pathlib import Path

from PySide6.QtCore import QMimeData, QEvent, Qt, QTimer
from PySide6.QtGui import QDrag, QCursor
from PySide6.QtWidgets import (QApplication, QComboBox, QSpinBox, QSizePolicy, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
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
from ui.pager import Pager


MACRO_MIME = "application/x-audrion-macro"


class ActionsPanel(QWidget):
    def __init__(self, store, engine, decks, music, emergency):
        super().__init__()
        self.setAcceptDrops(True)
        self.store, self.engine, self.decks = store, engine, decks
        self.music, self.emergency = music, emergency
        self.macros = store.get("macro", "all") or copy.deepcopy(TEMPLATES)
        box = QVBoxLayout(self)
        self.status = QLabel("Click to run. Turn on Edit buttons to change one.")
        self.status.setWordWrap(True)
        self.runner = Runner(self.execute, self.status.setText)
        self.editing = QCheckBox()
        onoff(self.editing, "Edit mode ON", "Edit mode OFF")
        self.editing.setToolTip("When on, clicking a button opens its editor")
        self.size = (store.get("macro_grid", "size") or [4])[0]
        self.blanks = []
        self.count = (store.get("macro_grid", "count") or [16])[0]
        self.press = None
        self.pager = Pager(self.layout_page)
        self.size_box = QComboBox()
        for n in (3, 4, 5, 6):
            self.size_box.addItem(f"{n} × {n} buttons", n)
        self.size_box.setCurrentIndex(max(self.size_box.findData(self.size), 0))
        self.size_box.currentIndexChanged.connect(self.change_grid)
        self.count_box = QSpinBox()
        self.count_box.setRange(1, 144)
        self.count_box.setPrefix("Buttons: ")
        self.count_box.setKeyboardTracking(False)
        self.count_box.setValue(self.count)
        self.count_box.valueChanged.connect(self.change_count)
        bar = QHBoxLayout()
        bar.addWidget(self.count_box, 1)
        bar.addWidget(self.size_box, 1)
        bar.addWidget(self.editing, 2)
        box.addLayout(bar)
        self.grid = QGridLayout()
        box.addLayout(self.grid, 1)              # buttons take the spare height
        box.addWidget(self.pager)
        box.addWidget(self.status)
        row = QGridLayout()
        row.addWidget(push("New button", self.new), 0, 0)
        row.addWidget(push("Cancel all macros", self.runner.cancel_all), 0, 1)
        row.addWidget(push("Restore music volume", lambda: engine.set_duck(1.0, 1)), 1, 0, 1, 2)
        box.addLayout(row)
        self.buttons = []
        self.build()
        timer = QTimer(self)
        timer.timeout.connect(self.tick)
        timer.start(50)

    def build(self):
        for b in self.buttons + self.blanks:
            self.grid.removeWidget(b)
            b.hide()
            b.deleteLater()
        self.buttons, self.blanks = [], []
        self.assign_slots()
        for i, m in enumerate(self.macros):
            b = push("", lambda i=i: self.edit(i) if self.editing.isChecked() else self.run(i))
            b.setStyleSheet(f"background:{m['color']}; color:white;")
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.setAcceptDrops(True)
            b.installEventFilter(self)
            b.customContextMenuRequested.connect(lambda _, i=i: self.menu(i))
            self.place(b, i)
            self.buttons.append(b)
        used = {m["slot"] for m in self.macros}
        for slot in range(self.total()):
            if slot not in used:
                b = push(f"+ {slot + 1}", lambda slot=slot: self.new(slot))
                b.setProperty("slot", slot)
                b.setToolTip("Empty: click to make a button here, or drag one onto it")
                b.setStyleSheet("QPushButton { background:transparent; color:#929bae; border:1px dashed #343c50; border-radius:10px; }")
                b.setAcceptDrops(True)
                b.installEventFilter(self)
                self.blanks.append(b)
        self.layout_page()
        self.tick()

    def assign_slots(self):
        """Every macro has its own slot; older saves without one are filled in order."""
        used = set()
        for m in self.macros:
            slot = m.get("slot")
            if not isinstance(slot, int) or slot < 0 or slot in used:
                slot = next(n for n in range(len(self.macros) + len(used) + 1)
                            if n not in used and all(o.get("slot") != n for o in self.macros))
            m["slot"] = slot
            used.add(slot)
        self.macros.sort(key=lambda m: m["slot"])

    def total(self):
        return max([self.count] + [m["slot"] + 1 for m in self.macros])     # never hide a macro

    def free_slot(self):
        used = {m["slot"] for m in self.macros}
        return next(n for n in range(len(used) + 1) if n not in used)

    def layout_page(self):
        per = self.size * self.size
        self.pager.set_pages(-(-self.total() // per))
        cells = [(m["slot"], b) for m, b in zip(self.macros, self.buttons)]
        cells += [(b.property("slot"), b) for b in self.blanks]
        for slot, b in cells:
            self.grid.removeWidget(b)
            b.hide()
            if slot // per == self.pager.page:
                self.place(b, slot % per)
                b.show()
        for n in range(6):
            self.grid.setRowStretch(n, 1 if n < self.size else 0)
            self.grid.setColumnStretch(n, 1 if n < self.size else 0)

    def change_count(self, count):
        self.count = count
        self.store.put("macro_grid", "count", [count])
        self.build()

    def move(self, i, slot):
        """Move macro i to a slot, swapping with whatever is there."""
        other = next((m for m in self.macros if m["slot"] == slot), None)
        if other is not None:
            other["slot"] = self.macros[i]["slot"]
        self.macros[i]["slot"] = slot
        self.runner.cancel_all()
        self.save()

    def place(self, b, i):
        b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        b.setMinimumSize(40, 34)
        self.grid.addWidget(b, i // self.size, i % self.size)

    def change_grid(self):
        self.size = self.size_box.currentData()
        self.store.put("macro_grid", "size", [self.size])
        self.pager.go(0)
        self.build()

    def eventFilter(self, obj, event):
        kind = event.type()
        if obj in self.buttons and kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self.press = event.position().toPoint()
        if obj in self.buttons and kind == QEvent.MouseMove and self.press is not None \
                and event.buttons() & Qt.LeftButton \
                and (event.position().toPoint() - self.press).manhattanLength() > max(
                    QApplication.startDragDistance(), 20):
            data = QMimeData()
            data.setData(MACRO_MIME, str(self.buttons.index(obj)).encode())
            drag = QDrag(self)
            drag.setMimeData(data)
            drag.setPixmap(obj.grab())
            obj.setDown(False)                      # a drag must not also run the macro
            self.press = None
            drag.exec(Qt.MoveAction)
            return True
        if kind in (QEvent.DragEnter, QEvent.Drop) and (obj in self.buttons or obj in self.blanks):
            data, i = event.mimeData(), self.buttons.index(obj) if obj in self.buttons else None
            slot = self.macros[i]["slot"] if i is not None else obj.property("slot")
            if data.hasFormat(MACRO_MIME):
                event.acceptProposedAction()
                if kind == QEvent.Drop:
                    source = int(bytes(data.data(MACRO_MIME)))
                    QTimer.singleShot(0, lambda: self.move(source, slot))
                return True
            if data.hasUrls():
                event.acceptProposedAction()
                if kind == QEvent.Drop:
                    path = data.urls()[0].toLocalFile()
                    QTimer.singleShot(0, lambda: self.drop_file(i, path, slot))
                return True
        return super().eventFilter(obj, event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):              # dropped beside the buttons: make a new one
        path = event.mimeData().urls()[0].toLocalFile()
        QTimer.singleShot(0, lambda: self.drop_file(None, path))

    def drop_file(self, index, path, slot=None):
        if Path(path).suffix.lower() not in (".mp3", ".wav", ".flac", ".ogg"):
            return
        menu = QMenu(self)
        choices = {menu.addAction(f"Play on deck {d}"): d for d in "AB"}
        deck = choices.get(menu.exec(QCursor.pos()))
        if deck is None:
            return
        if index is None:
            name, n = Path(path).stem[:24], 2
            while any(m["name"] == name for m in self.macros):
                name, n = f"{Path(path).stem[:20]} {n}", n + 1
            self.macros.append(dict(name=name, color="#2f5d8a", steps=[],
                                    confirm=False, enabled=True,
                                    slot=self.free_slot() if slot is None else slot))
            index = len(self.macros) - 1
        steps = self.macros[index]["steps"]
        found = next((s for s in steps if s["action"] == "load_play"), None)
        if found is None:
            found = step("load_play", deck)
            steps.append(found)
        found.update(target=deck, file=self.store.relative(path), start=0.0, end=0.0, loop=False)
        self.save()

    def tick(self):
        self.runner.tick()
        for m, b in zip(self.macros, self.buttons):
            running = m["name"] in self.runner.runs
            name = textwrap.fill(m["name"], max(b.width() // 8, 8), break_long_words=False)   # wrap in narrow cells
            b.setText(name.replace("&", "&&") + ("\nRunning" if running else ""))
            b.setEnabled(m["enabled"] or running or self.editing.isChecked())
            look = f"QPushButton {{ background:{m['color']}; color:white; border-radius:10px;{' border:4px solid #3ddc84;' if running else ''} }}" \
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
            if not 0 <= i < 144:
                raise ValueError("pad number must be 1 to 144")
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
            new["slot"] = (macro or self.macros[i])["slot"]
            self.macros[i:i + 1] = [new]
            self.save()

    def new(self, slot=None):
        blank = dict(name="New button", color="#2d3240", steps=[step("stop", "Both")],
                     confirm=False, enabled=True,
                     slot=self.free_slot() if slot is None else slot)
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
            m.append({**copy.deepcopy(m[i]), "name": f"{m[i]['name']} copy {len(m)}", "slot": self.free_slot()})
        elif pick == "Delete":
            if QMessageBox.question(self, "Delete", f"Delete “{m[i]['name']}”?") != QMessageBox.Yes:
                return
            del m[i]
        else:
            return self.move(i, max(m[i]["slot"] + (-1 if pick == "Move earlier" else 1), 0))
        self.save()
