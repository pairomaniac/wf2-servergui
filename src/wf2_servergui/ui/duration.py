"""The length of a ban. The server counts minutes, and people days and hours."""

import re

from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QSpinBox, QWidget

HOUR, DAY = 60, 1440
STEP = 10  # minutes, below an hour
PART = r"\d+(?:[.,]\d+)?"
UNITS = {
    "m": 1, "min": 1, "minute": 1, "h": HOUR, "hour": HOUR, "d": DAY, "day": DAY,
    "w": 7 * DAY, "week": 7 * DAY,
}


def duration_text(minutes: int) -> str:
    """For example 7 days, 18 h 31 min or 1 d 1 h."""
    days, rest = divmod(minutes, DAY)
    hours, rest = divmod(rest, HOUR)
    parts = [(days, "d", "day"), (hours, "h", "hour"), (rest, "min", "min")]
    parts = [part for part in parts if part[0]] or parts[-1:]
    if len(parts) > 1:
        return " ".join(f"{count} {short}" for count, short, _ in parts)
    count, _, name = parts[0]
    return f"{count} {name}{'s' if count > 1 and name != 'min' else ''}"


def parse_duration(text: str) -> int | None:
    """Minutes. A number without a unit is minutes too. None if it is not a length."""
    text = text.lower()
    if not re.fullmatch(rf"\s*{PART}(\s*[a-z]+\s*{PART})*\s*[a-z]*\s*", text):
        return None
    total = 0.0
    for number, name in re.findall(rf"({PART})\s*([a-z]*)", text):
        unit = UNITS.get(name.removesuffix("s") or "min")
        if unit is None:
            return None
        total += float(number.replace(",", ".")) * unit
    return round(total)


class DurationBox(QSpinBox):
    """The value is in minutes. Text that is not a length brings back the value from before it.

    The value follows the typing, so "400 days" is 4 and 40 minutes on the way.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(self.fontMetrics().horizontalAdvance("364 d 23 h 59 min") + 36)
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
        typing = re.fullmatch(r"[\d.,a-z\s]*", text.lower())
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
