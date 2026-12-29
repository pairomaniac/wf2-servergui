"""The Server tab: the server's own settings."""

from collections.abc import Callable

from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core import live_config
from wf2_servergui.core.files import UNTESTED_LIMIT
from wf2_servergui.core.server_config import (
    BAN_DURATION,
    BAN_KINDS,
    COUNTDOWN,
    DURATIONS,
    LOG_FILE,
    MAX_LENGTH,
    REPORT_LIMIT,
    REPORT_LIMITS,
    VOTING,
    ServerConfig,
    set_flag,
    spaces_between_flags,
    split_flags,
)

from . import theme
from .duration import DurationBox
from .race_fields import set_number
from .section import ROWS, Section, labelled, link, panel

OPTIONS = {  # flag: (label, whether a tick means that the flag is not set, tooltip)
    "leader enabled": (
        "Race director",
        False,
        "The first player to join can change the track and rules from the lobby.",
    ),
    "idle kicker disabled": (
        "Kick idle players",
        True,
        "A player who does nothing for 60 seconds from the race start is kicked.",
    ),
    "race end timer disabled": (
        "Time out after the first finisher",
        True,
        "The others have limited time left once the first player finishes.",
    ),
    "event loop disabled": (
        "Advance through the event loop",
        True,
        "Without this the server does not go to the next race by itself.",
    ),
    "hide default user liveries": (
        "Show custom liveries of normal users",
        True,
        "Without this the liveries of players without a role are hidden. Admins can still show "
        "them.",
    ),
    "disable auto-admin": (
        "Make the host's Steam account admin",
        True,
        "The Steam account that runs the server becomes admin at the first start.",
    ),
    "cup auto rotate": (
        "Vote between cups",
        True,
        "Without this the next cup on the list starts when a cup ends.",
    ),
}
DURATION_LABELS = (  # label, tooltip
    ("Length of automatic bans", "Length of the bans that come from reports"),
    ("Length of bans by admins", "Length of the bans that moderators and admins give"),
    ("Length of other bans", "Length of any other ban"),
)
BAN_TIPS = {
    "censor": "Liveries are hidden from others",
    "silence": "Liveries and chat are hidden from others",
    "suspend": "Cannot join the server",
}
TIPS = {
    "countdown time": "How long the lobby waits before a race",
    "voting time": "How long players can vote for the next cup",
}


class SecondsBox(QDoubleSpinBox):
    """Shows milliseconds as seconds, with decimals only when they are needed."""

    def __init__(self) -> None:
        super().__init__()
        self.setDecimals(3)
        self.setSuffix(" s")

    def textFromValue(self, value: float) -> str:
        return self.locale().toString(value, "g", 9)

    def validate(self, text: str, position: int) -> tuple:
        """Both 45.5 and 45,5 work, whatever the system's language uses."""
        for mark in ".,":
            text = text.replace(mark, self.locale().decimalPoint())
        return super().validate(text, position)


NARROW = 105  # digits: below this width the flags go under the other settings
OPTIONAL = ("public address",)  # can be added to a file from before the server had it


