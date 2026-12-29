"""The Roles & Bans tab."""

import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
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

from .allow import WAIT, allow
from .duration import DAY, DurationBox
from .keys import DELETE, on_key
from .plain import plain
from .row_button import RowButton, selected
from .section import ROWS, Section, fit_rows, labelled, panel

NARROW = 120  # digits: below this width the lists are above each other


class RolesTab(QWidget):
    """Edits the file while the server is stopped, and sends commands while it runs."""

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
        self.filling = False  # the lists: what is in the fields above them stays
        self.error = QLabel()
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.setWordWrap(True)

        self.roles = table(["Steam ID", "Role", ""])
        self.roles.setAccessibleName("Roles")
        self.role_id = id_line()
        self.role = QComboBox()
        self.role.addItems([name(role) for role in ROLES])
        self.role_add = QPushButton("Add")
        self.role_add.clicked.connect(self.add_role)
        self.role_remove = RowButton(self.roles, "Remove")
        self.role_remove.clicked.connect(self.remove_role)
        self.roles.itemSelectionChanged.connect(self.pick_role)
        self.role_id.textChanged.connect(self.name_buttons)
        self.role_id.returnPressed.connect(self.role_add.click)
        on_key(self.roles, DELETE, self.role_remove.click)

        self.bans = table(["Steam ID", "Type", "Until", "Times", ""])
        self.bans.setAccessibleName("Bans")
        self.ban_id = id_line()
        self.ban_type, self.minutes, self.permanent = ban_fields()
        self.ban_add = QPushButton("Add")
        self.ban_add.clicked.connect(self.add_ban)
        self.ban_remove = RowButton(self.bans, "Remove")
        self.ban_remove.clicked.connect(self.remove_ban)
        self.permanent.setMinimumHeight(self.ban_type.sizeHint().height())
        self.bans.itemSelectionChanged.connect(self.pick_ban)
        self.ban_id.textChanged.connect(self.name_buttons)
        self.ban_id.returnPressed.connect(self.ban_add.click)
        on_key(self.bans, DELETE, self.ban_remove.click)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addWidget(self.error)
        self.lists = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.lists.setSpacing(12)
        layout.addLayout(self.lists, 1)
        for title, entries, fields, stretch in (
            (
                "Roles",
                self.roles,
                (labelled("Steam ID", self.role_id), labelled("Role", self.role), self.role_add),
                2,
            ),
            (
                "Bans",
                self.bans,
                (
                    labelled("Steam ID", self.ban_id),
                    labelled("Type", self.ban_type),
                    labelled("Length", self.minutes),
                    self.permanent,
                    self.ban_add,
                ),
                3,
            ),
        ):
            section = Section(title)
            row = QHBoxLayout()
            row.setSpacing(10)
            for number, field in enumerate(fields):
                row.addWidget(field, 0 if number else 1, Qt.AlignmentFlag.AlignBottom)
            inside = QVBoxLayout(section)
            inside.setSpacing(ROWS)
            inside.addLayout(row)
            inside.addWidget(entries, 1)
            frame = panel(section)
            frame.layout().setStretch(0, 1)  # the list gets the height
            frame.layout().setStretch(1, 0)
            section.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
            self.lists.addWidget(frame, stretch)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """As when the lists are above each other, which a narrow window does."""
        frames = [self.lists.itemAt(index).widget() for index in range(self.lists.count())]
        width = max(frame.minimumSizeHint().width() for frame in frames)
        heights = [frame.minimumSizeHint().height() for frame in frames]
        beside = self.lists.direction() == QBoxLayout.Direction.LeftToRight
        return QSize(width + 24, (max if beside else sum)(heights) + 40)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        ways = QBoxLayout.Direction
        narrow = self.width() < NARROW * self.fontMetrics().horizontalAdvance("0")
        self.lists.setDirection(ways.TopToBottom if narrow else ways.LeftToRight)

    def name_buttons(self) -> None:
        """Whether the typed Steam ID is on the list already."""
        for line, entries, button in (
            (self.role_id, self.roles, self.role_add),
            (self.ban_id, self.bans, self.ban_add),
        ):
            known = [entries.item(row, 0).text() for row in range(entries.rowCount())]
            button.setText("Change" if line.text().strip() in known else "Add")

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
        chosen = [selected_id(each) for each in (self.roles, self.bans)]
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
        self.filling = True
        for each, steam_id in zip((self.roles, self.bans), chosen, strict=True):
            select_id(each, steam_id)
        self.filling = False
        self.name_buttons()
        self.set_locked(self.locked)

    def show_ended(self) -> None:
        """Bans end while the list is shown, without a change to the file."""
        for row, entry in enumerate(self.file.bans if self.file else []):
            item, text = self.bans.item(row, 2), until(entry.get("unban time point"))
            if item and item.text() != text:
                item.setText(text)

    def pick_role(self) -> None:
        row = selected(self.roles)
        if row >= 0 and not self.filling:
            self.role_id.setText(self.roles.item(row, 0).text())
            self.role.setCurrentText(self.roles.item(row, 1).text())
        self.set_locked(self.locked)

    def pick_ban(self) -> None:
        row = selected(self.bans)
        if row >= 0 and not self.filling:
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
            QMessageBox.warning(self, "Steam ID", plain(str(error)))
            return None

    def set_can_send(self, can_send: bool) -> None:
        """While the server runs, changes go through its console, and it writes the file.

        A ban that it ends stays in the list, with its count.
        """
        self.can_send = can_send
        self.ban_remove.setText("Unban" if can_send else "Remove")
        self.set_locked(self.locked)

    def set_locked(self, locked: bool) -> None:
        """`locked` means that the file cannot be saved. Commands can still work then."""
        self.locked = locked
        can_edit = self.file is not None and (self.can_send or not locked)
        for widget in (self.role_id, self.role, self.ban_id, self.ban_type, self.permanent):
            widget.setEnabled(can_edit)
        wait = not can_edit, WAIT
        for button in (self.role_add, self.ban_add):
            allow(button, wait)
        self.minutes.setEnabled(can_edit and not self.permanent.isChecked())
        self.role_remove.follow()
        self.ban_remove.follow()
        allow(self.role_remove, wait, (selected(self.roles) < 0, "Select a player"))
        row = selected(self.bans)
        ended = can_edit and self.can_send and row >= 0 and (
            minutes_left(self.file.bans[row].get("unban time point")) is None
        )
        none = row < 0, "Select a player"
        allow(self.ban_remove, wait, none, (ended, "This ban has ended"))


