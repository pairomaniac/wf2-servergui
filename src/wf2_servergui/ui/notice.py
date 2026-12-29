"""What the user should know, under the top bar: one row for each thing, with its own buttons."""

from html import escape

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import theme


class Notice(QFrame):
    """One row. A problem has a red edge. One that can be closed has a cross."""

    changed = Signal()

    def __init__(self, *buttons: QWidget, problem: bool = False, closable: bool = False) -> None:
        super().__init__()
        self.setObjectName("problem" if problem else "notice")
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.text = ""  # without the formatting
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 7, 16, 7)
        row.addWidget(self.label, 1)
        for button in buttons:
            row.addWidget(button)
        self.closed = False
        if closable:
            cross = QPushButton("×")
            cross.setObjectName("cross")
            theme.fit(cross, lambda: cross.setFixedWidth(theme.px(28)))
            cross.setToolTip("Hide for now")
            cross.setAccessibleName("Hide")
            cross.clicked.connect(self.close_row)
            row.addWidget(cross)
        self.say("")

    def close_row(self) -> None:
        self.closed = True
        self.hide()
        self.changed.emit()

    def say(self, title: str, text: str = "", when: bool = True) -> None:
        """What is the matter in bold, and then what to do. Hidden without a title or `when`.

        A closed one comes back when it has stopped applying and applies again.
        """
        applies = when and bool(title)
        self.closed = self.closed and applies
        self.text = ". ".join(filter(None, (title, text)))
        details = escape(text).replace("\n", "<br>")
        self.label.setText(f"<b>{escape(title)}</b>&nbsp; {details}")
        self.setVisible(applies and not self.closed)
        self.changed.emit()


class NoticeBar(QWidget):
    """Notices below each other. Each shows itself only when it has something to say."""

    def __init__(self, *rows: Notice) -> None:
        super().__init__()
        self.rows = rows
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)
        for row in rows:
            layout.addWidget(row)
            row.changed.connect(self.show_if_needed)
        self.show_if_needed()

    def show_if_needed(self) -> None:
        """Without a notice there is no empty edge either."""
        self.setVisible(any(not row.isHidden() for row in self.rows))

    def text(self) -> str:
        return "\n".join(row.text for row in self.rows if not row.isHidden())
