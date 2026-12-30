"""The list of races: track and layout, the race type in its colour, and the rules below."""

from PySide6.QtCore import QItemSelectionModel, QModelIndex, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
)

from wf2_servergui.core import presets
from wf2_servergui.core.cars import ALL, ONLY
from wf2_servergui.core.events import FLAGS, Event
from wf2_servergui.core.server_config import split_flags
from wf2_servergui.core.tracks import DERBIES, Track

from . import theme
from .plain import plain
from .race_fields import CLASSES, MODES, OPTIONS

NUMBER, TRACK, RACE, LAPS, TIME = range(5)
HEADERS = ["", "Track and layout", "Race", "Laps", "Time"]
RIGHT = (NUMBER, LAPS, TIME)
MODE = Qt.ItemDataRole.UserRole  # on each cell of a race
LAYOUT = MODE + 1
RULES = MODE + 2
COLORS = {mode: "derby" for mode in DERBIES} | {
    "gauntlet": "chase", "waypointrace": "waypoint", "suiciderace": "suicide",
}
# Room for these at least, so that the columns stay in place when a race is changed.
WIDEST = {NUMBER: "99", RACE: max(MODES.values(), key=len), LAPS: "250", TIME: "99 min"}
STRIP = 4
PAD = 8
SLACK = 1.05
AIR = 16  # above and below the text of a row, together
HANDLE = 10
SOFT = "#d5e2ec"  # less important text on the selected row


def rules_text(event: Event, car_names: dict[str, str], own: dict[str, dict] | None = None) -> str:
    """What a race does not allow. Empty if it has no rules.

    With the user's presets in `own`, cars that are one of them have its name.
    """
    flags, unknown = split_flags(event.flags, FLAGS)
    found = []
    classes = [letter for flag, letter in CLASSES.items() if flag not in flags]
    if 0 < len(classes) < len(CLASSES):  # the server ignores the flags when all four are set
        found.append(f"{'Class' if len(classes) == 1 else 'Classes'} {' '.join(classes)}")
    if event.cars is None:
        found.append("Own car rules")
    elif own and (name := presets.name_of(presets.CARS, event.cars, own)):
        found.append(name)
    elif event.cars[0] != ALL:
        rule, cars = event.cars
        what = f"{len(cars)} cars" if len(cars) > 1 else car_names.get(min(cars), min(cars))
        found.append(f"Only {what}" if rule == ONLY else f"No {what}" if len(cars) == 1
                     else f"{what} banned")
    found += [short for flag, (_, short, _) in OPTIONS.items() if flag in flags]
    found += [flag for flag in flags if flag not in OPTIONS and flag not in CLASSES]
    return ", ".join([*found, *([unknown] if unknown else [])])


class RaceTable(QTableWidget):
    """The list of races of a loop, a cup or all tracks."""

    def __init__(self) -> None:
        super().__init__(0, len(HEADERS))
        self.setObjectName("races")
        self.handles = False  # whether the rows can be dragged
        self.setHorizontalHeaderLabels(HEADERS)
        for column in RIGHT:
            self.horizontalHeaderItem(column).setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
        self.verticalHeader().hide()
        self.setShowGrid(False)
        self.setTabKeyNavigation(False)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setItemDelegate(RaceDelegate(self))
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.fit_columns(True)
        self.setMinimumWidth(440)
        theme.fit(self, self.fit_rows)

    def selectRow(self, row: int) -> None:  # noqa: N802
        """Only this one. Qt's own looks at the keys: with Ctrl held, as in Ctrl+S, it deselects."""
        if 0 <= row < self.rowCount():
            how = QItemSelectionModel.SelectionFlag
            self.selectionModel().setCurrentIndex(
                self.model().index(row, TRACK), how.ClearAndSelect | how.Rows
            )

    def moveCursor(self, action, modifiers) -> QModelIndex:  # noqa: N802
        """Home and End go to the first and the last race, not to another column."""
        ends = {self.CursorAction.MoveHome: 0, self.CursorAction.MoveEnd: self.rowCount() - 1}
        if action in ends:
            return self.model().index(ends[action], TRACK)
        return super().moveCursor(action, modifiers)

    def set_handles(self, handles: bool) -> None:
        if self.handles != handles:
            self.handles = handles
            self.viewport().update()

    def fit_columns(self, fit: bool) -> None:
        """Off while the list is filled: Qt would measure all cells again for each new one."""
        mode = QHeaderView.ResizeMode
        self.horizontalHeader().setSectionResizeMode(mode.ResizeToContents if fit else mode.Fixed)
        self.horizontalHeader().setSectionResizeMode(TRACK, mode.Stretch)

    def show_races(
        self, events: list[Event], tracks: dict[str, Track], car_names: dict[str, str]
    ) -> None:
        # Otherwise Qt selects another row when the current one goes away.
        self.setCurrentIndex(QModelIndex())
        self.clearSelection()
        self.fit_columns(False)
        own = presets.saved()
        self.setRowCount(len(events))
        for row, event in enumerate(events):
            track = tracks.get(event.track)
            mode = event.mode or (track.modes[0] if track and track.modes else "")
            missing = "track not found" if tracks and event.track else ""
            layout, rules = track.layout if track else missing, rules_text(event, car_names, own)
            if name := presets.name_of(presets.RACE, event.rules, own):
                rules = f"{name}: {rules}" if rules else name
            own_rules = rules_text(event, car_names)
            texts = (
                str(row + 1),
                track.venue if track else event.track,
                MODES.get(mode, mode),
                "–" if mode in DERBIES else event.laps,
                f"{event.minutes} min" if event.minutes else "",
            )
            for column, text in enumerate(texts):
                item = QTableWidgetItem(text)
                item.setData(MODE, mode)
                item.setData(LAYOUT, layout)
                item.setData(RULES, rules)
                item.setToolTip(plain(event.track))
                # The parts of a cell are painted one by one. This is for screen readers.
                if column == TRACK:
                    spoken = ", ".join(filter(None, (text, layout, rules)))
                    item.setData(Qt.ItemDataRole.AccessibleTextRole, spoken)
                    item.setToolTip(plain("\n".join(filter(None, (event.track, own_rules)))))
                self.setItem(row, column, item)
        self.fit_rows()
        self.fit_columns(True)

    def fit_rows(self) -> None:
        line = self.fontMetrics().height()
        for row in range(self.rowCount()):
            item = self.item(row, TRACK)
            rules = item is not None and item.data(RULES)
            self.setRowHeight(row, line * 2 + AIR if rules else line + AIR)


