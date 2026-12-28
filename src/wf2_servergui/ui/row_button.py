"""A button that lies on the selected row of a table."""

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QHeaderView, QPushButton, QTableWidget


class RowButton(QPushButton):
    """Lies on the selected row, in its last column."""

    def __init__(self, entries: QTableWidget, text: str) -> None:
        super().__init__(text, entries.viewport())
        self.setObjectName("rowButton")
        self.entries = entries
        entries.viewport().installEventFilter(self)
        entries.verticalScrollBar().valueChanged.connect(self.follow)
        header = entries.horizontalHeader()
        last = entries.columnCount() - 1
        header.setSectionResizeMode(last, QHeaderView.ResizeMode.Fixed)
        self.hide()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Resize:
            self.follow()
        return super().eventFilter(watched, event)

    def follow(self) -> None:
        """Move to the selected row, or hide."""
        row = selected(self.entries)
        self.setVisible(row >= 0)
        if row >= 0:
            header, last = self.entries.horizontalHeader(), self.entries.columnCount() - 1
            if header.sectionSize(last) < self.sizeHint().width():
                header.resizeSection(last, self.sizeHint().width())
            model = self.entries.model()
            cell = self.entries.visualRect(model.index(row, self.entries.columnCount() - 1))
            self.setGeometry(cell)


def selected(widget: QTableWidget) -> int:
    """The first selected row, or -1. While the mouse drags over the rows, currentRow() is late."""
    rows = widget.selectionModel().selectedRows()
    return min((row.row() for row in rows), default=-1)
