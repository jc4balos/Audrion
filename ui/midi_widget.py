import json
import logging
from pathlib import Path
from queue import SimpleQueue

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDial, QFileDialog, QLabel, QMenu, QPushButton, QSlider, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget)

from midi.mapping import pressed, read

SLIDERS = {"vol0": "Deck A volume", "vol1": "Deck B volume", "master": "Master volume",
           "xfade": "Crossfader", "samplevol": "Sampler volume"}


class MidiPanel(QWidget):
    def __init__(self, store, window):
        super().__init__()
        self.store, self.app = store, window
        self.map = store.get("midi", "all") or {}
        self.queue, self.ins, self.outs, self.down, self.lit = SimpleQueue(), {}, {}, {}, {}
        self.learning, self.ticks, self.error = None, 0, ""
        box = QVBoxLayout(self)
        self.devices, self.status = QLabel(), QLabel("Choose a control, click Learn, then press or move it.")
        self.control, self.list = QComboBox(), QTreeWidget()
        self.list.setHeaderLabels(["Control", "Device", "Input"])
        self.list.setRootIsDecorated(False)
        self.list.setColumnWidth(0, 170)
        self.controls = dict(SLIDERS)
        for i, d in enumerate("AB"):
            for verb in ("play", "pause", "stop"):
                self.controls[f"{verb}{i}"] = f"Deck {d} {verb}"
        for i, d in enumerate("AB"):
            self.controls.update({f"hot:{i}:{n}": f"Deck {d} hot cue {n + 1}" for n in range(4)})
            self.controls.update({f"eq:{i}:{n}": f"Deck {d} EQ {t}" for n, t in enumerate(("bass", "mid", "treble"))})
            self.controls[f"loop:{i}"] = f"Deck {d} loop on/off"
        self.controls.update(stopall="Stop all", emergency="Emergency mute", cue="Next event cue")
        self.controls.update({f"pad:{i}": f"Sound pad {i + 1}" for i in range(144)})
        for w in (self.devices, self.control):
            box.addWidget(w)
        for text, slot in (("Learn", self.learn), ("Cancel learning", self.cancel), ("Delete selected mapping", self.delete),
                           ("Export mappings", self.export), ("Import mappings", self.load)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, f=slot: f())
            box.addWidget(b)
        box.addWidget(self.list)
        box.addWidget(self.status)
        self.fill()
        timer = QTimer(self)
        timer.timeout.connect(self.tick)
        timer.start(20)

    def label(self, control):
        return self.controls.get(control, control.replace("macro:", "Button: "))

    def fill(self):
        current = self.control.currentData()
        self.control.clear()
        for key, text in self.controls.items():
            self.control.addItem(text, key)
        for m in self.app.actions.macros:
            self.control.addItem(f"Button: {m['name']}", f"macro:{m['name']}")
        self.control.setCurrentIndex(max(self.control.findData(current), 0))
        self.list.clear()
        for key, control in self.map.items():
            port, kind, channel, number = key.rsplit("|", 3)
            self.list.addTopLevelItem(QTreeWidgetItem(
                [self.label(control), port, f"{kind.upper()} {number}, ch {int(channel) + 1}"]))

    def showEvent(self, event):
        self.fill()

    def learn(self):
        self.learning = self.control.currentData()
        self.status.setText(f"Waiting: press or move the control for {self.label(self.learning)}.")

    def cancel(self):
        self.learning = None
        self.status.setText("Learning cancelled.")

    def learn_for(self, control):
        self.fill()
        self.control.setCurrentIndex(self.control.findData(control))
        self.learning = control
        self.status.setText(f"Waiting: press or move a control for {self.label(control)}.")
        self.app.actions.music.setCurrentWidget(self)

    def unmap(self, control):
        self.map = {k: v for k, v in self.map.items() if v != control}
        self.save()

    def rename(self, old, new):
        self.map = {k: new if v == old else v for k, v in self.map.items()}
        self.save()

    def menu(self, control, point):
        menu = QMenu(self)
        learn = menu.addAction("MIDI Learn")
        remove = menu.addAction("Remove MIDI mapping")
        remove.setEnabled(control in self.map.values())
        chosen = menu.exec(point)
        if chosen == learn:
            self.learn_for(control)
        elif chosen == remove:
            self.unmap(control)

    def attach(self, widget, control):
        widget.setContextMenuPolicy(Qt.CustomContextMenu)
        widget.customContextMenuRequested.connect(
            lambda p: self.menu(control, widget.mapToGlobal(p)))

    def attach_all(self):
        for dial in self.app.findChildren(QDial):
            self.attach(dial, dial.objectName())
        for name in SLIDERS:
            self.attach(self.app.findChild(QSlider, name), name)
        texts = {"Stop all": "stopall", "Go": "cue"}
        for b in self.app.findChildren(QPushButton):
            if b.objectName().startswith(("hot:", "loop:")):
                self.attach(b, b.objectName())
            elif b.objectName() == "emergency":
                self.attach(b, "emergency")
            elif b.text() in texts:
                self.attach(b, texts[b.text()])
        for i, panel in enumerate(self.app.decks):
            for b in panel.findChildren(QPushButton):
                if b.text() in ("Play", "Pause", "Stop"):
                    self.attach(b, f"{b.text().lower()}{i}")

    def save(self):
        self.store.put("midi", "all", self.map)
        self.fill()

    def delete(self):
        row = self.list.indexOfTopLevelItem(self.list.currentItem()) if self.list.currentItem() else -1
        if row >= 0:
            del self.map[list(self.map)[row]]
            self.save()

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export", "midi.json", "JSON (*.json)")
        if path:
            try:
                Path(path).write_text(json.dumps(self.map, indent=1), encoding="utf-8")
            except OSError as error:
                self.status.setText(f"Export failed: {error}")

    def load(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import", "", "JSON (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if not all(k.count("|") >= 3 and isinstance(v, str) for k, v in data.items()):
                raise ValueError("not a mapping file")
        except Exception as error:
            return self.status.setText(f"Import failed: {error}")
        self.map = data
        self.save()

    def scan(self):
        try:
            import mido
            for ports, names, opener in (
                    (self.ins, mido.get_input_names(), lambda n: mido.open_input(
                        n, callback=lambda msg, n=n: self.queue.put((n, msg)))),
                    (self.outs, mido.get_output_names(), mido.open_output)):
                for name in set(ports) - set(names):
                    ports.pop(name).close()
                    self.lit.clear()
                for name in set(names) - set(ports):
                    try:
                        ports[name] = opener(name)
                    except Exception:
                        logging.debug("MIDI port busy: %s", name)
            self.devices.setText("Connected: " + (", ".join(self.ins) or "no MIDI controller"))
        except Exception as error:
            if str(error) != self.error:
                logging.exception("MIDI unavailable")
            self.error = str(error)
            self.devices.setText(f"MIDI unavailable: {error}")

    def tick(self):
        if self.ticks % 100 == 0:
            self.scan()
        self.ticks += 1
        while not self.queue.empty():
            found = read(*self.queue.get())
            if found:
                self.handle(*found)
        if self.ticks % 5 == 0:
            self.leds()

    def handle(self, key, value):
        down = pressed(key, value)
        if self.learning:
            if value == 0:
                return
            old = self.map.get(key)
            self.map[key] = self.learning
            self.status.setText(f"Mapped {self.label(self.learning)}." +
                                (f" It replaced {self.label(old)}." if old else ""))
            self.learning, self.down[key] = None, down
            return self.save()
        control = self.map.get(key)
        if control in SLIDERS:
            return self.app.findChild(QSlider, control).setValue(round(value * 100 / 127))
        if control and control.startswith("eq:"):
            level = 100 if value in (63, 64) else round(value * 200 / 127)
            return self.app.findChild(QDial, control).setValue(level)
        if not control or down == self.down.get(key, False):
            return
        self.down[key] = down
        app = self.app
        if control.startswith("pad:"):
            i, sampler = int(control[4:]), app.sampler
            if down and sampler.audio[i] is None:
                return self.status.setText(f"Pad {i + 1} has no sound ready.")
            return sampler.trigger(i) if down else sampler.release(i)
        if not down:
            return
        if control.startswith("macro:"):
            for i, m in enumerate(app.actions.macros):
                if m["name"] == control[6:] and m["enabled"]:
                    return app.actions.run(i)
        elif control == "stopall":
            app.stop_all()
        elif control == "emergency":
            app.actions.emergency.toggle()
        elif control == "cue":
            app.actions.music.go()
        elif control.startswith(("hot:", "loop:")):
            kind, d, *n = control.split(":")
            deck = app.engine.decks[int(d)]
            app.engine.post(deck.hot_cue if kind == "hot" else deck.toggle_loop, *map(int, n))
        else:
            deck = app.engine.decks[int(control[-1])]
            app.engine.post(getattr(deck, control[:-1]))

    def leds(self):
        for key, control in self.map.items():
            port, kind, channel, number = key.rsplit("|", 3)
            if kind != "note":
                continue
            if control.startswith("pad:"):
                on = int(control[4:]) in self.app.engine.sampler.progress
            elif control.startswith("play"):
                on = self.app.engine.decks[int(control[-1])].state == "playing"
            elif control.startswith("macro:"):
                on = control[6:] in self.app.actions.runner.runs
            else:
                on = control == "emergency" and self.app.engine.emergency
            for name, out in self.outs.items():
                if name.startswith(port) and self.lit.get((key, name)) != on:
                    try:
                        import mido
                        out.send(mido.Message("note_on", channel=int(channel), note=int(number),
                                              velocity=127 if on else 0))
                        self.lit[(key, name)] = on
                    except Exception:
                        logging.exception("LED update failed")
