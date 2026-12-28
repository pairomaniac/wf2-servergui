"""The menu with the user's presets, for each part that has them."""

from collections.abc import Callable
from functools import partial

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
    def __init__(
        self, parent: QWidget, kind: str, get: Callable[[], object], put: Callable[[object], None]
    ) -> None:
        super().__init__("Presets", parent)
        self.kind, self.get, self.put = kind, get, put
        self.remove_menu = QMenu("Delete", self)
        self.aboutToShow.connect(self.fill)
        self.fill()

    def fill(self) -> None:
        self.clear()
        self.remove_menu.clear()
        self.addAction(presets.DEFAULT, partial(self.put, presets.DEFAULTS[self.kind]))
        saved = presets.read(self.kind)
        for name, value in saved.items():
            text = name.replace("&", "&&")
            self.addAction(text, partial(self.put, value))
            self.remove_menu.addAction(text, partial(self.delete, name))
        self.addSeparator()
        self.addAction("Save as preset…", self.save)
        if saved:
            self.addMenu(self.remove_menu)

    def save(self) -> None:
        name, ok = QInputDialog.getText(self.parentWidget(), "Save as preset", "Name")
        name = name.strip()
        if not ok:
            return
        if name in presets.read(self.kind) and not self.sure(f"Replace the preset {name}?"):
            return
        self.change(partial(presets.save, self.kind, name, self.get()))

    def delete(self, name: str) -> None:
        if self.sure(f"Delete the preset {name}?"):
            self.change(partial(presets.delete, self.kind, name))

    def sure(self, text: str) -> bool:
        button = QMessageBox.StandardButton
        answer = QMessageBox.question(
            self.parentWidget(), "Presets", text, button.Yes | button.Cancel, button.Cancel
        )
        return answer == button.Yes

    def change(self, action: Callable[[], None]) -> None:
        try:
            action()
        except (OSError, ValueError) as error:
            QMessageBox.critical(self.parentWidget(), "Presets", str(error))


def add_presets(buttons: QDialogButtonBox, menu: PresetMenu) -> None:
    """At the left end of a dialog's buttons."""
    button = QPushButton("Presets")
    button.setAutoDefault(False)
    button.setProperty("opensMenu", True)
    button.setMenu(menu)
    buttons.addButton(button, QDialogButtonBox.ButtonRole.ResetRole)