class ServerTab(QWidget):
    """Each field writes to the opened config at once. Saving is up to the window."""

    changed = Signal()
    HINT = "Save changes the running server at once. Stop it to edit the grey fields."

    def __init__(self) -> None:
        super().__init__()
        self.config: ServerConfig | None = None
        self.locked = self.live = False
        # (widget, section, key, type in the file, function that shows a value)
        self.fields: list[tuple[QWidget, str, str, type, Callable]] = []

        identity = Section("Identity")
        self.name = self.line("net", "name")
        self.description = QPlainTextEdit()
        self.description.setTabChangesFocus(True)
        self.description.setObjectName("field")
        theme.fit(
            self.description,
            lambda: self.description.setFixedHeight(
                max(54, 3 * self.description.fontMetrics().lineSpacing())
            ),
        )
        self.description.textChanged.connect(
            lambda: self.write("net", "description", self.description.toPlainText())
        )
        self.fields.append(
            (self.description, "net", "description", str, self.description.setPlainText)
        )
        self.password = self.line("net", "password")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        show = link("Show")
        show.setCheckable(True)
        show.toggled.connect(
            lambda on: self.password.setEchoMode(
                QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password
            )
        )
        show.toggled.connect(lambda on: show.setText("Hide" if on else "Show"))
        password = QWidget()
        row = QHBoxLayout(password)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        row.addWidget(self.password, 1)
        row.addWidget(show)
        self.port = self.number("net", "game port", 1, 65535)
        self.address = self.line("net", "public address")
        self.address.setPlaceholderText("name.at.ply.gg:12345")
        self.log_file = self.line("net", "log file name")
        self.log_file.setPlaceholderText(f"{LOG_FILE} if empty")
        fields = QGridLayout(identity)
        fields.setVerticalSpacing(ROWS)
        fields.addWidget(labelled("Name", self.name), 0, 0, 1, 2)
        fields.addWidget(labelled("Password", password), 0, 2)
        fields.addWidget(labelled("Description", self.description), 1, 0, 1, 3)
        network = Section("Network and log")
        line = QGridLayout(network)
        line.addWidget(labelled("Game port (UDP)", self.port), 0, 0)
        line.addWidget(labelled("Public address, behind a tunnel", self.address), 0, 1)
        line.addWidget(labelled("Log file name", self.log_file), 0, 2)
        self.password.setAccessibleName("Password")

        lobby = Section("Lobby")
        times = QHBoxLayout(lobby)
        times.setSpacing(12)
        self.countdown = self.seconds("countdown time", COUNTDOWN)
        self.voting = self.seconds("voting time", VOTING)
        for text, box in (("Countdown", self.countdown), ("Voting time", self.voting)):
            theme.fit(box, lambda box=box: box.setFixedWidth(theme.px(130)))
            times.addWidget(labelled(text, box))
        times.addStretch()
        for grid in (fields, line):
            grid.setHorizontalSpacing(12)
            for column, stretch in enumerate((2, 4, 3)):
                grid.setColumnStretch(column, stretch)

        flags = Section("Rules of the server")
        layout = QVBoxLayout(flags)
        layout.setSpacing(8)
        self.flags: dict[str, QCheckBox] = {}
        for flag, (text, inverted, tip) in OPTIONS.items():
            check = QCheckBox(text)
            check.setToolTip(tip)
            check.toggled.connect(
                lambda on, flag=flag, inverted=inverted: self.write_flag(flag, on != inverted)
            )
            self.flags[flag] = check
            layout.addWidget(check)
        self.flag_note = QLabel()
        self.flag_note.setTextFormat(Qt.TextFormat.PlainText)
        self.flag_note.setWordWrap(True)
        layout.addWidget(self.flag_note)
        layout.addStretch()

        bans = Section("Moderation")
        grid = QGridLayout(bans)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        for column, kind in enumerate(BAN_KINDS, 1):
            grid.addWidget(label(kind.capitalize(), BAN_TIPS[kind]), 0, column)
            limit = self.number(REPORT_LIMITS, f"{kind} report limit", *REPORT_LIMIT)
            limit.setSpecialValueText("Off")
            limit.setAccessibleName(f"{kind.capitalize()} after this many reports")
            grid.addWidget(limit, 1, column)
            for row, section in enumerate(DURATIONS, 2):
                key = f"{kind} duration"
                box = self.number(section, key, *BAN_DURATION, DurationBox())
                box.setAccessibleName(f"{DURATION_LABELS[row - 2][0]}, {kind}")
                grid.addWidget(box, row, column)
        reports = ("Ban after this many reports", "This many reports from players lead to a ban")
        for row, texts in enumerate((reports, *DURATION_LABELS), 1):
            grid.addWidget(label(*texts), row, 0)
        grid.setColumnStretch(4, 1)

        self.flag_panel = panel(flags)
        self.narrow = False
        self.page = QGridLayout(self)
        self.page.setContentsMargins(12, 12, 12, 12)
        self.page.setSpacing(12)
        self.main_panel = panel(identity, network, lobby)
        self.page.addWidget(self.main_panel, 1, 0)
        self.page.addWidget(self.flag_panel, 1, 1)
        self.page.addWidget(panel(bans), 3, 0, 1, 2)
        self.page.setRowStretch(4, 1)
        self.page.setColumnStretch(0, 3)
        self.page.setColumnStretch(1, 2)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """Narrower than the two panels beside each other. Then they go below each other."""
        hint = super().minimumSizeHint()
        return hint if self.narrow else QSize(min(hint.width(), 640), hint.height())

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        narrow = self.width() < NARROW * self.fontMetrics().horizontalAdvance("0")
        if narrow != self.narrow:
            self.narrow = narrow
            for each in (self.main_panel, self.flag_panel):
                self.page.removeWidget(each)
            self.page.addWidget(self.main_panel, 1, 0, 1, 2 if narrow else 1)
            if narrow:
                self.page.addWidget(self.flag_panel, 2, 0, 1, 2)
            else:
                self.page.addWidget(self.flag_panel, 1, 1)
            self.page.setColumnStretch(1, 0 if narrow else 2)
            for text in self.findChildren(QLabel, "row"):  # no room for one line then
                text.setWordWrap(narrow)

    def line(self, section: str, key: str) -> QLineEdit:
        edit = QLineEdit()

        def show(value: str) -> None:
            # A longer value from the file is shown whole, so that it can be corrected.
            length = len(value.encode("utf-16-le")) // 2
            limit = MAX_LENGTH.get(key, 255) if self.config.strict else 32767
            edit.setMaxLength(max(limit, length))
            edit.setText(value)
            edit.setCursorPosition(0)

        edit.textEdited.connect(lambda text: self.write(section, key, text))
        self.fields.append((edit, section, key, str, show))
        return edit

    def number(
        self, section: str, key: str, low: int, high: int, box: QSpinBox | None = None
    ) -> QSpinBox:
        box = box or QSpinBox()

        def show(value: int) -> None:
            top = high
            if not self.config.strict and key != "game port":
                top = max(high, UNTESTED_LIMIT)
            set_number(box, low, top, value)

        box.valueChanged.connect(lambda value: self.write(section, key, value))
        self.fields.append((box, section, key, int, show))
        return box

    def seconds(self, key: str, limits: tuple[int, int]) -> SecondsBox:
        """A field in seconds for a value in milliseconds."""
        box = SecondsBox()

        def show(value: int) -> None:
            top = limits[1] if self.config.strict else UNTESTED_LIMIT * 1000
            box.setRange(min(limits[0], value) / 1000, max(top, value) / 1000)
            box.setValue(value / 1000)

        box.valueChanged.connect(lambda value: self.write("game", key, round(value * 1000)))
        self.fields.append((box, "game", key, int, show))
        return box

    def values(self, section: str) -> dict:
        config = self.config
        if config is None:
            return {}
        return {"net": config.net, "game": config.game, **config.bans}[section]

    def write(self, section: str, key: str, value: object) -> None:
        self.values(section)[key] = value
        self.changed.emit()

    def write_flag(self, flag: str, on: bool) -> None:
        self.write("game", "flags", set_flag(self.values("game")["flags"], flag, on))
        self.show_flag_note()

    def show_flag_note(self) -> None:
        """Tell about flags that the server ignores or drops."""
        text = self.values("game").get("flags") or ""
        unknown = split_flags(text)[1]
        notes = []
        if spaces_between_flags(text):
            notes.append("These flags are separated by spaces, so the server ignores them all. "
                         "Changing any flag here corrects that.")
        if unknown:
            notes.append(
                f"Unknown flags: {unknown}. The app keeps them, but the server removes them when "
                "it writes the file."
            )
        self.flag_note.setText("\n".join(notes))
        self.flag_note.setVisible(bool(notes))

    def load(self, config: ServerConfig) -> None:
        self.config = config
        for widget, section, key, kind, show in self.fields:
            value = self.values(section).get(key)
            with QSignalBlocker(widget):
                show(value if type(value) is kind else kind())
        flags = split_flags(self.config.game.get("flags") or "")[0] if self.has_flags() else []
        for flag, check in self.flags.items():
            with QSignalBlocker(check):
                check.setChecked((flag in flags) != OPTIONS[flag][1])
        if self.has_flags():
            self.show_flag_note()
        else:
            self.flag_note.hide()
        self.set_locked(self.locked, self.live)

    def has_flags(self) -> bool:
        return isinstance(self.values("game").get("flags"), str)

    def set_locked(self, locked: bool, live: bool = False) -> None:
        """Locked fields can still be read and copied. A key missing from the file is disabled.

        `live` leaves those open that a running server has a command for.
        """
        self.locked, self.live = locked, live
        for widget, section, key, kind, _ in self.fields:
            values = self.values(section)
            present = type(values.get(key)) is kind or (key in OPTIONAL and key not in values)
            missing = "Missing from the file, or not the expected type"
            widget.setToolTip(TIPS.get(key, "") if present else missing)
            widget.setEnabled(present)
            shut = locked and not (live and key in live_config.KEYS)
            if widget.isReadOnly() != shut:
                widget.setReadOnly(shut)
                for each in (widget, *widget.findChildren(QLineEdit)):  # for the colour
                    each.style().unpolish(each)
                    each.style().polish(each)
            if isinstance(widget, QAbstractSpinBox):
                buttons = QAbstractSpinBox.ButtonSymbols
                widget.setButtonSymbols(buttons.NoButtons if shut else buttons.UpDownArrows)
        for flag, check in self.flags.items():
            shut = locked and not (live and flag in live_config.FLAGS)
            check.setEnabled(self.has_flags() and not shut)


def label(text: str, tip: str) -> QLabel:
    result = QLabel(text)
    result.setToolTip(tip)
    result.setObjectName("row")
    return result
