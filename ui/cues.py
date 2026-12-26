"""Visual feedback: a short flash on every click, and a lit state for whatever is running."""
from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import QPushButton

STYLE = """
QPushButton:pressed, QPushButton#primary:pressed { background:#5b21b6; color:white; }
QPushButton[flash="true"], QPushButton#primary[flash="true"] { background:#5b21b6; color:white; }
QPushButton[active="true"], QPushButton#primary[active="true"] { background:#17643f; color:white; border:2px solid #3ddc84; }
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
        widget.setStyleSheet(f"{kind} {{ background:{'#163d2c' if green else '#47191f'}; color:white; "
                             f"border:1px solid {'#3ddc84' if green else '#ff5964'}; border-radius:8px; padding:6px; }}"
                             f"{kind}:hover {{ border:1px solid white; }}")


def onoff(widget, on_text, off_text, green_when_on=True):
    def paint(on):
        widget.setText(on_text if on else off_text)
        state(widget, on, on == green_when_on)
    widget.toggled.connect(paint)
    paint(widget.isChecked())
