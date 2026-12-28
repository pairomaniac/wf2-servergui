from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.cars import ALL
from wf2_servergui.core.events import FLAGS, EventLoop
from wf2_servergui.core.server_config import set_flag, split_flags
from wf2_servergui.core.tracks import ALL_CARS, SINGLES, Track

from .car_rules import CarsDialog, summary
from .section import Section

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
    "cars": ("Max cars (with bots)", ""),
    "bots": ("Bots", ""),
    "reset_delay": ("Car reset delay", " s"),
    "runners": ("Runners (Chase)", " %"),
}
CHASE = "gauntlet"  # the only race type with teams
RUNNERS_TIP = "Share of the cars that are runners. The others chase them. Auto is half."
MAX_NUMBER = 2**31 - 1  # the highest that a QSpinBox takes
OPTIONS = {  # flag: (label, tooltip)
    "disable car resets": ("No car resets", "Players cannot reset their car during the race."),
    "disable wrong way limiter": (
        "No wrong-way limiter",
        "No countdown or limiting for driving the wrong way.",
    ),
    "disable upgrades": ("No upgrades", "Part upgrades are not allowed."),
    "disable tuning": ("No tuning", "Tuning is not allowed."),
    "disable off-board camera": (
        "On-board view only",
        "Players cannot use the cameras outside the car.",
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
    "flags": "Restrictions and car classes",
}


class EventEditor(Section):
    """The fields of one race."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.loop: EventLoop | None = None
        self.index = -1
        self.tracks: dict[str, Track] = {}
        self.choices: dict[str, dict[str, str]] = {"mode": MODES, "damage": {}}
        self.car_names: dict[str, str] = {}
        self.car_sets: dict[str, str] = {}
        self.single_cars: dict[str, str] = {}

        self.venue = QComboBox()
        self.venue.setMaxVisibleItems(20)
        self.venue.currentIndexChanged.connect(self.write_venue)
        self.track = QComboBox()
        self.track.currentIndexChanged.connect(self.write_track)
        self.car_set = QComboBox()
        self.car_set.setMaxVisibleItems(20)
        self.car_set.setToolTip("Allowed cars and car classes go before this")
        self.car_set.currentIndexChanged.connect(self.write_car_set)
        self.car = QComboBox()
        self.car.setMaxVisibleItems(12)
        self.car.currentIndexChanged.connect(lambda: self.write("ai_set", self.car.currentData()))
        self.combos = {field: QComboBox() for field in ("mode", "damage")}
        for field, combo in self.combos.items():
            combo.currentIndexChanged.connect(
                lambda _, field=field, combo=combo: self.write(field, combo.currentData())
            )
        # Long names must not widen the panel.
        for combo in (self.venue, self.track, self.car_set, self.car, *self.combos.values()):
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            combo.setMinimumContentsLength(12)
        self.numbers = {}
        for field, (_, suffix) in NUMBERS.items():
            box = QSpinBox()
            box.setSuffix(suffix)
            box.valueChanged.connect(lambda value, field=field: self.write(field, value))
            self.numbers[field] = box
        self.numbers["runners"].setToolTip(RUNNERS_TIP)
        self.flags = {}
        for flag, (label, tip) in OPTIONS.items():
            check = QCheckBox(label)
            check.setToolTip(tip)
            check.toggled.connect(lambda on, flag=flag: self.write_flag(flag, on))
            self.flags[flag] = check
        self.classes = {}
        for flag, letter in CLASSES.items():
            check = QCheckBox(letter)
            check.setToolTip(f"Unticked, class {letter} cars are not allowed")
            check.toggled.connect(lambda on, flag=flag: self.write_flag(flag, not on))
            self.classes[flag] = check
        self.class_note = QLabel(
            "No car fits only class A now. For bots, this and Allowed cars then do nothing."
        )
        self.class_note.setWordWrap(True)

        self.cars_button = QPushButton()
        self.cars_button.clicked.connect(self.edit_cars)
        # Shown by the Events tab, beside the other buttons for the selected race.
        self.apply_button = QPushButton("Apply to all races")
        menu = QMenu(self)
        for label, copied in (
            *((label, (field,)) for field, label in COPIED.items()),
            ("All of these", tuple(COPIED)),
        ):
            if len(copied) > 1:
                menu.addSeparator()
            menu.addAction(label).triggered.connect(
                lambda _=False, copied=copied: self.apply_to_all(copied)
            )
        self.apply_button.setMenu(menu)
        self.apply_button.setProperty("opensMenu", True)  # room for the arrow

        left, right = QFormLayout(), QFormLayout()
        left.addRow("Track", side_by_side(self.venue, self.track))
        left.addRow("Race type", self.combos["mode"])
        left.addRow("Bot cars", side_by_side(self.car_set, self.car))
        left.addRow("Damage", self.combos["damage"])
        left.addRow("Allowed cars", self.cars_button)
        left.addRow("Car classes", side_by_side(*self.classes.values()))
        left.addRow(self.class_note)
        for field, (label, _) in NUMBERS.items():
            right.addRow(label, self.numbers[field])
        columns = QHBoxLayout()
        columns.addLayout(left, 3)
        columns.addSpacing(10)
        columns.addLayout(right, 2)
        columns.addSpacing(10)
        checks = QVBoxLayout()
        for check in self.flags.values():
            checks.addWidget(check)
        checks.addStretch()
        columns.addLayout(checks, 1)
        columns.setContentsMargins(0, 0, 0, 0)
        self.setLayout(columns)

    def set_game_data(
        self, tracks: list[Track], ai_sets: dict[str, str], damage: dict[str, str]
    ) -> None:
        self.choices["damage"] = damage
        self.tracks = {track.id: track for track in tracks}
        self.car_sets = {path: name for path, name in ai_sets.items() if SINGLES not in path}
        self.single_cars = {path: name for path, name in ai_sets.items() if SINGLES in path}

    def load(self, loop: EventLoop | None, index: int) -> None:
        self.loop = loop
        self.index = index
        if loop is None:
            return
        self.setTitle(f"Race {index + 1}")
        track = self.tracks.get(loop.get(index, "track"))
        venues = {track.venue_id: track.venue for track in self.tracks.values()}
        fill(self.venue, venues, track.venue_id if track else loop.get(index, "track"))
        layouts = {
            other.id: other.layout
            for other in self.tracks.values()
            if track and other.venue_id == track.venue_id
        }
        fill(self.track, layouts, track.id if track else "")
        self.track.setVisible(track is not None)
        allowed = track.modes if track else ()
        self.choices["mode"] = {mode: mode_name(mode) for mode in allowed or MODES}
        # What the server uses when the file has no value.
        usual = {"mode": allowed[0] if allowed else "", "damage": "normal"}
        for field, combo in self.combos.items():
            fill(combo, self.choices[field], loop.get(index, field) or usual[field])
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
        self.show_teams()
        self.show_flags()
        self.cars_button.setText(summary(loop.cars(index), self.car_names) + "…")

    def edit_cars(self) -> None:
        limited = not all(check.isChecked() for check in self.classes.values())
        dialog = CarsDialog(self, self.loop.cars(self.index), self.car_names, limited)
        if not dialog.exec():
            return
        rule, cars = dialog.box.rules()
        rules = (rule, cars) if rule != ALL and cars else (ALL, set())
        if rules != self.loop.cars(self.index):
            self.loop.set_cars(self.index, *rules)
            self.cars_button.setText(summary(rules, self.car_names) + "…")
            self.changed.emit()

    def show_flags(self) -> None:
        flags = split_flags(self.loop.get(self.index, "flags"), FLAGS)[0]
        for flag, check in self.flags.items():
            with QSignalBlocker(check):
                check.setChecked(flag in flags)
        allowed = [flag for flag in self.classes if flag not in flags]
        for flag, check in self.classes.items():
            with QSignalBlocker(check):
                check.setChecked(flag in allowed)
            # The server ignores the classes when none is allowed.
            check.setEnabled(allowed != [flag])
        # Seen with the tested build: a later one may have such cars.
        self.class_note.setVisible(self.loop.strict and allowed == ["disable class a"])

    def show_teams(self) -> None:
        self.numbers["runners"].setEnabled(self.combos["mode"].currentData() == CHASE)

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


def side_by_side(*widgets: QWidget) -> QHBoxLayout:
    row = QHBoxLayout()
    for widget in widgets:
        row.addWidget(widget, 1)
    return row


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
