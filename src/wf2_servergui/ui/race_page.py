"""What the pages of the Events tab have in common: a title with buttons, a text and a list."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from wf2_servergui.core.events import Event, read_events

from .race_table import RaceTable
from .section import SidePanel
from .title import Title

if TYPE_CHECKING:
    from .events_tab import EventsTab


class RacePage(QWidget):
    """The tab holds the opened files and whether they can be changed."""

    def __init__(self, tab: EventsTab) -> None:
        super().__init__()
        self.tab = tab
        self.title = Title()
        self.badge = QLabel()
        self.badge.setObjectName("good")
        self.count = QLabel()
        self.count.setObjectName("muted")
        self.text = text_label()
        self.table = RaceTable()
        self.top = QHBoxLayout()
        self.top.addWidget(self.title)
        self.top.addWidget(self.badge)
        self.top.addWidget(self.count)
        self.top.addStretch(1)
        self.body = QVBoxLayout()
        self.body.addLayout(self.top)
        self.body.addWidget(self.text)
        self.body.addWidget(self.table, 1)
        self.columns = QHBoxLayout(self)
        self.columns.setContentsMargins(8, 0, 0, 0)
        self.columns.setSpacing(10)
        self.columns.addLayout(self.body, 1)
        self.badge.hide()
        self.hide()

    def add_side(self, page: QWidget) -> SidePanel:
        """The settings of what is selected, at the right."""
        side = SidePanel(page)
        self.columns.addWidget(side)
        return side

    def leave(self) -> None:
        """Another entry is about to be shown."""

    def update_buttons(self) -> None:
        """After a change to the files, the selection or the server's state."""

    def show_text(self, title: str, text: str) -> None:
        self.show_heading(title, text)
        self.count.hide()
        self.table.hide()

    def show_heading(self, title: str, text: str) -> None:
        self.title.setText(title)
        self.title.setToolTip(title)
        self.text.setText(text)
        self.text.setVisible(bool(text))

    def show_events(self, title: str, text: str, path: Path) -> None:
        try:
            events = read_events(path)
        except (OSError, ValueError) as error:
            self.show_text(title, f"{path.name} cannot be read: {error}")
            return
        self.show_rows(title, text, events)

    def show_rows(self, title: str, text: str, events: list[Event]) -> None:
        self.show_heading(title, text)  # hiding the list would lose the keyboard focus
        self.count.setText(f"{len(events)} race{'' if len(events) == 1 else 's'}")
        self.count.show()
        tracks = {track.id: track for track in self.tab.tracks}
        self.table.show_races(events, tracks, self.tab.car_names)
        self.table.show()


def text_label() -> QLabel:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def more_button() -> QPushButton:
    """For a menu with what is not needed often."""
    button = QPushButton("⋯")
    button.setObjectName("more")
    button.setAccessibleName("More")
    return button
