from PySide6.QtCore import QSignalBlocker, Qt, Signal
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

from .wheel import WheelGuard

LABELS = {ALL: "All cars", ONLY: "Only the ticked cars", EXCEPT: "All but the ticked cars"}


def summary(rules: tuple[str, set[str]] | None, names: dict[str, str]) -> str:
    """For a button."""
    if rules is None:
        return "Own rules"
    rule, cars = rules
    if rule == ALL:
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
        for rule, label in LABELS.items():
            self.rule.addItem(label, rule)
        self.rule.currentIndexChanged.connect(self.edited)
        self.cars = QListWidget()
        self.cars.setMinimumHeight(60)
        self.cars.itemChanged.connect(self.edited)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.rule)
        layout.addWidget(self.cars, 1)
        layout.addWidget(self.note)

    def load(self, rules: tuple[str, set[str]] | None, names: dict[str, str]) -> None:
        self.known = rules is not None
        rule, chosen = rules or (ALL, set())
        with QSignalBlocker(self.rule):
            self.rule.setCurrentIndex(self.rule.findData(rule))
        with QSignalBlocker(self.cars):
            self.cars.clear()
            unknown = {car: car for car in sorted(chosen - names.keys())}
            for car, name in {**names, **unknown}.items():
                item = QListWidgetItem(name, self.cars)
                item.setToolTip(car)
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
        note = "" if self.known else "These car rules cannot be edited here. They are kept."
        if self.known and rule != ALL and not ticked:
            note = "Tick at least one car. Without any, all cars are allowed."
        self.note.setText(note)
        self.note.setVisible(bool(note))
        self.rule.setEnabled(self.known)
        self.cars.setEnabled(self.known and rule != ALL)


class CarsDialog(QDialog):
    """The cars that one race allows."""

    def __init__(
        self,
        parent: QWidget,
        rules: tuple[str, set[str]] | None,
        names: dict[str, str],
        classes_limited: bool,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Allowed cars")
        self.resize(320, 480)
        self.box = CarRulesBox()
        self.box.load(rules, names)
        text = "A cup with its own list of cars uses that one instead."
        if classes_limited:
            text += (
                " The car classes of this race count too. If the two leave no car, bots drive any."
            )
        note = QLabel(text)
        note.setWordWrap(True)
        button = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(button.Ok | button.Cancel)
        buttons.button(button.Ok).setEnabled(self.box.known)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.box, 1)
        layout.addWidget(note)
        layout.addWidget(buttons)
        WheelGuard(self)
