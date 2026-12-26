import sys

if len(sys.argv) == 3 and sys.argv[1] == "--edit-plugin":   # plug-in settings window, own process
    from audio.chain import run_editor
    run_editor(sys.argv[2])
    sys.exit()

import logging
from logging.handlers import RotatingFileHandler

from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from audio.engine import AudioEngine
from library.store import ROOT
from ui.main_window import MainWindow
from ui.about import show_about
from ui.cues import Flash

logging.basicConfig(handlers=[RotatingFileHandler(ROOT / "console.log", maxBytes=1_000_000, backupCount=3)], level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")

app = QApplication(sys.argv)
bundle = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
app.setWindowIcon(QIcon(str(bundle / "assets" / "icon.ico")))


def unexpected(kind, error, trace):
    logging.error("Unexpected error", exc_info=(kind, error, trace))
    QMessageBox.warning(None, "Error", f"Something went wrong: {error}\nDetails are in console.log.")


sys.excepthook = unexpected
engine = AudioEngine()
flash = Flash()
app.installEventFilter(flash)
window = MainWindow(engine)
window.showMaximized()
QTimer.singleShot(0, lambda: show_about(window))     # greet once the window is up
code = app.exec()
engine.stop()
sys.exit(code)
