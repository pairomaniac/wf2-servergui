"""Grey buttons and menu entries, always with the reason in their tooltip."""

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QPushButton

STOP = "Stop the server first"
SAVE = "Save or revert first"
WAIT = "Wait until the server is ready"


def follow(target: QPushButton | QAction, source: QPushButton | QAction) -> None:
    """The same entry in another place."""
    target.setEnabled(source.isEnabled())
    target.setToolTip(source.toolTip())


def allow(target: QPushButton | QAction, *blocks: tuple[object, str], tip: str = "") -> None:
    """Usable if nothing blocks it. Each block says whether it applies, and why.

    The first that applies is the tooltip. Without one it is `tip`, or what it was at first.
    """
    usual = target.property("usualTip")
    if usual is None:
        # An action without a tooltip gives its text.
        usual = "" if target.toolTip() == target.text().rstrip("…") else target.toolTip()
        target.setProperty("usualTip", usual)
    reasons = [reason for applies, reason in blocks if applies]
    target.setEnabled(not reasons)
    target.setToolTip(reasons[0] if reasons else tip or usual)
