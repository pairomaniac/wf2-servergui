from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QMenu,
    QPushButton,
    QSpinBox,
)

from wf2_servergui.core.events import DAMAGE, FLAGS, EventLoop
from wf2_servergui.core.server_config import set_flag, split_flags
from wf2_servergui.core.tracks import Track

MODES = {
    "": "Default",
    "bangerrace": "Banger race",
    "deathmatch": "Deathmatch",
    "demolitionderby": "Demolition derby",
    "gauntlet": "Gauntlet",
    "lastmanstanding": "Last man standing",
    "suiciderace": "Suicide race",
    "waypointrace": "Waypoint race",
}
NUMBERS = {
    "laps": ("Laps", ""),
    "minutes": ("Time limit", " min"),
    "cars": ("Max cars (with bots)", ""),
    "bots": ("Bots", ""),
    "reset_delay": ("Car reset delay", " s"),
}
MAX_NUMBER = 2**31 - 1  # the highest that a QSpinBox takes
FLAG_LABELS = {
    "disable car resets": "No car resets",
    "disable wrong way limiter": "No wrong-way limiter",
    "disable upgrades": "No upgrades",
    "disable tuning": "No tuning",
    "disable off-board camera": "On-board view only",
    "disable class a": "No class A",
    "disable class b": "No class B",
    "disable class c": "No class C",
    "disable class d": "No class D",
}
FLAG_ROWS = 5
# Fields that can be copied to all races. The track and its race type are left out.
COPIED = {
    "ai_set": "Bot cars",
    "damage": "Damage",
    **{field: label for field, (label, _) in NUMBERS.items()},
    "flags": "Restrictions",
}


class EventEditor(QGroupBox):
    """The fields of one race."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.loop: EventLoop | None = None
        self.index = -1
        self.tracks: dict[str, Track] = {}
        self.choices: dict[str, dict[str, str]] = {
            "mode": MODES,
            "damage": {"": "Default", **DAMAGE},
            "ai_set": {},
        }

        self.track = QComboBox()
        self.track.currentIndexChanged.connect(self.write_track)
        self.combos = {field: QComboBox() for field in ("mode", "ai_set", "damage")}
        for field, combo in self.combos.items():
            combo.currentIndexChanged.connect(
                lambda _, field=field, combo=combo: self.write(field, combo.currentData())
            )
        for combo in (self.track, *self.combos.values()):  # long names must not widen the panel
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            combo.setMinimumContentsLength(18)
        self.numbers = {}
        for field, (_, suffix) in NUMBERS.items():
            box = QSpinBox()
            box.setSuffix(suffix)
            box.valueChanged.connect(lambda value, field=field: self.write(field, value))
            self.numbers[field] = box
        self.flags = {}
        for flag, label in FLAG_LABELS.items():
            check = QCheckBox(label)
            tip = f"Writes the flag: {flag}"
            if "class" in flag:
                tip += "\nWith all four classes ruled out, bots drive any car."
            check.setToolTip(tip)
            check.toggled.connect(lambda on, flag=flag: self.write_flag(flag, on))
            self.flags[flag] = check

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

        left, right = QFormLayout(), QFormLayout()
        left.addRow("Track", self.track)
        left.addRow("Race type", self.combos["mode"])
        left.addRow("Bot cars", self.combos["ai_set"])
        left.addRow("Damage", self.combos["damage"])
        left.addRow("", self.apply_button)
        for field, (label, _) in NUMBERS.items():
            right.addRow(label, self.numbers[field])
        columns = QHBoxLayout()
        columns.addLayout(left, 3)
        columns.addLayout(right, 2)
        checks = QGridLayout()
        for position, check in enumerate(self.flags.values()):
            checks.addWidget(check, position % FLAG_ROWS, position // FLAG_ROWS)
        checks.setRowStretch(FLAG_ROWS, 1)
        columns.addLayout(checks, 1)
        self.setLayout(columns)

    def set_game_data(self, tracks: list[Track], ai_sets: dict[str, str]) -> None:
        self.tracks = {track.id: track for track in tracks}
        self.choices["ai_set"] = {"": "Default", **ai_sets}

    def load(self, loop: EventLoop | None, index: int) -> None:
        self.loop = loop
        self.index = index
        if loop is None:
            return
        self.setTitle(f"Race {index + 1}")
        names = {track.id: f"{track.venue}: {track.layout}" for track in self.tracks.values()}
        fill(self.track, names, loop.get(index, "track"))
        track = self.tracks.get(loop.get(index, "track"))
        allowed = track.modes if track else ()
        self.choices["mode"] = {
            mode: label for mode, label in MODES.items() if not allowed or mode in ("", *allowed)
        }
        for field, combo in self.combos.items():
            fill(combo, self.choices[field], loop.get(index, field))
        for field, box in self.numbers.items():
            value = loop.get(index, field)
            low, high = loop.limits(field)
            with QSignalBlocker(box):
                set_number(box, low, high, value)
        flags = split_flags(loop.get(index, "flags"), FLAGS)[0]
        for flag, check in self.flags.items():
            with QSignalBlocker(check):
                check.setChecked(flag in flags)

    def write(self, field: str, value: str | int) -> None:
        self.loop.set(self.index, field, value)
        self.changed.emit()

    def write_flag(self, flag: str, on: bool) -> None:
        self.write("flags", set_flag(self.loop.get(self.index, "flags"), flag, on, FLAGS))

    def apply_to_all(self, copied: tuple[str, ...]) -> None:
        for field in copied:
            self.loop.apply_to_all(self.index, field)
        self.changed.emit()

    def write_track(self) -> None:
        track = self.tracks.get(self.track.currentData())
        if track:
            old = self.tracks.get(self.loop.get(self.index, "track"))
            self.loop.set_track(self.index, track, old)
            self.load(self.loop, self.index)
            self.changed.emit()


def set_number(box: QSpinBox, low: int, high: int, value: int) -> None:
    """A value outside the limits is shown too, as far as the box can."""
    value = max(-MAX_NUMBER, min(MAX_NUMBER, value))
    box.setRange(min(low, value), max(high, value))
    box.setValue(value)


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
