"""The settings of the selected race, at the right of the Events tab."""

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
from wf2_servergui.core.presets import CARS, RACE, name_of, saved
from wf2_servergui.core.server_config import set_flag, split_flags
from wf2_servergui.core.tracks import ALL_CARS, DERBIES, SINGLES, Track

from .car_rules import CarsDialog, summary
from .presets import PresetMenu
from .section import (
    PADDING,
    ROWS,
    Dropdown,
    Section,
    ShortButton,
    labelled,
    link,
    pairs,
    set_beside,
    two_parts,
)
from .title import Title

MODES = {  # as the game shows them: no readable file has these names
    "bangerrace": "Banger Racing",
    "deathmatch": "Deathmatch",
    "demolitionderby": "Demolition Derby",
    "gauntlet": "Chase",
    "lastmanstanding": "Last Man Standing",
    "suiciderace": "Suicide Racing",
    "waypointrace": "Waypoint Race",
}
NUMBERS = {
    "laps": ("Laps", ""),
    "minutes": ("Time limit", " min"),
    "cars": ("Max cars, with bots", ""),
    "bots": ("Bots", ""),
    "reset_delay": ("Car reset delay", " s"),
    "runners": ("Runners (Chase)", " %"),
}
CHASE = "gauntlet"  # the only race type with teams
WAYPOINTS = "waypointrace"  # the only race type with waypoints to collect
ORDER_NAMES = dict(zip(ORDERS, ("Sequential", "Random", "Free", "None"), strict=True))
ORDER_TIP = "The order in which the waypoints are collected"
RUNNERS_TIP = "Share of the cars that are runners. The others chase them. Auto is half."
MAX_NUMBER = 2**31 - 1  # the highest that a QSpinBox takes
OPTIONS = {  # flag: (label when it is off, short text when it is on, tooltip)
    "disable upgrades": ("Upgrades", "No upgrades", "Players can use part upgrades."),
    "disable tuning": ("Tuning", "No tuning", "Players can tune their cars."),
    "disable car resets": (
        "Car resets",
        "No car resets",
        "Players can reset their car during the race.",
    ),
    "disable off-board camera": (
        "Outside camera",
        "On-board view only",
        "Players can use the cameras outside the car.",
    ),
    "disable wrong way limiter": (
        "Wrong-way limiter",
        "No wrong-way limiter",
        "A countdown and limiting for driving the wrong way.",
    ),
}
CLASSES = {f"disable class {letter}": letter.upper() for letter in "abcd"}
ONE_CAR = "one car"  # an entry of the bot cars, not a value in the file
# Fields that can be copied to all races. The track and its race type are left out.
COPIED = {
    "ai_set": "Bot cars",
    "cars_allowed": "Allowed cars",
    "damage": "Damage",
    **{field: label for field, (label, _) in NUMBERS.items()},
    "order": "Waypoint order",
    "flags": "Car classes and what is allowed",
}

PRESET_CONTENT = (
    "Saves the laps, time limit, bots, max cars, damage, car reset delay, runners,\n"
    "the waypoint order, the cars of the bots, the allowed cars and what is allowed.\n"
    "Not the track, the race type and the weather."
)