def id_line() -> QLineEdit:
    line = QLineEdit()
    line.setPlaceholderText("17 digits")
    line.setMinimumWidth(150)
    return line


def ban_fields() -> tuple[QComboBox, DurationBox, QCheckBox]:
    """The type of a ban, its length, and whether it is permanent."""
    kind = QComboBox()
    kind.setAccessibleName("Type of ban")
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
    widget.setMinimumHeight(150)  # some rows. In a small window the page scrolls.
    widget.setHorizontalHeaderLabels(headers)
    widget.verticalHeader().hide()
    fit_rows(widget)
    widget.setShowGrid(False)
    widget.setTabKeyNavigation(False)
    widget.setAlternatingRowColors(True)
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    header = widget.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    header.setHighlightSections(False)
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    return widget


def show(widget: QTableWidget, rows: list[list]) -> None:
    widget.clearSelection()
    widget.setCurrentCell(-1, -1)  # else Qt selects another row when this one goes away
    widget.setRowCount(len(rows))
    for row, values in enumerate(rows):
        for column, value in enumerate(values):
            text = "" if value is None else str(value)  # Steam IDs do not fit Qt's integers
            widget.setItem(row, column, QTableWidgetItem(text))


def selected_id(widget: QTableWidget) -> str:
    """The Steam ID in the first column. Empty without a selected row."""
    item = widget.item(selected(widget), 0)
    return item.text() if item else ""


def select_id(widget: QTableWidget, steam_id: str) -> None:
    """After the list was filled again."""
    for row in range(widget.rowCount() if steam_id else 0):
        if widget.item(row, 0).text() == steam_id:
            widget.selectRow(row)
            return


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
