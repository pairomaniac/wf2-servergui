from dataclasses import replace

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QWidget,
)

from wf2_servergui.core.events import DAMAGE, EventLoop
from wf2_servergui.core.live import Race

from .event_editor import NUMBERS, fill, set_number


class RaceDialog(QDialog):
    """Changes the race that the server is on. The event loop's file stays as it is."""

    def __init__(self, parent: QWidget, race: Race, title: str, weathers: dict[str, str]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Current race")
        self.old = race
        form = QFormLayout(self)
        form.addRow(QLabel(title))
        self.combos = {"weather": QComboBox(), "damage": QComboBox()}
        fill(self.combos["weather"], weathers, race.weather)
        fill(self.combos["damage"], DAMAGE, race.damage)
        form.addRow("Weather", self.combos["weather"])
        form.addRow("Damage", self.combos["damage"])
        self.numbers = {}
        for field in ("laps", "cars", "bots"):
            box = self.numbers[field] = QSpinBox()
            set_number(box, *EventLoop.LIMITS[field], getattr(race, field))
            form.addRow(NUMBERS[field][0], box)
        note = QLabel("For this race only. The next one in the event loop has its own rules.")
        note.setWordWrap(True)
        form.addRow(note)
        button = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(button.Ok | button.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def race(self) -> Race:
        chosen = {field: combo.currentData() for field, combo in self.combos.items()}
        numbers = {field: box.value() for field, box in self.numbers.items()}
        known = {field: value for field, value in chosen.items() if value is not None}
        return replace(self.old, **known, **numbers)
