"""Players…: who is on the server, with kick, ban and roles."""

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.players import NO_ROLE, Player
from wf2_servergui.core.privileges import ROLES

from .duration import duration_text
from .roles_tab import ban_fields, name, show, table
from .row_button import selected
from .section import roomy
from .wheel import WheelGuard


class PlayersDialog(QDialog):
    """Who is on the server. The window does the work and calls show_players()."""

    refresh = Signal()
    kick = Signal(object)  # the player
    set_role = Signal(object, str)  # the player, the role or NO_ROLE
    ban = Signal(object, str, object)  # the player, the type, minutes or None

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Players")
        self.resize(860, 480)
        self.players: list[Player] = []
        self.ready = False
        self.note = QLabel()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh)
        self.table = table(["Name", "Role", "Steam ID"])
        self.table.setAccessibleName("Players")
        self.table.itemSelectionChanged.connect(self.pick)
        self.kick_button = QPushButton("Kick")
        self.kick_button.clicked.connect(lambda: self.kick.emit(self.player()))
        self.role = QComboBox()
        self.role.setAccessibleName("Role")
        for value in (NO_ROLE, *ROLES):
            self.role.addItem(role(value) or "No role", value)
        self.role_button = QPushButton("Set role")
        self.role_button.clicked.connect(
            lambda: self.set_role.emit(self.player(), self.role.currentData())
        )
        self.ban_type, self.minutes, self.permanent = ban_fields()
        self.ban_button = QPushButton("Ban…")
        self.ban_button.clicked.connect(self.ask_ban)
        for button in (self.refresh_button, self.kick_button, self.role_button, self.ban_button):
            button.setAutoDefault(False)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        top = QHBoxLayout()
        top.addWidget(self.note, 1)
        top.addWidget(self.refresh_button)
        row = QHBoxLayout()
        row.addWidget(self.kick_button)
        row.addStretch()
        row.addWidget(self.role)
        row.addWidget(self.role_button)
        row.addStretch()
        for widget in (self.ban_type, self.minutes, self.permanent, self.ban_button):
            row.addWidget(widget)
        layout = QVBoxLayout(self)
        roomy(layout)
        layout.addLayout(top)
        layout.addWidget(self.table, 1)
        layout.addLayout(row)
        layout.addWidget(buttons)
        self.set_busy("Reading the players…")
        WheelGuard(self)

    def set_busy(self, text: str) -> None:
        self.ready = False
        self.note.setText(text)
        self.show_state()

    def show_players(self, players: list[Player] | None) -> None:
        """None after an error: the list stays as it was."""
        chosen = self.player()
        if players is not None:
            self.players = players
            show(self.table, [[p.name, role(p.role), p.steam_id] for p in players])
            for row, player in enumerate(players):
                if chosen and player.steam_id == chosen.steam_id:
                    with QSignalBlocker(self.table):  # else a role that is being chosen is lost
                        self.table.selectRow(row)
                    if player.role != chosen.role:
                        self.pick()
        count = len(self.players)
        self.note.setText(f"{count} player{'' if count == 1 else 's'}, bots not counted")
        self.ready = True
        self.show_state()

    def player(self) -> Player | None:
        row = selected(self.table)
        return self.players[row] if 0 <= row < len(self.players) else None

    def pick(self) -> None:
        if player := self.player():
            self.role.setCurrentIndex(max(0, self.role.findData(player.role)))
        self.show_state()

    def show_state(self) -> None:
        self.refresh_button.setEnabled(self.ready)
        can_act = self.ready and self.player() is not None
        for widget in (
            self.kick_button,
            self.role,
            self.role_button,
            self.ban_type,
            self.permanent,
            self.ban_button,
        ):
            widget.setEnabled(can_act)
        self.minutes.setEnabled(can_act and not self.permanent.isChecked())

    def ask_ban(self) -> None:
        player, kind = self.player(), self.ban_type.currentText()
        minutes = None if self.permanent.isChecked() else self.minutes.value()
        length = "permanently" if minutes is None else f"for {duration_text(minutes)}"
        text = f"{player.name}\n{player.steam_id}\n\n{kind} {length}?"
        if role(player.role):
            text += f" The player also stops being {role(player.role)}."
        button = QMessageBox.StandardButton
        box = QMessageBox(QMessageBox.Icon.Question, "Ban", text, button.Yes | button.Cancel, self)
        box.setTextFormat(Qt.TextFormat.PlainText)  # players choose their names
        box.setDefaultButton(button.Cancel)
        if box.exec() == button.Yes:
            self.ban.emit(player, kind.lower(), minutes)


def role(value: str) -> str:
    return "" if value == NO_ROLE else name(value)
