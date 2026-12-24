import logging
import threading
from pathlib import Path

import mutagen
from PySide6.QtCore import Qt, Signal, QMimeData, QUrl
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QHeaderView, QComboBox, QFileDialog, QGridLayout, QInputDialog, QLineEdit,
    QMessageBox, QPushButton, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from audio.engine import SR
from audio.loader import decode
from audio.sampler import PADS
from library.store import FORMATS

from ui.preview import pick

from ui.cues import onoff


def read_tags(path):
    title, artist, seconds = path.stem, "", 0.0
    try:
        info = mutagen.File(path, easy=True)
        seconds = info.info.length
        title = (info.get("title") or [title])[0]
        artist = (info.get("artist") or [""])[0]
    except Exception:
        logging.warning("No metadata for %s", path)
    return str(path), title, artist, seconds


def button(text, slot):
    b = QPushButton(text)
    b.clicked.connect(lambda _=False: slot())
    return b


def page(*widgets, buttons=(), columns=2):
    w = QWidget()
    box = QVBoxLayout(w)
    for item in widgets:
        box.addWidget(item)
    grid = QGridLayout()
    for i, (text, slot) in enumerate(buttons):
        grid.addWidget(button(text, slot), i // columns, i % columns)
    box.addLayout(grid)
    return w


class Table(QTreeWidget):
    def __init__(self, headers, reordered=None):
        super().__init__()
        self.reordered = reordered
        self.setHeaderLabels(headers)
        self.setRootIsDecorated(False)
        self.setColumnWidth(0, 220)
        if reordered:
            self.setDragDropMode(QTreeWidget.InternalMove)

    def drag_files(self, resolve):
        """Let rows be dragged out as files. Copy only, so nothing leaves the table."""
        self.resolve = resolve
        self.setDragEnabled(True)
        self.setDragDropMode(QTreeWidget.DragOnly)

    def mimeTypes(self):
        return ["text/uri-list"] if hasattr(self, "resolve") else super().mimeTypes()

    def mimeData(self, items):
        if not hasattr(self, "resolve"):
            return super().mimeData(items)
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(self.resolve(i.data(0, Qt.UserRole)))) for i in items])
        return data

    def startDrag(self, actions):
        super().startDrag(Qt.CopyAction if hasattr(self, "resolve") else actions)

    def dropEvent(self, event):
        super().dropEvent(event)
        if self.reordered:
            self.reordered([self.topLevelItem(i).data(0, Qt.UserRole)
                            for i in range(self.topLevelItemCount())])

    def add(self, values, data, missing=False):
        item = QTreeWidgetItem(values)
        item.setData(0, Qt.UserRole, data)
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled)
        if missing:
            item.setForeground(0, QBrush(QColor("#ff6b6b")))
        self.addTopLevelItem(item)

    def row(self):
        item = self.currentItem()
        return self.indexOfTopLevelItem(item) if item else -1


