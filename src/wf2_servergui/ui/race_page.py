"""What the pages of the Events tab have in common: a title with buttons, a text and a list."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QModelIndex, QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.events import Event, read_events
from wf2_servergui.core.tracks import DERBIES, Track

from .event_editor import MODES

if TYPE_CHECKING:
    from .events_tab import EventsTab

HEADERS = ["#", "Track", "Layout", "Race", "Laps", "Time", "Bots"]


class Title(QLabel):
    """One line that is cut with an ellipsis, so that a long name does not widen the window."""

    def __init__(self) -> None:
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        font = self.font()
        font.setPointSizeF(font.pointSizeF() * 1.4)
        font.setBold(True)
        self.setFont(font)

    def minimumSizeHint(self) -> QSize:
        return QSize(1, super().minimumSizeHint().height())

    def paintEvent(self, _event) -> None:  # noqa: N802
        text = self.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, self.width()
        )
        flags = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        QPainter(self).drawText(self.rect(), flags, text)


class RacePage(QWidget):
    """The tab holds the opened files and whether they can be changed."""

    def __init__(self, tab: EventsTab) -> None:
        super().__init__()
        self.tab = tab
        self.title = Title()
        self.text = text_label()
        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)

        self.top = QHBoxLayout()
        self.top.addWidget(self.title, 1)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(8, 0, 0, 0)
        self.body.addLayout(self.top)
        self.body.addWidget(self.text)
        self.body.addWidget(self.table, 1)
        self.hide()

    def leave(self) -> None:
        """Another entry is about to be shown."""

    def update_buttons(self) -> None:
        """After a change to the files, the selection or the server's state."""

    def show_text(self, title: str, text: str) -> None:
        self.title.setText(title)
        self.text.setText(text)
        self.text.setVisible(bool(text))
        self.table.hide()

    def show_events(self, title: str, text: str, path: Path) -> None:
        try:
            events = read_events(path)
        except (OSError, ValueError) as error:
            self.show_text(title, f"{path.name} cannot be read: {error}")
            return
        self.show_rows(title, text, events)

    def show_rows(self, title: str, text: str, events: list[Event]) -> None:
        count = f"{len(events)} race{'' if len(events) == 1 else 's'}"
        self.show_text(title, "\n\n".join(filter(None, (text, count))))
        tracks = {track.id: track for track in self.tab.tracks}
        # Otherwise Qt selects another row when the current one goes away.
        self.table.setCurrentIndex(QModelIndex())
        self.table.clearSelection()
        self.table.setRowCount(len(events))
        for row, event in enumerate(events):
            for column, value in enumerate(self.row(event, tracks.get(event.track))):
                item = QTableWidgetItem(str(row + 1) if column == 0 else value)
                item.setToolTip(event.track)
                self.table.setItem(row, column, item)
        self.table.show()

    def row(self, event: Event, track: Track | None) -> list[str]:
        mode = event.mode or (track.modes[0] if track and track.modes else "")
        return [
            "",
            track.venue if track else event.track,
            track.layout if track else "",
            MODES.get(mode, mode),
            "–" if mode in DERBIES else event.laps,
            f"{event.minutes} min" if event.minutes else "",
            event.bots or "–",
        ]


def text_label() -> QLabel:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def button_row(actions: dict) -> tuple[QHBoxLayout, dict[str, QPushButton]]:
    """One button for each label. The last one removes something."""
    row, buttons = QHBoxLayout(), {}
    for label, action in actions.items():
        button = buttons[label] = QPushButton(label)
        button.clicked.connect(lambda _=False, action=action: action())
        row.addWidget(button)
    buttons[label].setObjectName("danger")
    return row, buttons


def update_row(
    buttons: dict[str, QPushButton], position: int, count: int, locked: bool
) -> None:
    """For a row that begins with up and down. Position is -1 if nothing is selected."""
    up, down, *_ = buttons.values()
    for button in buttons.values():
        button.setEnabled(position >= 0 and not locked)
    up.setEnabled(position > 0 and not locked)
    down.setEnabled(0 <= position < count - 1 and not locked)
