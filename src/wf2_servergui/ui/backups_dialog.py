"""Backups…: older versions of the server's files, to put one back."""

from pathlib import Path

from PySide6.QtCore import QLocale, QSize, Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QLabel,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.backups import Backup, contents, find
from wf2_servergui.core.files import KEEP

from . import theme
from .allow import allow
from .plain import plain
from .section import roomy

GAP = 10  # in a row, above and below the text together
BACKUP = Qt.ItemDataRole.UserRole


class BackupsDialog(QDialog):
    """Accepted with `backup()` chosen. The window asks and puts it back."""

    def __init__(self, parent: QWidget, save_dir: Path) -> None:
        """Raises OSError."""
        super().__init__(parent)
        self.setWindowTitle("Backups")
        self.resize(620, 480)
        found = find(save_dir)
        text = QLabel(
            f"The newest {KEEP} of each file are kept. Open a file to see its older versions."
            if found
            else "There are no backups yet. Each save makes one."
        )
        text.setWordWrap(True)
        self.tree = QTreeWidget()
        self.tree.setObjectName("backups")
        self.tree.setAccessibleName("Backups")
        self.tree.setHeaderLabels(["File, and when it was replaced", "Contents"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        row = QSize(0, self.fontMetrics().height() + theme.px(GAP))
        for name, backups in found.items():
            count = len(backups)
            top = QTreeWidgetItem([name, f"{count} backup{'' if count == 1 else 's'}"])
            top.setSizeHint(0, row)
            self.tree.addTopLevelItem(top)
            for backup in backups:
                item = QTreeWidgetItem([when(backup), ""])
                item.setData(0, BACKUP, backup)
                item.setToolTip(0, plain(backup.path.name))
                item.setSizeHint(0, row)
                top.addChild(item)
        self.tree.itemExpanded.connect(self.read)
        self.tree.currentItemChanged.connect(self.show_state)
        button = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(button.Close)
        self.restore_button = buttons.addButton(
            "Restore…", QDialogButtonBox.ButtonRole.AcceptRole
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        roomy(layout)
        layout.addWidget(text)
        layout.addWidget(self.tree, 1)
        layout.addWidget(buttons)
        self.show_state()

    def read(self, top: QTreeWidgetItem) -> None:
        """Only when a file is opened: there can be many."""
        for number in range(top.childCount()):
            item = top.child(number)
            if not item.text(1):
                item.setText(1, contents(item.data(0, BACKUP)))

    def backup(self) -> Backup | None:
        item = self.tree.currentItem()
        return item.data(0, BACKUP) if item else None

    def show_state(self) -> None:
        allow(self.restore_button, (self.backup() is None, "Select an older version"))


def when(backup: Backup) -> str:
    """With seconds: two saves can be in the same minute."""
    day = QLocale().toString(backup.replaced.date(), QLocale.FormatType.ShortFormat)
    return f"{day} {backup.replaced:%H:%M:%S}"
