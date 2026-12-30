"""Colours after the game's key art: slate blue sky, dust, and orange for the main action."""

from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QDir, QEvent, QObject, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QImage, QPainter, QPalette, QPen
from PySide6.QtWidgets import QApplication, QWidget

LIGHT = {
    "window": "#f0edea",
    "panel": "#ffffff",
    "header": "#e6e0db",
    "input": "#ffffff",
    "focus": "#386485",
    "base": "#ffffff",
    "alternate": "#f8f6f4",
    "button": "#faf9f7",
    "text": "#24292e",
    "muted": "#635c57",
    "disabled": "#8f8883",
    "border": "#cfc8c2",
    "field": "#8b847e",
    "tab": "#c26f12",
    "danger": "#ad3a33",
    "highlight": "#386485",
    "link": "#2b5577",
    "bar": "#2b5577",
    "derby": "#965000",
    "chase": "#8240a8",
    "waypoint": "#1a62a3",
    "suicide": "#1d6d3b",
    "good": "#1d6d3b",
    "warn": "#8a4b00",
    "chosen": "#e3edf4",
    "notice": "#f7e3c1",
    "notice_text": "#4a3208",
    "notice_edge": "#c98a2b",
}
DARK = {
    "window": "#1c2024",
    "panel": "#20252a",
    "header": "#2b3239",
    "input": "#1a1e22",
    "focus": "#7ca9c1",
    "base": "#20252a",
    "alternate": "#262c32",
    "button": "#39424b",
    "text": "#e6e3e0",
    "muted": "#a59f9a",
    "disabled": "#7d8187",
    "border": "#3d454d",
    "field": "#75818d",
    "tab": "#e8912d",
    "danger": "#e5837b",
    "highlight": "#386485",
    "link": "#7ca9c1",
    "bar": "#1f3d55",
    "derby": "#ffb55c",
    "chase": "#d6a5f2",
    "waypoint": "#79bcf5",
    "suicide": "#6cd693",
    "good": "#6cd693",
    "warn": "#ffb55c",
    "chosen": "#2d4356",
    "notice": "#4a3a20",
    "notice_text": "#f5dcb2",
    "notice_edge": "#a87a35",
}
USUAL_HEIGHT = 18  # of a line of text, in pixels
SIZES = {  # in the style sheet. The last two are how round the corners are
    "icon": 12, "box": 16, "touch": 24, "step": 26, "heading": 30, "round": 5, "slight": 3,
}
ORANGE = "#e8912d"  # where a dragged row lands, the first three places
current = LIGHT  # for what is painted by the app itself
symbols: dict[str, str] = {}  # their addresses
STYLE = """
#bar {{ background: {bar}; }}
#bar QLabel {{ color: #ffffff; }}
#notice, #problem {{
    background: {notice}; border: 1px solid {notice_edge}; border-left: 4px solid {notice_edge};
    border-radius: {round}px;
}}
#problem {{ border-color: {danger}; }}
#notice QLabel, #problem QLabel {{ color: {notice_text}; }}
#panel {{ background: {panel}; border: 1px solid {border}; border-radius: {round}px; }}
#bottom {{ border-top: 1px solid {border}; }}
QLabel#muted {{ color: {muted}; }}
QLabel#problem {{ color: {danger}; }}
QLabel[tone="quiet"] {{ color: {muted}; }}
QLabel[tone="bad"] {{ color: {danger}; }}
QLabel[tone="good"] {{ color: {good}; }}
QLabel[tone="warn"] {{ color: {warn}; }}
QSpinBox[bad="true"] {{ color: {danger}; border-color: {danger}; }}
#sign {{ image: url({warning}); min-width: {icon}px; max-width: {icon}px; }}
#news {{ color: {warn}; font-weight: bold; }}
QLabel#good {{ color: {good}; font-weight: bold; }}
#side {{ background: {panel}; }}

QGroupBox {{ border: none; margin-top: {heading}px; font-weight: bold; }}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left; left: -2px;
    padding: 2px 0;
}}
QGroupBox * {{ font-weight: normal; }}

QTabWidget::pane {{ border: none; border-top: 1px solid {border}; }}
QTabWidget::tab-bar {{ left: 4px; }}
QTabBar::tab {{
    padding: 10px 16px 8px; color: {muted}; background: transparent;
    border: none; border-bottom: 3px solid transparent;
}}
QTabBar::tab:hover, QTabBar::tab:focus {{ color: {text}; }}
QTabBar::tab:selected {{ color: {text}; border-bottom-color: {tab}; }}
QTabBar::tab:selected:focus {{
    background: {header};
    border-top-left-radius: {round}px; border-top-right-radius: {round}px;
}}
QTabBar::tab:disabled {{ color: {disabled}; }}

#sidebar {{ background: {window}; border: none; outline: none; }}
#sidebar::item {{ padding: 0 6px; }}
#sidebar::item:first {{
    border-top-left-radius: {round}px; border-bottom-left-radius: {round}px;
}}
#sidebar::item:last {{
    border-top-right-radius: {round}px; border-bottom-right-radius: {round}px;
}}
#sidebar::item:only-one {{ border-radius: {round}px; }}
#sidebar::item:hover:!selected {{ background: {header}; }}
#sidebar::item:selected {{ background: {highlight}; color: #ffffff; }}
#sidebar::branch {{ background: {window}; }}
QTableView, QListView, #backups {{
    border: 1px solid {border}; border-radius: {slight}px; outline: none;
}}
QListView::item {{ padding: 4px 0; }}
QDialogButtonBox, QMessageBox {{ dialogbuttonbox-buttons-have-icons: 0; }}
QHeaderView {{ background: {header}; border: none; }}
QHeaderView::section {{
    background: {header}; color: {muted}; border: none; padding: 7px 4px;
}}

#races QHeaderView::section {{ padding: 7px 8px; }}

QLineEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox {{
    background: {input}; color: {text}; border: 1px solid {field}; padding: 5px 6px;
    border-radius: {round}px;
}}
QPlainTextEdit {{ padding: 1px 2px; }}
QAbstractSpinBox {{ padding: 4px 0 4px 4px; }}
QComboBox {{ padding-left: 8px; }}
QLineEdit:focus, QPlainTextEdit:focus, QAbstractSpinBox:focus, QComboBox:focus {{
    border-color: {focus};
}}
QLineEdit:disabled, QPlainTextEdit:disabled, QAbstractSpinBox:disabled, QComboBox:disabled {{
    background: {window}; color: {disabled}; border-color: {border};
}}
QLineEdit[readOnly="true"], QPlainTextEdit#field[readOnly="true"],
QAbstractSpinBox[readOnly="true"] {{ background: {window}; color: {muted}; }}
QComboBox {{ combobox-popup: 0; }}  /* a list that scrolls, not one as high as the screen */
QComboBox::drop-down {{ border: none; width: {touch}px; }}
QComboBox::down-arrow {{ image: url({down}); width: {icon}px; height: {icon}px; }}
QComboBox::down-arrow:disabled {{ image: url({down_off}); }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
    subcontrol-origin: padding; subcontrol-position: center right;
    width: {step}px; height: {touch}px; border: none; background: transparent;
    border-radius: {slight}px;
}}
QAbstractSpinBox::down-button {{ right: {step}px; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: {header}; }}
QAbstractSpinBox::up-arrow {{ image: url({plus}); width: {icon}px; height: {icon}px; }}
QAbstractSpinBox::down-arrow {{ image: url({minus}); width: {icon}px; height: {icon}px; }}
QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::up-arrow:off {{ image: url({plus_off}); }}
QAbstractSpinBox::down-arrow:disabled, QAbstractSpinBox::down-arrow:off {{
    image: url({minus_off});
}}

QCheckBox {{ spacing: 8px; min-height: {touch}px; }}
QCheckBox:focus {{ color: {link}; }}
QCheckBox::indicator, QAbstractItemView::indicator {{
    width: {box}px; height: {box}px; border: 1px solid {muted}; background: {input};
    border-radius: {slight}px;
}}
QCheckBox::indicator:checked, QAbstractItemView::indicator:checked {{
    background: {highlight}; border-color: {highlight}; image: url({check});
}}
QCheckBox::indicator:indeterminate {{
    background: {muted}; border-color: {muted}; image: url({dash});
}}
QCheckBox::indicator:indeterminate:disabled {{ image: url({dash_off}); }}
QCheckBox::indicator:focus {{ border-color: {focus}; }}
QCheckBox::indicator:disabled, QAbstractItemView::indicator:disabled {{
    background: {window}; border-color: {border};
}}
QCheckBox::indicator:checked:disabled, QAbstractItemView::indicator:checked:disabled {{
    image: url({check_off});
}}

/* The same size in every state: a button keeps the width that it was first given. */
QPushButton {{
    background: {button}; color: {text}; border: 1px solid {field}; padding: 6px 16px;
    border-radius: {round}px;
}}
QPushButton:hover {{ background: {base}; }}
QPushButton:pressed {{ background: {border}; }}
QPushButton:focus, QPushButton:default {{ border-color: {focus}; }}
QPushButton:disabled {{ background: {window}; color: {disabled}; border-color: {border}; }}
QPushButton[opensMenu="true"] {{ padding-right: {step}px; }}
QPushButton::menu-indicator {{
    image: url({down}); width: {icon}px; height: {icon}px;
    subcontrol-origin: padding; subcontrol-position: center right; right: 8px;
}}
QPushButton::menu-indicator:disabled {{ image: url({down_off}); }}
QPushButton#link, QPushButton#dangerLink {{
    background: transparent; border: 1px solid transparent; color: {link};
    padding: 4px 6px;
}}
QPushButton#dangerLink {{ color: {danger}; }}
QPushButton#link:hover, QPushButton#dangerLink:hover {{ background: {header}; }}
QPushButton#link:focus, QPushButton#dangerLink:focus {{ border-color: {focus}; }}
QPushButton#link:disabled, QPushButton#dangerLink:disabled {{ color: {disabled}; }}
QPushButton#link::menu-indicator, QPushButton#more::menu-indicator {{ image: none; width: 0; }}
QPushButton#plus {{
    background: {highlight}; border: 1px solid {highlight}; color: #ffffff; font-weight: bold;
    padding: 0;
}}
QPushButton#plus:hover, QPushButton#plus:focus {{ border-color: {text}; }}
QPushButton#plus:disabled {{
    background: transparent; border-color: {border}; color: {disabled};
}}
QPushButton#plus::menu-indicator {{ image: none; width: 0; }}
QPushButton#rowButton {{
    background: {highlight}; border: 1px solid transparent; color: #ffffff; font-weight: bold;
    padding: 2px 6px;
}}
QPushButton#rowButton:hover, QPushButton#rowButton:focus {{ border-color: #ffffff; }}
QPushButton#rowButton:disabled {{ color: #a9bccb; }}
QPushButton#choice {{ background: {input}; padding: 6px 4px; }}
QPushButton#choice:checked {{ background: {chosen}; border-color: {focus}; color: {link}; }}
QPushButton#choice[mixed="true"]:enabled {{ border: 1px dashed {focus}; color: {link}; }}
QPushButton#choice:focus {{ border: 2px solid {focus}; padding: 5px 3px; }}
QPushButton#choice:disabled {{ color: {disabled}; border-color: {border}; }}
QPushButton#cross {{
    background: transparent; border-color: transparent; color: {notice_text}; padding: 2px 0;
}}
QPushButton#cross:hover {{ border-color: {notice_text}; }}
QPushButton#cross:focus {{ border-color: {focus}; }}
QPushButton#danger:enabled {{ border-color: {danger}; }}
QPushButton#danger:enabled:focus {{ border: 2px solid {danger}; padding: 5px 15px; }}
#bar QPushButton, #bar QComboBox {{
    background: rgba(255, 255, 255, 36); color: #ffffff; border-color: transparent;
}}
#bar QPushButton:hover, #bar QComboBox:hover {{ background: rgba(255, 255, 255, 60); }}
#bar QPushButton:focus, #bar QComboBox:focus {{ border-color: #ffffff; }}
#bar QPushButton:disabled, #bar QComboBox:disabled {{
    background: rgba(255, 255, 255, 16); color: rgba(255, 255, 255, 110);
}}
#bar QPushButton#stop:enabled {{ background: #b23b33; border-color: #eba39d; }}
#bar QPushButton#stop:enabled:hover {{ background: #c4483f; }}
#bar QPushButton#force:enabled {{ border-color: #eba39d; }}
#bar QPushButton#force:enabled:hover {{ background: #b23b33; }}
#bar QPushButton#stop:enabled:focus, #bar QPushButton#force:enabled:focus {{
    border: 2px solid #ffffff; padding: 5px 15px;
}}
#bar QPushButton#small {{ background: transparent; padding: 0 5px; }}
#bar QPushButton#small:hover {{ background: rgba(255, 255, 255, 60); }}
#bar QPushButton#small:focus {{ border-color: #ffffff; }}
#bar QComboBox::down-arrow {{ image: url({down_bar}); }}
#bar QComboBox QAbstractItemView {{ background: {base}; color: {text}; }}
QPushButton#primary:enabled {{ background: #f2a942; color: #2a1c08; border-color: #c97f1e; }}
QPushButton#primary::menu-indicator:enabled {{ image: url({down_dark}); }}
QPushButton#primary:enabled:hover {{ background: #f6b75c; }}
QPushButton#primary:enabled:pressed {{ background: #dd9430; }}
QPushButton#primary:enabled:focus {{ border: 2px solid #8a5410; padding: 5px 15px; }}
"""
# Lines on a square of 12 by 12. A style sheet takes its symbols only from files.
SHAPES = {
    "check": [[(2, 6.5), (5, 9.5), (10, 3)]],
    "copy": [[(4, 4), (11, 4), (11, 11), (4, 11), (4, 4)], [(8, 1), (1, 1), (1, 8)]],
    "down": [[(2, 4), (6, 8), (10, 4)]],
    "minus": [[(2, 6), (10, 6)]],
    "plus": [[(2, 6), (10, 6)], [(6, 2), (6, 10)]],
    "warning": [[(6, 1), (11, 10.5), (1, 10.5), (6, 1)], [(6, 4.5), (6, 7)], [(6, 8.6), (6, 9)]],
}
SYMBOLS = {  # name in the style sheet: shape, colour
    "check": ("check", "#ffffff"),
    "check_off": ("check", "disabled"),
    "copy": ("copy", "#ffffff"),
    "dash": ("minus", "input"),
    "dash_off": ("minus", "disabled"),
    "down": ("down", "muted"),
    "down_off": ("down", "disabled"),
    "down_bar": ("down", "#ffffff"),
    "down_dark": ("down", "#2a1c08"),
    "minus": ("minus", "muted"),
    "minus_off": ("minus", "disabled"),
    "plus": ("plus", "muted"),
    "plus_off": ("plus", "disabled"),
    "warning": ("warning", "warn"),  # also used outside the style sheet, as is copy
    "warning_selected": ("warning", "#ffb55c"),
}
folder: TemporaryDirectory | None = None  # of the symbols, removed when the app ends


