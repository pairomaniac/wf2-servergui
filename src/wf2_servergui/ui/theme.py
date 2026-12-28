"""Colours after the game's key art: slate blue sky, dust, and orange for the main action."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

LIGHT = {
    "window": "#f0edea",
    "base": "#ffffff",
    "alternate": "#f8f6f4",
    "button": "#faf9f7",
    "text": "#24292e",
    "muted": "#736c67",
    "disabled": "#a39c97",
    "border": "#cfc8c2",
    "danger": "#c4554d",
    "highlight": "#386485",
    "link": "#2b5577",
    "bar": "#2b5577",
    "notice": "#f7e3c1",
    "notice_text": "#4a3208",
}
DARK = {
    "window": "#1c2024",
    "base": "#2a3037",
    "alternate": "#2f363d",
    "button": "#39424b",
    "text": "#e6e3e0",
    "muted": "#a59f9a",
    "disabled": "#6d7075",
    "border": "#3d454d",
    "danger": "#b5564f",
    "highlight": "#386485",
    "link": "#7ca9c1",
    "bar": "#1f3d55",
    "notice": "#4a3a20",
    "notice_text": "#f5dcb2",
}
STYLE = """
#bar {{ background: {bar}; }}
#bar QLabel {{ color: #ffffff; }}
#notice, #problem {{ background: {notice}; border-left: 4px solid {notice}; }}
#problem {{ border-left-color: {danger}; }}
#notice QLabel, #problem QLabel {{ color: {notice_text}; }}
QLabel#muted {{ color: {muted}; }}
#sidebar {{ background: {window}; border: none; outline: none; }}
#sidebar::item {{ padding: 4px 6px; border-radius: 3px; }}
#sidebar::item:hover:!selected {{ background: {alternate}; }}
#sidebar::item:selected {{ background: {highlight}; color: #ffffff; }}
#sidebar::branch {{ background: {window}; }}
QGroupBox {{ border: none; margin-top: 16px; font-weight: bold; }}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left; padding: 2px 0; }}
QGroupBox * {{ font-weight: normal; }}
QLabel#heading {{ font-weight: bold; }}
QTabWidget::pane {{ border: 1px solid {border}; background: {window}; top: -1px; }}
QComboBox {{ combobox-popup: 0; }}  /* a list that scrolls, not one as high as the screen */
QTabBar::tab {{
    padding: 7px 14px; color: {muted}; background: transparent;
    border: none; border-bottom: 3px solid transparent;
}}
QTabBar::tab:hover {{ color: {text}; }}
QTabBar::tab:selected {{ color: {text}; border-bottom-color: #e8912d; }}
QTabBar::tab:disabled {{ color: {disabled}; }}
/* The same size when disabled: a button keeps the width that it was first given. */
QPushButton#primary {{
    background: {button}; color: {disabled}; border: 1px solid {border};
    border-radius: 3px; padding: 5px 14px;
}}
QPushButton#primary:enabled {{ background: #f2a942; color: #2a1c08; border-color: #c97f1e; }}
QPushButton#primary:enabled:hover {{ background: #f6b75c; }}
QPushButton#primary:enabled:pressed {{ background: #dd9430; }}
QPushButton#primary:enabled:focus {{ border: 2px solid #8a5410; padding: 4px 13px; }}
QPushButton#danger {{
    background: {button}; color: {disabled}; border: 1px solid {border};
    border-radius: 3px; padding: 3px 6px; min-width: 66px;
}}
QPushButton#danger:enabled {{ color: {text}; border-color: {danger}; }}
QPushButton#danger:enabled:hover {{ background: {base}; }}
QPushButton#danger:enabled:pressed {{ background: {border}; }}
QPushButton#danger:enabled:focus {{ border: 2px solid {danger}; padding: 2px 5px; }}
"""


def follow_system(app: QApplication) -> None:
    """Light or dark like the system, also when that changes."""
    hints = app.styleHints()
    apply(app, hints.colorScheme() == Qt.ColorScheme.Dark)
    hints.colorSchemeChanged.connect(lambda scheme: apply(app, scheme == Qt.ColorScheme.Dark))


def apply(app: QApplication, dark: bool) -> None:
    colors = DARK if dark else LIGHT
    role = QPalette.ColorRole
    palette = QPalette(QColor(colors["button"]), QColor(colors["window"]))
    for name, roles in {
        "window": (role.Window,),
        "base": (role.Base, role.ToolTipBase),
        "alternate": (role.AlternateBase,),
        "button": (role.Button,),
        "text": (role.WindowText, role.Text, role.ButtonText, role.ToolTipText),
        "muted": (role.PlaceholderText,),
        "highlight": (role.Highlight, role.Accent),
        "link": (role.Link,),
    }.items():
        for each in roles:
            palette.setColor(each, QColor(colors[name]))
    palette.setColor(role.HighlightedText, QColor("#ffffff"))
    for each in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, each, QColor(colors["disabled"]))
    app.setStyle("Fusion")  # the same look on Windows and Linux
    app.setPalette(palette)
    app.setStyleSheet(STYLE.format(**colors))
