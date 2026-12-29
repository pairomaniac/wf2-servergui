"""The settings of the selected race, at the right of the Events tab."""

from collections.abc import Callable
from typing import TypeVar

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.cars import ALL
from wf2_servergui.core.events import FLAGS, ORDERS, SEQUENTIAL, EventLoop
from wf2_servergui.core.presets import CARS, DEFAULT, RACE, same
from wf2_servergui.core.server_config import set_flag, split_flags
from wf2_servergui.core.tracks import ALL_CARS, SINGLES, Track

from .car_rules import CarsDialog, summary
from .presets import PresetButton, PresetMenu
from .race_fields import (
    CHASE,
    CLASSES,
    MIXED,
    MODES,
    NUMBERS,
    OPTIONS,
    ORDER_NAMES,
    ORDER_TIP,
    RUNNERS_TIP,
    WAYPOINTS,
    fill,
    mode_name,
    name_auto,
    set_mixed,
    set_number,
)
from .section import (
    PADDING,
    ROWS,
    Dropdown,
    Section,
    labelled,
    link,
    pairs,
    set_beside,
    two_parts,
)
from .title import Title

Value = TypeVar("Value")
ONE_CAR = "one car"  # an entry of the bot cars, not a value in the file

PRESET_CONTENT = (
    "Saves everything but the track, race type and weather."
)

