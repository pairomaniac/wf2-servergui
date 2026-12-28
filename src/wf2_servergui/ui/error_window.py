"""A window for errors that nothing else has caught. The app goes on after them."""

import sys
import threading
from collections.abc import Callable
from types import TracebackType

from PySide6.QtCore import QObject, Qt, QUrl, Signal, qVersion
from PySide6.QtGui import QDesktopServices, QFontDatabase, QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.errors import details
from wf2_servergui.core.update import PROJECT

from .section import roomy


class ErrorWindow(QDialog):
    """Shows an error that nothing caught, with a button to copy it."""

    def __init__(self, parent: QWidget | None, text: str) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Unexpected error")
        self.resize(680, 420)
        note = QLabel(
            "Something went wrong in the app. It goes on, but what you just did may not have "
            "worked.\n\n"
            "To report it, copy the details into a new issue on GitHub. Your password, Steam IDs "
            "and home folder are left out. Look through the text before you send it."
        )
        note.setWordWrap(True)
        self.text = QPlainTextEdit(text)
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.copy_button = QPushButton("Copy details")
        self.copy_button.clicked.connect(self.copy)
        self.report_button = QPushButton("Open GitHub")
        self.report_button.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(f"{PROJECT}/issues"))
        )
        close = QPushButton("Close")
        close.setDefault(True)
        close.clicked.connect(self.close)
        row = QHBoxLayout()
        row.addWidget(self.copy_button)
        row.addWidget(self.report_button)
        row.addStretch()
        row.addWidget(close)
        layout = QVBoxLayout(self)
        roomy(layout)
        layout.addWidget(note)
        layout.addWidget(self.text, 1)
        layout.addLayout(row)

    def copy(self) -> None:
        QGuiApplication.clipboard().setText(self.text.toPlainText())
        self.copy_button.setText("Copied")


class ErrorReporter(QObject):
    """Shows each error once: one that comes back every second must not fill the screen."""

    caught = Signal(object)

    def __init__(self, about: Callable[[], tuple[dict[str, str], list[str]]]) -> None:
        """`about` returns versions to add to the text, and secrets to leave out."""
        super().__init__()
        self.about = about
        self.seen: set[tuple] = set()
        self.window: ErrorWindow | None = None
        # Queued: it can come from another thread, or while something is being drawn.
        self.caught.connect(self.show_error, Qt.ConnectionType.QueuedConnection)

    def install(self) -> None:
        sys.excepthook = self.hook
        threading.excepthook = lambda found: self.hook(
            found.exc_type, found.exc_value, found.exc_traceback
        )

    def hook(
        self, kind: type[BaseException], error: BaseException, trace: TracebackType | None
    ) -> None:
        sys.__excepthook__(kind, error, trace)
        if isinstance(error, Exception):  # not Ctrl+C
            self.caught.emit(error)

    def show_error(self, error: Exception) -> None:
        try:
            versions, secrets = self.about()
        except Exception:  # what it asks may be what is broken. Then the text cannot be cleaned.
            return
        place = error.__traceback__
        while place and place.tb_next:
            place = place.tb_next
        key = (type(error), place and (place.tb_frame.f_code.co_filename, place.tb_lineno))
        if key in self.seen or self.window:
            return
        self.seen.add(key)
        text = details(error, {**versions, "Qt": qVersion()}, secrets)
        parent = QApplication.activeModalWidget() or QApplication.activeWindow()
        self.window = ErrorWindow(parent, text)
        self.window.destroyed.connect(self.forget)
        self.window.open()

    def forget(self) -> None:
        self.window = None
