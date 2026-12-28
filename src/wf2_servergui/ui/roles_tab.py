import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.players import NO_ROLE
from wf2_servergui.core.privileges import (
    BAN_TYPES,
    PERMANENT,
    ROLES,
    PrivilegeFile,
    minutes_left,
    parse_steam_id,
)
from wf2_servergui.core.server_config import BAN_DURATION

from .duration import DAY, DurationBox

MIN_ROWS = 3  # an empty table is this high


class RolesTab(QWidget):
    changed = Signal()
    # While the server runs, with the Steam ID first:
    live_role = Signal(object, str)
    live_ban = Signal(object, str, object)  # the type, minutes or None
    unban = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.file: PrivilegeFile | None = None
        self.locked = False
        self.can_send = False
        self.error = QLabel()
        self.error.setWordWrap(True)

        self.roles = table(["Steam ID", "Role"])
        self.role_id = id_line()
        self.role = QComboBox()
        self.role.addItems([name(role) for role in ROLES])
        self.role_add = QPushButton("Add or change")
        self.role_add.clicked.connect(self.add_role)
        self.role_remove = QPushButton("Remove")
        self.role_remove.setObjectName("danger")
        self.role_remove.clicked.connect(self.remove_role)
        self.roles.itemSelectionChanged.connect(self.pick_role)

        self.bans = table(["Steam ID", "Type", "Until", "Times banned"])
        self.ban_id = id_line()
        self.ban_type, self.minutes, self.permanent = ban_fields()
        self.ban_add = QPushButton("Add or change")
        self.ban_add.clicked.connect(self.add_ban)
        self.ban_remove = QPushButton("Remove")
        self.ban_remove.setObjectName("danger")
        self.ban_remove.clicked.connect(self.remove_ban)
        self.bans.itemSelectionChanged.connect(self.pick_ban)

        layout = QVBoxLayout(self)
        layout.addWidget(self.error)
        for title, entries, widgets in (
            ("Roles", self.roles, (self.role_id, self.role, self.role_add, self.role_remove)),
            (
                "Bans",
                self.bans,
                (
                    self.ban_id,
                    self.ban_type,
                    self.minutes,
                    self.permanent,
                    self.ban_add,
                    self.ban_remove,
                ),
            ),
        ):
            heading = QLabel(title)
            heading.setObjectName("heading")
            row = QHBoxLayout()
            for widget in widgets:
                row.addWidget(widget)
            row.addStretch()
            layout.addWidget(heading)
            layout.addWidget(entries, 1)
            layout.addLayout(row)
            layout.addSpacing(14)
        layout.addStretch()

    def load(self, save_dir: Path, strict: bool) -> None:
        try:
            self.file = PrivilegeFile(save_dir)
            self.file.strict = strict
            self.error.hide()
        except (OSError, ValueError) as error:
            self.file = None
            self.error.setText(f"Roles and bans cannot be read: {error}")
            self.error.show()
        self.show_file()

    def files(self) -> list[PrivilegeFile]:
        return [self.file] if self.file else []

    def show_file(self) -> None:
        roles = self.file.roles if self.file else []
        bans = self.file.bans if self.file else []
        show(self.roles, [[entry.get("platform id"), name(entry.get("role"))] for entry in roles])
        show(
            self.bans,
            [
                [
                    entry.get("banned id"),
                    name(entry.get("ban type")),
                    until(entry.get("unban time point")),
                    entry.get("times banned"),
                ]
                for entry in bans
            ],
        )
        fit(self.roles)
        fit(self.bans)
        self.set_locked(self.locked)

    def pick_role(self) -> None:
        row = selected(self.roles)
        if row >= 0:
            self.role_id.setText(self.roles.item(row, 0).text())
            self.role.setCurrentText(self.roles.item(row, 1).text())
        self.set_locked(self.locked)

    def pick_ban(self) -> None:
        row = selected(self.bans)
        if row >= 0:
            self.ban_id.setText(self.bans.item(row, 0).text())
            self.ban_type.setCurrentText(self.bans.item(row, 1).text())
            end = self.file.bans[row].get("unban time point")
            self.permanent.setChecked(end == PERMANENT)
            if end != PERMANENT and (left := minutes_left(end)):
                self.minutes.setValue(min(left, BAN_DURATION[1]))
        self.set_locked(self.locked)

    def add_role(self) -> None:
        steam_id = self.steam_id(self.role_id)
        role = self.role.currentText().lower()
        if steam_id is not None and self.can_send:
            self.live_role.emit(steam_id, role)
        elif steam_id is not None:
            self.file.set_role(steam_id, role)
            self.edited(self.role_id)

    def add_ban(self) -> None:
        steam_id = self.steam_id(self.ban_id)
        kind = self.ban_type.currentText().lower()
        minutes = None if self.permanent.isChecked() else self.minutes.value()
        if steam_id is not None and self.can_send:
            self.live_ban.emit(steam_id, kind, minutes)
        elif steam_id is not None:
            self.file.set_ban(steam_id, kind, minutes)
            self.edited(self.ban_id)

    def remove_role(self) -> None:
        if self.can_send:
            entry = self.file.roles[selected(self.roles)]
            self.live_role.emit(entry.get("platform id"), NO_ROLE)
            return
        self.file.remove_role(selected(self.roles))
        self.edited(self.role_id)

    def remove_ban(self) -> None:
        if self.can_send:
            self.unban.emit(self.file.bans[selected(self.bans)].get("banned id"))
            return
        self.file.remove_ban(selected(self.bans))
        self.edited(self.ban_id)

    def edited(self, line: QLineEdit) -> None:
        line.clear()
        self.show_file()
        self.changed.emit()

    def steam_id(self, line: QLineEdit) -> int | None:
        try:
            return parse_steam_id(line.text())
        except ValueError as error:
            QMessageBox.warning(self, "Steam ID", str(error))
            return None

    def set_can_send(self, can_send: bool) -> None:
        """While the server runs, changes go through its console, and it writes the file.

        A ban that it ends stays in the list, with its count.
        """
        self.can_send = can_send
        self.ban_remove.setText("Unban" if can_send else "Remove")
        self.set_locked(self.locked)

    def set_locked(self, locked: bool) -> None:
        self.locked = locked
        can_edit = self.file is not None and (self.can_send or not locked)
        for widget in (self.role_id, self.role, self.role_add):
            widget.setEnabled(can_edit)
        for widget in (self.ban_id, self.ban_type, self.permanent, self.ban_add):
            widget.setEnabled(can_edit)
        self.minutes.setEnabled(can_edit and not self.permanent.isChecked())
        self.role_remove.setEnabled(can_edit and selected(self.roles) >= 0)
        row = selected(self.bans)
        can_remove = can_edit and row >= 0
        if can_remove and self.can_send:
            can_remove = minutes_left(self.file.bans[row].get("unban time point")) is not None
        self.ban_remove.setEnabled(can_remove)


