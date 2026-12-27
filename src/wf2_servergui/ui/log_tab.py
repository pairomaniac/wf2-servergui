from pathlib import Path

from PySide6.QtCore import Signal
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


class LogTab(QWidget):
    command = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.reader: LogReader | None = None
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.follow = QCheckBox("Follow")
        self.follow.setChecked(True)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setMaximumBlockCount(5000)
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.line = QLineEdit()
        self.line.setPlaceholderText("Console command. Replies appear in the server's own window.")
        self.line.returnPressed.connect(self.send)
        self.button = QPushButton("Send")
        self.button.clicked.connect(self.send)
        top = QHBoxLayout()
        top.addWidget(self.note, 1)
        top.addWidget(self.follow)
        bottom = QHBoxLayout()
        bottom.addWidget(self.line)
        bottom.addWidget(self.button)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.text)
        layout.addLayout(bottom)

    def send(self) -> None:
        if self.button.isEnabled() and self.line.text().strip():
            self.command.emit(self.line.text())
            self.line.clear()

    def set_can_send(self, can_send: bool) -> None:
        self.line.setEnabled(can_send)
        self.button.setEnabled(can_send)

    def set_file(self, path: Path | None) -> None:
        if path is None:
            self.reader = None
            self.text.clear()
            self.note.setText("No log file. Give it a name in the Server tab.")
        elif self.reader is None or self.reader.path != path:
            self.reader = LogReader(path)
            self.text.clear()
            self.update_text()

    def update_text(self) -> None:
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
            bar = self.text.verticalScrollBar()
            position = bar.value()
            self.text.appendPlainText(text.rstrip("\n"))
            bar.setValue(bar.maximum() if self.follow.isChecked() else position)
