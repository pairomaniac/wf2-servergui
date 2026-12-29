"""Nothing is grey without a reason in its tooltip."""

import time

from helpers import SERVER
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QPushButton
from unsaved import unexplained

from wf2_servergui.ui.allow import allow


def look_everywhere(window):
    """On every tab, and on every kind of entry of the Events tab."""
    events, found = window.events, {}
    for number in range(window.tabs.count()):
        window.tabs.setCurrentIndex(number)
        entries = [None]
        if window.tabs.currentWidget() is events:
            entries = [
                events.loop_group, events.cup_group, events.find("group Tracks"),
                *events.loop_items.values(), *(
                    events.cup_group.child(n) for n in range(events.cup_group.childCount())
                ),
            ]
        for entry in entries:
            if entry:
                events.tree.setCurrentItem(entry)
            window.refresh()
            if bad := unexplained(window):
                found[number, entry.text(0) if entry else ""] = bad
    return found


def test_every_grey_button_says_why(window, editing, processes, save_dir):
    assert not look_everywhere(window)
    editing.cups_page.new_cup()  # cannot be saved: it has no races
    assert not look_everywhere(window)
    editing.cups.set(0, "loop", "default_loop.becl")
    window.server.port.setValue(30200)
    assert not look_everywhere(window)
    window.foot.save_button.click()
    window.runner.starting_since = time.monotonic()
    assert not look_everywhere(window)
    window.runner.starting_since = None
    processes.append((5, [SERVER]))
    window.poll()
    assert not look_everywhere(window)
    window.runner.running_since -= 100  # it takes commands
    assert not look_everywhere(window)
    editing.open("default_loop").set(0, "laps", 7)
    assert not look_everywhere(window)
    window.foot.save_button.click()
    assert not look_everywhere(window)
    window.runner.stopping_since = time.monotonic()
    assert not look_everywhere(window)


def test_every_grey_button_says_why_without_a_server(window, save_dir, library):
    (library / "steamapps/appmanifest_3519390.acf").unlink()
    (save_dir / "server_config.scnf").unlink()
    window.reload()
    assert not look_everywhere(window)


def test_allow(window):
    button, action = QPushButton("Go", window), QAction("Go…", window)
    button.setToolTip("Goes")
    for each, usual in ((button, "Goes"), (action, "Go")):
        allow(each, (False, "A"), (True, "B"), (True, "C"))
        assert not each.isEnabled() and each.toolTip() == "B"
        allow(each, (False, "A"), ("", "B"))
        assert each.isEnabled() and each.toolTip() == usual
        allow(each, tip="Now it goes")
        assert each.toolTip() == "Now it goes"
