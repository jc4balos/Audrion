"""Visual feedback: a short flash on every click, and a lit state for whatever is running."""
from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import QPushButton

STYLE = """
QPushButton:pressed { background:#4a90d9; color:white; }
QPushButton[flash="true"] { background:#4a90d9; color:white; }
QPushButton[active="true"] { background:#1f7a4a; color:white; border:2px solid #7dffb0; }
"""


def mark(button, on, name="active"):
    if button is not None and bool(button.property(name)) != on:
        button.setProperty(name, on)
        button.style().unpolish(button)
        button.style().polish(button)


class Flash(QObject):
    def eventFilter(self, obj, event):
        if isinstance(obj, QPushButton) and event.type() == QEvent.MouseButtonRelease:
            mark(obj, True, "flash")
            QTimer.singleShot(250, obj, lambda: mark(obj, False, "flash"))
        return False
