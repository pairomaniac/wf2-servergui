"""Keep the mouse wheel from changing a field that the user only scrolls past."""

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QAbstractSpinBox, QComboBox, QWidget


class WheelGuard(QObject):
    """The wheel changes a number or a list only after a click on it. Else it scrolls the page."""

    def __init__(self, root: QWidget) -> None:
        super().__init__(root)
        for field in (*root.findChildren(QAbstractSpinBox), *root.findChildren(QComboBox)):
            field.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # not focused by the wheel itself
            field.installEventFilter(self)

    def eventFilter(self, field: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Wheel and not field.hasFocus():
            event.ignore()  # it goes on to the page
            return True
        return False
