"""Draws the map of a track."""

from itertools import pairwise

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget

from wf2_servergui.core.track_map import TrackMap

MARGIN = 12
MAX_WIDTH = 420
HEIGHT = 240
MAIN_WIDTH = 5
OTHER_WIDTH = 2.5


def rounded(line: QPolygonF, closed: bool) -> QPainterPath:
    """Bends instead of corners: a curve from the middle of one side to the middle of the next."""
    points = [line[-1], *line, line[0]] if closed else list(line)
    middles = [(a + b) / 2 for a, b in pairwise(points)]
    path = QPainterPath(middles[0] if closed else points[0])
    for corner, middle in zip(points[1:-1], middles[1:], strict=True):
        path.quadTo(corner, middle)
    if not closed:
        path.lineTo(points[-1])
    return path


class TrackMapView(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.map: TrackMap | None = None
        self.setFixedHeight(HEIGHT)  # the same for all, so that the text below stays in place
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.hide()

    def show_map(self, track_map: TrackMap | None) -> None:
        self.map = track_map
        others = track_map is not None and track_map.others
        self.setToolTip("The thin lines are other routes" if others else "")
        self.setVisible(track_map is not None)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        if self.map is None:
            return
        lines = [QPolygonF([QPointF(*point) for point in line]) for line in self.map.others]
        main = QPolygonF([QPointF(*point) for point in self.map.main])
        bounds = main.boundingRect()
        for line in lines:
            bounds = bounds.united(line.boundingRect())
        area = QRectF(0, 0, min(self.width(), MAX_WIDTH), self.height())
        area.adjust(MARGIN, MARGIN, -MARGIN, -MARGIN)
        scale = min(area.width() / max(bounds.width(), 1), area.height() / max(bounds.height(), 1))

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(area.center())
        painter.scale(scale, scale)
        painter.translate(-bounds.center())

        def pen(role: QPalette.ColorRole, width: float) -> QPen:
            style = Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin
            result = QPen(self.palette().color(role), width, *style)
            result.setCosmetic(True)  # the width is in pixels
            return result

        painter.setPen(pen(QPalette.ColorRole.PlaceholderText, OTHER_WIDTH))
        for line in lines:
            painter.drawPath(rounded(line, closed=False))
        painter.setPen(pen(QPalette.ColorRole.Link, MAIN_WIDTH))
        if self.map.is_arena:
            fill = self.palette().color(QPalette.ColorRole.Link)
            fill.setAlphaF(0.25)
            painter.setBrush(fill)
            painter.drawPolygon(main)
        else:
            painter.drawPath(rounded(main, closed=True))
