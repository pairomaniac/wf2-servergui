"""How the app groups its fields: panels with a thin border, and headings with a line after them."""

from PySide6.QtGui import QPainter, QPaintEvent, QPalette
from PySide6.QtWidgets import (
    QFrame,
    QGroupBox,
    QStyle,
    QStyleOptionGroupBox,
    QVBoxLayout,
)

GAP = 8  # between the heading and its line


class Section(QGroupBox):
    """A bold heading, a line to the right edge, and the fields below."""

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        super().paintEvent(event)
        if not self.title():
            return
        option = QStyleOptionGroupBox()
        self.initStyleOption(option)
        part = QStyle.SubControl.SC_GroupBoxLabel
        heading = self.style().subControlRect(
            QStyle.ComplexControl.CC_GroupBox, option, part, self
        )
        painter = QPainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.Mid))
        middle = heading.center().y()
        painter.drawLine(heading.right() + GAP, middle, self.width(), middle)


def panel(*sections: Section) -> QFrame:
    """The sections below each other. Free room stays empty at the bottom."""
    frame = QFrame()
    frame.setObjectName("panel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(12, 6, 12, 10)
    layout.setSpacing(8)
    for section in sections:
        section.layout().setContentsMargins(0, 0, 0, 0)  # in line with the heading
        layout.addWidget(section)
    layout.addStretch()
    return frame
