"""The menu with the user's presets, for each part that has them."""

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialogButtonBox,
    QInputDialog,
    QMenu,
    QMessageBox,
    QPushButton,
    QWidget,
)

from wf2_servergui.core import presets


class PresetMenu(QMenu):
    """`content` says what a preset has, and `describe` gives the values of one as text."""

    told = Signal(str)  # what was done, for the foot

    def __init__(
        self,
        parent: QWidget,
        kind: str,
        get: Callable[[], object],
        put: Callable[[object], None],
        content: str = "",
        describe: Callable[[object], str] = lambda _: "",
    ) -> None:
        super().__init__("Presets", parent)
        self.kind, self.get, self.put = kind, get, put
        self.content, self.describe = content, describe
        self.setToolTipsVisible(True)
        self.remove_menu = QMenu("Delete", self)
        self.aboutToShow.connect(self.fill)
        self.fill()

    def fill(self) -> None:
        self.clear()
        self.remove_menu.clear()
        saved = presets.read(self.kind)
        for name, value in {presets.DEFAULT: presets.DEFAULTS[self.kind], **saved}.items():
            action = self.addAction(name.replace("&", "&&"), partial(self.use, name, value))
            action.setToolTip(self.describe(value))
        for name in saved:
            self.remove_menu.addAction(name.replace("&", "&&"), partial(self.delete, name))
        self.addSeparator()
        self.addAction("Save as preset…", self.save)
        if saved:
            self.addMenu(self.remove_menu)

    def use(self, name: str, value: object) -> None:
        self.put(value)
        self.told.emit(f"{name} is used here{self.values(value)}. Not saved yet.")

    def values(self, value: object) -> str:
        text = self.describe(value)
        return f": {text}" if text else ""

    def save(self) -> None:
        label = f"{self.content}\n\nName" if self.content else "Name"
        name, ok = QInputDialog.getText(self.parentWidget(), "Save as preset", label)
        name = name.strip()
        if not ok:
            return
        if name in presets.read(self.kind) and not self.sure(f"Replace the preset {name}?"):
            return
        value = self.get()
        if self.change(partial(presets.save, self.kind, name, value)):
            self.told.emit(f"Preset {name} is saved{self.values(value)}.")

    def delete(self, name: str) -> None:
        if self.sure(f"Delete the preset {name}?"):
            self.change(partial(presets.delete, self.kind, name))

    def sure(self, text: str) -> bool:
        button = QMessageBox.StandardButton
        answer = QMessageBox.question(
            self.parentWidget(), "Presets", text, button.Yes | button.Cancel, button.Cancel
        )
        return answer == button.Yes

    def change(self, action: Callable[[], None]) -> bool:
        try:
            action()
        except (OSError, ValueError) as error:
            QMessageBox.critical(self.parentWidget(), "Presets", str(error))
            return False
        return True


def add_presets(buttons: QDialogButtonBox, menu: PresetMenu) -> None:
    """At the left end of a dialog's buttons."""
    button = QPushButton("Presets")
    button.setAutoDefault(False)
    button.setProperty("opensMenu", True)
    button.setMenu(menu)
    buttons.addButton(button, QDialogButtonBox.ButtonRole.ResetRole)