def id_line() -> QLineEdit:
    line = QLineEdit()
    line.setPlaceholderText("Steam ID (17 digits)")
    line.setMinimumWidth(180)
    return line


def ban_fields() -> tuple[QComboBox, DurationBox, QCheckBox]:
    """The type of a ban, its length, and whether it is permanent."""
    kind = QComboBox()
    kind.addItems([name(kind) for kind in BAN_TYPES])
    kind.setToolTip(
        "Suspended: cannot join.\nSilenced: liveries and chat are hidden from others.\n"
        "Censored: liveries are hidden from others."
    )
    minutes = DurationBox()
    minutes.setRange(*BAN_DURATION)
    minutes.setValue(DAY)
    minutes.setToolTip("For example 30 min, 12 hours, 7 days or 1 d 6 h")
    permanent = QCheckBox("Permanent")
    permanent.toggled.connect(minutes.setDisabled)
    return kind, minutes, permanent


def table(headers: list[str]) -> QTableWidget:
    widget = QTableWidget(0, len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.verticalHeader().hide()
    widget.setShowGrid(False)
    widget.setAlternatingRowColors(True)
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    header = widget.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    header.setHighlightSections(False)
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    return widget


def fit(widget: QTableWidget) -> None:
    """No higher than its rows. With many rows it scrolls."""
    rows = max(widget.rowCount(), MIN_ROWS) * widget.verticalHeader().defaultSectionSize()
    header = widget.horizontalHeader().sizeHint().height()
    widget.setMaximumHeight(header + rows + 2 * widget.frameWidth())


def show(widget: QTableWidget, rows: list[list]) -> None:
    widget.clearSelection()
    widget.setRowCount(len(rows))
    for row, values in enumerate(rows):
        for column, value in enumerate(values):
            text = "" if value is None else str(value)  # Steam IDs do not fit Qt's integers
            widget.setItem(row, column, QTableWidgetItem(text))


def selected(widget: QTableWidget) -> int:
    return widget.currentRow() if widget.selectedItems() else -1


def name(value: object) -> str:
    return "VIP" if value == "vip" else str(value or "").capitalize()


def until(value: object) -> str:
    if value == PERMANENT:
        return "Permanent"
    try:
        text = datetime.fromtimestamp(value / 1000).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OverflowError, OSError):
        return "Unknown"
    return text if value / 1000 > time.time() else f"{text} (over)"