class MusicPanel(QTabWidget):
    imported = Signal(list)
    effect = Signal(object, str)

    def __init__(self, store, engine, decks):
        super().__init__()
        self.store, self.engine, self.decks = store, engine, decks
        self.played, self.effect_loading = set(), False
        self.setAcceptDrops(True)
        self.imported.connect(self.on_imported)
        self.effect.connect(self.on_effect)

        self.search = QLineEdit(placeholderText="Search title or artist")
        self.search.textChanged.connect(self.show_library)
        self.library = Table(["Title", "Artist", "Length"])
        self.library.drag_files(self.store.full)
        header = self.library.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.library.setColumnWidth(1, 80)
        self.library.setSortingEnabled(True)
        self.library.sortByColumn(0, Qt.AscendingOrder)
        self.library.itemDoubleClicked.connect(lambda *_: self.load_free(self.chosen()))
        self.addTab(page(self.search, self.library, buttons=(
            ("Import files", self.import_files), ("Import folder", self.import_folder),
            ("Remove from library", self.remove_track),
            ("Preview on monitor", self.preview_chosen), ("Stop preview", self.stop_preview),
            ("Load to A", lambda: self.load_deck(0)), ("Load to B", lambda: self.load_deck(1)),
            ("Add to queue", lambda: self.enqueue(False)), ("Play next", lambda: self.enqueue(True)),
            ("Add to playlist", lambda: self.add_to("playlist")),
            ("Add to cues", lambda: self.add_to("cues"))), columns=2), "Library")

        self.preview_request = 0
        auto = QPushButton(checkable=True)
        auto.setChecked(True)
        onoff(auto, "Click a track to preview: ON", "Click a track to preview: OFF")
        self.widget(0).layout().addWidget(auto)
        self.library.itemClicked.connect(
            lambda *_: self.preview_chosen() if auto.isChecked() and self.engine.monitor else None)
        self.combos, self.tables = {}, {}
        self.list_tab("playlist", "Playlists", (("Queue all", self.queue_all),))
        self.tables["queue"] = Table(["Track", "Status"], lambda items: self.save("queue", items))
        self.addTab(page(self.tables["queue"], buttons=(
            ("Load next", self.load_next), ("Skip", lambda: self.remove("queue", 0)),
            ("Remove", lambda: self.remove("queue")), ("Clear", self.clear_queue))), "Queue")
        self.list_tab("cues", "Event cues", (("Go", self.go), ("Music / effect", self.toggle_type)))
        for kind in ("playlist", "queue", "cues"):
            self.show_list(kind)
        self.show_library()

    def list_tab(self, kind, title, extra):
        combo = self.combos[kind] = QComboBox()
        combo.addItems(self.store.names(kind))
        combo.currentTextChanged.connect(lambda _: (self.played.clear(), self.show_list(kind)))
        table = self.tables[kind] = Table(["Name", "Type", "Status"],
                                          lambda items: self.save(kind, items))
        self.addTab(page(combo, table, buttons=extra + (
            ("Remove item", lambda: self.remove(kind)), ("New list", lambda: self.new(kind)),
            ("Rename list", lambda: self.rename(kind)), ("Delete list", lambda: self.delete(kind)))), title)

    # Lists
    def name(self, kind):
        return "" if kind == "queue" else self.combos[kind].currentText()

    def items(self, kind):
        return self.store.get(kind, self.name(kind))

    def save(self, kind, items, select=0):
        if kind == "queue" or self.name(kind):
            self.store.put(kind, self.name(kind), items)
            self.show_list(kind, select)

    def show_list(self, kind, select=0):
        table = self.tables[kind]
        table.clear()
        for item in self.items(kind):
            missing = not self.store.full(item["path"]).exists()
            status = "Missing" if missing else "Played" if kind == "cues" and item["id"] in self.played else "Ready"
            values = [Path(item["path"]).stem, status] if kind == "queue" else [
                Path(item["path"]).stem, item["type"].title(), status]
            table.add(values, item, missing)
        if table.topLevelItemCount():
            table.setCurrentItem(table.topLevelItem(max(0, min(select, table.topLevelItemCount() - 1))))

    def ask(self, kind, title, current=""):
        name, ok = QInputDialog.getText(self, title, "Name", text=current)
        name = name.strip()
        if ok and name in self.store.names(kind):
            QMessageBox.warning(self, title, "That name is already used.")
            return ""
        return name if ok else ""

    def refill(self, kind, current=""):
        combo = self.combos[kind]
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(self.store.names(kind))
        if current:
            combo.setCurrentText(current)
        combo.blockSignals(False)
        self.show_list(kind)

    def new(self, kind):
        name = self.ask(kind, "New list")
        if name:
            self.store.put(kind, name, [])
            self.refill(kind, name)

    def rename(self, kind):
        old = self.name(kind)
        new = old and self.ask(kind, "Rename list", old)
        if new:
            self.store.rename(kind, old, new)
            self.refill(kind, new)

    def delete(self, kind):
        name = self.name(kind)
        if name and QMessageBox.question(self, "Delete list", f"Delete “{name}”?") == QMessageBox.Yes:
            self.store.delete(kind, name)
            self.refill(kind)

    def remove(self, kind, index=None):
        items = self.items(kind)
        index = self.tables[kind].row() if index is None else index
        if 0 <= index < len(items):
            del items[index]
            self.save(kind, items, index)

    def entry(self, path):
        used = [i["id"] for k in ("playlist", "queue", "cues")
                for n in self.store.names(k) for i in self.store.get(k, n)]
        return {"id": max(used, default=0) + 1, "path": path, "type": "music"}

    def preview_chosen(self):
        path = self.chosen()
        if not path:
            return
        if not self.engine.monitor:
            return QMessageBox.information(self, "Preview", "Set a monitor in Audio settings first.")

        self.stop_preview()
        request = self.preview_request

        def work():
            try:
                data = decode(str(self.store.full(path)), SR)[:SR * 60]
                if request == self.preview_request:
                    self.engine.post(self.engine.preview, data)
            except Exception:
                logging.exception("Preview failed for %s", path)
        threading.Thread(target=work, daemon=True).start()

    def stop_preview(self):
        self.preview_request += 1
        self.engine.post(self.engine.preview, None)

    def chosen(self):
        item = self.library.currentItem()
        return item.data(0, Qt.UserRole) if item else None

    def add_to(self, kind):
        path = self.chosen()
        if not path:
            return
        if not self.name(kind):
            self.new(kind)
        if self.name(kind):
            self.save(kind, self.items(kind) + [self.entry(path)])

    def enqueue(self, first):
        if self.chosen():
            items = self.items("queue")
            items.insert(0 if first else len(items), self.entry(self.chosen()))
            self.save("queue", items)

    def queue_all(self):
        self.save("queue", self.items("queue") + self.items("playlist"))

    def clear_queue(self):
        if QMessageBox.question(self, "Queue", "Clear the whole queue?") == QMessageBox.Yes:
            self.save("queue", [])

    # Playback
    def load_deck(self, index, path=None, autoplay=False):
        path = path or self.chosen()
        if not path:
            return False
        if not self.store.full(path).exists():
            QMessageBox.warning(self, "Missing file", f"File not found: {self.store.full(path)}")
            return False
        self.stop_preview()
        return self.decks[index].load(str(self.store.full(path)), autoplay)

    def free_deck(self):
        for states in (("empty", "stopped"), ("paused",)):
            for i, panel in enumerate(self.decks):
                if not panel.loading and panel.deck.state in states:
                    return i
        QMessageBox.information(self, "Decks busy", "Stop a deck first.")

    def load_free(self, path, autoplay=False):
        index = self.free_deck() if path else None
        return index is not None and self.load_deck(index, path, autoplay)

    def load_next(self):
        items = self.items("queue")
        if items and self.load_free(items[0]["path"]):
            self.remove("queue", 0)

    def toggle_type(self):
        items, i = self.items("cues"), self.tables["cues"].row()
        if i >= 0:
            items[i]["type"] = "effect" if items[i]["type"] == "music" else "music"
            self.save("cues", items, i)

    def go(self):
        items, i = self.items("cues"), self.tables["cues"].row()
        if i < 0 or self.effect_loading or any(d.loading for d in self.decks):
            return
        item = items[i]
        path = self.store.full(item["path"])
        if not path.exists():
            QMessageBox.warning(self, "Missing file", f"File not found: {path}")
            return
        if item["type"] == "effect":
            self.effect_loading = True

            def work():
                try:
                    self.effect.emit(decode(path, SR), "")
                except Exception as error:
                    logging.exception("Cue effect failed: %s", path)
                    self.effect.emit(None, str(error))
            threading.Thread(target=work, daemon=True).start()
        else:
            index = self.free_deck()
            if index is None or not self.load_deck(index, item["path"], True):
                return
            other = self.decks[1 - index]
            other.fade("stop")
        self.played.add(item["id"])
        self.show_list("cues", i + 1)

    def on_effect(self, data, error):
        self.effect_loading = False
        if error:
            QMessageBox.warning(self, "Cue failed", error)
        else:
            self.engine.post(self.engine.sampler.trigger, PADS, data, "one_shot", "stop")

    # Library
    def show_library(self):
        text = self.search.text().lower()
        self.library.clear()
        for path, title, artist, seconds in self.store.tracks():
            if text in f"{title} {artist}".lower():
                m, s = divmod(int(seconds), 60)
                self.library.add([title, artist, f"{m:03}:{s:02}"], path,
                                 not self.store.full(path).exists())

    def scan(self, sources):
        def work():
            rows = []
            try:
                for source in map(Path, sources):
                    for f in (source.rglob("*") if source.is_dir() else [source]):
                        if f.suffix.lower() in FORMATS:
                            rows.append(read_tags(f.resolve()))
            except OSError:
                logging.exception("Import stopped early")
            self.imported.emit(rows)
        threading.Thread(target=work, daemon=True).start()

    def on_imported(self, rows):
        self.store.add_tracks(rows)
        self.show_library()
        QMessageBox.information(self, "Import", f"Imported {len(rows)} tracks.")

    def import_files(self):
        paths = pick(self, self.engine, "Import", many=True)
        if paths:
            self.scan(paths)

    def import_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Import folder")
        if folder:
            self.scan([folder])

    def remove_track(self):
        if self.chosen():
            self.store.remove_track(self.chosen())
            self.show_library()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.scan([u.toLocalFile() for u in event.mimeData().urls()])
