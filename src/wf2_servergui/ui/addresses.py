"""The running server's two addresses in the top bar, each with a button to copy it."""

import time

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QWidget

from wf2_servergui.core import network

from . import theme
from .allow import allow
from .background import Background
from .plain import plain

COVERED = "•••.•••.•••.•••"
ROW = 20  # two are as high as the logo
OLD = 600  # seconds, after which the address is looked up again
WIDEST = "255.255.255.255:65535"


class Addresses(QWidget):
    """The public one is covered until the user presses Show, also in what is said after copying.

    A local server does not tell its public address. It is then looked up, but only when the user
    wants to see or copy it.
    """

    told = Signal(str, str)  # for the foot of the window: text and tone

    def __init__(self, background: Background) -> None:
        super().__init__()
        self.background = background
        self.local = self.public = self.found = ""
        self.port = 0
        self.found_at = 0.0
        self.shown = self.looking = False
        self.wide = True
        self.local_text, self.public_text = QLabel(), QLabel()
        self.show_button = self.button("Show", "Show the public address")
        self.show_button.clicked.connect(self.toggle)
        self.copy_local = self.button("", "Copy the local address")
        self.copy_local.clicked.connect(lambda: self.copy("local", self.local))
        self.copy_public = self.button("", "Copy the public address")
        self.copy_public.clicked.connect(self.copy_the_public)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 4, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(0)
        for row, (name, text, copy) in enumerate(
            (("Local IP", self.local_text, self.copy_local),
             ("Public IP", self.public_text, self.copy_public))
        ):
            grid.addWidget(QLabel(name), row, 0)
            grid.addWidget(text, row, 1)
            grid.addWidget(copy, row, 3)
        grid.addWidget(self.show_button, 1, 2)
        theme.fit(self, self.fit)

    def button(self, text: str, name: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("small")
        button.setAccessibleName(name)
        button.setToolTip(name)
        return button

    def fit(self) -> None:
        """Nothing beside it moves when the public address is shown or covered."""
        for button in (self.copy_local, self.copy_public):
            button.setIcon(QIcon(theme.symbols.get("copy", "")))
            button.setIconSize(QSize(1, 1) * theme.px(theme.SIZES["icon"]))
        for button in (self.copy_local, self.copy_public, self.show_button):
            button.setFixedHeight(theme.px(ROW))
        width = self.public_text.fontMetrics().horizontalAdvance(WIDEST)
        for label in (self.local_text, self.public_text):
            label.setFixedWidth(width)
        letters = self.show_button.fontMetrics()
        self.show_button.setFixedWidth(letters.horizontalAdvance("Show") + theme.px(14))

    def update_from(self, local: str, public: str, port: int, wide: bool) -> None:
        """`public` is what the settings or the log tell. A narrow window has only the buttons."""
        self.local, self.public, self.port, self.wide = local, public, port, wide
        self.refresh()

    def forget(self) -> None:
        """The next start may be on another day, with another address. It is covered again."""
        self.found, self.shown = "", False

    def address(self) -> str:
        """The public one, as far as it is known."""
        return self.public or (f"{self.found}:{self.port}" if self.found else "")

    def refresh(self) -> None:
        self.local_text.setText(self.local or "not known")
        self.shown = self.shown and bool(self.address())
        text = self.address() if self.shown else COVERED
        self.public_text.setToolTip(plain(text))
        room = self.public_text.width()
        letters = self.public_text.fontMetrics()
        text = letters.elidedText(text, Qt.TextElideMode.ElideRight, room)
        self.public_text.setText("looking…" if self.looking else text)
        self.show_button.setText("Hide" if self.shown else "Show")
        allow(self.copy_local, (not self.local, "The address is not known"))
        for widget in (self.local_text, self.public_text, self.show_button):
            widget.setVisible(self.wide)

    def forget_old(self) -> None:
        """A provider can give another address while the server runs."""
        if time.monotonic() - self.found_at > OLD:
            self.found = ""

    def toggle(self) -> None:
        self.shown = not self.shown
        if self.shown:
            self.forget_old()
        if self.shown and not self.address():
            self.shown = False
            self.look_up("show")
        self.refresh()

    def copy(self, which: str, address: str) -> None:
        QGuiApplication.clipboard().setText(address)
        self.told.emit(f"Copied the {which} address", "good")

    def copy_the_public(self) -> None:
        self.forget_old()
        if address := self.address():
            self.copy("public", address)
        else:
            self.look_up("copy")

    def look_up(self, then: str) -> None:
        """The buttons stay on meanwhile, or the focus would go to the next one."""
        if self.looking:
            return
        self.looking = True
        self.refresh()
        self.background.run(
            network.public_address, lambda found, _: self.looked_up(then, str(found or ""))
        )

    def looked_up(self, then: str, found: str) -> None:
        self.looking, self.found, self.found_at = False, found, time.monotonic()
        if not found:
            text = f"The public address is not known: {network.ASKED} did not answer."
            self.told.emit(text, "bad")
        elif then == "show":
            self.shown = True
        else:
            self.copy_the_public()
        self.refresh()
