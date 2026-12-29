"""The right-click menu of a list."""

from collections.abc import Callable, Iterable

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QPushButton, QTableWidget, QTreeWidget

from .allow import follow

Source = QPushButton | QAction


class ContextMenu(QMenu):
    """Has the same entries as the buttons and menus of the page, as they are now."""

    def __init__(
        self, view: QTableWidget | QTreeWidget, sources: Callable[[], Iterable[Source]]
    ) -> None:
        super().__init__(view)
        self.view, self.sources = view, sources
        self.setToolTipsVisible(True)
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        view.customContextMenuRequested.connect(self.open)

    def open(self, position: QPoint) -> None:
        """The press has selected the entry already."""
        if self.view.itemAt(position):
            self.fill()
            if self.actions():
                self.popup(self.view.viewport().mapToGlobal(position))

    def fill(self) -> None:
        self.clear()
        for source in self.sources():
            button = isinstance(source, QPushButton)
            if source.isHidden() if button else not source.isVisible():
                continue
            action = self.addAction(source.text(), source.click if button else source.trigger)
            follow(action, source)
            if button and source.menu():
                action.setMenu(source.menu())
