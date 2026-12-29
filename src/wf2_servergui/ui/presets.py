"""The menu with the user's presets, for each part that has them."""

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import (
    QDialogButtonBox,
    QInputDialog,
    QMenu,
    QMessageBox,
    QWidget,
)

from wf2_servergui.core import presets

from . import theme
from .allow import allow
from .plain import headed, plain
from .section import ShortButton

ROOM = 72  # beside the text of the button: its padding and the arrow


class Stored(QObject):
    """Tells when a preset is saved or deleted: its name can be on buttons and in lists."""

    changed = Signal()


stored = Stored()


class PresetMenu(QMenu):
    """`content` says what a preset has, and `describe` gives the values of one as text.

    `by_hand` is an entry that opens the window to choose the values, and what it does.
    """

    told = Signal(str)  # what was done, for the foot
    named = Signal(str)  # the preset that the values are the same as, or nothing
    skip: tuple[str, ...] = ()  # settings that are not shown here, so they do not count

    def __init__(
        self,
        parent: QWidget,
        kind: str,
        get: Callable[[], object],
        put: Callable[[object], None],
        content: str = "",
        describe: Callable[[object], str] = lambda _: "",
        by_hand: tuple[str, Callable[[], None]] | None = None,
    ) -> None:
        super().__init__("Presets", parent)
        self.kind, self.get, self.put = kind, get, put
        self.content, self.describe, self.by_hand = content, describe, by_hand
        self.where = "here"  # for the message
        self.last = ""  # chosen or saved here. Another one can have the same values
        self.setToolTipsVisible(True)
        self.rename_menu, self.remove_menu = QMenu("Rename", self), QMenu("Delete", self)
        self.aboutToShow.connect(self.fill)
        self.fill()

    def fill(self) -> None:
        self.clear()
        self.rename_menu.clear()
        self.remove_menu.clear()
        saved = presets.read(self.kind)
        now = self.show_name()
        for name, value in {presets.DEFAULT: presets.DEFAULTS[self.kind], **saved}.items():
            action = self.addAction(name.replace("&", "&&"), partial(self.use, name, value))
            action.setCheckable(True)
            action.setChecked(name == now)
            action.setToolTip(plain(self.describe(value)))
        for name in saved:
            text = name.replace("&", "&&")
            self.rename_menu.addAction(f"{text}…", partial(self.rename, name))
            self.remove_menu.addAction(f"{text}…", partial(self.delete, name))
        self.addSeparator()
        if self.by_hand:
            self.addAction(*self.by_hand)
        # Several races that differ have no values in common to save.
        action = self.addAction("Save as preset…", self.save)
        allow(action, (not self.get(), "The races differ"))
        if saved:
            self.addMenu(self.rename_menu)
            self.addMenu(self.remove_menu)

    def show_name(self) -> str:
        """Tell which preset the values are the same as. Call it when they have changed."""
        now = self.get()
        found = [
            name
            for name, value in {
                presets.DEFAULT: presets.DEFAULTS[self.kind], **presets.read(self.kind)
            }.items()
            if presets.same(self.kind, value, now, self.skip)
        ]
        name = self.last if self.last in found else found[0] if found else ""
        self.setTitle(f"Preset: {name.replace('&', '&&')}" if name else "Presets")
        self.named.emit(name)
        return name

    def use(self, name: str, value: object) -> None:
        self.last = name
        self.put(value)
        self.show_name()
        self.told.emit(f"{name} is used {self.where}{self.values(value)}. Not saved yet.")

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
            self.last = name
            self.show_name()
            self.told.emit(f"Preset {name} is saved{self.values(value)}.")

    def rename(self, old: str) -> None:
        new, ok = QInputDialog.getText(
            self.parentWidget(), "Rename preset", "New name", text=old
        )
        new = new.strip()
        if ok and new != old and self.change(partial(presets.rename, self.kind, old, new)):
            self.last = new if self.last == old else self.last
            self.show_name()

    def delete(self, name: str) -> None:
        if self.sure(f"Delete the preset {name}?"):
            self.change(partial(presets.delete, self.kind, name))
            self.show_name()

    def sure(self, text: str) -> bool:
        button = QMessageBox.StandardButton
        answer = QMessageBox.question(
            self.parentWidget(), "Presets", plain(text), button.Yes | button.Cancel, button.Cancel
        )
        return answer == button.Yes

    def change(self, action: Callable[[], None]) -> bool:
        try:
            action()
        except (OSError, ValueError) as error:
            QMessageBox.critical(self.parentWidget(), "Presets", headed("Presets", str(error)))
            return False
        stored.changed.emit()
        return True


class PresetButton(ShortButton):
    """Says what is set, and opens the presets. The one that is chosen is used at once.

    `say` makes the text from the name of the preset in use, or from nothing.
    """

    at_left = True

    def __init__(self, menu: PresetMenu, say: Callable[[str], str]) -> None:
        super().__init__()
        self.menu_of_presets, self.say = menu, say
        self.setProperty("opensMenu", True)
        self.setMenu(menu)
        menu.named.connect(self.show_name)
        stored.changed.connect(menu.show_name)

    def show_name(self, name: str) -> None:
        now, text = self.menu_of_presets.get(), self.say(name)
        self.setText(text.replace("&", "&&"))
        about = self.menu_of_presets.describe(now) if now else ""
        self.setToolTip(plain(f"{text}: {about}" if about and about != text else text))


def add_presets(buttons: QDialogButtonBox, menu: PresetMenu) -> None:
    """At the left end of a dialog's buttons. The button has the name of the preset in use."""
    button = ShortButton()
    # The same width for every name, so that nothing moves.
    def resize() -> None:
        widest = button.fontMetrics().horizontalAdvance("Preset: Default name")
        button.setFixedWidth(widest + theme.px(ROOM))

    theme.fit(button, resize)

    def show_name(name: str) -> None:
        button.setText(menu.title())
        button.setToolTip(plain(name))

    button.setAutoDefault(False)
    button.setProperty("opensMenu", True)
    button.setMenu(menu)
    buttons.addButton(button, QDialogButtonBox.ButtonRole.ResetRole)
    menu.named.connect(show_name)
    menu.show_name()