class RaceDelegate(QStyledItemDelegate):
    """Paints a race: the track with its layout, and its rules on a second line."""

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:  # noqa: N802
        text = index.data() or ""
        metrics = QFontMetrics(bold(option.font))
        least = WIDEST.get(index.column(), "")
        # With a scaled display the painted text can be wider than it is measured here.
        width = round(max(map(metrics.horizontalAdvance, (text, least))) * SLACK) + 2 * PAD
        if index.column() == NUMBER:
            width += STRIP + theme.px(HANDLE) + PAD
        return QSize(width, option.fontMetrics.height() + AIR)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        colors, column = theme.current, index.column()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        strong = "#ffffff" if selected else colors["text"]
        soft = SOFT if selected else colors["muted"]
        kind = colors.get(COLORS.get(index.data(MODE), ""))
        stripe = "alternate" if index.row() % 2 else "base"
        painter.save()
        painter.fillRect(option.rect, QColor(colors["highlight" if selected else stripe]))
        line = QRect(option.rect)
        line.setHeight(option.fontMetrics.height() + AIR)
        inside = line.adjusted(PAD, 0, -PAD, 0)
        text = index.data() or ""
        painter.setFont(option.font)
        if column == NUMBER:
            if kind:
                strip = QRect(option.rect.topLeft(), QSize(STRIP, option.rect.height()))
                painter.fillRect(strip, QColor(kind))
            if self.parent().handles:
                draw_handle(painter, option.rect, soft)
            draw(painter, inside, text, soft, right=True)
        elif column == TRACK:
            used = draw(painter, inside, text, strong)
            draw(painter, inside.adjusted(used + PAD, 0, 0, 0), index.data(LAYOUT) or "", soft)
            if rules := index.data(RULES):
                below = inside.translated(0, option.fontMetrics.height() - 1)
                draw(painter, below, rules, strong if selected else colors["link"])
        elif column == RACE:
            if kind:
                painter.setFont(bold(option.font))
            draw(painter, inside, text, strong if selected else kind or soft)
        else:
            draw(painter, inside, text, strong if column == LAPS else soft, right=True)
        painter.restore()


def draw(painter: QPainter, area: QRect, text: str, color: str, right: bool = False) -> int:
    """One line, cut with an ellipsis. Returns its width."""
    if area.width() <= 0:
        return 0
    metrics = painter.fontMetrics()
    text = metrics.elidedText(text, Qt.TextElideMode.ElideRight, area.width())
    side = Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft
    painter.setPen(QColor(color))
    painter.drawText(area, side | Qt.AlignmentFlag.AlignVCenter, text)
    return metrics.horizontalAdvance(text)


def draw_handle(painter: QPainter, area: QRect, color: str) -> None:
    left, middle = area.left() + STRIP + PAD, area.center().y()
    painter.setPen(QColor(color))
    gap = theme.px(3)
    for y in (middle - gap, middle, middle + gap):
        painter.drawLine(left, y, left + theme.px(HANDLE), y)


def bold(font: QFont) -> QFont:
    font = QFont(font)
    font.setBold(True)
    return font
