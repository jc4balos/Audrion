"""About window. Put your https links in DONATE_URL and REPO_URL to switch the buttons on."""
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout

from ui.theme import LINE, MUTED, logo

VERSION = "1.0.0"
AUTHOR = "John Conrad C. Abalos"
DONATE_URL = "https://buymeacoffee.com/jc4balost"          # example shape: "https://your-donation-page"
REPO_URL = "https://github.com/jc4balos/Audrion"            # example shape: "https://github.com/your-name/audrion"


def label(text, style="", wrap=True):
    item = QLabel(text)
    item.setWordWrap(wrap)
    item.setAlignment(Qt.AlignCenter)
    item.setStyleSheet(style)
    return item


def open_link(dialog, title, url):
    if not QDesktopServices.openUrl(QUrl(url)):
        QMessageBox.information(dialog, title, f"Could not open the browser. Visit:\n{url}")


def link_button(dialog, text, title, url):
    """A button that opens url in the browser; disabled until url is an https link."""
    item = QPushButton(text)
    item.setEnabled(url.startswith("https://"))
    item.setAutoDefault(False)             # Enter must not open the browser by accident
    item.clicked.connect(lambda _=False: open_link(dialog, title, url))
    return item


def build_about(parent):
    dialog = QDialog(parent)
    dialog.setWindowTitle("About Audrion")
    dialog.setFixedWidth(420)
    box = QVBoxLayout(dialog)
    box.setContentsMargins(32, 28, 32, 20)
    box.setSpacing(8)

    box.addWidget(logo(48))
    box.addWidget(label(f"Version {VERSION}", f"color:{MUTED};"))
    box.addWidget(label("Sound sampler and live event audio console for Windows."))
    box.addWidget(label(f"Developed by {AUTHOR}"))

    line = QLabel()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background:{LINE};")
    box.addSpacing(10)
    box.addWidget(line)
    box.addSpacing(10)

    box.addWidget(label("Support Audrion's development with a donation, or help improve it."))
    links = QHBoxLayout()
    donate = link_button(dialog, "♥  Donate", "Donate", DONATE_URL)
    donate.setObjectName("primary")
    links.addWidget(donate, 1)
    links.addWidget(link_button(dialog, "Contribute", "Contribute", REPO_URL), 1)
    box.addLayout(links)
    closed = [name for name, url in (("donations", DONATE_URL), ("the code repository", REPO_URL))
              if not url.startswith("https://")]
    note = (f"Coming soon: {' and '.join(closed)}." if closed else "Both open in your browser.")
    box.addWidget(label(note, f"color:{MUTED}; font-size:12px;"))

    box.addSpacing(10)
    box.addWidget(label("Built with Python, PySide6 (Qt), pedalboard and other open-source "
                        "libraries, each under its own licence.", f"color:{MUTED}; font-size:12px;"))
    row = QHBoxLayout()
    row.addStretch()
    close = QPushButton("Close")
    close.setDefault(True)
    close.clicked.connect(dialog.reject)
    row.addWidget(close)
    box.addLayout(row)
    return dialog


def show_about(parent):
    dialog = build_about(parent)
    dialog.exec()
    dialog.deleteLater()
