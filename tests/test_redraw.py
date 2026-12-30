"""The window looks at the server every second. It must not draw anything then without a reason."""

import pytest
from conftest import SERVER
from PySide6.QtCore import QEvent, QObject
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget


class Watch(QObject):
    """Notes what is drawn or laid out."""

    def __init__(self):
        super().__init__()
        self.seen = []

    def eventFilter(self, target, event):  # noqa: N802
        kinds = QEvent.Type.Paint, QEvent.Type.LayoutRequest
        if event.type() in kinds and isinstance(target, QWidget):
            self.seen.append(f"{event.type().name} {type(target).__name__} {target.objectName()}")
        return False


@pytest.mark.parametrize("running", [False, True])
def test_nothing_is_drawn_while_nothing_changes(window, editing, processes, running):
    if running:
        processes.append((5, [SERVER]))
    app = QApplication.instance()
    window.show()
    window.timer.stop()
    drawn = {}
    for tab in range(window.tabs.count()):
        window.tabs.setCurrentIndex(tab)
        if app.focusWidget():
            app.focusWidget().clearFocus()  # the cursor blinks
        window.poll()
        QTest.qWait(100)  # until all has its size
        watch = Watch()
        app.installEventFilter(watch)
        for _ in range(3):
            window.poll()
            app.processEvents()
        app.removeEventFilter(watch)
        if watch.seen:
            drawn[window.tabs.tabText(tab)] = watch.seen
    assert not drawn