def scale() -> float:
    """How much larger the system's text is than usual, in quarters. Never below 1.

    The scale of the display is not part of it: Qt sees to that.
    """
    height = QFontMetrics(QApplication.font()).height()
    return max(1.0, round(height / USUAL_HEIGHT * 4) / 4)


def px(size: int) -> int:
    """A size for the usual text, for the text that the system has now."""
    return round(size * scale())


class TextSize(QObject):
    """Tells when the system's text size has changed while the app is open."""

    changed = Signal()

    def follow(self, window: QWidget) -> None:
        self.font = QApplication.font()
        window.installEventFilter(self)

    def eventFilter(self, _watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.ApplicationFontChange):
            QTimer.singleShot(0, self, self.check)  # when all widgets have the new font
        return False

    def check(self) -> None:
        if QApplication.font() == self.font:
            return
        self.font = QApplication.font()
        # Widgets with a style sheet keep the old font until it is set again. It has sizes too.
        apply(QApplication.instance(), current is DARK)
        self.changed.emit()


class Fit(QObject):
    """Belongs to the widget, so that it ends with it."""

    def __init__(self, widget: QWidget, resize: Callable[[], None]) -> None:
        super().__init__(widget)
        self.resize = resize
        text_size.changed.connect(self.run)

    def run(self) -> None:
        self.resize()


