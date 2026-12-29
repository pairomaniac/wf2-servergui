"""The bottom bar: what is not saved or applied, what just happened, and Undo, Revert, Save."""

from __future__ import annotations

import re
import time
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea

from . import theme
from .allow import SAVE, STOP, WAIT, allow
from .plain import plain
from .section import set_main, set_tone

if TYPE_CHECKING:
    from .main_window import MainWindow

MESSAGE_SECONDS = 8


class Foot(QFrame):
    """Has room for two lines, so that nothing moves."""

    def __init__(self, window: MainWindow) -> None:
        super().__init__()
        self.window = window
        self.message = ""  # what just happened, for a moment
        self.message_tone = ""
        self.message_since = 0.0
        self.message_state: tuple | None = None  # what was unsaved and not applied at that time
        self.changes = QLabel()
        self.changes.setWordWrap(True)
        self.changes.setTextFormat(Qt.TextFormat.PlainText)
        theme.fit(
            self.changes,
            lambda: self.changes.setMinimumHeight(2 * self.changes.fontMetrics().lineSpacing()),
        )
        self.apply_button = QPushButton("Apply now")
        self.apply_button.setObjectName("primary")
        self.apply_button.clicked.connect(window.apply_events)
        self.undo_button = QPushButton("Undo")
        self.undo_button.setToolTip("Take back the last change (Ctrl+Z)")
        self.undo_button.clicked.connect(window.undo)
        self.redo_button = QPushButton("Redo")
        self.redo_button.setToolTip("Make the change again that was undone (Ctrl+Y)")
        self.redo_button.clicked.connect(window.redo)
        self.revert_button = QPushButton("Revert all")
        self.revert_button.setToolTip("Drop all unsaved changes, on every tab")
        self.revert_button.clicked.connect(window.revert)
        self.save_button = QPushButton("Save")
        self.save_button.setObjectName("primary")
        self.save_button.setToolTip("Ctrl+S")
        self.save_button.clicked.connect(window.save)
        self.setObjectName("bottom")
        bottom = QHBoxLayout(self)
        bottom.setContentsMargins(16, 10, 16, 10)
        bottom.setSpacing(8)
        bottom.addWidget(self.changes, 1)
        for button in (
            self.apply_button,
            self.undo_button,
            self.redo_button,
            self.revert_button,
            self.save_button,
        ):
            bottom.addWidget(button)

    def tell(self, text: str, tone: str) -> None:
        """For some seconds, or until the next edit or save. `tone` as in set_tone()."""
        self.message_state = None
        self.message_tone = tone
        self.message, self.message_since = text.strip(), time.monotonic()

    def message_is_new(self) -> bool:
        return time.monotonic() - self.message_since < MESSAGE_SECONDS

    def update_buttons(self, dirty: bool, starting: bool, can_change: bool) -> None:
        window, events, commands = self.window, self.window.events, self.window.commands
        running, config = window.runner.running, window.config
        problems = window.problems()
        waits = running and bool(events.unapplied)
        if not waits:
            commands.not_applied = ""
        others = config is not None and config.changed  # they go another way
        self.apply_button.setText("Save and apply" if dirty and not others else "Apply now")
        self.show_text(dirty, waits, problems)

        nothing, busy = (not dirty, "Nothing to save"), (starting or commands.applying, WAIT)
        live = not window.settings_changed() and all(
            file.live or (file is config and can_change) for file in window.changed_files()
        )
        waiting = running and not window.runner.is_ready()
        allow(self.undo_button, (not window.history.steps, "Nothing to undo"), busy)
        allow(self.redo_button, (not window.history.undone, "Nothing to redo"), busy)
        allow(self.revert_button, nothing, (commands.applying, WAIT))
        allow(
            self.save_button,
            nothing,
            busy,
            (running and not live, WAIT if waiting else STOP),
            (problems, plain("\n".join(problems))),
        )
        set_main(self.save_button, not waits)
        self.apply_button.setVisible(bool(events.unapplied))
        allow(
            self.apply_button,
            (dirty and problems, plain("\n".join(problems[:1]))),
            (dirty and (others or not self.save_button.isEnabled()), SAVE),
            (not events.can_send or commands.changing, WAIT),
            tip="Saves your changes first" if dirty else "",
        )

    def show_text(self, dirty: bool, waits: bool, problems: list[str]) -> None:
        """A reason why saving is not possible is never covered by a message."""
        commands = self.window.commands
        state = dirty, frozenset(self.window.events.unapplied)
        if self.message_state is None:
            self.message_state = state
        elif self.message_state != state:  # there is something newer to say
            self.message = ""
        text = "Unsaved changes" if dirty else "No unsaved changes"
        tip = ""
        if dirty and problems:
            more = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
            text, tip = f"Cannot save. {problems[0]}{more}", "\n".join(problems)
        elif commands.not_applied and not dirty:
            tip = commands.not_applied
            text = f"Not applied. {tip.splitlines()[0]}"
        elif self.window.runner.running:
            if waits and not dirty:
                text = "Saved, but the server does not have it yet"
            text = f"{text}. {self.hint()}"
        tone = "bad" if tip else "warn" if dirty or waits else "quiet"
        if commands.applying or commands.changing:
            text, tip, tone = commands.changing_text, "", ""
            if commands.applying:
                text = "Changing the server's settings…"
        elif self.message and tone != "bad" and self.message_is_new():
            tip, tone = self.message, self.message_tone
            room = max(200, self.changes.width() * 7 // 4)  # two lines, that wrap at a space
            text = self.changes.fontMetrics().elidedText(tip, Qt.TextElideMode.ElideMiddle, room)
            text = re.sub(r"([/\\])", "\\1\u200b", text)  # a path can wrap at its folders
        self.changes.setText(text)
        self.changes.setToolTip(plain(tip))
        set_tone(self.changes, tone)

    def hint(self) -> str:
        """While the server runs: how a change gets to it."""
        events = self.window.events
        if "loop" in events.unapplied:
            return f"{self.apply_button.text()} starts the event loop again from race 1."
        if events.unapplied:
            return f"{self.apply_button.text()} does not interrupt the race."
        loop = events.loops.get(events.active_loop())
        if loop and loop.changed:
            return "After Save, Apply now starts the event loop again from race 1."
        page = self.window.tabs.currentWidget()
        page = page.widget() if isinstance(page, QScrollArea) else page
        return getattr(page, "HINT", "")
