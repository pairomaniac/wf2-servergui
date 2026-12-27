from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from wf2_servergui.core.cups import (
    ALL,
    EXCEPT,
    FLAGS,
    ONLY,
    POINTS,
    START_ORDERS,
    CupFile,
    parse_points,
    trimmed,
)
from wf2_servergui.core.server_config import set_flag, split_flags

from .event_editor import fill
from .points_dialog import PointsDialog

SHOWN_POINTS = 5
CAR_RULES = {ALL: "All cars", ONLY: "Only the ticked cars", EXCEPT: "All but the ticked cars"}
NUMBERS = {
    "best_lap": "Best lap bonus",
    "high_score": "Highest score bonus",
    "multiplier": "Last race multiplier",
}


class CupEditor(QGroupBox):
    """The fields of one cup."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__("Cup settings")
        self.cups: CupFile | None = None
        self.index = -1
        self.car_names: dict[str, str] = {}
        self.locked = False

        self.lines = {field: QLineEdit() for field in ("name", "description")}
        for field, line in self.lines.items():
            line.textEdited.connect(lambda text, field=field: self.write(field, text))
        self.points = QLabel()
        self.points_button = QPushButton("Edit…")
        self.points_button.clicked.connect(self.edit_points)
        self.loop = QComboBox()
        self.loop.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.order = QComboBox()
        for field, combo in (("loop", self.loop), ("start_order", self.order)):
            combo.currentIndexChanged.connect(
                lambda _, field=field, combo=combo: self.write(field, combo.currentData())
            )
        self.numbers = {field: QSpinBox() for field in NUMBERS}
        for field, box in self.numbers.items():
            box.valueChanged.connect(lambda value, field=field: self.write(field, value))
        self.no_bots = QCheckBox("No points for bots")
        self.no_bots.toggled.connect(
            lambda on: self.write(
                "flags", set_flag(self.cups.get(self.index, "flags"), FLAGS[0], on, FLAGS)
            )
        )
        self.rule = QComboBox()
        for rule, label in CAR_RULES.items():
            self.rule.addItem(label, rule)
        self.rule.currentIndexChanged.connect(self.write_cars)
        self.cars = QListWidget()
        self.cars.setMinimumHeight(60)
        self.cars.itemChanged.connect(self.write_cars)
        self.car_note = QLabel()
        self.car_note.setWordWrap(True)

        form = QFormLayout()
        form.addRow("Name", self.lines["name"])
        form.addRow("Description", self.lines["description"])
        form.addRow("Races", self.loop)
        form.addRow("Start order", self.order)
        points = QHBoxLayout()
        points.addWidget(self.points, 1)
        points.addWidget(self.points_button)
        form.addRow("Points by position", points)
        for field, label in NUMBERS.items():
            form.addRow(label, self.numbers[field])
        form.addRow("", self.no_bots)
        right = QVBoxLayout()
        right.addWidget(self.rule)
        right.addWidget(self.cars, 1)
        right.addWidget(self.car_note)
        layout = QHBoxLayout(self)
        layout.addLayout(form, 3)
        layout.addLayout(right, 2)

    def load(self, cups: CupFile, index: int, loops: dict[str, str]) -> None:
        self.cups = cups
        self.index = index
        for field, line in self.lines.items():
            line.setText(cups.get(index, field))
            line.setCursorPosition(0)
        self.show_points()
        fill(self.loop, loops, cups.get(index, "loop"))
        orders = {order: order.capitalize() for order in START_ORDERS}
        fill(self.order, orders, cups.get(index, "start_order"))
        for field, box in self.numbers.items():
            value = cups.get(index, field)
            low, high = cups.limits(field)
            with QSignalBlocker(box):
                box.setRange(min(low, value), max(high, value))
                box.setValue(value)
        with QSignalBlocker(self.no_bots):
            flags = split_flags(cups.get(index, "flags"), FLAGS)[0]
            self.no_bots.setChecked(FLAGS[0] in flags)
        rule, chosen = cups.cars(index) or (ALL, set())
        with QSignalBlocker(self.rule):
            self.rule.setCurrentIndex(self.rule.findData(rule))
        with QSignalBlocker(self.cars):
            self.cars.clear()
            unknown = {car: car for car in sorted(chosen - self.car_names.keys())}
            for car, name in {**self.car_names, **unknown}.items():
                item = QListWidgetItem(name, self.cars)
                item.setToolTip(car)
                item.setData(Qt.ItemDataRole.UserRole, car)
                item.setCheckState(
                    Qt.CheckState.Checked if car in chosen else Qt.CheckState.Unchecked
                )
        self.show_car_state()

    def set_locked(self, locked: bool) -> None:
        self.locked = locked
        self.setEnabled(not locked)

    def show_car_state(self) -> None:
        known = self.cups.cars(self.index) is not None
        note = "" if known else "This cup has car rules that cannot be edited here. They are kept."
        if known and self.rule.currentData() != ALL and not self.ticked():
            note = "Tick at least one car. Without any, all cars are allowed."
        self.car_note.setText(note)
        self.car_note.setVisible(bool(note))
        self.rule.setEnabled(known)
        self.cars.setEnabled(known and self.rule.currentData() != ALL)

    def ticked(self) -> set[str]:
        items = (self.cars.item(row) for row in range(self.cars.count()))
        return {
            item.data(Qt.ItemDataRole.UserRole)
            for item in items
            if item.checkState() == Qt.CheckState.Checked
        }

    def show_points(self) -> None:
        points = trimmed(self.cups.points(self.index))
        first = ", ".join(map(str, points[:SHOWN_POINTS]))
        rest = f" … ({len(points)} positions)" if len(points) > SHOWN_POINTS else ""
        self.points.setText(first + rest or "None")

    def edit_points(self) -> None:
        dialog = PointsDialog(self, self.cups.points(self.index), parse_points(POINTS))
        if dialog.exec():
            self.cups.set_points(self.index, dialog.points())
            self.show_points()
            self.changed.emit()

    def write(self, field: str, value: str | int) -> None:
        self.cups.set(self.index, field, value)
        self.changed.emit()

    def write_cars(self) -> None:
        self.cups.set_cars(self.index, self.rule.currentData(), self.ticked())
        self.show_car_state()
        self.changed.emit()
