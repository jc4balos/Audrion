"""One place for the app's colours and control styles."""
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QLabel

ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "assets"

BG, SURFACE, RAISED, HOVER = "#0e1014", "#161a22", "#222836", "#2b3242"
LINE, TEXT, MUTED = "#2c3342", "#eceef3", "#929bae"
ACCENT, ACCENT_HI = "#7c3aed", "#9d6bff"
GREEN, RED = "#3ddc84", "#ff5964"

STYLE = f"""
QWidget {{ color:{TEXT}; font-family:"Segoe UI Variable Text","Segoe UI","Inter",sans-serif; font-size:14px; }}
QScrollArea {{ background:transparent; border:0; }}
QScrollArea > QWidget > QWidget {{ background:transparent; }}
QToolTip {{ background:{RAISED}; color:{TEXT}; border:1px solid {LINE}; padding:5px 8px; }}

QPushButton {{ background:{RAISED}; border:1px solid {LINE}; border-radius:8px; min-height:38px; padding:0 12px; }}
QPushButton:hover {{ background:{HOVER}; border-color:#46506a; }}
QPushButton:focus {{ border-color:{ACCENT}; }}
QPushButton:disabled {{ color:#5d6578; background:{SURFACE}; }}
QPushButton:checked {{ background:#c92f3c; border-color:{RED}; color:white; }}
QPushButton#primary {{ background:{ACCENT}; border-color:{ACCENT}; color:#ffffff; font-weight:600; }}
QPushButton#primary:hover {{ background:{ACCENT_HI}; }}
QPushButton#primary:disabled {{ background:{SURFACE}; border-color:{LINE}; color:#5d6578; }}
QPushButton#panelToggle:checked {{ background:#2a1f4d; border-color:{ACCENT}; color:{TEXT}; }}
QPushButton#emergency {{ border-color:{RED}; color:#ff8b93; font-weight:600; }}
QPushButton#emergency:checked {{ background:#d92d3a; color:white; }}

QGroupBox {{ background:{SURFACE}; border:1px solid {LINE}; border-radius:12px;
             margin-top:22px; padding:8px 4px 4px 4px; }}
QGroupBox::title {{ subcontrol-origin:margin; left:6px; top:2px; color:{MUTED}; font-weight:600; }}

QTabWidget::pane {{ border:0; border-top:1px solid {LINE}; }}
QTabBar::tab {{ background:transparent; color:{MUTED}; padding:8px 12px; border:0;
                border-bottom:2px solid transparent; }}
QTabBar::tab:hover {{ color:{TEXT}; }}
QTabBar::tab:selected {{ color:{TEXT}; border-bottom-color:{ACCENT}; }}

QLineEdit, QComboBox {{ background:{BG}; border:1px solid {LINE}; border-radius:7px; min-height:28px; padding:0 8px; }}
QLineEdit:focus, QComboBox:focus {{ border-color:{ACCENT}; }}
QComboBox QAbstractItemView {{ background:{RAISED}; border:1px solid {LINE}; selection-background-color:{ACCENT}; }}

QListWidget, QTreeWidget, QTableWidget {{ background:{BG}; border:1px solid {LINE}; border-radius:8px; outline:0; }}
QListWidget::item, QTreeWidget::item {{ padding:4px; }}
QListWidget::item:selected, QTreeWidget::item:selected {{ background:#3b2a6e; color:white; }}
QHeaderView::section {{ background:{SURFACE}; color:{MUTED}; border:0; border-bottom:1px solid {LINE}; padding:6px; }}

QSlider::groove:horizontal {{ height:6px; background:{BG}; border-radius:3px; }}
QSlider::sub-page:horizontal {{ background:{ACCENT}; border-radius:3px; }}
QSlider::handle:horizontal {{ background:{TEXT}; width:16px; margin:-5px 0; border-radius:8px; }}
QSlider::groove:vertical {{ width:6px; background:{BG}; border-radius:3px; }}
QSlider::add-page:vertical {{ background:{ACCENT}; border-radius:3px; }}
QSlider::handle:vertical {{ background:{TEXT}; height:14px; margin:0 -9px; border-radius:4px; }}
QSlider#xfade::sub-page:horizontal {{ background:{BG}; }}

QProgressBar {{ background:{BG}; border:0; border-radius:4px; max-height:8px; }}
QProgressBar::chunk {{ background:{GREEN}; border-radius:4px; }}

QScrollBar:vertical {{ background:transparent; width:10px; margin:0; }}
QScrollBar:horizontal {{ background:transparent; height:10px; margin:0; }}
QScrollBar::handle {{ background:#39415a; border-radius:4px; min-height:28px; min-width:28px; margin:1px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width:0; height:0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background:transparent; }}

QSplitter::handle {{ background:transparent; }}
QSplitter::handle:hover {{ background:{ACCENT}; }}
QMenu {{ background:{RAISED}; border:1px solid {LINE}; padding:4px; }}
QMenu::item {{ padding:6px 24px; border-radius:5px; }}
QMenu::item:selected {{ background:{ACCENT}; color:#ffffff; }}
"""


def apply_palette():
    """Fusion style plus a dark palette, so native parts (arrows, spin boxes, dialogs) match."""
    app = QApplication.instance()
    app.setStyle("Fusion")
    palette = QPalette()
    for role, colour in (("Window", BG), ("WindowText", TEXT), ("Base", BG), ("AlternateBase", SURFACE),
                         ("Text", TEXT), ("Button", RAISED), ("ButtonText", TEXT), ("Highlight", ACCENT),
                         ("HighlightedText", "#ffffff"), ("ToolTipBase", RAISED), ("ToolTipText", TEXT),
                         ("PlaceholderText", MUTED), ("Link", ACCENT_HI)):
        palette.setColor(getattr(QPalette, role), QColor(colour))
    app.setPalette(palette)


def logo(height):
    """The Audrion wordmark, sharp on scaled displays."""
    ratio = QApplication.primaryScreen().devicePixelRatio()
    picture = QPixmap(str(ASSETS / "logo.png")).scaledToHeight(round(height * ratio), Qt.SmoothTransformation)
    picture.setDevicePixelRatio(ratio)
    label = QLabel()
    label.setPixmap(picture)
    label.setAlignment(Qt.AlignCenter)
    label.setAccessibleName("Audrion")
    return label
