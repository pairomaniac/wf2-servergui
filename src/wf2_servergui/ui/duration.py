"""The length of a ban. The server counts minutes, and people days and hours."""

import re

from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QSpinBox, QWidget

HOUR, DAY = 60, 1440
STEP = 10  # minutes, below an hour
UNITS = {
    "m": 1, "min": 1, "minute": 1, "h": HOUR, "hour": HOUR, "d": DAY, "day": DAY,
    "w": 7 * DAY, "week": 7 * DAY,
}


def duration_text(minutes: int) -> str:
    """In days or hours only when that is exact."""
    for unit, name in ((DAY, "day"), (HOUR, "hour")):
        if minutes and minutes % unit == 0:
            count = minutes // unit
            return f"{count} {name}{'' if count == 1 else 's'}"
    return f"{minutes} min"


def parse_duration(text: str) -> int | None:
    """Minutes, also for a number without a unit. None if it is not a length."""
    match = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*([a-z]*)\s*", text.lower())
    unit = match and UNITS.get(match[2].removesuffix("s") or "min")
    return round(float(match[1].replace(",", ".")) * unit) if unit else None


class DurationBox(QSpinBox):
    """The value is in minutes. Text that is not a length brings back the value from before it.

    The value follows the typing, so "400 days" is 4 and 40 minutes on the way.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(self.fontMetrics().horizontalAdvance("525599 min") + 36)
        self.before = self.value()
        self.editingFinished.connect(self.finished)

    def finished(self) -> None:
        self.before = self.value()

    def setValue(self, value: int) -> None:
        super().setValue(value)
        self.before = self.value()

    def textFromValue(self, value: int) -> str:
        return duration_text(value)

    def valueFromText(self, text: str) -> int:
        minutes = parse_duration(text)
        return self.before if minutes is None else minutes

    def fixup(self, text: str) -> str:
        """Too long or too short becomes the limit."""
        minutes = parse_duration(text)
        if minutes is None:
            minutes = self.before
        return duration_text(max(self.minimum(), min(self.maximum(), minutes)))

    def validate(self, text: str, position: int) -> tuple:
        minutes = parse_duration(text)
        if minutes is not None and self.minimum() <= minutes <= self.maximum():
            return QValidator.State.Acceptable, text, position
        typing = re.fullmatch(r"\s*\d*[.,]?\d*\s*[a-z]*\s*", text.lower())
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
