"""The settings of the selected cup, at the right of the Events tab."""

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.cars import ALL, EXCEPT, ONLY
from wf2_servergui.core.cups import FLAGS, START_ORDERS, CupFile, trimmed
from wf2_servergui.core.presets import CARS, POINTS_KIND, name_of, saved
from wf2_servergui.core.server_config import set_flag, split_flags

from . import theme
from .car_rules import CarsDialog
from .plain import plain
from .points_bars import PointsBars
from .points_dialog import PointsDialog
from .race_fields import fill, set_number
from .section import (
    PADDING,
    ROWS,
    Dropdown,
    Section,
    labelled,
    link,
    pairs,
    set_beside,
    two_parts,
)
from .title import Title

NUMBERS = {
    "best_lap": "Best lap bonus",
    "high_score": "Highest score bonus",
    "multiplier": "Last race multiplier",
}
NAME = 150  # the widest name of a preset beside a heading
RULES = {ALL: "All cars", ONLY: "Only these cars", EXCEPT: "All cars except"}


class CupEditor(QWidget):
    """The settings of one cup."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.cups: CupFile | None = None
        self.index = -1
        self.car_names: dict[str, str] = {}

        self.lines = {name: QLineEdit() for name in ("name", "description")}
        for name, line in self.lines.items():
            line.textEdited.connect(lambda text, name=name: self.write(name, text))
        self.first = self.lines["name"]  # for the keyboard
        self.loop = Dropdown()
        self.order = QComboBox()
        self.order.setToolTip(
            "Points: the cup's leaders start in front.\nLast race: in the order they finished it.\n"
            "Reversed: the other way round."
        )
        for name, combo in (("loop", self.loop), ("start_order", self.order)):
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            combo.setMinimumContentsLength(8)
            combo.currentIndexChanged.connect(
                lambda _, name=name, combo=combo: self.write(name, combo.currentData())
            )
        self.points = PointsBars()
        self.points_button = link("Edit…")
        self.points_button.setAccessibleName("Edit the points")
        self.points_button.clicked.connect(self.edit_points)
        self.numbers = {name: QSpinBox() for name in NUMBERS}
        self.numbers["multiplier"].setPrefix("× ")
        for name, box in self.numbers.items():
            box.valueChanged.connect(lambda value, name=name: self.write(name, value))
        self.bots_score = QCheckBox("Bots score points")
        self.bots_score.toggled.connect(
            lambda on: self.write(
                "flags", set_flag(self.cups.get(self.index, "flags"), FLAGS[0], not on, FLAGS)
            )
        )
        self.cars_button = link("Edit…")
        self.cars_button.setAccessibleName("Edit the cars")
        self.cars_button.clicked.connect(self.edit_cars)
        self.rule = QLabel()
        self.rule.setObjectName("muted")
        self.rule.setWordWrap(True)
        self.car_buttons: dict[str, QPushButton] = {}

        heading = Title()
        heading.setText("Cup settings")
        points = self.points_part = Section("Points", self.points_button)
        inside = QVBoxLayout(points)
        inside.setSpacing(ROWS)
        inside.addWidget(self.points)
        numbers = [labelled(NUMBERS[name], box) for name, box in self.numbers.items()]
        inside.addLayout(pairs(*numbers))
        inside.addWidget(self.bots_score)
        cars = self.cars_part = Section("Cars", self.cars_button)
        inside = QVBoxLayout(cars)
        inside.addWidget(self.rule)
        self.car_grid = QGridLayout()
        self.car_grid.setSpacing(0)
        self.car_grid.setColumnStretch(2, 1)
        inside.addLayout(self.car_grid)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*PADDING)
        layout.setSpacing(ROWS)
        layout.addWidget(heading)
        for section in (points, cars):
            section.layout().setContentsMargins(0, 0, 0, 0)
        first = [
            labelled("Name", self.lines["name"]),
            labelled("Description", self.lines["description"]),
            labelled("Races from", self.loop),
            labelled("Start order", self.order),
        ]
        self.parts = two_parts(first, [points, cars])
        layout.addLayout(self.parts)
        layout.addStretch()

    def set_wide(self, wide: bool) -> None:
        set_beside(self.parts, wide)

    def load(self, cups: CupFile, index: int, loops: dict[str, str]) -> None:
        self.cups = cups
        self.index = index
        for name, line in self.lines.items():
            line.setText(cups.get(index, name))
            line.setCursorPosition(0)
        self.show_points()
        fill(self.loop, loops, cups.get(index, "loop"))
        self.loop.setToolTip(plain(self.loop.currentText()))
        orders = {order: order.capitalize() for order in START_ORDERS}
        fill(self.order, orders, cups.get(index, "start_order"))
        for name, box in self.numbers.items():
            low, high = cups.limits(name)
            with QSignalBlocker(box):
                set_number(box, low, high, cups.get(index, name))
        with QSignalBlocker(self.bots_score):
            flags = split_flags(cups.get(index, "flags"), FLAGS)[0]
            self.bots_score.setChecked(FLAGS[0] not in flags)
        self.show_cars()

    def set_locked(self, locked: bool) -> None:
        self.setEnabled(not locked)

    def show_points(self) -> None:
        points = self.cups.points(self.index)
        self.points.show_points(trimmed(points))
        self.name_button(self.points_part, name_of(POINTS_KIND, points, saved()))

    def name_button(self, part: Section, name: str) -> None:
        """A preset in use has its name on the button that opens it."""
        room = theme.px(NAME)
        short = self.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, room)
        part.button.setText(f"{short.replace('&', '&&').removesuffix('…') or 'Edit'}…")
        part.button.setToolTip(plain(name))
        part.place_button()

    def show_names(self) -> None:
        """After a preset was saved or deleted."""
        if self.cups and 0 <= self.index < len(self.cups.items):
            self.show_points()
            self.show_cars()

    def edit_points(self) -> None:
        dialog = PointsDialog(self, self.cups.points(self.index))
        if dialog.exec():
            self.cups.set_points(self.index, dialog.points())
            self.show_points()
            self.changed.emit()

    def show_cars(self) -> None:
        """The rule, and a button for each car that takes it off the list."""
        rules = self.cups.cars(self.index)
        rule, cars = rules or (ALL, set())
        self.rule.setText(
            RULES[rule] if rules else "These car rules cannot be edited here. They are kept."
        )
        self.cars_button.setVisible(rules is not None)
        self.name_button(self.cars_part, name_of(CARS, rules, saved()))
        for button in self.car_buttons.values():
            self.car_grid.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.car_buttons = {}
        names = {car: self.car_names.get(car, car) for car in cars}
        for place, car in enumerate(sorted(names, key=lambda car: names[car].lower())):
            button = link(f"{names[car]} ×", danger=rule == EXCEPT)
            button.setToolTip(plain(f"Take {names[car]} off the list"))
            button.setAccessibleName(f"Take {names[car]} off the list")
            button.clicked.connect(lambda _=False, car=car: self.write_cars(rule, cars - {car}))
            self.car_grid.addWidget(button, place // 2, place % 2)
            self.car_buttons[car] = button

    def edit_cars(self) -> None:
        dialog = CarsDialog(self, self.cups.cars(self.index), self.car_names)
        if dialog.exec():
            self.write_cars(*dialog.box.rules())

    def write_cars(self, rule: str, cars: set[str]) -> None:
        """Without a car the server allows all."""
        rules = (rule, cars) if rule != ALL and cars else (ALL, set())
        if rules != self.cups.cars(self.index):
            self.cups.set_cars(self.index, *rules)
            self.show_cars()
            self.changed.emit()

    def write(self, name: str, value: str | int) -> None:
        self.cups.set(self.index, name, value)
        self.changed.emit()
