"""Keys for the lists, and the window that names all keys."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from .section import Section, roomy

DELETE = ("Delete", "Backspace")
ENTER = ("Return", "Enter")
KEYS = {
    "Everywhere": (
        ("Ctrl+S", "Save"),
        ("Ctrl+1 to Ctrl+5", "Open a tab"),
        ("F1", "Show these keys"),
    ),
    "Events": (
        ("Up, Down, Home, End", "Select in a list"),
        ("Shift+Up, Shift+Down", "Select several races or tracks"),
        ("Ctrl+A", "Select all races or tracks"),
        ("Enter", "Go to the races, then to the settings. On a track: add it"),
        ("Esc", "Go back from the settings"),
        ("Alt+Up, Alt+Down", "Move the race or cup"),
        ("Delete, Backspace", "Remove the races, the cup or the event loop"),
    ),
    "Other lists": (
        ("Space", "Tick a car, or a track to generate from"),
        ("Delete, Backspace", "Remove a role or a ban"),
    ),
}


def on_key(view: QWidget, keys: tuple[str, ...], act: Callable[[], None]) -> None:
    """Only while this widget has the focus. Holding the key down does it once."""
    for key in keys:
        shortcut = QShortcut(QKeySequence(key), view)
        shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        shortcut.setAutoRepeat(False)
        shortcut.activated.connect(act)


class KeysDialog(QDialog):
    """The list behind F1."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Keyboard shortcuts")
        layout = QVBoxLayout(self)
        roomy(layout)
        width = max(
            self.fontMetrics().horizontalAdvance(key) for part in KEYS.values() for key, _ in part
        )
        for title, part in KEYS.items():
            section = Section(title)
            grid = QGridLayout(section)
            grid.setHorizontalSpacing(24)
            grid.setVerticalSpacing(6)
            grid.setColumnMinimumWidth(0, width)
            grid.setColumnStretch(1, 1)
            for row, (key, text) in enumerate(part):
                grid.addWidget(QLabel(key), row, 0)
                what = QLabel(text)
                what.setObjectName("muted")
                grid.addWidget(what, row, 1)
            layout.addWidget(section)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
