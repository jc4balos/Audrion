"""Rearranges the console to suit the window size."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QLabel, QPushButton, QScrollArea,
    QSizePolicy, QSplitter, QTabWidget, QVBoxLayout, QWidget)

COMPACT = """
QWidget { font-size:12px; }
QPushButton { min-height:28px; padding:0 4px; }
QTabBar::tab { padding:6px 8px; }
"""


def modes(width, height):
    """(everything on one page?, deck arrangement)"""
    one_page = width >= 1500 and height >= 950
    decks = "row" if width >= 1100 else "pairs" if width >= 760 else "column"
    return one_page, decks


def scrolled(widget):
    area = QScrollArea(widgetResizable=True)
    area.setFrameShape(QFrame.NoFrame)
    area.setWidget(widget)
    return area


class Responsive:
    def __init__(self, window, top, mixer, lower, bottom):
        self.window, self.mixer, self.lower, self.state = window, mixer, lower, None
        self.style = window.styleSheet()
        old = top.parentWidget().layout()
        root = QWidget()
        box = QVBoxLayout(root)
        for layout in (top, bottom):
            old.removeItem(layout)
            layout.setParent(None)
        deck_page = QWidget()
        self.grid = QGridLayout(deck_page)
        self.pages = [scrolled(deck_page), scrolled(lower)]
        self.split, self.tabs = QSplitter(Qt.Vertical), QTabWidget()
        self.summary = QLabel()
        box.addLayout(top)
        box.addWidget(self.split, 1)
        box.addWidget(self.tabs, 1)
        box.addWidget(self.summary)
        box.addLayout(bottom)          # outside the scroll areas: always reachable

        tools = window.actions.music   # tall tabs scroll instead of stretching the window
        for i in reversed(range(tools.count())):
            title, page = tools.tabText(i), tools.widget(i)
            if title in ("Actions", "Mic", "Master FX", "Profiles"):
                tools.removeTab(i)
                tools.insertTab(i, scrolled(page), title)
                page.show()
        tools.setUsesScrollButtons(True)
        tools.setCurrentIndex(0)
        for combo in root.findChildren(QComboBox):   # long device names must not widen the window
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(8)
        for label in [window.info] + [p.title for p in window.decks]:
            label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        window.setCentralWidget(root)

        full = QPushButton("Full screen (F11)")
        full.clicked.connect(self.full_screen)
        bottom.addWidget(full)
        QShortcut(QKeySequence("F11"), window, self.full_screen)
        window.setMinimumSize(640, 480)

    def full_screen(self):
        self.window.showMaximized() if self.window.isFullScreen() else self.window.showFullScreen()

    def apply(self, width, height):
        one_page, decks = modes(width, height)
        if (one_page, decks) == self.state:
            return
        self.state = (one_page, decks)
        self.window.setStyleSheet(self.style + ("" if one_page else COMPACT))
        a, b = self.window.decks
        for w in (a, self.mixer, b):
            self.grid.removeWidget(w)
        places = {"row": [(0, 0), (0, 1), (0, 2)],
                  "pairs": [(0, 0), (1, 0, 1, 2), (0, 1)],
                  "column": [(0, 0), (1, 0), (2, 0)]}[decks]
        for w, place in zip((a, self.mixer, b), places):
            self.grid.addWidget(w, *place)
        for column, stretch in enumerate({"row": (3, 2, 3), "pairs": (1, 1, 0), "column": (1, 0, 0)}[decks]):
            self.grid.setColumnStretch(column, stretch)
        self.lower.setOrientation(Qt.Horizontal if width >= 1000 else Qt.Vertical)
        for i, page in enumerate(self.pages):
            if one_page:
                self.split.addWidget(page)
            else:
                self.tabs.addTab(page, ("Decks and mixer", "Pads, actions and library")[i])
            page.show() if one_page or i == self.tabs.currentIndex() else None
        self.split.setVisible(one_page)
        self.tabs.setVisible(not one_page)
