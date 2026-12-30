"""The top bar: what the server does, its addresses, and the buttons that start and stop it."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton

from wf2_servergui.core import network, update

from . import theme
from .addresses import Addresses
from .allow import SAVE, WAIT, allow
from .plain import plain

if TYPE_CHECKING:
    from .main_window import MainWindow

# Widths with text of the usual size. Larger text needs more.
ROOM_FOR_ADDRESSES = 1100  # a narrower window has only the buttons to copy them
ROOM_FOR_LOGO = 900
BAR_WIDTH = 600  # room for the buttons and a little of the state
LOGO = Path(__file__).parent / "logo.png"
LOGO_HEIGHT = 40


class TopBar(QFrame):
    """Shows only the buttons that fit what the server does."""

    def __init__(self, window: MainWindow) -> None:
        super().__init__()
        self.window = window
        runner, commands = window.runner, window.commands
        ratio = window.devicePixelRatioF()
        self.logo = logo = QLabel()

        def draw_logo() -> None:
            picture = QPixmap(str(LOGO)).scaledToHeight(
                round(theme.px(LOGO_HEIGHT) * ratio), Qt.TransformationMode.SmoothTransformation
            )
            picture.setDevicePixelRatio(ratio)
            logo.setPixmap(picture)

        theme.fit(logo, draw_logo)
        logo.setAccessibleName(update.NAME)
        self.state = QLabel()
        self.state.setTextFormat(Qt.TextFormat.RichText)
        self.state.setMinimumWidth(1)  # a long track name must not widen the window
        self.mode = QComboBox()
        self.mode.setAccessibleName("Local or online")
        self.mode.addItems(["Local (not listed)", "Online (listed)"])
        self.mode.currentIndexChanged.connect(window.save_mode)
        self.start_button = QPushButton("Start server")
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(lambda: runner.start_server())
        self.race_button = QPushButton("Current race…")
        self.race_button.setToolTip("Change the weather, laps, bots and other rules while it runs")
        self.race_button.clicked.connect(commands.read_race)
        self.players_button = QPushButton("Players…")
        self.players_button.setToolTip("See who is on the server, kick, ban or give a role")
        self.players_button.clicked.connect(commands.open_players)
        self.addresses = Addresses(window.background)
        self.addresses.told.connect(window.tell)
        self.restart_button = QPushButton("Restart")
        self.restart_button.setToolTip("Stop the server and start it again")
        self.restart_button.clicked.connect(runner.restart_server)
        self.stop_button = QPushButton("Stop server")
        self.stop_button.setObjectName("stop")
        self.stop_button.clicked.connect(runner.stop_server)
        self.kill_button = QPushButton("Force stop…")
        self.kill_button.setObjectName("force")
        self.kill_button.clicked.connect(runner.kill_server)
        self.setObjectName("bar")
        # Else a wide window could not be made narrow. The logo and addresses go then.
        theme.fit(
            self, lambda: self.setMinimumSize(theme.px(BAR_WIDTH), theme.px(LOGO_HEIGHT) + 20)
        )
        top = QHBoxLayout(self)
        top.setContentsMargins(16, 10, 16, 10)
        top.setSpacing(8)
        top.addWidget(logo)
        top.addSpacing(10)
        top.addWidget(self.state, 1)
        for widget in (
            self.addresses,
            self.mode,
            self.start_button,
            self.race_button,
            self.players_button,
            self.restart_button,
            self.stop_button,
            self.kill_button,
        ):
            top.addWidget(widget)

    def show_state(self) -> None:
        """The second line has the track and the weather while the server runs."""
        runner, updates, log = self.window.runner, self.window.updates, self.window.log
        color = "#7ed08a" if runner.running else "#a9bccb"  # on the blue bar
        waiting = runner.running and runner.stopping_since is None and not runner.is_ready()
        state = "Starting…" if waiting else runner.state_text
        if runner.restart_mode is not None and runner.stopping_since is not None:
            state = "Restarting…"
        lines = [state + self.players_text()]
        if runner.running and log.reachable():
            lines[0] += " · Reachable"
        if updates.installing and self.window.server_dir:
            lines = [f"Updating the server{f': {updates.progress} %' if updates.progress else '…'}"]
        if runner.running and (race := log.current_race()):
            lines.append(race)
        first, *others = (escape(self.shorten(line)) for line in lines)
        text = f'<span style="color:{color}">●</span> <b>{first}</b>'
        self.state.setText("<br>".join([text, *others]))
        self.state.setToolTip(plain("\n".join(lines)))
        self.fit_bar()

    def update_buttons(self, dirty: bool, busy: bool, can_change: bool) -> None:
        window, runner = self.window, self.window.runner
        stopping = runner.stopping_since
        there, ready = window.server_dir is not None, runner.is_ready()
        can_send, ending = ready and there, stopping is not None or runner.stop_failed
        seen = {
            self.mode: not runner.running,  # the state says it then
            self.start_button: not runner.running,
            self.race_button: can_send,
            self.players_button: can_send,
            self.addresses: ready,
            self.restart_button: can_send and not ending,
            self.stop_button: runner.running,
            self.kill_button: runner.running and there and (ending or not can_send),
        }
        # Hide first: with all of them for a moment, a small window would grow and stay so.
        for button in sorted(seen, key=seen.get):
            button.setVisible(seen[button])
        self.mode.setEnabled(not busy)
        ends = (stopping is not None, "The server is stopping")
        allow(self.start_button, (busy, WAIT), (dirty, SAVE))
        allow(self.stop_button, (not there, "The server's folder was not found"), ends)
        allow(self.restart_button, (dirty, SAVE), (not can_change, WAIT))
        allow(self.race_button, ends, (window.commands.changing, WAIT))
        allow(self.players_button, ends)

    def fit_bar(self) -> None:
        """In a narrow window what the server does matters more than the logo and the addresses."""
        self.logo.setVisible(self.window.width() >= theme.px(ROOM_FOR_LOGO))
        net = self.window.config.net if self.window.config else {}
        port = net.get("game port", 30100)
        here = network.local_address() if self.window.runner.running else ""
        self.addresses.update_from(
            f"{here}:{port}" if here else "",
            str(net.get("public address") or self.window.log.address()),
            port,
            self.window.width() >= theme.px(ROOM_FOR_ADDRESSES),
        )

    def players_text(self) -> str:
        """Bots are not counted."""
        ready = self.window.runner.is_ready() and self.window.runner.stopping_since is None
        count = self.window.log.players() if ready else None
        if count is None:
            return ""
        return f" · {count} player{'' if count == 1 else 's'}"

    def shorten(self, line: str) -> str:
        """Cut with an ellipsis where the buttons begin."""
        room = self.state.width() - 24  # the dot, and bold is wider
        return self.state.fontMetrics().elidedText(line, Qt.TextElideMode.ElideRight, room)
