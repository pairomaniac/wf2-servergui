from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.files import SaveRefused
from wf2_servergui.core.process import server_arguments, server_mode
from wf2_servergui.core.server_config import FILE_NAME, ServerConfig
from wf2_servergui.core.settings import load_settings, save_settings
from wf2_servergui.core.tracks import read_tracks, weather_names

from .events_tab import EventsTab
from .server_tab import ServerTab
from .settings_tab import SettingsTab

POLL_MS = 2000


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Wreckfest 2 Server")
        self.resize(1080, 760)
        self.config: ServerConfig | None = None
        self.running = False

        self.state = QLabel()
        self.state.setTextFormat(Qt.TextFormat.RichText)
        self.notice = QLabel()
        self.notice.setWordWrap(True)
        self.notice.setStyleSheet("background: #ffe8a3; color: #3b2f00; padding: 6px;")

        self.server = ServerTab()
        self.events = EventsTab()
        self.settings = SettingsTab()
        self.server_page = QScrollArea()
        self.server_page.setWidgetResizable(True)
        self.server_page.setFrameShape(QScrollArea.Shape.NoFrame)
        self.server_page.setWidget(self.server)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.server_page, "Server")
        self.tabs.addTab(self.events, "Events")
        self.tabs.addTab(self.settings, "Settings")

        self.changes = QLabel()
        self.changes.setWordWrap(True)
        self.revert_button = QPushButton("Revert")
        self.revert_button.clicked.connect(self.reload)
        self.save_button = QPushButton("Save")
        self.save_button.clicked.connect(self.save)
        bottom = QHBoxLayout()
        bottom.addWidget(self.changes, 1)
        bottom.addWidget(self.revert_button)
        bottom.addWidget(self.save_button)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.addWidget(self.state)
        layout.addWidget(self.notice)
        layout.addWidget(self.tabs, 1)
        layout.addLayout(bottom)
        self.setCentralWidget(body)

        self.reload()
        self.server.changed.connect(self.refresh)
        self.events.changed.connect(self.refresh)
        self.settings.changed.connect(self.refresh)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(POLL_MS)

    def reload(self) -> None:
        """Read the settings and the server's files again. Unsaved changes are lost."""
        settings = load_settings()
        self.server_dir = settings.find_server()
        self.save_dir = settings.find_save_dir()
        if self.server_dir:
            self.events.set_game_data(
                self.server_dir, read_tracks(self.server_dir)[0], weather_names(self.server_dir)
            )
        else:
            self.events.set_game_data(None, [], {})
        self.settings.load(settings)
        self.config = None
        self.config_error = ""
        if self.save_dir is None:
            self.config_error = (
                "The save folder was not found. Start the server once, or choose the folder in "
                "Settings."
            )
        else:
            try:
                self.config = ServerConfig(self.save_dir)
                self.server.load(self.config)
                self.events.load(self.config, self.save_dir)
            except (OSError, ValueError) as error:
                self.config = None
                self.config_error = f"{self.save_dir / FILE_NAME} cannot be read: {error}"
        self.check_server()
        self.refresh()

    def is_running(self) -> bool:
        return server_arguments(self.server_dir) is not None

    def check_server(self) -> None:
        try:
            arguments = server_arguments(self.server_dir)
        except OSError as error:  # not known, so nothing may be saved
            self.running = True
            self.state_text = f"Cannot tell whether the server is running: {error}"
            return
        self.running = arguments is not None
        mode = server_mode(arguments) if arguments else ""
        self.state_text = f"Running{f' ({mode})' if mode else ''}" if self.running else "Stopped"

    def poll(self) -> None:
        was_running = self.running
        self.check_server()
        # The server writes its files on shutdown. Unsaved changes stay until reverted.
        if was_running and not self.running and not self.dirty:
            self.reload()
        else:
            self.refresh()

    @property
    def dirty(self) -> bool:
        config_changed = self.config is not None and self.config.changed
        return config_changed or self.settings.edited() != self.settings.settings

    def refresh(self) -> None:
        color = "#2e9e4f" if self.running else "#888888"
        self.state.setText(f'<span style="color:{color}">●</span> <b>{self.state_text}</b>')
        notice = self.config_error
        if self.running and not notice:
            notice = ("The server is running. Stop it to edit: it overwrites these files on "
                      "shutdown.")
        self.notice.setText(notice)
        self.notice.setVisible(bool(notice))
        for page in (self.server_page, self.events):
            self.tabs.setTabEnabled(self.tabs.indexOf(page), self.config is not None)
        self.server.set_locked(self.running)
        self.events.set_locked(self.running)
        self.settings.set_locked(self.running)

        dirty = self.dirty
        problems = self.settings.problems()
        if self.config is not None and self.config.changed:
            problems += self.config.problems()
        text = "Unsaved changes" if dirty else "No unsaved changes"
        if dirty and problems:
            text = "Cannot save. " + "; ".join(problems)
        self.changes.setText(text)
        self.revert_button.setEnabled(dirty)
        self.save_button.setEnabled(dirty and not problems and not self.running)

    def save(self) -> bool:
        try:
            if self.config is not None and self.config.changed:
                self.config.save(self.is_running)
            if self.settings.edited() != self.settings.settings:
                save_settings(self.settings.edited())
        except (SaveRefused, OSError) as error:
            self.show_error(str(error))
            return False
        self.reload()
        return True

    def show_error(self, text: str) -> None:
        QMessageBox.critical(self, "Not saved", text)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.dirty:
            button = QMessageBox.StandardButton
            choices = button.Discard | button.Cancel
            if self.save_button.isEnabled():
                choices |= button.Save
            answer = QMessageBox.question(self, "Unsaved changes", "Close without saving?", choices)
            if answer == button.Cancel or (answer == button.Save and not self.save()):
                event.ignore()
                return
        event.accept()