class EventEditor(QWidget):
    """The settings of one race."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.loop: EventLoop | None = None
        self.index = -1
        self.tracks: dict[str, Track] = {}
        self.damages: dict[str, str] = {}
        self.car_names: dict[str, str] = {}
        self.car_sets: dict[str, str] = {}
        self.single_cars: dict[str, str] = {}

        self.heading = Title()
        self.duplicate_button = link("Duplicate")
        self.remove_button = link("Remove", danger=True)
        self.apply_menu = QMenu("Apply to all races", self)
        for label, copied in (
            *((label, (field,)) for field, label in COPIED.items()),
            ("All of these", tuple(COPIED)),
        ):
            if len(copied) > 1:
                self.apply_menu.addSeparator()
            self.apply_menu.addAction(label).triggered.connect(
                lambda _=False, copied=copied: self.apply_to_all(copied)
            )
        self.more_button = link("⋯")
        self.more_button.setAccessibleName("More")
        menu = QMenu(self)
        menu.addMenu(self.apply_menu)
        self.presets = PresetMenu(
            self, RACE, self.preset, self.use_preset, PRESET_CONTENT, self.preset_text
        )
        menu.addMenu(self.presets)
        menu.aboutToShow.connect(self.presets.show_name)
        self.more_button.setMenu(menu)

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
            check.toggled.connect(lambda on, flag=flag: self.write_flag(flag, not on))
            self.flags[flag] = check
        self.classes = {}
        for flag, letter in CLASSES.items():
            button = QPushButton(letter)
            button.setObjectName("choice")
            button.setCheckable(True)
            button.setMinimumWidth(34)
            button.setAccessibleName(f"Class {letter}")
            button.setToolTip(f"Pressed in, class {letter} cars are allowed")
            button.toggled.connect(lambda on, flag=flag: self.write_flag(flag, not on))
            self.classes[flag] = button
        self.class_note = note(
            "No car fits only class A now. For bots, this and Allowed cars then do nothing."
        )
        self.flag_note = note("")
        self.cars_button = ShortButton()
        self.cars_button.clicked.connect(self.edit_cars)

        head = QHBoxLayout()
        head.setSpacing(2)
        head.addWidget(self.heading)
        head.addStretch(1)
        for button in (self.duplicate_button, self.remove_button, self.more_button):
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
        cars_layout.addLayout(
            pairs(
                labelled("Bots drive", self.car_set, self.car),
                labelled("Allowed cars", self.cars_button),
            )
        )
        row = QHBoxLayout()
        row.setSpacing(4)
        label = QLabel("Classes")
        label.setObjectName("muted")
        row.addWidget(label)
        row.addStretch()
        for button in self.classes.values():
            row.addWidget(button)
        cars_layout.addLayout(row)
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
            self.duplicate_button,
            self.remove_button,
            self.more_button,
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

    def load(self, loop: EventLoop | None, index: int) -> None:
        """Show a race. Values that the app does not know are shown as they are."""
        self.loop = loop
        self.index = index
        if loop is None:
            return
        self.heading.setText(f"Race {index + 1}")
        track = self.tracks.get(loop.get(index, "track"))
        venues = {track.venue_id: track.venue for track in self.tracks.values()}
        fill(self.venue, venues, track.venue_id if track else loop.get(index, "track"))
        layouts = {
            other.id: other.layout
            for other in self.tracks.values()
            if track and other.venue_id == track.venue_id
        }
        fill(self.track, layouts, track.id if track else "")
        self.layout_field.setVisible(track is not None)
        allowed = track.modes if track else ()
        # What the server uses when the file has no value.
        mode = loop.get(index, "mode") or (allowed[0] if allowed else "")
        fill(self.mode, {each: mode_name(each) for each in allowed or MODES}, mode)
        fill(self.damage, self.damages, loop.get(index, "damage") or "normal")
        cars = loop.get(index, "ai_set") or ALL_CARS
        one = cars in self.single_cars
        sets = self.car_sets | ({ONE_CAR: "One car"} if self.single_cars else {})
        fill(self.car_set, sets, ONE_CAR if one else cars)
        fill(self.car, self.single_cars, cars if one else "")
        self.car.setVisible(one)
        for field, box in self.numbers.items():
            value = loop.get(index, field)
            low, high = loop.limits(field)
            with QSignalBlocker(box):
                set_number(box, low, high, value)
        name_auto(self.numbers["runners"])
        order = loop.order(index)
        fill(self.order, {o: n for o, n in ORDER_NAMES.items() if n != "None" or o == order}, order)
        self.show_teams()
        self.show_flags()
        self.show_cars()

    def show_many(self, count: int) -> None:
        """With several races selected only *Duplicate* and *Remove* work."""
        if count > 1:
            self.heading.setText(f"{count} races")
        for number in range(self.parts.count()):
            self.parts.itemAt(number).widget().setEnabled(count <= 1)
        self.more_button.setEnabled(count <= 1)

    def preset(self) -> dict[str, object]:
        """Everything but the track, the race type and the weather."""
        if self.loop is None or not 0 <= self.index < len(self.loop.items):
            return {}
        return self.loop.rules(self.index)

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
        for name, value in values.items():
            if name in self.hidden:
                continue
            if name == "cars_allowed":
                if self.loop.cars(self.index):  # rules that are not known stay
                    self.loop.set_cars(self.index, *value)
            elif name == "flags":  # those that are not known stay
                wanted = split_flags(value, FLAGS)[0]
                for flag in FLAGS:
                    flags = self.loop.get(self.index, "flags")
                    self.loop.set(self.index, "flags", set_flag(flags, flag, flag in wanted, FLAGS))
            else:
                self.loop.set(self.index, name, value)
        self.load(self.loop, self.index)
        self.changed.emit()

    def edit_cars(self) -> None:
        limited = not all(check.isChecked() for check in self.classes.values())
        text = "A cup with its own list of cars uses that one instead."
        if limited:
            text += (
                " The car classes of this race count too. If the two leave no car, bots drive any."
            )
        dialog = CarsDialog(self, self.loop.cars(self.index), self.car_names, text)
        if not dialog.exec():
            return
        rule, cars = dialog.box.rules()
        rules = (rule, cars) if rule != ALL and cars else (ALL, set())
        if rules != self.loop.cars(self.index):
            self.loop.set_cars(self.index, *rules)
            self.show_cars()
            self.changed.emit()

    def show_cars(self) -> None:
        if self.loop is None:
            return
        cars = self.loop.cars(self.index)
        text, name = summary(cars, self.car_names), name_of(CARS, cars, saved())
        self.cars_button.setText(f"{name.replace('&', '&&') or text}…")
        self.cars_button.setToolTip(f"{name}: {text}" if name else text)

    def show_flags(self) -> None:
        flags, unknown = split_flags(self.loop.get(self.index, "flags"), FLAGS)
        for flag, check in self.flags.items():
            with QSignalBlocker(check):
                check.setChecked(flag not in flags)
        others = [flag for flag in flags if flag not in self.flags and flag not in self.classes]
        others += [unknown] if unknown else []
        self.flag_note.setText(f"Other flags, kept as they are: {', '.join(others)}")
        self.flag_note.setVisible(bool(others))
        allowed = [flag for flag in self.classes if flag not in flags]
        for flag, check in self.classes.items():
            with QSignalBlocker(check):
                check.setChecked(flag in allowed)
            # The server ignores the classes when none is allowed.
            check.setEnabled(allowed != [flag])
        # Seen with the tested build: a later one may have such cars.
        self.class_note.setVisible(self.loop.strict and allowed == ["disable class a"])

    def show_teams(self) -> None:
        mode = self.mode.currentData()
        self.runners.setVisible(self.for_many or mode == CHASE)
        bad = self.loop is not None and self.loop.order(self.index) not in ORDERS
        self.order_field.setVisible(self.for_many or mode == WAYPOINTS or (bad and mode != CHASE))

    def write(self, field: str, value: str | int) -> None:
        self.loop.set(self.index, field, value)
        if field == "mode":
            self.show_teams()
        self.changed.emit()

    def write_flag(self, flag: str, on: bool) -> None:
        self.write("flags", set_flag(self.loop.get(self.index, "flags"), flag, on, FLAGS))
        self.show_flags()

    def write_car_set(self) -> None:
        one = self.car_set.currentData() == ONE_CAR
        self.car.setVisible(one)
        if one:
            fill(self.car, self.single_cars, next(iter(self.single_cars)))
        self.write("ai_set", (self.car if one else self.car_set).currentData())

    def apply_to_all(self, copied: tuple[str, ...]) -> None:
        for field in copied:
            self.loop.apply_to_all(self.index, field)
        self.changed.emit()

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


def mode_name(mode: str) -> str:
    return MODES.get(mode, f"{mode} (unknown)")


def short_types(modes: tuple[str, ...]) -> str:
    """All derbies are allowed together, and their three names are long."""
    names = ["Derby"] if set(modes) == set(DERBIES) else map(mode_name, modes)
    return ", ".join(names)


def note(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


def set_number(box: QSpinBox, low: int, high: int, value: int) -> None:
    """A value outside the limits is shown too, as far as the box can."""
    value = max(-MAX_NUMBER, min(MAX_NUMBER, value))
    box.setRange(min(low, value), max(high, value))
    box.setValue(value)


def name_auto(runners: QSpinBox) -> None:
    """Qt shows the text at the lowest value, which is below 0 if the file has such a value."""
    runners.setSpecialValueText("Auto" if runners.minimum() == 0 else "")


def fill(combo: QComboBox, choices: dict[str, str], current: str) -> None:
    """A value that is not among the choices is kept and shown as it is. Without one, "Choose…"."""
    with QSignalBlocker(combo):
        combo.clear()
        for value, label in choices.items():
            combo.addItem(label, value)
        combo.setPlaceholderText("Choose…")  # shown while nothing is selected
        if current and current not in choices:
            name = f"{MODES[current]} (not here)" if current in MODES else f"{current} (unknown)"
            combo.addItem(name, current)
        combo.setCurrentIndex(combo.findData(current))
