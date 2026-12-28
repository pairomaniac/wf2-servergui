from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
)

from wf2_servergui.core.cups import (
    FLAGS,
    POINTS,
    START_ORDERS,
    CupFile,
    parse_points,
    trimmed,
)
from wf2_servergui.core.server_config import set_flag, split_flags

from .car_rules import CarRulesBox
from .event_editor import fill, set_number
from .points_dialog import PointsDialog
from .section import Section

SHOWN_POINTS = 5
NUMBERS = {
    "best_lap": "Best lap bonus",
    "high_score": "Highest score bonus",
    "multiplier": "Last race multiplier",
}


class CupEditor(Section):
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
        self.order.setToolTip(
            "Points: the cup's leaders start in front.\nLast race: in the order they finished it.\n"
            "Reversed: the other way round."
        )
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
        self.car_rules = CarRulesBox()
        self.car_rules.changed.connect(self.write_cars)

        form = QFormLayout()
        form.addRow("Name", self.lines["name"])
        form.addRow("Description", self.lines["description"])
        form.addRow("Event loop", self.loop)
        form.addRow("Start order", self.order)
        points = QHBoxLayout()
        points.addWidget(self.points, 1)
        points.addWidget(self.points_button)
        form.addRow("Points by position", points)
        for field, label in NUMBERS.items():
            form.addRow(label, self.numbers[field])
        form.addRow("", self.no_bots)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(form, 3)
        layout.addSpacing(10)
        layout.addWidget(self.car_rules, 2)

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
                set_number(box, low, high, value)
        with QSignalBlocker(self.no_bots):
            flags = split_flags(cups.get(index, "flags"), FLAGS)[0]
            self.no_bots.setChecked(FLAGS[0] in flags)
        self.car_rules.load(cups.cars(index), self.car_names)

    def set_locked(self, locked: bool) -> None:
        self.locked = locked
        self.setEnabled(not locked)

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
        self.cups.set_cars(self.index, *self.car_rules.rules())
        self.changed.emit()
