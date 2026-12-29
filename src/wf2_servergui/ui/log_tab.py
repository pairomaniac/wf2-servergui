"""The Log tab: the server's log, console commands and their answers."""

import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.logfile import LogReader

from .allow import allow


class LogTab(QWidget):
    """Shows what the log gets. Without a log file it shows only answers to commands."""

    command = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.reader: LogReader | None = None
        self.note = QLabel()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        self.follow = QCheckBox("Follow")
        self.follow.setChecked(True)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setAccessibleName("Server log")
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.text.setMaximumBlockCount(5000)
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.line = QLineEdit()
        self.line.setAccessibleName("Console command or chat message")
        self.line.setPlaceholderText("Console command, for example help, or a chat message")
        self.line.returnPressed.connect(lambda: self.send())
        self.button = QPushButton("Send")
        self.button.clicked.connect(lambda: self.send())
        self.chat_button = QPushButton("Send as chat")
        self.chat_button.setToolTip("Players see it in the game's chat")
        self.chat_button.clicked.connect(lambda: self.send("message "))
        top = QHBoxLayout()
        top.addWidget(self.note, 1)
        top.addWidget(self.follow)
        bottom = QHBoxLayout()
        bottom.addWidget(self.line)
        bottom.addWidget(self.button)
        bottom.addWidget(self.chat_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addWidget(self.text)
        layout.addLayout(bottom)

    def send(self, prefix: str = "") -> None:
        if self.button.isEnabled() and self.line.text().strip():
            self.command.emit(prefix + self.line.text())
            self.line.clear()

    def show_answer(self, command: str, answer: str) -> None:
        if self.reader:  # lines with a time are in the log too
            lines = answer.splitlines()
            answer = "\n".join(line for line in lines if not re.match(r"[\d:]+\.\d+: ", line))
        if command.strip().lower().startswith("password "):
            command = "password •••••"
        self.append(f"> {command}\n{answer}".rstrip())

    def set_can_send(self, can_send: bool) -> None:
        self.line.setEnabled(can_send)
        for button in (self.button, self.chat_button):
            allow(button, (not can_send, "The server has to run"))

    def set_file(self, path: Path | None) -> None:
        if path is None:
            if self.reader:  # else there are only answers from the console, which stay
                self.reader = None
                self.text.clear()
            self.note.setText("No log file yet. Start the server from here to get one.")
        elif self.reader is None or self.reader.path != path:
            self.reader = LogReader(path)
            self.text.clear()
            self.update_text()

    def errors(self) -> list[str]:
        """What the server rejected at its last start, as far as the log has been read."""
        return self.reader.errors if self.reader else []

    def current_race(self) -> str:
        """The track and its weather, as far as the log tells."""
        names = (self.reader.track, self.reader.weather) if self.reader else ()
        return " · ".join(filter(None, names))

    def reachable(self) -> bool | None:
        """What the running server says about being reached from the internet."""
        return self.reader.reachable if self.reader else None

    def address(self) -> str:
        """The running server's own address on the internet. Only online servers log it."""
        return self.reader.address if self.reader else ""

    def players(self) -> int | None:
        """How many are on the running server, without the bots. None if the log does not tell."""
        found = self.reader.players if self.reader else None
        return None if found is None else len(found)

    def started(self) -> bool:
        """Whether the running server takes commands, as far as the log tells."""
        return self.reader is None or bool(self.reader.started)

    def racing(self) -> bool:
        """Whether a race is being driven, as far as the log tells."""
        return self.reader is not None and self.reader.racing

    def server_stopped(self) -> None:
        """The next start finds these out again."""
        if self.reader:
            self.reader.reachable = self.reader.started = self.reader.players = None
            self.reader.address = ""

    def forget_errors(self) -> None:
        if self.reader:
            self.reader.errors = []

    def update_text(self) -> None:
        """Add what the server has written since the last time."""
        if self.reader is None:
            return
        try:
            text, restarted = self.reader.read()
        except OSError:
            self.note.setText(f"{self.reader.path.name} does not exist yet.")
            return
        self.note.setText(str(self.reader.path))
        if restarted:
            self.text.clear()
        if text:
            self.append(text.rstrip("\n"))

    def append(self, text: str) -> None:
        bar = self.text.verticalScrollBar()
        position = bar.value()
        self.text.appendPlainText(text)
        bar.setValue(bar.maximum() if self.follow.isChecked() else position)
