"""Audio file picker that plays the clicked file on the monitor channel only."""
import logging
import threading

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QLabel

from audio.engine import SR
from audio.loader import decode

FILTER = "Audio (*.mp3 *.wav *.flac *.ogg)"


class Picker(QFileDialog):
    ready = Signal(int, object)

    def __init__(self, parent, engine, title, many):
        super().__init__(parent, title, "", FILTER)
        self.engine, self.request = engine, 0
        self.setOption(QFileDialog.DontUseNativeDialog)   # the Windows dialog cannot report clicks
        self.setFileMode(QFileDialog.ExistingFiles if many else QFileDialog.ExistingFile)
        self.note = QLabel()
        self.layout().addWidget(self.note, self.layout().rowCount(), 0, 1, -1)
        self.note.setText("Click a file to hear it on the monitor." if engine.monitor
                          else "Monitor is off: set it in Audio settings to preview.")
        self.ready.connect(self.play)
        self.currentChanged.connect(self.load)
        self.resize(800, 500)

    def load(self, path):
        self.request += 1
        request = self.request
        self.engine.post(self.engine.preview, None)
        if not self.engine.monitor or not path.lower().endswith((".mp3", ".wav", ".flac", ".ogg")):
            return

        def work():
            try:
                self.ready.emit(request, decode(path, SR)[:SR * 60])
            except Exception:
                logging.exception("Preview failed for %s", path)
        threading.Thread(target=work, daemon=True).start()

    def play(self, request, data):
        if request == self.request:
            self.engine.post(self.engine.preview, data)

    def done(self, result):
        self.request += 1                      # ignore a file still loading
        self.engine.post(self.engine.preview, None)
        super().done(result)


def pick(parent, engine, title, many=False):
    dialog = Picker(parent, engine, title, many)
    paths = dialog.selectedFiles() if dialog.exec() else []
    dialog.deleteLater()
    return paths if many else (paths[0] if paths else "")
