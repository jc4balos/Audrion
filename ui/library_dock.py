"""The library as a side panel, always next to the decks, pads and macro buttons."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton, QSplitter, QVBoxLayout, QWidget


class Dock(QWidget):
    def __init__(self, music, page):
        super().__init__()
        self.music = music
        self.setAcceptDrops(True)                # files from Explorer are imported
        box = QVBoxLayout(self)
        hint = QLabel("LIBRARY: drag a track onto a deck, pad or action button.")
        hint.setWordWrap(True)
        box.addWidget(hint)
        box.addWidget(page)
        page.show()
        self.setMinimumWidth(280)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and event.source() is not self.music.library:
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.music.scan([u.toLocalFile() for u in event.mimeData().urls()])


def attach(window, music, bottom):
    index = next(i for i in range(music.count()) if music.tabText(i) == "Library")
    page = music.widget(index)
    music.removeTab(index)
    dock, main = Dock(music, page), window.takeCentralWidget()
    split = QSplitter(Qt.Horizontal)
    split.setChildrenCollapsible(False)
    split.addWidget(dock)
    split.addWidget(main)
    split.setStretchFactor(1, 1)
    split.setSizes([330, 950])
    window.setCentralWidget(split)
    toggle = QPushButton("Library")
    toggle.setCheckable(True)
    toggle.setChecked(True)
    toggle.setStyleSheet("QPushButton:checked { background:#2d3240; border-color:#7fb4ff; }")
    toggle.toggled.connect(dock.setVisible)
    dock.toggle = toggle
    bottom.addWidget(toggle)
    return dock
