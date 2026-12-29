"""What the tests of the window share."""

import json
import time
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QLineEdit,
    QWidget,
)

from wf2_servergui.core import (
    steam,
)

FIXTURE = Path(__file__).parent / "fixtures/server_config.scnf"
DAMAGE = {"normal": "Normal", "wrecker": "Wrecker"}
SERVER = r"S:\common\Wreckfest 2 Dedicated Server\Wreckfest2.exe"


def stored(save_dir):
    return json.loads((save_dir / FIXTURE.name).read_text("utf-8"))


def group(window, index):
    item = window.events.tree.topLevelItem(index)
    return [item.child(row) for row in range(item.childCount())]


def shown(widget, tab):
    """Whether it shows when the tab does. isHidden() does not know about a hidden page."""
    return widget.isVisibleTo(tab)


def show_tracks(window, mode="", *rows):
    """Open the Tracks page with a race type chosen, and select rows."""
    events = window.events
    events.tree.setCurrentItem(events.find("group Tracks"))
    events.tracks_page.type_filter.setCurrentIndex(events.tracks_page.type_filter.findData(mode))
    events.page.table.clearSelection()
    for row in rows:
        events.page.table.selectRow(row)


def add_to(events, name):
    events.tracks_page.fill_add_menu()  # as when the button is pressed
    (action,) = [a for a in events.tracks_page.add_menu.actions() if a.text().split(" ")[0] == name]
    action.trigger()


def group_item(window, index):
    return window.events.tree.topLevelItem(index)


def cells(window, row):
    return [window.events.page.table.item(row, column).text() for column in range(5)]


class FakeProcess:
    code = None

    def poll(self):
        return self.code


def wait_until(condition):
    for _ in range(200):
        QApplication.processEvents()
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("timed out")


START = "20:13:09.874: --- Server log started ---\n"


def set_build(library, build):
    manifest = library / f"steamapps/appmanifest_{steam.SERVER_APP}.acf"
    manifest.write_text(manifest.read_text("utf-8") + f'\n"buildid"\t\t"{build}"\n', "utf-8")


RACES = [("track01_1", "bangerrace"), ("track02_1", "bangerrace"), ("track03_1", "deathmatch")]


def saved_loop(save_dir):
    return json.loads((save_dir / "default_loop.becl").read_text("utf-8"))["events"]


def press(view, key):
    """Alt and an arrow, in the list."""
    window = view.window()
    window.tabs.setCurrentWidget(window.events)
    window.activateWindow()
    view.setFocus()
    QApplication.processEvents()
    QTest.keyClick(view, key, Qt.KeyboardModifier.AltModifier)
    QApplication.processEvents()


def drag(view, start, end):
    """With the left button, in small steps as a hand does it."""
    port = view.viewport()
    QTest.mousePress(port, Qt.MouseButton.LeftButton, pos=start)
    for part in range(1, 11):
        QTest.mouseMove(port, start + (end - start) * part / 10)
    QTest.mouseRelease(port, Qt.MouseButton.LeftButton, pos=end)
    QApplication.processEvents()


def order(editing):
    return [event.track for event in editing.loops_page.loop().rows()]


def backups(save_dir, name):
    return list(save_dir.glob(f"backups/{name}.*.bak"))


def saved_cups(save_dir):
    return json.loads((save_dir / "server_cup_config.ccnl").read_text("utf-8"))["cups"]


ID = 76561190000000001 + 10**10  # beyond 2^53, not a real account


def places(window):
    """Where each button, field and list of the open page is."""
    kinds = (QAbstractButton, QAbstractSpinBox, QComboBox, QLineEdit, QAbstractItemView)
    for _ in range(3):  # layouts settle in steps
        QApplication.processEvents()
    page = window.tabs.currentWidget()
    return {
        each: (each.mapTo(window, QPoint(0, 0)), each.width())
        for each in page.findChildren(QWidget)
        if isinstance(each, kinds) and each.isVisible()
        # The + buttons are made again with the list on the left.
        and each.objectName() not in ("plus", "qt_spinbox_lineedit")
    }


def key(widget, code, modifier=Qt.KeyboardModifier.NoModifier):
    """To the widget with the focus, as a real key press."""
    widget.window().activateWindow()
    widget.setFocus()
    QApplication.processEvents()
    QTest.keyClick(widget, code, modifier)
    QApplication.processEvents()


def names(menu):
    menu.aboutToShow.emit()
    return [action.text() for action in menu.actions() if not action.isSeparator()]


def choose(menu, name):
    menu.aboutToShow.emit()
    next(action for action in menu.actions() if action.text() == name).trigger()
