from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.cups import POSITIONS

from .event_editor import set_number
from .section import roomy
from .wheel import WheelGuard

COLUMNS = 3
MAX_POINTS = 999


class PointsDialog(QDialog):
    """One number for each finishing position."""

    def __init__(self, parent: QWidget, points: list[int], default: list[int]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Points by position")
        self.boxes = []
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        count = max(POSITIONS, len(points))
        rows = -(-count // COLUMNS)
        for position in range(count):
            box = QSpinBox()
            row, column = position % rows, position // rows * 2
            grid.addWidget(QLabel(f"{position + 1}."), row, column)
            grid.addWidget(box, row, column + 1)
            self.boxes.append(box)
        self.show_points(points)
        button = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(button.Ok | button.Cancel | button.RestoreDefaults)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.defaults = buttons.button(button.RestoreDefaults)
        self.defaults.clicked.connect(lambda: self.show_points(default))
        layout = QVBoxLayout(self)
        roomy(layout)
        layout.addLayout(grid)
        layout.addWidget(buttons)
        WheelGuard(self)

    def show_points(self, points: list[int]) -> None:
        """Positions without a number get none."""
        for position, box in enumerate(self.boxes):
            set_number(box, 0, MAX_POINTS, points[position] if position < len(points) else 0)

    def points(self) -> list[int]:
        return [box.value() for box in self.boxes]
