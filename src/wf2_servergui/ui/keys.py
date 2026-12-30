"""Keys for the lists, and the window that names all keys."""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from .section import Section, roomy

DELETE = ("Delete", "Backspace")
ENTER = ("Return", "Enter")
REDO = ("Ctrl+Y", "Ctrl+Shift+Z")
KEYS = {
    "Everywhere": (
        ("Ctrl+S", "Save"),
        ("Ctrl+Z", "Undo the last change that is not saved"),
        ("Ctrl+Y, Ctrl+Shift+Z", "Redo what was undone"),
        ("Ctrl+1 to Ctrl+5", "Open a tab"),
        ("F1", "Show these keys"),
    ),
    "Events": (
        ("Up, Down, Home, End", "Select in a list"),
        ("Shift+Up, Shift+Down", "Select several in a list"),
        ("Ctrl+A", "Select all in a list"),
        ("Enter", "Open, or go to the races and then to the settings. On a track: add it"),
        ("Esc", "Go back from the settings"),
        ("Alt+Up, Alt+Down", "Move the races or the cup"),
        ("Delete, Backspace", "Delete the selected races, cups or event loops"),
        ("F2", "Rename the event loop or the cup"),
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


class UndoKey(QObject):
    """The keys for Undo and Redo in a field go to the window's own, for all kinds of changes."""

    def __init__(self, root: QWidget) -> None:
        super().__init__(root)
        for kind in (QLineEdit, QAbstractSpinBox, QPlainTextEdit):
            for field in root.findChildren(kind):
                field.installEventFilter(self)

    def eventFilter(self, field: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.ShortcutOverride and (
            event.matches(QKeySequence.StandardKey.Undo)
            or QKeySequence(event.keyCombination()) in map(QKeySequence, REDO)
        ):
            event.ignore()  # the field does not take it, so the shortcut gets it
            return True
        return False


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
