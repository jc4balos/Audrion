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


def state(widget, on, green=None):
    """Green or red background. green defaults to on; pass it when 'on' is the silent state."""
    green = on if green is None else green
    if widget.property("lamp") != green:
        widget.setProperty("lamp", green)
        kind = type(widget).__name__
        widget.setStyleSheet(f"{kind} {{ background:{'#1f7a4a' if green else '#a8262f'}; color:white; "
                             "border:1px solid #454c60; border-radius:4px; padding:6px; }"
                             f"{kind}:hover {{ border:1px solid white; }}")


def onoff(widget, on_text, off_text, green_when_on=True):
    def paint(on):
        widget.setText(on_text if on else off_text)
        state(widget, on, on == green_when_on)
    widget.toggled.connect(paint)
    paint(widget.isChecked())
