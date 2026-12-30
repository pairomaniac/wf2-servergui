"""The list on the pages of all event loops and all cups."""

from __future__ import annotations

from PySide6.QtCore import (
    QItemSelection,
    QItemSelectionModel,
    QModelIndex,
    QSignalBlocker,
    Qt,
    Signal,
)
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem

from .keys import ENTER, on_key
from .plain import plain
from .section import fit_rows


class EntryList(QTableWidget):
    """One row for each entry, which has a key. Several can be selected."""

    opened = Signal(object)  # the key

    def __init__(self, headers: dict[str, bool]) -> None:
        """The columns, and whether each shares the room that is left."""
        super().__init__(0, len(headers))
        self.keys: list = []
        self.setHorizontalHeaderLabels(list(headers))
        self.verticalHeader().hide()
        self.setShowGrid(False)
        self.setTabKeyNavigation(False)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header, mode = self.horizontalHeader(), QHeaderView.ResizeMode
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for column, wide in enumerate(headers.values()):
            header.setSectionResizeMode(column, mode.Stretch if wide else mode.ResizeToContents)
        self.itemDoubleClicked.connect(lambda item: self.opened.emit(self.keys[item.row()]))
        on_key(self, ENTER, self.open_chosen)
        fit_rows(self)

    def show_entries(self, entries: dict) -> None:
        """The texts of each key. What was selected stays selected."""
        chosen = self.chosen()
        with QSignalBlocker(self):
            self.setCurrentIndex(QModelIndex())  # else Qt selects another row
            self.keys = list(entries)
            self.setRowCount(len(entries))
            for row, texts in enumerate(entries.values()):
                for column, text in enumerate(texts):
                    item = QTableWidgetItem(text)
                    item.setToolTip(plain(text))
                    self.setItem(row, column, item)
        self.choose(chosen)

    def chosen(self) -> list:
        rows = sorted(index.row() for index in self.selectionModel().selectedRows())
        return [self.keys[row] for row in rows]

    def choose(self, keys: list) -> None:
        """Only these. The keyboard goes on from the first."""
        rows = [self.keys.index(key) for key in keys if key in self.keys]
        model, how = self.model(), QItemSelectionModel.SelectionFlag
        chosen = QItemSelection()
        for row in rows:
            chosen.select(model.index(row, 0), model.index(row, self.columnCount() - 1))
        if rows:
            self.selectionModel().setCurrentIndex(model.index(rows[0], 0), how.NoUpdate)
        self.selectionModel().select(chosen, how.ClearAndSelect)

    def open_chosen(self) -> None:
        if len(chosen := self.chosen()) == 1:
            self.opened.emit(chosen[0])
