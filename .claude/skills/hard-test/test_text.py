"""Names the text that does not fit, on every page at several window and font sizes."""

import pytest
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QPushButton, QSizePolicy

from wf2_servergui.ui import theme
from wf2_servergui.ui.split_dialog import SplitDialog
from wf2_servergui.ui.title import Title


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
