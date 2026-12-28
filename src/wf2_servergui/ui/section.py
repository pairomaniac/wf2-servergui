"""How the app groups its fields: panels with a thin border, and headings with a line after them."""

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QPainter, QPaintEvent, QPalette, QResizeEvent
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyleOptionGroupBox,
    QVBoxLayout,
    QWidget,
)

GAP = 8  # between the heading and its line
SIDE_WIDTH = 310


class Section(QGroupBox):
    """A bold heading, a line to the right edge, and the fields below.

    A button for the whole section can be at the end of the line.
    """

    def __init__(self, title: str = "", button: QPushButton | None = None) -> None:
        super().__init__(title)
        self.button = button
        if button:
            button.setParent(self)

    def heading_rect(self):
        option = QStyleOptionGroupBox()
        self.initStyleOption(option)
        part = QStyle.SubControl.SC_GroupBoxLabel
        return self.style().subControlRect(QStyle.ComplexControl.CC_GroupBox, option, part, self)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        super().paintEvent(event)
        if not self.title():
            return
        heading = self.heading_rect()
        painter = QPainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.Mid))
        middle = heading.center().y()
        end = self.button.x() - GAP if self.button else self.width()
        painter.drawLine(heading.right() + GAP, middle, end, middle)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.button:
            self.button.adjustSize()
            top = max(0, self.heading_rect().center().y() - self.button.height() // 2)
            self.button.move(self.width() - self.button.width(), top)


def panel(*sections: Section) -> QFrame:
    """The sections below each other. Free room stays empty at the bottom."""
    frame = QFrame()
    frame.setObjectName("panel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(12, 6, 12, 10)
    layout.setSpacing(8)
    for section in sections:
        layout.addWidget(section)
        section.layout().setContentsMargins(0, 0, 0, 0)  # in line with the heading
    layout.addStretch()
    return frame


class SidePanel(QScrollArea):
    """The settings of what is selected. As wide as its fields need, and it scrolls if too high."""

    def __init__(self, page: QWidget) -> None:
        super().__init__()
        self.setObjectName("panel")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        page.setObjectName("side")
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWidget(page)

    def sizeHint(self) -> QSize:  # noqa: N802
        bar = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
        needed = self.widget().minimumSizeHint().width() + bar + 2 * self.frameWidth()
        return QSize(max(SIDE_WIDTH, needed), 200)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.sizeHint().width(), 80)

    def eventFilter(self, watched, event: QEvent) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.LayoutRequest:  # the fields may need another width
            self.updateGeometry()
        return super().eventFilter(watched, event)


def labelled(label: str, *widgets: QWidget) -> QWidget:
    """A label above its field. Hide the result to hide both."""
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(2)
    text = QLabel(label)
    text.setObjectName("muted")
    text.setBuddy(widgets[0])
    layout.addWidget(text)
    for widget in widgets:
        layout.addWidget(widget)
        widget.setAccessibleName(label)
    return box


def pairs(*fields: QWidget) -> QGridLayout:
    """Two columns of the same width."""
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(10)
    grid.setVerticalSpacing(6)
    for number, each in enumerate(fields):
        grid.addWidget(each, number // 2, number % 2, Qt.AlignmentFlag.AlignTop)
    grid.setColumnStretch(0, 1)
    grid.setColumnStretch(1, 1)
    return grid


def link(text: str, danger: bool = False) -> QPushButton:
    """A button without a frame, for an action beside what it acts on."""
    button = QPushButton(text)
    button.setObjectName("dangerLink" if danger else "link")
    return button
