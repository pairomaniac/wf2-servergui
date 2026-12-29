"""The window that makes cups from an event loop."""

from __future__ import annotations

import random
from itertools import groupby
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.cups import MAX_CUPS, SAFE_RACES
from wf2_servergui.core.events import EventLoop
from wf2_servergui.core.split import LEFT_OVER, PICKS, RANDOM, SHORTER, loses_cars, split

from .allow import allow
from .plain import plain
from .race_fields import fill
from .section import PADDING, ROWS, Dropdown, SidePanel, labelled, resize_to, roomy
from .title import Title
from .wheel import WheelGuard

if TYPE_CHECKING:
    from .events_tab import EventsTab

USUAL = 5  # races in a cup


class SplitDialog(QDialog):
    """How to share the races out, and a preview with the names of the cups."""

    def __init__(self, tab: EventsTab, name: str) -> None:
        super().__init__(tab)
        self.tab = tab
        self.loop: EventLoop | None = None
        self.parts: list[list[int]] = []
        self.seed = random.randrange(2**32)
        self.setWindowTitle("Split into cups")
        resize_to(self, 980, 660)
        old = [tab.cups.get(cup, "name") for cup in range(len(tab.cups.items))]
        self.old = {each.lower() for each in old}

        self.source = Dropdown()
        fill(self.source, {each: each for each in tab.loop_items}, name)
        self.source.currentIndexChanged.connect(self.open_loop)
        self.each = QSpinBox()
        self.each.setRange(1, SAFE_RACES)
        self.each.setValue(USUAL)
        self.each.valueChanged.connect(self.share_out)
        self.pick = QComboBox()
        fill(self.pick, PICKS, next(iter(PICKS)))
        self.pick.currentIndexChanged.connect(self.share_out)
        self.again = QPushButton("Shuffle again")
        self.again.setAutoDefault(False)
        self.again.clicked.connect(self.shuffle)
        self.rest = QComboBox()
        fill(self.rest, LEFT_OVER, SHORTER)
        self.rest.currentIndexChanged.connect(self.share_out)
        self.replace = QCheckBox("Replace all current cups")
        self.replace.setToolTip(f"You have {len(old)}. Their event loops stay.")
        self.replace.setVisible(bool(old))
        self.replace.toggled.connect(self.share_out)
        choices = QWidget()
        inside = QVBoxLayout(choices)
        inside.setContentsMargins(*PADDING)
        inside.setSpacing(ROWS)
        for widget in (
            labelled("Races from", self.source),
            labelled("Races in each cup", self.each),
            labelled("Which races go together", self.pick),
            self.again,
            labelled("Races left over", self.rest),
            self.replace,
        ):
            inside.addWidget(widget)
        inside.addStretch()

        self.heading = Title()
        self.names: list[QLineEdit] = []
        self.tracks: list[QLabel] = []
        self.rows: list[QWidget] = []
        preview = QWidget()
        below = QVBoxLayout(preview)
        below.setContentsMargins(*PADDING)
        below.setSpacing(ROWS)
        for number in range(1, MAX_CUPS + 1):
            line, label = QLineEdit(), QLabel()
            line.setAccessibleName(f"Name of cup {number}")
            line.textEdited.connect(lambda _, line=line: self.renamed(line))
            label.setObjectName("muted")
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            row = QWidget()
            inner = QVBoxLayout(row)
            inner.setContentsMargins(0, 0, 0, 0)
            inner.setSpacing(4)
            inner.addWidget(line)
            inner.addWidget(label)
            below.addWidget(row)
            self.names.append(line)
            self.tracks.append(label)
            self.rows.append(row)
        below.addStretch()
        area = SidePanel(preview)
        area.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.problem = QLabel()
        self.problem.setTextFormat(Qt.TextFormat.PlainText)
        self.problem.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.make_button = buttons.addButton("", QDialogButtonBox.ButtonRole.AcceptRole)
        self.make_button.setObjectName("primary")
        self.make_button.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        right = QVBoxLayout()
        right.setSpacing(10)
        right.addWidget(self.heading)
        right.addWidget(area, 1)
        both = QHBoxLayout()
        both.setSpacing(16)
        both.addWidget(SidePanel(choices))
        both.addLayout(right, 1)
        bottom = QHBoxLayout()
        bottom.addWidget(self.problem, 1)
        bottom.addWidget(buttons)
        layout = QVBoxLayout(self)
        roomy(layout)
        layout.addLayout(both, 1)
        layout.addLayout(bottom)
        WheelGuard(self)
        self.open_loop()

    def cups(self) -> list[tuple[str, list[int]]]:
        """The name and the races of each new cup."""
        return [
            (line.text().strip(), races)
            for line, races in zip(self.names, self.parts, strict=False)
        ]

    def renamed(self, line: QLineEdit) -> None:
        """A name that the user gave stays when the cups change."""
        line.setModified(bool(line.text()))
        self.check()

    def shuffle(self) -> None:
        self.seed = random.randrange(2**32)
        self.share_out()

    def open_loop(self) -> None:
        self.loop, self.error = None, ""
        try:
            self.loop = self.tab.open(self.source.currentData())
        except (OSError, ValueError) as error:
            self.error = f"{self.source.currentData()}.becl cannot be read: {error}"
        self.share_out()

    def share_out(self) -> None:
        tracks = {track.id: track for track in self.tab.tracks}
        ids = [event.track for event in self.loop.rows()] if self.loop else []
        venues = [tracks[each].venue if each in tracks else each for each in ids]
        layouts = [tracks[each].layout if each in tracks else "" for each in ids]
        each, pick = self.each.value(), self.pick.currentData()
        self.parts = split(venues, each, pick, self.rest.currentData(), self.seed)
        self.again.setEnabled(pick == RANDOM)
        self.rest.setEnabled(len(ids) > each and len(ids) % each > 0)
        taken = set() if self.replace.isChecked() else self.old
        number = 0
        for row, line, label, races in zip(
            self.rows, self.names, self.tracks,
            [*self.parts, *([[]] * MAX_CUPS)][:MAX_CUPS], strict=True,
        ):
            row.setVisible(bool(races) and len(self.parts) <= MAX_CUPS)
            if not races:
                continue
            number += 1
            while f"cup {number}" in taken:
                number += 1
            if not line.isModified():
                line.setText(f"Cup {number}")
            groups = [
                f"{venue}: {', '.join(names)}" if (names := [layouts[r] for r in own if layouts[r]])
                else venue
                for venue, own in (
                    (venue, list(found)) for venue, found in groupby(races, lambda r: venues[r])
                )
            ]
            count = f"{len(races)} race{'' if len(races) == 1 else 's'}"
            label.setText(f"{count} · {' · '.join(groups)}")
        self.check()

    def check(self) -> None:
        count = len(self.parts)
        room = MAX_CUPS - (0 if self.replace.isChecked() else len(self.tab.cups.items))
        problem = self.error
        if problem:
            pass
        elif not count:
            problem = "This event loop has no races."
        elif count > room:
            have = f", and there is room for {max(room, 0)}" if room < MAX_CUPS else ""
            problem = f"That makes {count} cups. The server takes {MAX_CUPS} at most{have}."
        elif max(map(len, self.parts)) > SAFE_RACES:
            problem = f"The server may refuse a cup with more than {SAFE_RACES} races."
        elif not all(name for name, _ in self.cups()):
            problem = "Give each cup a name."
        text = problem or "Nothing is saved until you press Save in the main window."
        if not problem and self.loop and any(loses_cars(self.loop, part) for part in self.parts):
            text = (
                "Some races have allowed cars of their own. They do not count in a cup. "
                + text
            )
        self.problem.setText(text)
        total = sum(map(len, self.parts))
        self.heading.setText(f"{total} race{'' if total == 1 else 's'} in {count} "
                             f"cup{'' if count == 1 else 's'}")
        self.make_button.setText(f"Make {count} cup{'' if count == 1 else 's'}")
        allow(self.make_button, (problem, plain(problem)))
