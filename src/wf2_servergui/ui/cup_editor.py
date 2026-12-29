"""The settings of the selected cup, at the right of the Events tab."""

from PySide6.QtCore import QSignalBlocker, Signal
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
from wf2_servergui.core.presets import CARS, DEFAULT, POINTS_KIND
from wf2_servergui.core.server_config import set_flag, split_flags

from .car_rules import CarsDialog, summary
from .plain import plain
from .points_bars import PointsBars, points_text
from .points_dialog import POSITIONS, PointsDialog
from .presets import PresetButton, PresetMenu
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
        self.point_presets = PresetMenu(
            self, POINTS_KIND, self.points_now, self.use_points,
            describe=lambda points: points_text(trimmed(points)),
            by_hand=("Edit points…", self.edit_points),
        )
        self.points_button = PresetButton(self.point_presets, lambda name: name or "Custom")
        self.points_button.setAccessibleName("Points")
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
        self.car_presets = PresetMenu(
            self, CARS, self.cars, lambda rules: self.write_cars(*rules),
            describe=lambda rules: summary(rules, self.car_names),
            by_hand=("Choose cars…", self.edit_cars),
        )
        self.cars_button = PresetButton(self.car_presets, self.cars_text)
        self.cars_button.setAccessibleName("Allowed cars")
        self.rule = QLabel()
        self.rule.setObjectName("muted")
        self.rule.setWordWrap(True)
        self.car_buttons: dict[str, QPushButton] = {}

        heading = Title()
        heading.setText("Cup settings")
        points = Section("Points")
        inside = QVBoxLayout(points)
        inside.setSpacing(ROWS)
        inside.addWidget(self.points_button)
        inside.addWidget(self.points)
        numbers = [labelled(NUMBERS[name], box) for name, box in self.numbers.items()]
        inside.addLayout(pairs(*numbers))
        inside.addWidget(self.bots_score)
        cars = Section("Allowed cars")
        inside = QVBoxLayout(cars)
        inside.addWidget(self.cars_button)
        inside.addWidget(self.rule)
        self.ignored = QLabel()
        self.ignored.setObjectName("muted")
        self.ignored.setWordWrap(True)
        self.ignored.hide()
        self.car_grid = QGridLayout()
        self.car_grid.setSpacing(0)
        self.car_grid.setColumnStretch(2, 1)
        inside.addLayout(self.car_grid)
        inside.addWidget(self.ignored)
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
        self.loop.setToolTip(plain(self.loop.currentText()) if loops else "No event loops yet")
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

    def shown(self) -> bool:
        return self.cups is not None and 0 <= self.index < len(self.cups.items)

    def points_now(self) -> list[int]:
        return self.cups.points(self.index) if self.shown() else []

    def cars(self) -> tuple[str, set[str]] | None:
        return self.cups.cars(self.index) if self.shown() else None

    def cars_text(self, name: str) -> str:
        return name if name and name != DEFAULT else summary(self.cars(), self.car_names)

    def show_points(self) -> None:
        self.points.show_points(trimmed(self.points_now()))
        self.point_presets.show_name()

    def edit_points(self) -> None:
        dialog = PointsDialog(self, self.points_now())
        if dialog.exec():
            self.use_points(dialog.points())

    def use_points(self, points: list[int]) -> None:
        """Every position gets a number: the server gives the last one to all that follow."""
        self.cups.set_points(self.index, points + [0] * (POSITIONS - len(points)))
        self.show_points()
        self.changed.emit()

    def show_cars(self) -> None:
        """The rule, and a button for each car that takes it off the list."""
        rules = self.cups.cars(self.index)
        rule, cars = rules or (ALL, set())
        self.rule.setText(
            RULES[rule] if rules else "These car rules cannot be edited here. They are kept."
        )
        self.rule.setVisible(rules is None or rule != ALL)  # else the button says it
        self.cars_button.setVisible(rules is not None)
        self.car_presets.show_name()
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

    def show_ignored(self, races: int) -> None:
        """So many races allow other cars than the cup. The server does not look at those lists."""
        have = "1 race has its" if races == 1 else f"{races} races have their"
        self.ignored.setText(f"{have} own allowed cars. They do not count in a cup.")
        self.ignored.setVisible(races > 0)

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