def fit(widget: QWidget, resize: Callable[[], None]) -> None:
    """Give a size now, and again when the system's text size changes."""
    resize()
    Fit(widget, resize)


text_size = TextSize()


def draw_symbols(colors: dict[str, str]) -> dict[str, str]:
    """Returns the address of each symbol for the style sheet."""
    global folder
    if folder is None:
        folder = TemporaryDirectory(prefix="wf2-servergui-", ignore_cleanup_errors=True)
        QDir.setSearchPaths("symbols", [folder.name])  # no path with odd letters in the sheet
    found = {}
    for symbol, (shape, color) in SYMBOLS.items():
        color = colors.get(color, color)
        size = SIZES["icon"]
        name = f"{shape}-{color[1:]}-{px(size)}"
        for ratio, suffix in ((1, ""), (2, "@2x"), (3, "@3x")):
            pixels = px(size) * ratio
            image = QImage(pixels, pixels, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(pixels / size, pixels / size)
            painter.setPen(QPen(QColor(color), 1.5))
            for line in SHAPES[shape]:
                painter.drawPolyline([QPointF(*point) for point in line])
            painter.end()
            image.save(str(Path(folder.name) / f"{name}{suffix}.png"))
        found[symbol] = f"symbols:{name}.png"
    return found


def follow_system(app: QApplication) -> None:
    """Light or dark like the system, also when that changes."""
    hints = app.styleHints()
    apply(app, hints.colorScheme() == Qt.ColorScheme.Dark)
    hints.colorSchemeChanged.connect(lambda scheme: apply(app, scheme == Qt.ColorScheme.Dark))


def apply(app: QApplication, dark: bool) -> None:
    global current, symbols
    current = colors = DARK if dark else LIGHT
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
        "border": (role.Mid,),
    }.items():
        for each in roles:
            palette.setColor(each, QColor(colors[name]))
    palette.setColor(role.HighlightedText, QColor("#ffffff"))
    for each in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, each, QColor(colors["disabled"]))
    app.setStyle("Fusion")  # the same look on Windows and Linux
    app.setPalette(palette)
    sizes = {name: px(size) for name, size in SIZES.items()}
    symbols = draw_symbols(colors)
    app.setStyleSheet(STYLE.format(**colors, **sizes, **symbols))
