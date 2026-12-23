import logging
import sys
from logging.handlers import RotatingFileHandler

from PySide6.QtWidgets import QApplication, QMessageBox

from audio.engine import AudioEngine
from ui.main_window import MainWindow

logging.basicConfig(handlers=[RotatingFileHandler("console.log", maxBytes=1_000_000, backupCount=3)], level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")

app = QApplication(sys.argv)


def unexpected(kind, error, trace):
    logging.error("Unexpected error", exc_info=(kind, error, trace))
    QMessageBox.warning(None, "Error", f"Something went wrong: {error}\nDetails are in console.log.")


sys.excepthook = unexpected
engine = AudioEngine()
window = MainWindow(engine)
window.showMaximized()
code = app.exec()
engine.stop()
sys.exit(code)
