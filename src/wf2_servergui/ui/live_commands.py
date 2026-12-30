"""What the window sends to the running server, and what it says about the answers."""

from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMessageBox, QWidget

from wf2_servergui.core import control, live, live_config, players
from wf2_servergui.core.server_config import ServerConfig

from .background import Background, Done
from .events_tab import EventsTab
from .log_tab import LogTab
from .players_dialog import PlayersDialog
from .race_dialog import RaceDialog


class LiveCommands(QObject):
    """Changes the race, the settings, the players and the roles of the running server."""

    changed = Signal()
    failed = Signal(str, str)  # title and text
    told = Signal(str, str)  # for the foot of the window: text and tone
    show_events = Signal()  # the Events tab has the reason
    config_applied = Signal(str)  # or the error
    roles_changed = Signal(str)  # or the error
    answered = Signal(str, object)  # one command of a change, answer or None

    def __init__(
        self, window: QWidget, background: Background, events: EventsTab, log: LogTab
    ) -> None:
        super().__init__(window)
        self.window, self.background = window, background
        self.events, self.log = events, log
        self.server_dir: Path | None = None
        self.changing = False
        self.changing_text = ""
        self.applying = False  # the settings are on their way to the server
        self.not_applied = ""  # why the server did not take the saved files
        self.refused: tuple[int, str, str] | None = None  # the cup that the server did not take
        self.race_dialog: RaceDialog | None = None
        self.race_track = ""  # what the dialog was about
        self.players_dialog: PlayersDialog | None = None
        self.players_on: set[str] | None = None  # their ids at the last look at the log
        self.answered.connect(self.show_answer)

    def send(self, command: str, done: Done | None = None) -> None:
        self.background.run(
            partial(control.send, self.server_dir, command), done or partial(self.sent, command)
        )

    def sent(self, command: str, answer: str | None, error: str) -> None:
        if error:
            self.failed.emit("Not sent", error)
            return
        if answer is not None:
            self.log.show_answer(command, answer)
        place = "the server's own window" if answer is None else "the Log tab"
        self.told.emit(f"Sent. The server's answer is in {place}.", "")

    def apply_config(self, config: ServerConfig) -> None:
        """Send the changed settings to the server, which writes the file itself."""
        self.applying = True
        self.changed.emit()
        self.background.run(
            partial(
                live_config.apply,
                self.server_dir,
                config.path,
                live_config.changes(config),
                self.answered.emit,
            ),
            self.show_config_applied,
        )

    def show_config_applied(self, _: None, error: str) -> None:
        self.applying = False
        self.config_applied.emit(error)

    def change(
        self, commands: list[str], wanted: dict, applied: set[str] | None = None
    ) -> None:
        """Send commands and check that the race then has the wanted values.

        `applied` is what the server reads again with them, as in EventsTab.unapplied.
        """
        self.changing = True
        self.changing_text = "Applying…" if applied else "Changing…"
        self.not_applied = ""
        self.refused = None
        self.told.emit("", "")
        # Just after a start the first track still loads. During a race a refusal is final.
        since = self.window.runner.running_since
        until = 0.0 if self.log.racing() else since + live.LOAD_SECONDS
        self.background.run(
            partial(live.change, self.server_dir, commands, wanted, self.answered.emit, until),
            partial(self.show_change, commands, wanted, applied or set()),
        )

    def show_answer(self, command: str, answer: str | None) -> None:
        self.log.update_text()
        if answer is not None:
            self.log.show_answer(command, answer)
            self.refused = live.refused_cup(answer) or self.refused
        self.changed.emit()

    def show_change(
        self,
        commands: list[str],
        wanted: dict,
        applied: set[str],
        values: dict | None,
        error: str,
    ) -> None:
        """Show how a change went.

        `wanted` is what was asked for and `values` what the server has now, or None if its answer
        could not be read. `applied` names the files that it was told to read again.
        """
        self.changing = False
        self.log.update_text()
        failed = "Not applied" if applied else "Not changed"
        if error == live.CUP_RUNS:
            self.not_applied = error if applied else ""
            self.changed.emit()
            if self.end_cup_first(commands):
                self.change([live.END_CUP, *commands], wanted, applied)
            return
        if error:
            if self.refused and (reason := self.events.show_refused(*self.refused)):
                self.show_events.emit()
                error = (
                    f"{reason}\n\nChoose another event loop under Races from, then press "
                    "Apply now. No cup can be started until then."
                )
                self.not_applied = reason
            elif applied:
                self.not_applied = error
            self.changed.emit()
            self.failed.emit(failed, error)
            return
        if values is None or values == wanted:
            self.events.unapplied.difference_update(applied)
        if values is None:
            self.told.emit("Sent. The answer is in the server's own window.", "")
            return
        track = values.get("track", "")
        kept = {field: value for field, value in values.items() if value != wanted[field]}
        if kept:
            text = ", ".join(self.describe(kept, track))
            self.changed.emit()
            text = f"The server did not take all of it. It has: {text}"
            if "track" in kept and self.log.racing():
                (stays,) = self.describe({"track": track}, "")
                again = "Press Apply now again" if applied else "Try again"
                text = (
                    f"A race is being driven, so the server stays on {stays}. "
                    f"{again} when the race is over."
                )
            self.not_applied = text if applied else ""
            self.changed.emit()
            self.failed.emit(failed, text)
            return
        if applied:
            names = {"loop": "races", "cups": "cups"}
            news = " and ".join(name for part, name in names.items() if part in applied)
            self.told.emit(f"Applied. The server has the new {news}.", "good")
            return
        self.told.emit("Done. " + ", ".join(self.describe(values, track)), "good")

    def end_cup_first(self, commands: list[str]) -> bool:
        """Ask whether to end the cup that is in the way. Not when the window is closing."""
        if self.background.muted:
            return False
        what = "start the new one" if commands[0].startswith("cup start") else "change the race"
        if commands[0] == "cup reload":
            what = "apply the changes"
        box = QMessageBox(self.window)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Cup")
        box.setText(f"{live.CUP_RUNS} End it for everyone and {what}?")
        end = box.addButton("End cup", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))
        box.exec()
        return box.clickedButton() is end

    def describe(self, values: dict, track: str) -> list[str]:
        """The values of a race with their names, for showing."""
        tracks = {t.id: f"{t.venue}: {t.layout}" for t in self.events.tracks}
        names = {
            "track": tracks,
            "weather": self.events.weathers(track or self.race_track),
            "damage": self.events.damage,
            "runners": {0: "auto"} | {share: f"{share}%" for share in range(1, 101)},
        }
        labels = {"track": "", "weather": "", "damage": "damage ", "cars": "max cars "}
        return [
            f"{labels.get(field, field + ' ')}{names.get(field, {}).get(value, value)}"
            for field, value in values.items()
        ]

    def read_race(self) -> None:
        """The dialog opens at once and is filled when the server has answered."""
        dialog = self.race_dialog = RaceDialog(self.window)
        dialog.accepted.connect(self.change_race)
        dialog.end_race.connect(lambda: self.change(["race_end"], {}))
        dialog.open()
        self.background.run(
            partial(live.read_race, self.server_dir), partial(self.show_race, dialog)
        )

    def show_race(self, dialog: RaceDialog, race: live.Race | None, error: str) -> None:
        if dialog is not self.race_dialog or not dialog.isVisible():  # closed meanwhile
            return
        if race is None:
            dialog.reject()
            self.failed.emit("Current race", error)
            return
        (title,) = self.describe({"track": race.track}, "")
        weathers = self.events.weathers(race.track)
        dialog.show_race(race, title, weathers, self.events.damage)

    def change_race(self) -> None:
        race = self.race_dialog.old
        self.race_track = race.track
        if wanted := live.changes(race, self.race_dialog.race()):
            self.change(live.commands(wanted), wanted)

    def open_players(self) -> None:
        dialog = self.players_dialog = PlayersDialog(self.window)
        ask, answered = self.ask_players, self.answered.emit
        dialog.refresh.connect(lambda: ask("Reading the players…", players.read))
        dialog.kick.connect(lambda player: ask("Kicking…", players.kick, player, answered))
        dialog.set_role.connect(
            lambda *values: ask("Changing the role…", players.change_role, *values, answered)
        )
        dialog.ban.connect(lambda *values: ask("Banning…", players.ban, *values, answered))
        dialog.open()
        dialog.refresh.emit()

    def follow_players(self, ids: set[str] | None) -> None:
        """Read the open list again when someone has come or gone, as far as the log tells."""
        dialog = self.players_dialog
        before, self.players_on = self.players_on, None if ids is None else set(ids)
        if before is None or ids is None or before == ids:
            return
        if dialog and dialog.isVisible() and dialog.ready:
            read = partial(players.read, self.server_dir)
            self.background.run(read, partial(self.show_new, dialog))

    def show_new(self, dialog: PlayersDialog, found: list | None, _error: str) -> None:
        """Quietly: nobody asked. While a kick or a ban runs, that shows the list itself."""
        if found is not None and dialog is self.players_dialog and dialog.ready:
            dialog.show_players(found)

    def ask_players(self, text: str, action: Callable, *values: object) -> None:
        dialog = self.players_dialog
        dialog.set_busy(text)
        self.background.run(
            partial(action, self.server_dir, *values), partial(self.show_players, dialog)
        )

    def show_players(
        self, dialog: PlayersDialog, found: list[players.Player] | None, error: str
    ) -> None:
        if dialog is self.players_dialog and dialog.isVisible():
            dialog.show_players(found)
        elif not error:
            return
        if error:  # also when closed meanwhile: a kick or a ban may have failed
            self.failed.emit("Players", error)

    def change_roles(self, action: Callable, *values: object) -> None:
        """Roles and bans. The server writes the file."""
        self.background.run(
            partial(action, self.server_dir, *values, self.answered.emit),
            lambda _, error: self.roles_changed.emit(error),
        )
