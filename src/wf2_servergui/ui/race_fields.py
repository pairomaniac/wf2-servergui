"""What a race's fields are called, and how its values are put into them."""

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QComboBox, QSpinBox

from wf2_servergui.core.events import ORDERS
from wf2_servergui.core.tracks import DERBIES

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
MIXED = "Mixed"  # shown where the selected races differ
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


def mode_name(mode: str) -> str:
    return MODES.get(mode, f"{mode} (unknown)")


def short_types(modes: tuple[str, ...]) -> str:
    """All derbies are allowed together, and their three names are long."""
    names = ["Derby"] if set(modes) == set(DERBIES) else map(mode_name, modes)
    return ", ".join(names)


def set_number(box: QSpinBox, low: int, high: int, value: int) -> None:
    """A value outside the limits is shown too, as far as the box can."""
    value = max(-MAX_NUMBER, min(MAX_NUMBER, value))
    box.setRange(min(low, value), max(high, value))
    box.setValue(value)


def set_mixed(box: QSpinBox, low: int, high: int) -> None:
    """The text is at a value below the lowest one, which nobody can pick."""
    box.setRange(low - 1, high)
    box.setSpecialValueText(MIXED)
    box.setValue(low - 1)


def name_auto(runners: QSpinBox) -> None:
    """Qt shows the text at the lowest value, which is below 0 if the file has such a value."""
    runners.setSpecialValueText("Auto" if runners.minimum() == 0 else "")


def fill(combo: QComboBox, choices: dict[str, str], current: str | None) -> None:
    """A value that is not among the choices is kept and shown as it is. Without one, "Choose…".

    None is for races that differ.
    """
    with QSignalBlocker(combo):
        combo.clear()
        for value, label in choices.items():
            combo.addItem(label, value)
        # Shown while nothing is selected.
        combo.setPlaceholderText(MIXED if current is None else "Choose…")
        if current and current not in choices:
            name = f"{MODES[current]} (not here)" if current in MODES else f"{current} (unknown)"
            combo.addItem(name, current)
        combo.setCurrentIndex(combo.findData(current))
        combo.setEnabled(combo.count() > 0)  # grey if there is nothing to choose
