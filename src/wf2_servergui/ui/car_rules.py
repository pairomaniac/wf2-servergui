"""Which cars a race or a cup allows: a summary with a button, and the window behind it."""

from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.cars import ALL, EXCEPT, ONLY
from wf2_servergui.core.presets import CARS

from . import theme
from .plain import plain
from .presets import PresetMenu, add_presets
from .section import roomy
from .wheel import WheelGuard

LABELS = {ALL: "All cars", ONLY: "Only the ticked cars", EXCEPT: "All but the ticked cars"}


def summary(rules: tuple[str, set[str]] | None, names: dict[str, str]) -> str:
    """For a button."""
    if rules is None:
        return "Own rules"
    rule, cars = rules
    if rule == ALL or not cars:
        return LABELS[ALL]
    count = f"{len(cars)} cars" if len(cars) > 1 else names.get(min(cars), min(cars))
    return f"Only {count}" if rule == ONLY else f"All but {count}"


class CarRulesBox(QWidget):
    """The rule and a list of cars to tick."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.known = True
        self.rule = QComboBox()
        self.rule.setAccessibleName("Rule for the cars")
        for rule, label in LABELS.items():
            self.rule.addItem(label, rule)
        self.rule.currentIndexChanged.connect(self.edited)
        self.cars = QListWidget()
        self.cars.setAccessibleName("Cars")
        self.cars.setMinimumHeight(60)
        self.cars.itemChanged.connect(self.edited)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self.rule)
        layout.addWidget(self.cars, 1)
        layout.addWidget(self.note)

    def load(self, rules: tuple[str, set[str]] | None, names: dict[str, str]) -> None:
        self.known = rules is not None
        rule, chosen = rules or (ALL, set())
        with QSignalBlocker(self.rule):
            self.rule.setCurrentIndex(self.rule.findData(rule))
        # Qt leaves out the padding of the style sheet until the first click, and then rows move.
        height = max(self.cars.fontMetrics().height(), theme.px(18)) + 8
        with QSignalBlocker(self.cars):
            self.cars.clear()
            unknown = {car: car for car in sorted(chosen - names.keys())}
            for car, name in {**names, **unknown}.items():
                item = QListWidgetItem(name, self.cars)
                item.setSizeHint(QSize(0, height))
                item.setToolTip(plain(car))
                item.setData(Qt.ItemDataRole.UserRole, car)
                item.setCheckState(
                    Qt.CheckState.Checked if car in chosen else Qt.CheckState.Unchecked
                )
        self.show_state()

    def rules(self) -> tuple[str, set[str]]:
        items = (self.cars.item(row) for row in range(self.cars.count()))
        ticked = {
            item.data(Qt.ItemDataRole.UserRole)
            for item in items
            if item.checkState() == Qt.CheckState.Checked
        }
        return self.rule.currentData(), ticked

    def edited(self) -> None:
        self.show_state()
        self.changed.emit()

    def show_state(self) -> None:
        rule, ticked = self.rules()
        # Always one text, so that the list keeps its height.
        if not self.known:
            note = "These car rules cannot be edited here. They are kept."
        elif rule == ALL:
            note = "Every car can be used."
        elif not ticked:
            note = "Tick at least one car, or all are allowed."
        else:
            note = f"{len(ticked)} car{'' if len(ticked) == 1 else 's'} ticked."
        self.note.setText(note)
        self.rule.setEnabled(self.known)
        self.cars.setEnabled(self.known and rule != ALL)


class CarsDialog(QDialog):
    """The cars that a race or a cup allows."""

    def __init__(
        self,
        parent: QWidget,
        rules: tuple[str, set[str]] | None,
        names: dict[str, str],
        note: str = "",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Allowed cars")
        self.resize(380, 540)
        self.box = CarRulesBox()
        self.box.load(rules, names)
        button = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(button.Ok | button.Cancel)
        buttons.button(button.Ok).setEnabled(self.box.known)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        if self.box.known:
            self.presets = PresetMenu(
                self, CARS, self.box.rules, lambda rules: self.box.load(rules, names)
            )
            add_presets(buttons, self.presets)
            self.box.changed.connect(self.presets.show_name)
        layout = QVBoxLayout(self)
        roomy(layout)
        layout.addWidget(self.box, 1)
        if note:
            label = QLabel(note)
            label.setWordWrap(True)
            layout.addWidget(label)
        layout.addWidget(buttons)
        WheelGuard(self)
