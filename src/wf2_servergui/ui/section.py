"""How the app groups its fields: panels with a thin border, and headings with a line after them."""

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QPainter, QPaintEvent, QPalette, QResizeEvent
from PySide6.QtWidgets import (
    QBoxLayout,
    QComboBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QScrollBar,
    QSizePolicy,
    QStyle,
    QStyleOptionButton,
    QStyleOptionComboBox,
    QStyleOptionGroupBox,
    QStylePainter,
    QTableWidget,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .plain import plain

GAP = 8  # between the heading and its line
SIDE_WIDTH = 344
PADDING = (16, 12, 16, 16)  # inside a panel
ROWS = 12  # between fields below each other
SECTIONS = 18  # between groups of fields


class Dropdown(QComboBox):
    """A name that does not fit ends in an ellipsis, and the tooltip has all of it."""

    def showPopup(self) -> None:  # noqa: N802
        """The list is as wide as its longest name, also when the field is not."""
        view = self.view()
        bar = view.verticalScrollBar().sizeHint().width()
        need = view.sizeHintForColumn(0) + 2 * view.frameWidth()
        need += bar if self.count() > self.maxVisibleItems() else 0
        view.setMinimumWidth(min(need, self.screen().availableGeometry().width()))
        super().showPopup()

    def shown_text(self) -> str:
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        part = QStyle.SubControl.SC_ComboBoxEditField
        kind = QStyle.ComplexControl.CC_ComboBox
        room = self.style().subControlRect(kind, option, part, self).width()
        return self.fontMetrics().elidedText(
            self.currentText(), Qt.TextElideMode.ElideRight, room
        )

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        if self.currentIndex() < 0 or self.shown_text() == self.currentText():
            super().paintEvent(event)
            return
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        option.currentText = self.shown_text()
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option)

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.ToolTip and self.shown_text() != self.currentText():
            QToolTip.showText(event.globalPos(), plain(self.currentText()), self)
            return True
        return super().event(event)


ARROW = 20  # what the arrow of a menu takes from the text


class ShortButton(QPushButton):
    """For a text of any length: it never widens its place, and ends in an ellipsis if it is cut."""

    def __init__(self) -> None:
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def shown_text(self) -> str:
        option = QStyleOptionButton()
        self.initStyleOption(option)
        part = QStyle.SubElement.SE_PushButtonContents
        room = self.style().subElementRect(part, option, self).width()
        if self.menu():
            room -= theme.px(ARROW)
        return self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, room)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = self.shown_text()
        QStylePainter(self).drawControl(QStyle.ControlElement.CE_PushButton, option)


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
        self.place_button()

    def place_button(self) -> None:
        """At the end of the line. Call it when the button has another text."""
        if self.button:
            self.button.adjustSize()
            top = max(0, self.heading_rect().center().y() - self.button.height() // 2)
            self.button.move(self.width() - self.button.width(), top)


def panel(*sections: Section) -> QFrame:
    """The sections below each other. Free room stays empty at the bottom."""
    frame = QFrame()
    frame.setObjectName("panel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(*PADDING)
    layout.setSpacing(SECTIONS)
    for section in sections:
        layout.addWidget(section)
        section.layout().setContentsMargins(0, 0, 0, 0)  # in line with the heading
    layout.addStretch()
    return frame


class QuietBar(QScrollBar):
    """Keeps its place, but shows nothing when there is nothing to scroll."""

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        if self.maximum() > self.minimum():
            super().paintEvent(event)


class Scroll(QScrollArea):
    """Its page keeps its width, whether it has to scroll or not."""

    def __init__(self, page: QWidget) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.setWidget(page)
        self.setVerticalScrollBar(QuietBar())
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)


class SidePanel(Scroll):
    """The settings of what is selected. As wide as its fields need, and it scrolls if too high."""

    def __init__(self, page: QWidget) -> None:
        super().__init__(page)
        self.setObjectName("panel")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        page.setObjectName("side")
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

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
    layout.setSpacing(4)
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
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(ROWS)
    for number, each in enumerate(fields):
        grid.addWidget(each, number // 2, number % 2, Qt.AlignmentFlag.AlignTop)
    grid.setColumnStretch(0, 1)
    grid.setColumnStretch(1, 1)
    return grid


def two_parts(first: list, second: list) -> QBoxLayout:
    """The widgets and layouts of the first below each other, and then those of the second.

    A direction from left to right puts the two beside each other.
    """
    parts = QBoxLayout(QBoxLayout.Direction.TopToBottom)
    parts.setSpacing(SECTIONS)
    for contents in (first, second):
        part = QWidget()
        layout = QVBoxLayout(part)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(ROWS)
        for each in contents:
            if isinstance(each, QWidget):
                layout.addWidget(each)
            else:
                layout.addLayout(each)
        parts.addWidget(part, 1, Qt.AlignmentFlag.AlignTop)
    return parts


def set_beside(parts: QBoxLayout, beside: bool) -> None:
    ways = QBoxLayout.Direction
    parts.setDirection(ways.LeftToRight if beside else ways.TopToBottom)
    parts.setSpacing(28 if beside else SECTIONS)


def set_tone(label: QLabel, tone: str) -> None:
    """The colour of a changing text. The style sheet has them.

    "good": done or up to date. "warn": waits for the user. "bad": failed. "quiet": nothing to do.
    """
    if label.property("tone") != tone:
        label.setProperty("tone", tone)
        label.style().unpolish(label)
        label.style().polish(label)


def set_main(button: QPushButton, main: bool) -> None:
    """Orange, for the one thing to press next."""
    name = "primary" if main else ""
    if button.objectName() != name:
        button.setObjectName(name)
        button.style().unpolish(button)
        button.style().polish(button)


def fit_rows(table: QTableWidget) -> None:
    header = table.verticalHeader()
    theme.fit(table, lambda: header.setDefaultSectionSize(table.fontMetrics().height() + 16))


def roomy(layout: QLayout) -> None:
    """The edges and gaps of a dialog."""
    layout.setContentsMargins(16, 16, 16, 16)
    layout.setSpacing(ROWS)


def resize_to(window: QWidget, width: int, height: int) -> None:
    """Larger with larger text, but not beyond what the screen has room for."""
    room = window.screen().availableGeometry()
    width = max(width, min(theme.px(width), room.width() - 60))
    window.resize(width, min(theme.px(height), room.height() - 60))


def link(text: str, danger: bool = False) -> QPushButton:
    """A button without a frame, for an action beside what it acts on."""
    button = QPushButton(text)
    button.setObjectName("dangerLink" if danger else "link")
    return button
