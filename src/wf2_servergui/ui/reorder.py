"""Drag the rows of a list into another order. Alt+Up and Alt+Down do the same."""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QAbstractItemView, QApplication, QFrame

from . import theme

EDGE = 24  # this near the top or bottom the list scrolls
SCROLL_MS = 60
TIP = "Drag to move, or press Alt+Up and Alt+Down"


class Reorder(QObject):
    """Follows the mouse itself. Qt's own dragging would copy rows between the lists."""

    def __init__(
        self,
        view: QAbstractItemView,
        rects: Callable[[], list[QRect]],  # of the rows that can move, in the viewport
        selected: Callable[[], list[int]],
        move: Callable[[list[int], int], None],  # these, in front of that row
    ) -> None:
        super().__init__(view)
        self.view, self.rects, self.selected, self.move = view, rects, selected, move
        self.enabled = False
        self.source: list[int] = []  # the pressed row, and the others if it is one of several
        self.gap = -1  # it lands before this row, once it is dragged
        self.count = 0
        self.start = self.mouse = QPoint()
        self.line = QFrame(view.viewport())
        self.line.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.line.setStyleSheet(f"background: {theme.ORANGE}; border: none;")
        self.line.hide()
        self.timer = QTimer(self)
        self.timer.setInterval(SCROLL_MS)
        self.timer.timeout.connect(self.scroll)
        view.viewport().installEventFilter(self)
        view.installEventFilter(self)
        for key, step in (("Alt+Up", -1), ("Alt+Down", 1)):
            shortcut = QShortcut(QKeySequence(key), view)
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
            shortcut.activated.connect(lambda step=step: self.step(step))

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        if not enabled:
            self.stop()

    def step(self, step: int) -> None:
        rows = self.selected()
        if self.enabled and rows:
            gap = rows[0] - 1 if step < 0 else rows[-1] + 2
            self.put(rows, min(max(gap, 0), len(self.rects())))

    def put(self, rows: list[int], gap: int) -> None:
        """Not if they are there already."""
        together = rows == list(range(rows[0], rows[0] + len(rows)))
        if not (together and rows[0] <= gap <= rows[-1] + 1):
            self.move(rows, gap)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        kind = event.type()
        if watched is self.view:
            if kind == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape and self.gap >= 0:
                self.stop()
                return True
            return False
        if kind == QEvent.Type.MouseButtonPress:
            self.stop()
            plain = event.modifiers() == Qt.KeyboardModifier.NoModifier  # else it selects several
            if self.enabled and plain and event.button() == Qt.MouseButton.LeftButton:
                self.press(event.position().toPoint())
        elif kind == QEvent.Type.MouseMove and self.source:
            self.drag(event.position().toPoint())
            return True  # or the selection follows the mouse
        elif kind == QEvent.Type.MouseButtonRelease and self.source:
            self.drop()
        return False

    def press(self, position: QPoint) -> None:
        """The view has not changed the selection yet."""
        rects, selected = self.rects(), self.selected()
        pressed = [row for row, rect in enumerate(rects) if rect.contains(position)][:1]
        self.source = selected if pressed and pressed[0] in selected else pressed
        self.count, self.start = len(rects), position

    def drag(self, position: QPoint) -> None:
        moved = (position - self.start).manhattanLength()
        if self.gap < 0 and moved < QApplication.startDragDistance():
            return
        if self.gap < 0:
            self.view.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            self.timer.start()
        self.mouse = position
        self.show_line()

    def show_line(self) -> None:
        rects = self.rects()
        if len(rects) != self.count:  # the files were read again
            self.stop()
            return
        y = self.mouse.y()
        self.gap = sum(y > rect.center().y() for rect in rects)
        last = self.gap == len(rects)
        near = rects[-1] if last else rects[self.gap]
        top = near.bottom() if last else near.top() - 1
        self.line.setGeometry(near.left(), max(0, top), near.width(), 2)
        self.line.show()
        self.line.raise_()

    def scroll(self) -> None:
        bar, y = self.view.verticalScrollBar(), self.mouse.y()
        step = -1 if y < EDGE else 1 if y > self.view.viewport().height() - EDGE else 0
        if step:
            unit = self.view.verticalScrollMode() == QAbstractItemView.ScrollMode.ScrollPerItem
            bar.setValue(bar.value() + step * (1 if unit else EDGE))
            self.show_line()

    def drop(self) -> None:
        source, gap = self.source, self.gap
        same = len(self.rects()) == self.count
        self.stop()
        if gap >= 0 and same and self.enabled:
            # Not inside the event: the move makes the list again.
            QTimer.singleShot(0, self, lambda: self.finish(source, gap))

    def finish(self, rows: list[int], gap: int) -> None:
        if self.enabled and len(self.rects()) == self.count:
            self.put(rows, gap)

    def stop(self) -> None:
        self.source, self.gap = [], -1
        self.timer.stop()
        self.line.hide()
        self.view.viewport().unsetCursor()
