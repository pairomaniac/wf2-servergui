"""What the user should know, under the top bar: one row for each thing, with its own buttons."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget


class Notice(QFrame):
    """One row. A problem has a red edge."""

    def __init__(self, *buttons: QWidget, problem: bool = False) -> None:
        super().__init__()
        self.setObjectName("problem" if problem else "notice")
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 5, 12, 5)
        row.addWidget(self.label, 1)
        for button in buttons:
            row.addWidget(button)
        self.say("")

    def say(self, text: str, when: bool = True) -> None:
        """The row is hidden without a text, or when it does not apply."""
        self.label.setText(text)
        self.setVisible(when and bool(text))


class NoticeBar(QWidget):
    def __init__(self, *rows: Notice) -> None:
        super().__init__()
        self.rows = rows
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(1)
        for row in rows:
            layout.addWidget(row)

    def text(self) -> str:
        return "\n".join(row.label.text() for row in self.rows if not row.isHidden())


def running_note(what: str) -> QLabel:
    """For the top of a page that is locked while the server runs."""
    note = QLabel(f"The server is running. Stop it to edit {what}.")
    note.setObjectName("muted")
    note.hide()
    return note
