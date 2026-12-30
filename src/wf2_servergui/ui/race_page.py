"""What the pages of the Events tab have in common: a title with buttons, a text and a list."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from wf2_servergui.core.cups import MAX_CUPS
from wf2_servergui.core.events import Event, read_events

from . import theme
from .context_menu import ContextMenu, Source
from .entry_list import EntryList
from .keys import DELETE, on_key
from .plain import plain
from .race_table import RaceTable
from .row_button import selected
from .section import SidePanel, link
from .title import Title

if TYPE_CHECKING:
    from .events_tab import EventsTab


CHOOSER_WIDTH = 120  # of its text
FULL = f"The server takes {MAX_CUPS} cups at most"
NO_TRACKS = "The tracks were not found"
NO_LOOPS = "There are no event loops"


class RacePage(QWidget):
    """The tab holds the opened files and whether they can be changed."""

    side: QWidget | None = None
    editor: QWidget | None = None  # the tracks have none
    entries: EntryList  # all event loops or cups, on the page of their heading

    def __init__(self, tab: EventsTab) -> None:
        super().__init__()
        self.tab = tab
        self.compact = False  # the window is small: one part at a time, and no list on the left
        self.opened = False  # the settings are what is shown then
        self.has_side = False  # something is selected
        self.title = Title()
        self.chooser = QPushButton()  # instead of the title and the list on the left
        self.chooser.setMenu(tab.entries_menu)
        self.chooser.setProperty("opensMenu", True)
        theme.fit(self.chooser, self.fit_chooser)
        self.chooser.hide()
        self.badge = QLabel()
        self.badge.setObjectName("good")
        self.count = QLabel()
        self.count.setObjectName("muted")
        self.text = text_label()
        self.table = RaceTable()
        self.table.setAccessibleName("Races")
        self.top = QHBoxLayout()
        self.top.setSpacing(6)
        self.top.addWidget(self.title)
        self.top.addWidget(self.chooser)
        self.top.addWidget(self.badge)
        self.top.addWidget(self.count)
        self.top.addStretch(1)
        self.list_part = QWidget()
        self.body = QVBoxLayout(self.list_part)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(10)
        self.body.addLayout(self.top)
        self.body.addWidget(self.text)
        self.body.addWidget(self.table, 1)
        self.columns = QHBoxLayout(self)
        self.columns.setContentsMargins(8, 0, 0, 0)
        self.columns.setSpacing(12)
        self.columns.addWidget(self.list_part, 1)
        self.badge.hide()
        self.hide()

    def add_entries(self, name: str, headers: dict[str, bool]) -> None:
        """The list, with *Delete* above it. The page connects both."""
        self.entries = EntryList(headers)
        self.entries.setAccessibleName(name)
        self.entries.itemSelectionChanged.connect(self.update_buttons)
        self.entries.hide()
        self.delete_button = link("Delete", danger=True)
        self.open_action = QAction("Open", self)
        self.open_action.triggered.connect(self.entries.open_chosen)
        self.entries_actions = ContextMenu(
            self.entries, lambda: [self.open_action, self.delete_button]
        )
        on_key(self.entries, DELETE, self.delete_button.click)
        row = QHBoxLayout()
        row.addWidget(self.text, 1)
        row.addWidget(self.delete_button)
        self.body.insertLayout(1, row)
        self.body.insertWidget(self.body.indexOf(self.table), self.entries, 1)

    def add_side(self, page: QWidget, back: str, below: QPushButton | None = None) -> None:
        """The settings of what is selected, at the right. In a small window they fill the page.

        `below` is a button under them, where it moves nothing when it comes and goes.
        """
        self.back_button = link(f"‹ {back}")
        self.back_button.clicked.connect(lambda: self.open_side(False))
        self.previous_button, self.next_button = link("‹"), link("›")
        for button, name, step in (
            (self.previous_button, "Previous", -1),
            (self.next_button, "Next", 1),
        ):
            button.setAccessibleName(name)
            button.setToolTip(name)
            button.clicked.connect(
                lambda _=False, step=step: self.table.selectRow(selected(self.table) + step)
            )
        self.position = QLabel()
        self.navigation = QWidget()
        row = QHBoxLayout(self.navigation)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.back_button)
        row.addStretch()
        for widget in (self.previous_button, self.position, self.next_button):
            row.addWidget(widget)
        self.navigation.hide()
        self.side = QWidget()
        layout = QVBoxLayout(self.side)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self.navigation)
        layout.addWidget(SidePanel(page), 1)
        if below:
            layout.addWidget(below)
        self.columns.addWidget(self.side)
        leave = QShortcut(QKeySequence("Esc"), self.side)
        leave.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        leave.activated.connect(self.leave_side)

    def set_compact(self, compact: bool) -> None:
        """In a small window the races and the settings take turns."""
        self.compact = compact
        self.title.setVisible(not compact)
        self.chooser.setVisible(compact)
        self.columns.setContentsMargins(0 if compact else 8, 0, 0, 0)
        if self.side:
            self.navigation.setVisible(compact)
            if self.editor:
                self.editor.set_wide(compact)
            self.opened = False
            self.show_side(self.has_side)

    def open_side(self, opened: bool = True) -> None:
        """Show the settings instead of the list, or the list again. Only in a small window."""
        if self.compact:
            self.opened = opened
            self.show_side(self.has_side)
            (self.back_button if opened else self.table).setFocus()

    def enter(self) -> None:
        """Enter in the list on the left."""
        for each in (self.table, getattr(self, "entries", self.table)):
            if not each.isHidden():
                each.setFocus()

    def enter_side(self) -> None:
        """Enter in the list of races."""
        if self.has_side and self.editor and self.editor.isEnabled():
            self.open_side()
            self.editor.first.setFocus()

    def leave_side(self) -> None:
        self.open_side(False)
        self.table.setFocus()

    def show_side(self, has_side: bool) -> None:
        """The settings, if something is selected that has them."""
        self.has_side = has_side
        self.opened = self.opened and has_side
        self.list_part.setVisible(not (self.compact and self.opened))
        self.side.setVisible(has_side and (self.opened or not self.compact))
        row, count = selected(self.table), self.table.rowCount()
        self.position.setText(f"{row + 1} of {count}")
        self.previous_button.setEnabled(row > 0)
        self.next_button.setEnabled(row < count - 1)

    def entry_actions(self) -> list[Source]:
        """For the right-click menu of the list on the left."""
        return []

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
        self.title.setToolTip(plain(title))
        self.fit_chooser()
        self.chooser.setToolTip(plain(title))
        self.text.setText(text)
        self.text.setVisible(bool(text))

    def fit_chooser(self) -> None:
        width = theme.px(CHOOSER_WIDTH)
        self.chooser.setFixedWidth(width + theme.px(50))
        metrics = self.chooser.fontMetrics()
        short = metrics.elidedText(self.title.text(), Qt.TextElideMode.ElideRight, width)
        self.chooser.setText(short.replace("&", "&&"))

    def show_events(self, title: str, text: str, path: Path) -> None:
        try:
            events = read_events(path)
        except (OSError, ValueError) as error:
            self.show_text(title, f"{path.name} cannot be read: {error}")
            return
        self.show_rows(title, text, events)

    def show_rows(self, title: str, text: str, events: list[Event]) -> None:
        tracks = {track.id: track for track in self.tab.tracks}
        if tracks and (count := sum(bool(e.track) and e.track not in tracks for e in events)):
            text = (
                f"{text}{'. ' if text else ''}{count} race{' is' if count == 1 else 's are'} on "
                "unknown tracks. Without their mod the server skips them."
            )
        self.show_heading(title, text)  # hiding the list would lose the keyboard focus
        self.count.setText(f"{len(events)} race{'' if len(events) == 1 else 's'}")
        self.count.show()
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
