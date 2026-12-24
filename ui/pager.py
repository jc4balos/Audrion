"""◀ Page 1 / 3 ▶. Holding a dragged pad or button over an arrow turns the page."""
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget


class Pager(QWidget):
    def __init__(self, changed):
        super().__init__()
        self.page, self.pages, self.changed = 0, 1, changed
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.back, self.label, self.next = QPushButton("◀"), QLabel(), QPushButton("▶")
        self.label.setAlignment(Qt.AlignCenter)
        for widget, step in ((self.back, -1), (self.label, 0), (self.next, 1)):
            row.addWidget(widget, 1)
            if step:
                widget.clicked.connect(lambda _=False, s=step: self.go(self.page + s))
                widget.setAcceptDrops(True)
                widget.installEventFilter(self)
        self.paint()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.DragEnter:
            self.go(self.page + (1 if obj is self.next else -1))
            event.acceptProposedAction()
            return True
        return False

    def go(self, page):
        page = min(max(page, 0), self.pages - 1)
        if page != self.page:
            self.page = page
            self.paint()
            self.changed()

    def set_pages(self, pages):
        self.pages = max(pages, 1)
        self.page = min(self.page, self.pages - 1)
        self.paint()

    def paint(self):
        self.label.setText(f"Page {self.page + 1} / {self.pages}")
        self.back.setEnabled(self.page > 0)
        self.next.setEnabled(self.page < self.pages - 1)
