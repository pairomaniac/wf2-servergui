"""Names the text that does not fit, on every page at several window and font sizes."""

import pytest
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QPushButton, QSizePolicy

from wf2_servergui.core import network
from wf2_servergui.ui import theme
from wf2_servergui.ui.split_dialog import SplitDialog
from wf2_servergui.ui.title import Title
from wf2_servergui.ui.top_bar import ROOM_FOR_ADDRESSES, ROOM_FOR_LOGO


def cut_off(root):
    """Titles and buttons that may be narrow end in "…" on purpose, and some labels wrap."""
    for _ in range(10):  # the layouts pass a new size on one by one
        QApplication.processEvents()
    for kind in (QPushButton, QCheckBox, QLabel):
        for widget in root.findChildren(kind):
            on_purpose = (
                isinstance(widget, Title)
                or widget.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Ignored
                or (kind is QLabel and (widget.wordWrap() or not widget.text()))
            )
            if widget.isVisible() and not on_purpose:
                need = widget.sizeHint().width()
                if widget.width() < need - 1:
                    yield f"{widget.text()[:40]!r} has {widget.width()} of {need}"


@pytest.mark.parametrize("points", [9, 10, 12, 14])  # Windows has wider fonts
@pytest.mark.parametrize("size", [(720, 540), (945, 700), (1080, 760)])
def test_text_fits(window, editing, cups, styled, points, size):  # noqa: F811
    app = QApplication.instance()
    old, font = app.font(), app.font()
    font.setPointSize(points)
    app.setFont(font)
    theme.apply(app, False)
    found = set()
    try:
        window.resize(*size)
        for tab in range(window.tabs.count()):
            window.tabs.setCurrentIndex(tab)
            found |= {f"{window.tabs.tabText(tab)}: {text}" for text in cut_off(window)}
        window.tabs.setCurrentWidget(editing)
        entries = (
            editing.loop_items["default_loop"],
            editing.cup_group.child(0),
            editing.find("group Tracks"),
        )
        split = SplitDialog(editing, "default_loop")
        split.show()
        found |= {f"Split into cups: {text}" for text in cut_off(split)}
        split.close()
        editing.tree.setCurrentItem(editing.cup_group)
        found |= {f"Cups: {text}" for text in cut_off(window)}
        for item in entries:
            editing.tree.setCurrentItem(item)
            for opened in (False, True):
                if editing.page.side:
                    editing.page.open_side(opened)
                found |= {f"{item.text(0)}: {text}" for text in cut_off(window)}
    finally:
        app.setFont(old)
    assert not found, "\n".join(sorted(found))


@pytest.mark.parametrize("scale", [1, 1.25, 1.5])
def test_the_state_can_be_read(window, console, styled, monkeypatch, scale):  # noqa: F811
    """With a running server, just below and above the widths where the bar changes."""
    monkeypatch.setattr(network, "local_address", lambda: "192.168.100.200")
    monkeypatch.setattr(window.log, "players", lambda: 24)
    app = QApplication.instance()
    old, font = app.font(), app.font()
    while theme.scale() < scale:
        font.setPointSizeF(font.pointSizeF() + 0.5)
        app.setFont(font)
    theme.apply(app, False)
    window.runner.running_since -= 100  # it takes commands
    found = []
    try:
        for width in (ROOM_FOR_LOGO, ROOM_FOR_ADDRESSES):
            for each in (width - 1, width, theme.px(width) - 1, theme.px(width)):
                window.resize(each, 700)
                for _ in range(5):
                    QApplication.processEvents()
                    window.poll()
                text = window.bar.state.text()
                if "Running" not in text:
                    found.append(f"{window.width()}: {text}")
    finally:
        app.setFont(old)
    assert not found, "\n".join(found)
