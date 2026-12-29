"""The Events tab's page of all tracks."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core import live
from wf2_servergui.core.events import Event
from wf2_servergui.core.track_map import read_map
from wf2_servergui.core.tracks import Track

from .keys import ENTER, on_key
from .plain import plain
from .race_fields import MODES, mode_name, short_types
from .race_page import RacePage, text_label
from .race_table import HEADERS, MODE, RACE, TRACK
from .section import PADDING
from .title import Title
from .track_map import TrackMapView

if TYPE_CHECKING:
    from .events_tab import EventsTab


HINT = "Select a track to see its map. With Ctrl or Shift you can add several at once."


class TracksPage(RacePage):
    """All layouts, or those that allow a race type. The map of the selected one is at the right."""

    def __init__(self, tab: EventsTab) -> None:
        super().__init__(tab)
        self.shown_track: Track | None = None
        self.shown_tracks: list[Track] = []  # the rows
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.horizontalHeaderItem(RACE).setText("Race types")
        for column in range(len(HEADERS)):  # there are no rules to show
            self.table.setColumnHidden(column, column not in (TRACK, RACE))
        self.table.itemSelectionChanged.connect(self.select_track)
        self.table.setAccessibleName("Tracks")
        self.type_filter = QComboBox()
        self.type_filter.setAccessibleName("Race types to show")
        self.type_filter.setToolTip("Show only the layouts that allow a race type")
        self.type_filter.currentIndexChanged.connect(self.filter_tracks)
        self.weather = QComboBox()
        self.weather.setAccessibleName("Weather")
        self.weather.setToolTip("Weather for Play now. It lasts until the next track.")
        self.play_button = QPushButton("Play now")
        self.play_button.clicked.connect(self.play_track)
        self.add_button = QPushButton()
        self.add_button.setToolTip("Choose the event loop to add to")
        self.add_menu = QMenu(self)
        self.add_menu.aboutToShow.connect(self.fill_add_menu)
        self.add_button.setObjectName("primary")
        self.add_button.setMenu(self.add_menu)
        self.add_button.setProperty("opensMenu", True)  # room for the arrow
        self.map_button = QPushButton("Map")
        self.map_button.setToolTip("The map of the selected track, and Play now")
        self.map_button.clicked.connect(lambda: self.open_side())
        for widget in (self.type_filter, self.map_button, self.add_button):
            self.top.addWidget(widget)
        on_key(self.table, ENTER, self.open_add_menu)
        self.heading = Title()
        self.layout_name = text_label()
        self.layout_name.setObjectName("muted")
        self.map = TrackMapView()
        self.about = text_label()
        details = QWidget()
        layout = QVBoxLayout(details)
        layout.setContentsMargins(*PADDING)
        layout.setSpacing(10)
        for widget in (self.heading, self.layout_name, self.map):
            layout.addWidget(widget)
        row = QHBoxLayout()
        row.addWidget(self.weather, 1)
        row.addWidget(self.play_button)
        layout.addLayout(row)
        layout.addWidget(self.about)  # last: its height differs
        layout.addStretch()
        self.add_side(details, "All tracks")

    def leave(self) -> None:
        self.shown_track = None

    def set_tracks(self, tracks: list[Track]) -> None:
        allowed = {mode for track in tracks for mode in track.modes}
        with QSignalBlocker(self.type_filter):
            chosen = self.type_filter.currentData()
            self.type_filter.clear()
            self.type_filter.addItem("All race types", "")
            for mode in [*(m for m in MODES if m in allowed), *sorted(allowed - MODES.keys())]:
                self.type_filter.addItem(mode_name(mode), mode)
            self.type_filter.setCurrentIndex(max(self.type_filter.findData(chosen), 0))

    def show_tracks(self) -> None:
        mode = self.type_filter.currentData() or ""
        self.shown_tracks = [
            track for track in self.tab.tracks if not mode or mode in track.modes
        ]
        rows = [Event(track.id, mode, "", "", "") for track in self.shown_tracks]
        with QSignalBlocker(self.table):  # nothing is selected in the new rows
            self.show_rows("Tracks", "", rows)
        for row, track in enumerate(self.shown_tracks):
            item = self.table.item(row, RACE)
            item.setText(short_types(track.modes))
            item.setToolTip(plain(", ".join(map(mode_name, track.modes))))
            if len(track.modes) > 1:
                item.setData(MODE, "")  # no colour for several types
        self.table.setColumnHidden(RACE, bool(mode))
        self.count.setText(f"{len(rows)} layout{'' if len(rows) == 1 else 's'}")
        self.show_track()

    def filter_tracks(self) -> None:
        if self.tab.page is self:
            self.show_tracks()
            self.update_buttons()

    def selected_tracks(self) -> list[Track]:
        rows = sorted(index.row() for index in self.table.selectionModel().selectedRows())
        return [self.shown_tracks[row] for row in rows]

    def select_track(self) -> None:
        self.show_track()
        self.update_buttons()

    def show_track(self) -> None:
        """The map and text of the selected layout, if it is only one."""
        selected = self.selected_tracks()
        self.shown_track = track = selected[0] if len(selected) == 1 else None
        many = f"{len(selected)} tracks selected"
        self.heading.setText(track.venue if track else many if selected else "No track selected")
        self.layout_name.setText(track.layout if track else " ")
        self.about.setText(HINT)
        folder = self.tab.server_dir
        self.map.show_map(read_map(folder, track) if track and folder else None)
        if track:
            place = " · ".join(filter(None, (track.country, f"Id: {track.id}")))
            text = track.description or track.venue_description
            self.about.setText("\n\n".join(filter(None, (text, place))))
            self.weather.clear()
            self.weather.addItem("Any weather", "")
            for weather, name in self.tab.weathers(track.id).items():
                self.weather.addItem(name, weather)

    def open_add_menu(self) -> None:
        if self.selected_tracks() and self.add_button.isEnabled():
            self.add_button.showMenu()

    def fill_add_menu(self) -> None:
        """All event loops, the one in use first."""
        self.add_menu.clear()
        items, active = self.tab.loop_items, self.tab.active_loop()
        for name in sorted(items, key=lambda name: name != active):
            text = items[name].text(0).replace("&", "&&")
            self.add_menu.addAction(text, lambda name=name: self.add_races(name))

    def add_races(self, target: str) -> None:
        """Add the selected tracks to an event loop, or all that are shown."""
        try:
            loop = self.tab.open(target)
        except (OSError, ValueError) as error:
            self.tab.message.emit(f"{target} cannot be read: {error}")
            return
        mode = self.type_filter.currentData()
        tracks = self.selected_tracks() or self.shown_tracks
        numbers = [loop.add(track, mode) + 1 for track in tracks]
        races = f"race {numbers[0]}"
        if len(numbers) > 1:
            races = f"races {numbers[0]}-{numbers[-1]}"
        self.tab.message.emit(f"Added to {target} as {races}. Not saved yet.")
        self.tab.edited()

    def play_track(self) -> None:
        weather = self.weather.currentData()
        wanted = {"weather": weather} if weather else {}
        self.tab.change.emit(
            [f"level {self.shown_track.id}", *live.commands(wanted)],
            {"track": self.shown_track.id, **wanted},
        )

    def update_buttons(self) -> None:
        tab, one = self.tab, self.shown_track is not None
        self.play_button.setVisible(tab.can_send)
        self.play_button.setEnabled(one and not tab.changing)
        self.play_button.setToolTip(
            "Changes the track. Laps and other rules stay as they are, and so does the race type "
            "if the track allows it."
        )
        self.show_side(one or not self.compact)
        self.map_button.setVisible(self.compact)
        self.map_button.setEnabled(one)
        self.weather.setVisible(tab.can_send)
        self.weather.setEnabled(one)
        self.count.setVisible(not self.compact)
        self.add_button.setVisible(bool(self.shown_tracks))
        chosen = len(self.selected_tracks())
        what = {0: "all ", 1: ""}.get(chosen, f"{chosen} ")
        self.add_button.setMinimumWidth(0)
        self.add_button.setText("Add all to")
        self.add_button.setMinimumWidth(self.add_button.sizeHint().width())
        self.add_button.setText(f"Add {what}to")
        self.add_button.setEnabled(not tab.locked and bool(tab.loop_items))
