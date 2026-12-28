"""The length of a ban. The server counts minutes, and people days and hours."""

import re

from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QSpinBox, QWidget

HOUR, DAY = 60, 1440
STEP = 10  # minutes, below an hour
UNITS = {"m": 1, "min": 1, "minute": 1, "h": HOUR, "hour": HOUR, "d": DAY, "day": DAY}


def duration_text(minutes: int) -> str:
    """In days or hours only when that is exact."""
    for unit, name in ((DAY, "day"), (HOUR, "hour")):
        if minutes and minutes % unit == 0:
            count = minutes // unit
            return f"{count} {name}{'' if count == 1 else 's'}"
    return f"{minutes} min"


def parse_duration(text: str) -> int | None:
    """Minutes, also for a number without a unit. None if it is not a length."""
    match = re.fullmatch(r"\s*(\d+)\s*([a-z]*)\s*", text.lower())
    unit = match and UNITS.get(match[2].removesuffix("s") or "min")
    return int(match[1]) * unit if unit else None


class DurationBox(QSpinBox):
    """The value is in minutes."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(self.fontMetrics().horizontalAdvance("525599 min") + 36)

    def textFromValue(self, value: int) -> str:
        return duration_text(value)

    def valueFromText(self, text: str) -> int:
        minutes = parse_duration(text)
        return self.value() if minutes is None else minutes

    def validate(self, text: str, position: int) -> tuple:
        minutes = parse_duration(text)
        if minutes is not None and self.minimum() <= minutes <= self.maximum():
            return QValidator.State.Acceptable, text, position
        typing = re.fullmatch(r"\s*\d*\s*[a-z]*\s*", text.lower())
        state = QValidator.State.Intermediate if typing else QValidator.State.Invalid
        return state, text, position

    def stepBy(self, steps: int) -> None:
        """To the next whole day, hour or ten minutes."""
        value = self.value()
        for _ in range(abs(steps)):
            size = value if steps > 0 else value - 1
            unit = DAY if size >= DAY else HOUR if size >= HOUR else STEP
            value = (value // unit + 1) * unit if steps > 0 else (value - 1) // unit * unit
        self.setValue(value)
