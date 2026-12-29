"""The points of a cup as bars, one for each position."""

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from . import theme

SHOWN = 5  # numbers in the text
PODIUM = 3
MARKS = (0, 3, 9)  # positions with their number below, and the last one


def points_text(points: list[int]) -> str:
    first = ", ".join(map(str, points[:SHOWN]))
    rest = f" … ({len(points)} positions)" if len(points) > SHOWN else ""
    return first + rest or "None"


class PointsBars(QWidget):
    """The points of a cup as bars."""

    def __init__(self) -> None:
        super().__init__()
        self.points: list[int] = []
        theme.fit(
            self, lambda: self.setFixedHeight(theme.px(46) + self.fontMetrics().height())
        )

    def show_points(self, points: list[int]) -> None:
        """Without the zeros at the end."""
        self.points = points
        self.setToolTip(self.text())
        self.setAccessibleName(f"Points by position: {self.text()}")
        self.update()

    def text(self) -> str:
        return points_text(self.points)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter, colors = QPainter(self), theme.current
        painter.setPen(QColor(colors["muted"]))
        if not self.points:
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No points")
            return
        font = painter.font()
        font.setPointSizeF(font.pointSizeF() * 0.85)
        painter.setFont(font)
        height = self.height() - self.fontMetrics().height()
        step = self.width() / max(len(self.points), 12)
        end = -1  # of the last number
        for place, value in enumerate(self.points):
            left, bar = round(place * step), round(value / max(self.points) * height)
            color = theme.ORANGE if place < PODIUM else colors["highlight"]
            painter.fillRect(left, height - bar, max(1, round(step) - 3), bar, QColor(color))
            wide = painter.fontMetrics().horizontalAdvance(str(value))
            left = min(left, self.width() - wide)
            if (place in MARKS or place == len(self.points) - 1) and left > end:
                area = QRect(left, height, wide + 1, self.height() - height)
                painter.drawText(area, Qt.AlignmentFlag.AlignCenter, str(value))
                end = left + wide + 4
