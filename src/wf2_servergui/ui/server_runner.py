"""Starting and stopping the server, and what is known about the one that runs."""

from __future__ import annotations

import time
from dataclasses import replace
from datetime import date
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QMessageBox

from wf2_servergui.core import control, network
from wf2_servergui.core.events import DEFAULT_LOOP, loop_path, replaces_default
from wf2_servergui.core.files import SaveRefused, back_up
from wf2_servergui.core.logfile import NO_START, put_aside, summary
from wf2_servergui.core.process import find_server
from wf2_servergui.core.server_config import LOG_FILE, write_first
from wf2_servergui.core.steam import make_save_dir

if TYPE_CHECKING:
    from .main_window import MainWindow

START_SECONDS = 90  # a new Proton prefix takes a while
READY_SECONDS = 30  # then commands are sent although the log does not say that it has started
STOP_SECONDS = 15
STOP_AGAIN = 1000  # ms


class ServerRunner(QObject):
    """The window looks at it every second, and shows what it finds."""

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window
        self.running = False
        self.state_text = "Stopped"
        self.process = None  # what start() returned, until it ends
        self.starting_since: float | None = None
        self.stopping_since: float | None = None
        self.running_since = 0.0
        self.start_errors: list[str] = []
        self.told_to_stop = False  # by the user, in this app
        self.stop_failed = False
        self.server_mode = ""  # of the running server, as far as it can be told
        self.restart_mode: str | None = None  # to start with again when it has stopped
        self.vanished = ""  # when the server stopped without that
        self.exit_code: int | None = None  # of a server that this app started

    def is_running(self) -> bool:
        return find_server(self.window.server_dir) is not None

    def check_server(self) -> None:
        """Find out whether the server runs, and what the top bar says about it."""
        try:
            server = find_server(self.window.server_dir)
        except OSError as error:  # not known, so nothing may be saved
            self.running = True
            self.state_text = f"Cannot tell whether the server is running: {error}"
            return
        was_running, self.running = self.running, server is not None
        if self.running:
            if not was_running:
                self.running_since = time.monotonic()
            self.vanished = ""
            if not was_running and self.process is None:  # started elsewhere
                self.exit_code = None
        elif was_running:
            self.vanished = "" if self.told_to_stop else time.strftime("%H:%M")
            self.told_to_stop = self.stop_failed = False
        self.server_mode = server.mode if server else ""
        mode = f" ({self.server_mode})" if self.server_mode else ""
        self.state_text = f"Running{mode}" if self.running else "Stopped"
        if self.running:
            self.starting_since = None
            if self.stopping_since is not None:
                late = time.monotonic() - self.stopping_since > STOP_SECONDS
                self.state_text = "Still running after shutdown was sent" if late else "Stopping…"
        else:
            self.stopping_since = None
            if self.starting_since is not None:
                self.state_text = "Starting…"

    def is_ready(self) -> bool:
        """Whether the running server takes commands. Online it first asks the router."""
        waited = time.monotonic() - self.running_since
        return self.running and (self.window.log.started() or waited > READY_SECONDS)

    def reason(self, errors: list[str]) -> str:
        """Why the server did not start. It does not say so when another program has its port."""
        text = summary(errors)
        port = self.window.config.net.get("game port") if self.window.config else None
        if NO_START in errors and not self.running and type(port) is int:
            if network.port_in_use(port):
                text += (
                    f" Another program uses UDP port {port}. Close it, or change the port in the "
                    "Server tab."
                )
        return text

    def add_log_file(self) -> None:
        """The server names none by default. Errors, the current track and weather come from it."""
        folder, server = self.window.save_dir, self.window.server_dir
        try:
            if not self.is_running():
                if folder is None and server:  # its very first start
                    folder = make_save_dir(server)
                if folder and write_first(folder):
                    self.window.reload()
                    return
        except OSError as error:
            self.window.tell(f"No log file: {error}", "bad")
        config = self.window.config
        if config is None or config.net.get("log file name") not in (None, ""):
            return
        config.net["log file name"] = LOG_FILE
        try:
            config.save(self.is_running)
        except (SaveRefused, OSError) as error:  # the server can run without it
            self.window.tell(f"No log file: {error}", "bad")
        self.window.reload()

    def put_log_aside(self) -> None:
        path = self.window.log.reader.path if self.window.log.reader else None
        try:
            if path and path.parent == self.window.save_dir and not self.is_running():
                put_aside(path, date.today())
        except OSError as error:  # the server can go on with the old one
            self.window.tell(f"The old log was not put aside: {error}", "bad")

    def start_server(self, mode: str = "") -> None:
        """The config and the log are prepared first: a running server has both in use."""
        self.add_log_file()
        self.put_log_aside()
        settings, folder = self.window.settings.settings, self.window.save_dir
        try:
            if folder and replaces_default(folder, self.window.events.active_loop()):
                back_up(loop_path(folder, DEFAULT_LOOP))
            self.process = control.start(replace(settings, mode=mode or settings.mode))
        except (control.ControlError, OSError) as error:
            self.window.show_error("Not started", str(error))
        else:
            self.starting_since = time.monotonic()
            self.vanished, self.exit_code = "", None
            self.start_errors = []
            self.window.log.forget_errors()
        self.window.poll()

    def check_start(self) -> None:
        """Notice a start that failed. Also collects the ended process."""
        code = self.process.poll() if self.process else None
        ended = code is not None
        if ended:
            self.process, self.exit_code = None, code
        if self.starting_since is None:
            return
        if ended or time.monotonic() - self.starting_since > START_SECONDS:
            self.starting_since = None
            self.state_text = "Stopped"
            reason = f"It ended with code {code}." if ended else "It has not appeared."
            text = f"The server did not start. {reason}\n{self.reason(self.window.log.errors())}"
            self.window.show_error("Not started", text.strip())

    def stop_server(self) -> None:
        if self.sure_about_players("Stop server", "Stop the server?"):
            self.send_stop()

    def restart_server(self) -> None:
        """A stop and a start, in the mode that it runs in."""
        if self.sure_about_players("Restart", "Restart the server?"):
            self.restart_mode = self.server_mode
            self.send_stop()

    def start_again(self) -> None:
        mode, self.restart_mode = self.restart_mode, None
        if self.window.dirty:
            self.window.tell("Not started again. Save or revert your changes first.", "bad")
        else:
            self.start_server(mode or "")

    def sure_about_players(self, title: str, question: str) -> bool:
        """Asks only if somebody is on the server, as far as the log tells."""
        self.window.log.update_text()
        count = self.window.log.players()
        if not count:
            return True
        who = "1 player is" if count == 1 else f"{count} players are"
        return self.sure_to_end(title, f"{question}\n\n{who} on it and will be disconnected.")

    def send_stop(self) -> None:
        self.stop_failed = False
        self.stopping_since = time.monotonic()
        self.told_to_stop = True
        self.window.commands.send("shutdown", self.shutdown_sent)
        self.window.poll()

    def stop_again(self) -> None:
        """The server drops what is typed before it has started."""
        self.window.poll()
        since = self.stopping_since  # None once the server has stopped
        if since is not None and time.monotonic() - since < STOP_SECONDS:
            self.window.commands.send("shutdown", self.shutdown_sent)

    def shutdown_sent(self, answer: str | None, error: str) -> None:
        """The top bar shows how it goes on."""
        if answer is not None and not control.stopping(answer):
            QTimer.singleShot(STOP_AGAIN, self, self.stop_again)
        if error:
            self.stopping_since = self.restart_mode = None
            self.told_to_stop = False
            self.stop_failed = True
            self.window.refresh()
            self.window.show_error("Not sent", error)
        elif answer is not None:
            self.window.log.show_answer("shutdown", answer)

    def send_command(self, command: str) -> None:
        """From the Log tab."""
        command = command.strip()
        if command.lower() in ("exit", "quit"):
            text = f"{command} ends the server at once. Players are disconnected."
            if not self.sure_to_end("Send", text):
                return
        if command.lower() not in ("shutdown", "exit", "quit"):
            self.window.commands.send(command)
            return
        self.told_to_stop = True
        sent = self.shutdown_sent if command == "shutdown" else self.exit_sent
        self.window.commands.send(command, sent)

    def exit_sent(self, answer: str | None, error: str) -> None:
        if error:
            self.told_to_stop = False
            self.window.show_error("Not sent", error)

    def kill_server(self) -> None:
        """For a server that does not react to Stop server."""
        if self.sure_to_end("Force stop", "End the server at once? Players are disconnected."):
            self.told_to_stop = True
            self.restart_mode = None
            try:
                control.kill(self.window.server_dir)
            except control.ControlError as error:
                self.told_to_stop = False
                self.window.show_error("Not stopped", str(error))
            self.window.poll()

    def sure_to_end(self, title: str, text: str) -> bool:
        button = QMessageBox.StandardButton
        answer = QMessageBox.warning(
            self.window, title, text, button.Yes | button.Cancel, button.Cancel
        )
        return answer == button.Yes
