"""Current race…: change the race that the server runs now."""

from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QMessageBox,
    QSpinBox,
    QWidget,
)

from wf2_servergui.core.events import EventLoop
from wf2_servergui.core.live import Race

from .race_fields import CHASE, NUMBERS, RUNNERS_TIP, fill, name_auto, set_number
from .section import roomy
from .wheel import WheelGuard


class RaceDialog(QDialog):
    """Changes the race that the server is on. The event loop's file stays as it is."""

    end_race = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Current race")
        self.old: Race | None = None
        form = QFormLayout(self)
        roomy(form)
        self.title = QLabel("Reading the current race…")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        form.addRow(self.title)
        self.combos = {"weather": QComboBox(), "damage": QComboBox()}
        for name, combo in self.combos.items():
            combo.setAccessibleName(name.capitalize())
            combo.setMinimumContentsLength(22)
        form.addRow("Weather", self.combos["weather"])
        form.addRow("Damage", self.combos["damage"])
        self.numbers = {}
        for field in ("laps", "cars", "bots", "runners"):
            label, suffix = NUMBERS[field]
            box = self.numbers[field] = QSpinBox()
            box.setSuffix(suffix)
            box.setAccessibleName(label)
            form.addRow(label, box)
        self.numbers["runners"].setToolTip(RUNNERS_TIP)
        note = QLabel(
            "For this race only. The next one in the event loop has its own rules. "
            "Bot difficulty is set in the game's lobby and stays."
        )
        note.setWordWrap(True)
        form.addRow(note)
        button = QDialogButtonBox.StandardButton
        self.buttons = QDialogButtonBox(button.Ok | button.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.end_button = self.buttons.addButton(
            "End race…", QDialogButtonBox.ButtonRole.ResetRole
        )
        self.end_button.setToolTip("End the race that is being driven, without results")
        self.end_button.setAutoDefault(False)
        self.end_button.clicked.connect(self.ask_end)
        form.addRow(self.buttons)
        self.set_ready(False)
        WheelGuard(self)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        """Qt stops at two thirds of the screen's height. On a small screen that cuts the note."""
        self.resize(self.layout().totalSizeHint())
        super().showEvent(event)

    def ask_end(self) -> None:
        button = QMessageBox.StandardButton
        answer = QMessageBox.warning(
            self,
            "End race",
            "End this race for everyone? Nobody gets a result.",
            button.Yes | button.Cancel,
            button.Cancel,
        )
        if answer == button.Yes:
            self.reject()
            self.end_race.emit()

    def set_ready(self, ready: bool) -> None:
        for widget in (*self.combos.values(), *self.numbers.values()):
            widget.setEnabled(ready)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(ready)

    def show_race(
        self, race: Race, title: str, weathers: dict[str, str], damage: dict[str, str]
    ) -> None:
        self.old = race
        self.title.setText(title)
        fill(self.combos["weather"], weathers, race.weather)
        fill(self.combos["damage"], damage, race.damage)
        for field, box in self.numbers.items():
            set_number(box, *EventLoop.LIMITS[field], getattr(race, field))
        name_auto(self.numbers["runners"])
        self.set_ready(True)
        self.numbers["runners"].setEnabled(race.mode == CHASE)

    def race(self) -> Race:
        chosen = {field: combo.currentData() for field, combo in self.combos.items()}
        numbers = {field: box.value() for field, box in self.numbers.items()}
        known = {field: value for field, value in chosen.items() if value is not None}
        return replace(self.old, **known, **numbers)