class EventEditor(QWidget):
    """The settings of the selected races. A change goes to all of them."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.loop: EventLoop | None = None
        self.index = -1
        self.rows: list[int] = []  # the selected races
        self.tracks: dict[str, Track] = {}
        self.damages: dict[str, str] = {}
        self.car_names: dict[str, str] = {}
        self.car_sets: dict[str, str] = {}
        self.single_cars: dict[str, str] = {}

        self.heading = Title()
        self.duplicate_button = link("Duplicate")
        self.remove_button = link("Delete", danger=True)
        self.cup_button = link("Make a cup…")
        self.cup_button.hide()
        self.add_button = link("Add to")
        self.add_button.setToolTip("Copies go to the end of another event loop")
        self.add_menu = QMenu(self)
        self.add_button.setMenu(self.add_menu)
        self.add_button.setProperty("opensMenu", True)
        self.presets = PresetMenu(
            self, RACE, self.preset, self.use_preset, PRESET_CONTENT, self.preset_text
        )
        self.preset_button = PresetButton(
            self.presets, lambda name: name or ("Custom" if self.preset() else MIXED)
        )
        self.preset_field = labelled("Preset", self.preset_button)
        self.changed.connect(self.presets.show_name)
        self.car_presets = PresetMenu(
            self, CARS, self.cars, self.use_cars,
            describe=lambda rules: summary(rules, self.car_names),
            by_hand=("Choose cars…", self.edit_cars),
        )

        self.venue = Dropdown()
        self.venue.setMaxVisibleItems(20)
        self.first = self.venue  # for the keyboard
        self.venue.currentIndexChanged.connect(self.write_venue)
        self.track = Dropdown()
        self.track.currentIndexChanged.connect(self.write_track)
        self.mode = Dropdown()
        self.mode.currentIndexChanged.connect(
            lambda: self.write("mode", self.mode.currentData())
        )
        self.car_set = Dropdown()
        self.car_set.setMaxVisibleItems(20)
        self.car_set.setToolTip("Allowed cars and car classes go before this")
        self.car_set.currentIndexChanged.connect(self.write_car_set)
        self.car = Dropdown()
        self.car.setMaxVisibleItems(12)
        self.car.currentIndexChanged.connect(lambda: self.write("ai_set", self.car.currentData()))
        self.damage = Dropdown()
        self.damage.currentIndexChanged.connect(
            lambda: self.write("damage", self.damage.currentData())
        )
        self.order = Dropdown()
        self.order.setToolTip(ORDER_TIP)
        self.order.currentIndexChanged.connect(
            lambda: self.write("order", self.order.currentData())
        )
        # Long names must not widen the panel.
        for combo in (
            self.venue, self.track, self.mode, self.car_set, self.car, self.damage, self.order
        ):
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            combo.setMinimumContentsLength(8)
        self.numbers = {}
        for name, (_, suffix) in NUMBERS.items():
            box = QSpinBox()
            box.setSuffix(suffix)
            box.valueChanged.connect(lambda value, name=name: self.write(name, value))
            self.numbers[name] = box
        self.numbers["runners"].setToolTip(RUNNERS_TIP)
        self.flags = {}
        for flag, (label, _, tip) in OPTIONS.items():
            check = QCheckBox(label)
            check.setToolTip(tip)
            check.checkStateChanged.connect(
                lambda state, flag=flag: self.write_flag(flag, state == Qt.CheckState.Unchecked)
            )
            self.flags[flag] = check
        self.classes = {}
        for flag, letter in CLASSES.items():
            button = QPushButton(letter)
            button.setObjectName("choice")
            button.setCheckable(True)
            button.setMinimumWidth(34)
            button.toggled.connect(lambda on, flag=flag: self.write_flag(flag, not on))
            self.classes[flag] = button
        self.class_note = note(
            "No car fits only class A, so bots ignore this."
        )
        self.flag_note = note("")
        self.cars_button = PresetButton(self.car_presets, self.cars_text)

        head = QHBoxLayout()
        head.setSpacing(2)
        head.addWidget(self.heading)
        head.addStretch(1)
        for button in (
            self.cup_button, self.add_button, self.duplicate_button, self.remove_button
        ):
            head.addWidget(button)
        race, cars, allowed = QWidget(), Section("Cars"), Section("Allowed")
        fields = {name: labelled(label, self.numbers[name]) for name, (label, _) in NUMBERS.items()}
        self.runners = fields["runners"]
        self.order_field = labelled("Waypoint order", self.order)
        for field in (self.runners, self.order_field):
            keep = field.sizePolicy()
            keep.setRetainSizeWhenHidden(True)
            field.setSizePolicy(keep)
        self.fields = fields | {
            "order": self.order_field, "damage": labelled("Damage", self.damage)
        }
        self.layout_field = labelled("Layout", self.track)
        self.venue_field = labelled("Track", self.venue)
        self.mode_field = labelled("Race type", self.mode)
        self.for_many = False
        self.hidden: tuple[str, ...] = ()  # fields that this window does not have
        self.race_grid = pairs(
            fields["laps"],
            fields["minutes"],
            fields["bots"],
            fields["cars"],
            self.fields["damage"],
            fields["reset_delay"],
        )
        race.setLayout(self.race_grid)
        cars_layout = QVBoxLayout(cars)
        cars_layout.setSpacing(ROWS)
        bots_drive = labelled("Bots drive", self.car_set, self.car)
        cars_layout.addLayout(
            pairs(
                bots_drive,
                labelled("Allowed cars", self.cars_button),
            )
        )
        classes = QWidget()
        row = QHBoxLayout(classes)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        label = QLabel("Classes")
        label.setObjectName("muted")
        row.addWidget(label)
        row.addStretch()
        for button in self.classes.values():
            row.addWidget(button)
        cars_layout.addWidget(classes)
        cars_layout.addWidget(self.class_note)
        checks = QGridLayout(allowed)
        checks.setHorizontalSpacing(12)
        checks.setVerticalSpacing(6)
        for number, check in enumerate(self.flags.values()):
            checks.addWidget(check, number // 2, number % 2)
        checks.addWidget(self.flag_note, len(self.flags), 0, 1, 2)
        for column in (0, 1):
            checks.setColumnStretch(column, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*PADDING)
        layout.setSpacing(ROWS)
        layout.addLayout(head)
        layout.addWidget(self.preset_field)
        for section in (race, cars, allowed):
            section.layout().setContentsMargins(0, 0, 0, 0)
        # Runners and the waypoint order share a place and go with the race type. Nothing moves.
        where = pairs(self.venue_field, self.layout_field, self.mode_field, self.runners)
        where.addWidget(self.order_field, 1, 1, Qt.AlignmentFlag.AlignTop)
        self.parts = two_parts([where, race], [cars, allowed])
        layout.addLayout(self.parts)
        layout.addStretch()

    def set_for_many(self, hidden: tuple[str, ...]) -> None:
        """Only the rules, for races that are not made yet. Without the fields that are hidden."""
        self.for_many, self.hidden = True, hidden
        self.presets.skip = hidden
        for widget in (
            self.heading,
            self.add_button,
            self.duplicate_button,
            self.remove_button,
            self.preset_field,
            self.venue_field,
            self.mode_field,
            *(self.fields[name] for name in hidden),
        ):
            widget.hide()
        left = [each for name, each in self.fields.items() if name not in hidden]
        for number, each in enumerate(left):  # without holes
            self.race_grid.addWidget(each, number // 2, number % 2, Qt.AlignmentFlag.AlignTop)

    def set_wide(self, wide: bool) -> None:
        set_beside(self.parts, wide)

    def set_game_data(
        self, tracks: list[Track], ai_sets: dict[str, str], damage: dict[str, str]
    ) -> None:
        self.damages = damage
        self.tracks = {track.id: track for track in tracks}
        self.car_sets = {path: name for path, name in ai_sets.items() if SINGLES not in path}
        self.single_cars = {path: name for path, name in ai_sets.items() if SINGLES in path}

    def load(self, loop: EventLoop | None, index: int, rows: list[int] | None = None) -> None:
        """Show a race, or several. Values that the app does not know are shown as they are."""
        self.loop = loop
        self.index = index
        self.rows = rows or [index]
        if loop is None:
            return
        many = len(self.rows) > 1
        self.heading.setText(f"{len(self.rows)} races" if many else f"Race {index + 1}")
        self.presets.where = self.car_presets.where = (
            f"in {len(self.rows)} races" if many else "here"
        )
        self.show_track()
        mode = self.shared(self.mode_of)
        modes = self.modes()
        fill(self.mode, {each: mode_name(each) for each in modes}, mode)
        self.mode_field.setEnabled(bool(modes))
        self.mode_field.setToolTip("" if modes else "These tracks have no race type in common")
        damage = self.shared(lambda row: loop.get(row, "damage") or "normal")
        fill(self.damage, self.damages, damage)
        self.show_car_set()
        for field in self.numbers:
            self.show_number(field)
        order = self.shared(loop.order)
        fill(self.order, {o: n for o, n in ORDER_NAMES.items() if n != "None" or o == order}, order)
        self.show_teams()
        self.show_flags()
        self.show_cars()
        self.presets.show_name()

    def shared(self, read: Callable[[int], Value]) -> Value | None:
        """What the selected races have in common, or None if they differ."""
        first, *others = [read(row) for row in self.rows]
        return first if all(other == first for other in others) else None

    def show_track(self) -> None:
        """Only one race at a time can get another track."""
        many = len(self.rows) > 1
        ids = [self.loop.get(row, "track") for row in self.rows]
        track = self.tracks.get(ids[0])
        venues = {track.venue_id: track.venue for track in self.tracks.values()}
        places = {self.tracks[each].venue_id if each in self.tracks else each for each in ids}
        fill(self.venue, venues, places.pop() if len(places) == 1 else None)
        layouts = {
            other.id: other.layout
            for other in self.tracks.values()
            if track and other.venue_id == track.venue_id
        }
        fill(self.track, layouts, (track.id if track else "") if len({*ids}) == 1 else None)
        self.layout_field.setVisible(track is not None or many)
        for field in (self.venue_field, self.layout_field):
            field.setEnabled(not many)

    def modes(self) -> list[str]:
        """The race types that the tracks of all selected races allow."""
        tracks = [self.tracks.get(self.loop.get(row, "track")) for row in self.rows]
        allowed = [track.modes for track in tracks if track and track.modes]
        first = allowed[0] if allowed else tuple(MODES)
        return [mode for mode in first if all(mode in others for others in allowed)]

    def mode_of(self, row: int) -> str:
        """What the server uses when the file has no value."""
        track = self.tracks.get(self.loop.get(row, "track"))
        usual = track.modes[0] if track and track.modes else ""
        return self.loop.get(row, "mode") or usual

    def show_car_set(self) -> None:
        cars = self.shared(lambda row: self.loop.get(row, "ai_set") or ALL_CARS)
        one = self.shared(lambda row: self.loop.get(row, "ai_set") in self.single_cars)
        sets = self.car_sets | ({ONE_CAR: "One car"} if self.single_cars else {})
        fill(self.car_set, sets, ONE_CAR if one else cars)
        fill(self.car, self.single_cars, cars if one else "")
        self.car.setVisible(bool(one))

    def show_number(self, field: str) -> None:
        box, (low, high) = self.numbers[field], self.loop.limits(field)
        value = self.shared(lambda row: self.loop.get(row, field))
        with QSignalBlocker(box):
            if value is None:
                set_mixed(box, low, high)
                return
            set_number(box, low, high, value)
            if field == "runners":
                name_auto(box)
            else:
                box.setSpecialValueText("")

    def preset(self) -> dict[str, object]:
        """Everything but the track, the race type and the weather. Nothing if the races differ."""
        if self.loop is None or not all(0 <= row < len(self.loop.items) for row in self.rows):
            return {}
        first, *others = [self.loop.rules(row) for row in self.rows]
        return first if all(same(RACE, first, other) for other in others) else {}

    def preset_text(self, values: dict[str, object]) -> str:
        """What a preset sets, for the menu and its tooltips."""
        parts = [
            f"{values[name]} {word}{'s' if plural and values[name] != 1 else ''}"
            for name, word, plural in (
                ("laps", "lap", True), ("minutes", "min", False), ("bots", "bot", True)
            )
            if name in values
        ]
        if "cars" in values:
            parts.append(f"max {values['cars']} cars")
        if "damage" in values:
            damage = values["damage"] or "normal"
            parts.append(f"damage {self.damages.get(damage, damage)}")
        if values.get("order", SEQUENTIAL) != SEQUENTIAL:
            parts.append(f"waypoints {ORDER_NAMES.get(values['order'], values['order']).lower()}")
        if "flags" in values and (flags := split_flags(values["flags"], FLAGS)[0]):
            parts.append(", ".join(sorted(flags)))
        if "cars_allowed" in values:
            parts.append(summary(values["cars_allowed"], {}).lower())
        return ", ".join(parts)

    def use_preset(self, values: dict[str, object]) -> None:
        """For all selected races."""
        for row in self.rows:
            self.use_preset_in(row, values)
        self.load(self.loop, self.index, self.rows)
        self.changed.emit()

    def use_preset_in(self, row: int, values: dict[str, object]) -> None:
        for name, value in values.items():
            if name in self.hidden:
                continue
            if name == "cars_allowed":
                if self.loop.cars(row):  # rules that are not known stay
                    self.loop.set_cars(row, *value)
            elif name == "flags":  # those that are not known stay
                wanted = split_flags(value, FLAGS)[0]
                for flag in FLAGS:
                    flags = self.loop.get(row, "flags")
                    self.loop.set(row, "flags", set_flag(flags, flag, flag in wanted, FLAGS))
            else:
                self.loop.set(row, name, value)

    def car_rules(self) -> list[tuple[str, set[str]] | None]:
        """Of each selected race."""
        if self.loop is None or not all(0 <= row < len(self.loop.items) for row in self.rows):
            return []
        return [self.loop.cars(row) for row in self.rows]

    def cars(self) -> tuple[str, set[str]] | None:
        """Nothing if the races differ, or if the rules are not known."""
        rules = self.car_rules()
        return rules[0] if rules and all(each == rules[0] for each in rules) else None

    def cars_text(self, name: str) -> str:
        if name and name != DEFAULT:
            return name
        rules = self.cars()
        if rules is None and any(self.car_rules()):
            return MIXED
        return summary(rules, self.car_names)

    def edit_cars(self) -> None:
        text = "In a cup, the cup's own list counts instead."
        if any(
            flag in CLASSES
            for row in self.rows
            for flag in split_flags(self.loop.get(row, "flags"), FLAGS)[0]
        ):
            text += " Car class counts too."
        dialog = CarsDialog(self, self.cars() or (ALL, set()), self.car_names, text)
        if dialog.exec():
            self.use_cars(dialog.box.rules())

    def use_cars(self, rules: tuple[str, set[str]]) -> None:
        """For all selected races. Rules that are not known stay."""
        rule, cars = rules
        rules = (rule, cars) if rule != ALL and cars else (ALL, set())
        changed = [
            row for row, now in zip(self.rows, self.car_rules(), strict=True)
            if now is not None and now != rules
        ]
        for row in changed:
            self.loop.set_cars(row, *rules)
        if changed:
            self.show_cars()
            self.changed.emit()

    def show_cars(self) -> None:
        if self.loop is not None:
            self.cars_button.setEnabled(any(self.car_rules()))
            self.car_presets.show_name()

    def show_flags(self) -> None:
        found = [split_flags(self.loop.get(row, "flags"), FLAGS) for row in self.rows]
        off = {flag: sum(flag in flags for flags, _ in found) for flag in FLAGS}
        for flag, check in self.flags.items():
            some = 0 < off[flag] < len(found)
            with QSignalBlocker(check):
                check.setTristate(some)  # else a click could go back to it
                state = Qt.CheckState
                check.setCheckState(
                    state.PartiallyChecked if some
                    else state.Unchecked if off[flag] else state.Checked
                )
        others = dict.fromkeys(
            each
            for flags, unknown in found
            for each in (*flags, *([unknown] if unknown else []))
            if each not in self.flags and each not in self.classes
        )
        self.flag_note.setText(f"Other flags, kept as they are: {', '.join(others)}")
        self.flag_note.setVisible(bool(others))
        # The server ignores the classes when none is allowed.
        only = [
            allowed[0]
            for flags, _ in found
            if len(allowed := [flag for flag in self.classes if flag not in flags]) == 1
        ]
        for flag, button in self.classes.items():
            some = 0 < off[flag] < len(found)
            with QSignalBlocker(button):
                button.setChecked(not off[flag])
            button.setEnabled(bool(off[flag]) or flag not in only)
            name = f"Class {CLASSES[flag]}"
            button.setAccessibleName(f"{name}, allowed in some of the races" if some else name)
            button.setToolTip(
                f"{name} is allowed in some of these races. Press to allow it in all." if some
                else f"Pressed in, class {CLASSES[flag]} cars are allowed"
            )
            if button.property("mixed") != some:
                button.setProperty("mixed", some)
                button.style().unpolish(button)
                button.style().polish(button)
        # Seen with the tested build: a later one may have such cars.
        self.class_note.setVisible(self.loop.strict and "disable class a" in only)

    def show_teams(self) -> None:
        """For several races only if all have the same race type."""
        mode = self.mode.currentData()
        bad = self.loop is not None and any(self.loop.order(row) not in ORDERS for row in self.rows)
        self.runners.setVisible(self.for_many or mode == CHASE)
        self.order_field.setVisible(self.for_many or mode == WAYPOINTS or (bad and mode != CHASE))

    def write(self, field: str, value: str | int) -> None:
        for row in self.rows:
            self.loop.set(row, field, value)
        if field == "mode":
            self.show_teams()
        elif field in self.numbers and self.numbers[field].specialValueText() == MIXED:
            self.show_number(field)
        self.changed.emit()

    def write_flag(self, flag: str, on: bool) -> None:
        for row in self.rows:
            flags = self.loop.get(row, "flags")
            self.loop.set(row, "flags", set_flag(flags, flag, on, FLAGS))
        self.show_flags()
        self.changed.emit()

    def write_car_set(self) -> None:
        one = self.car_set.currentData() == ONE_CAR
        self.car.setVisible(one)
        if one:
            fill(self.car, self.single_cars, next(iter(self.single_cars)))
        self.write("ai_set", (self.car if one else self.car_set).currentData())

    def write_venue(self) -> None:
        """Take the venue's first layout."""
        venue = self.venue.currentData()
        tracks = (track for track in self.tracks.values() if track.venue_id == venue)
        self.set_track(next(tracks, None))

    def write_track(self) -> None:
        self.set_track(self.tracks.get(self.track.currentData()))

    def set_track(self, track: Track | None) -> None:
        if track:
            old = self.tracks.get(self.loop.get(self.index, "track"))
            self.loop.set_track(self.index, track, old)
            self.load(self.loop, self.index)
            self.changed.emit()


def note(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label
