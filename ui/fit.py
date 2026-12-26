"""Picks the largest font (and word wrapping) that fits text inside a button."""
from functools import lru_cache

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontMetrics


@lru_cache(maxsize=1024)
def fit(text, width, height, family=""):
    """Returns (wrapped text, pixel size). Explicit new lines are kept."""
    for size in range(min(max(height // 4, 9), 28), 8, -1):
        font = QFont(family) if family else QFont()
        font.setPixelSize(size)
        font.setBold(True)
        metrics, lines = QFontMetrics(font), []
        for part in text.split("\n"):
            line = ""
            for word in part.split():
                trial = f"{line} {word}".strip()
                if line and metrics.horizontalAdvance(trial) > width:
                    lines.append(line)
                    line = word
                else:
                    line = trial
            lines.append(line)
        if metrics.lineSpacing() * len(lines) <= height \
                and all(metrics.horizontalAdvance(s) <= width for s in lines):
            return "\n".join(lines), size
    # too long even at the smallest size: cut with an ellipsis
    font.setPixelSize(9)
    metrics = QFontMetrics(font)
    room = max(height // metrics.lineSpacing(), 1)
    return "\n".join(metrics.elidedText(s, Qt.ElideRight, width) for s in lines[:room]), 9
