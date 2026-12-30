"""The window that generates an event loop from ticked tracks."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QSignalBlocker, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core import presets
from wf2_servergui.core.cups import cup_loop_path, cup_loops
from wf2_servergui.core.events import DEFAULT_LOOP, MAX_EVENTS, Event, EventLoop, loop_path
from wf2_servergui.core.generator import DERBY, LAPS, ORDERS, SETTINGS, Plan, usual_laps
from wf2_servergui.core.tracks import DERBIES

from . import theme
from .allow import allow
from .event_editor import EventEditor
from .keys import on_key
from .plain import plain
from .presets import add_presets, stored
from .race_fields import (
    MODES,
    NUMBERS,
    ORDER_NAMES,
    fill,
    mode_name,
    set_number,
    short_types,
)
from .race_table import COLORS, rules_text
from .row_button import RowButton, selected
from .section import (
    PADDING,
    ROWS,
    SECTIONS,
    Dropdown,
    Section,
    ShortButton,
    SidePanel,
    fit_rows,
    labelled,
    pairs,
    resize_to,
    roomy,
)
from .title import Title
from .wheel import WheelGuard

if TYPE_CHECKING:
    from .events_tab import EventsTab

TRACK, LAYOUT, GOOD_FOR, LAPS_COLUMN, OWN, EDIT = range(6)
HEADERS = ["Track", "Layout", "Good for", "Laps", "Own settings", ""]
END, REPLACE = "end", "replace"
MOST = 500  # of one race type


APART = ("laps", "bots", "minutes", "damage")  # not in Rules…, but in this window


class GeneratorDialog(QDialog):
    """The window behind Generate…. `plan` holds what is chosen."""

    def __init__(self, tab: EventsTab, plan: Plan) -> None:
        super().__init__(tab)
        self.tab = tab
        self.plan = plan = copy.deepcopy(plan)
        self.tracks = list(tab.tracks)  # the tab may read its files again meanwhile
        self.setWindowTitle("Generate an event loop")
        resize_to(self, 1200, 800)
        self.strict = tab.config.strict
        paths = [path for loop in cup_loops(tab.save_dir, tab.server_dir)
                 if (path := cup_loop_path(loop, tab.save_dir, tab.server_dir))]
        self.laps = usual_laps([loop_path(tab.save_dir, DEFAULT_LOOP), *paths])

        self.into = Dropdown()
        fill(self.into, {"": "A new event loop"} | {n: n for n in tab.loop_items}, plan.target)
        self.into.setCurrentIndex(max(self.into.findData(plan.target), 0))
        self.into.currentIndexChanged.connect(self.write_target)
        self.name = QLineEdit()
        self.name.setMaxLength(64)
        self.name.textChanged.connect(self.check)
        self.name_field = labelled("Name", self.name)
        self.how = QComboBox()
        fill(
            self.how,
            {END: "Add at the end", REPLACE: "Replace the old ones"},
            REPLACE if plan.replace else END,
        )
        self.how.currentIndexChanged.connect(self.write_target)
        self.how_field = labelled("Its own races", self.how)

        many = Section("How many races")
        grid = QGridLayout(many)
        grid.setColumnStretch(1, 1)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        allowed = {mode for track in self.tracks for mode in track.modes}
        modes = [m for m in MODES if m in allowed and m not in DERBIES]
        modes += sorted(allowed - MODES.keys())
        if allowed.intersection(DERBIES):
            modes.append(DERBY)
        self.counts: dict[str, QSpinBox] = {}
        self.names: dict[str, str] = {}
        self.strips: dict[str, QFrame] = {}
        for row, mode in enumerate(modes):
            strip = self.strips[mode] = QFrame()
            strip.setFixedWidth(4)
            box = self.counts[mode] = QSpinBox()
            box.setRange(0, MOST)
            box.setValue(plan.counts.get(mode, 0))
            name = self.names[mode] = "Derby" if mode == DERBY else mode_name(mode)
            box.setAccessibleName(name)
            box.valueChanged.connect(lambda value, mode=mode: self.write_count(mode, value))
            box.setMinimumWidth(theme.px(110))
            grid.addWidget(strip, row, 0)
            grid.addWidget(QLabel(name), row, 1)
            grid.addWidget(box, row, 2)
        self.color_strips()
        kinds = QVBoxLayout()
        kinds.setContentsMargins(0, 0, 0, 0)
        kinds.setSpacing(4)
        self.derbies: dict[str, QCheckBox] = {}
        for mode in (m for m in DERBIES if m in allowed):
            check = self.derbies[mode] = QCheckBox(mode_name(mode))
            check.setChecked(mode in plan.derbies)
            check.setToolTip("Shared evenly among the ticked types")
            check.toggled.connect(lambda on, mode=mode: self.write_derby(mode, on))
            kinds.addWidget(check)
        grid.addLayout(kinds, len(modes), 1, 1, 2)
        self.order = QComboBox()
        fill(self.order, ORDERS, plan.order)
        self.order.currentIndexChanged.connect(self.write_order)
        order = labelled("Order of the races", self.order)

        every = Section("Every race")
        self.numbers = {}
        for name in ("bots", "minutes"):
            box = self.numbers[name] = QSpinBox()
            box.setSuffix(NUMBERS[name][1])
            set_number(box, *self.limits(name), plan.common[name])
            box.valueChanged.connect(lambda value, name=name: self.write_common(name, value))
        self.damage = QComboBox()
        fill(self.damage, tab.damage, plan.common["damage"] or "normal")
        self.damage.currentIndexChanged.connect(
            lambda: self.write_common("damage", self.damage.currentData())
        )
        self.rules = ShortButton()
        self.rules_preset = ""  # chosen in its window
        self.rules.clicked.connect(self.edit_rules)
        every.setLayout(
            pairs(
                labelled("Bots", self.numbers["bots"]),
                labelled("Time limit", self.numbers["minutes"]),
                labelled("Damage", self.damage),
                labelled("Rules", self.rules),
            )
        )
        choices = QWidget()
        inside = QVBoxLayout(choices)
        inside.setContentsMargins(*PADDING)
        inside.setSpacing(ROWS)
        for widget in (labelled("Put the races in", self.into), self.name_field, self.how_field):
            inside.addWidget(widget)
        for section in (many, every):
            section.layout().setContentsMargins(0, 0, 0, 0)
        for widget in (many, order, every):
            if widget is not order:
                inside.addSpacing(SECTIONS - ROWS)
            inside.addWidget(widget)
        inside.addStretch()

        heading = Title()
        heading.setText("Tracks")
        self.ticked = QLabel()
        self.ticked.setObjectName("muted")
        self.search = QLineEdit()
        self.search.setAccessibleName("Find a track")
        self.search.setPlaceholderText("Find a track")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.tick_button, self.untick_button = QPushButton("Tick all"), QPushButton("Untick all")
        for button, on in ((self.tick_button, True), (self.untick_button, False)):
            button.setToolTip("The tracks that the list shows now")
            button.clicked.connect(lambda _=False, on=on: self.tick_all(on))
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(heading)
        top.addWidget(self.ticked)
        top.addStretch(1)
        for widget in (self.search, self.tick_button, self.untick_button):
            top.addWidget(widget)
        self.table = track_table()
        self.table.setAccessibleName("Tracks")
        self.edit_button = RowButton(self.table, "Edit…")
        self.edit_button.clicked.connect(self.edit_own)
        self.table.itemSelectionChanged.connect(self.edit_button.follow)
        self.table.itemChanged.connect(self.write_cell)
        on_key(self.table, ("Space",), self.toggle_track)
        self.table.cellDoubleClicked.connect(
            lambda _, column: self.edit_own() if column == OWN else None
        )
        self.fill_table()

        self.problem = QLabel()
        self.problem.setTextFormat(Qt.TextFormat.PlainText)
        self.problem.setWordWrap(True)
        button = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(button.Cancel)
        self.generate_button = buttons.addButton("", QDialogButtonBox.ButtonRole.AcceptRole)
        self.generate_button.setObjectName("primary")
        self.generate_button.setDefault(True)
        for each in (self.tick_button, self.untick_button, self.rules, self.edit_button):
            each.setAutoDefault(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        right = QVBoxLayout()
        right.setSpacing(10)
        right.addLayout(top)
        right.addWidget(self.table, 1)
        parts = QHBoxLayout()
        parts.setSpacing(16)
        parts.addWidget(SidePanel(choices))
        parts.addLayout(right, 1)
        bottom = QHBoxLayout()
        bottom.addWidget(self.problem, 1)
        bottom.addWidget(buttons)
        layout = QVBoxLayout(self)
        roomy(layout)
        layout.addLayout(parts, 1)
        layout.addLayout(bottom)
        stored.changed.connect(self.show_names)
        WheelGuard(self)
        self.show_rules()
        self.write_target()

    def limits(self, name: str) -> tuple[int, int]:
        loop = memory_loop(self.strict)
        return loop.limits(name)

    def target(self) -> str:
        return self.plan.target or self.name.text().strip()

    # What the user changes

    def write_target(self) -> None:
        self.plan.target = self.into.currentData()
        self.plan.replace = bool(self.plan.target) and self.how.currentData() == REPLACE
        self.name_field.setVisible(not self.plan.target)
        self.how_field.setVisible(bool(self.plan.target))
        self.check()

    def write_count(self, mode: str, value: int) -> None:
        self.plan.counts[mode] = value
        self.check()

    def write_derby(self, mode: str, on: bool) -> None:
        (self.plan.derbies.add if on else self.plan.derbies.discard)(mode)
        self.check()

    def write_order(self) -> None:
        self.plan.order = self.order.currentData()

    def write_common(self, name: str, value: object) -> None:
        self.plan.common[name] = value
        self.show_own()

    def write_cell(self, item: QTableWidgetItem) -> None:
        track = self.tracks[item.row()]
        if item.column() == TRACK:
            on = item.checkState() == Qt.CheckState.Checked
            (self.plan.unticked.discard if on else self.plan.unticked.add)(track.id)
            self.show_tick(item.row())
            self.check()
        elif item.column() == LAPS_COLUMN:
            self.plan.laps[track.id] = item.data(Qt.ItemDataRole.EditRole)

    def toggle_track(self) -> None:
        if (row := selected(self.table)) >= 0:
            item, state = self.table.item(row, TRACK), Qt.CheckState
            on = item.checkState() == state.Checked
            item.setCheckState(state.Unchecked if on else state.Checked)

    def tick_all(self, on: bool) -> None:
        with QSignalBlocker(self.table):
            for row, track in enumerate(self.tracks):
                if not self.table.isRowHidden(row):
                    (self.plan.unticked.discard if on else self.plan.unticked.add)(track.id)
                    self.show_tick(row)
        self.table.viewport().update()
        self.check()

    def filter(self, text: str) -> None:
        words = text.lower().split()
        for row, track in enumerate(self.tracks):
            types = " ".join(map(mode_name, track.modes))
            found = f"{track.venue} {track.layout} {types} {short_types(track.modes)}".lower()
            self.table.setRowHidden(row, not all(word in found for word in words))
        self.edit_button.follow()

    def edit_rules(self) -> None:
        values = self.ask("Rules of every race", self.plan.common, APART)
        if values is not None:
            self.plan.common |= values
            self.show_rules()
            self.show_own()

    def edit_own(self) -> None:
        """What differs from the common settings is the track's own."""
        row = selected(self.table)
        if row < 0:
            return
        track = self.tracks[row]
        old = self.plan.common | self.plan.own.get(track.id, {})
        title = f"{track.venue}, {track.layout}"
        values = self.ask(title, old, ("laps",))
        if values is not None:
            common = self.plan.common
            self.plan.own[track.id] = {
                name: value for name, value in values.items() if not same(name, value, common[name])
            }
            self.show_own()

    def ask(self, title: str, values: dict, hidden: tuple[str, ...]) -> dict | None:
        dialog = RulesDialog(self, title, values, hidden)
        if not dialog.exec():
            return None
        if hidden == APART:
            self.rules_preset = dialog.editor.presets.last
        return dialog.values()

    # What the window shows

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "problem"):
            for row in range(self.table.rowCount()):  # the system has changed to dark or light
                self.show_tick(row)
            self.color_strips()

    def color_strips(self) -> None:
        for mode, strip in self.strips.items():
            color = theme.current["derby" if mode == DERBY else COLORS.get(mode, "muted")]
            strip.setStyleSheet(f"background: {color}; border: none;")

    def fill_table(self) -> None:
        tracks = self.tracks
        with QSignalBlocker(self.table):
            self.table.setRowCount(len(tracks))
            for row, track in enumerate(tracks):
                types = short_types(track.modes)
                for column, text in ((TRACK, track.venue), (LAYOUT, track.layout),
                                     (GOOD_FOR, types), (OWN, ""), (EDIT, "")):
                    item = QTableWidgetItem(text)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    item.setToolTip(plain(text))
                    self.table.setItem(row, column, item)
                laps = QTableWidgetItem()
                if set(track.modes) <= set(DERBIES):
                    laps.setText("–")
                    laps.setFlags(laps.flags() & ~Qt.ItemFlag.ItemIsEditable)
                else:
                    count = self.plan.laps.setdefault(track.id, self.laps.get(track.id, LAPS))
                    laps.setData(Qt.ItemDataRole.EditRole, count)
                    laps.setToolTip("Double-click or type to change")
                self.table.setItem(row, LAPS_COLUMN, laps)
                self.show_tick(row)
        self.table.resizeColumnsToContents()
        for column in (TRACK, LAYOUT, GOOD_FOR):
            self.table.setColumnWidth(column, self.table.columnWidth(column) + 16)
        self.table.setColumnWidth(LAPS_COLUMN, theme.px(92))  # room for the field with its buttons
        self.show_own()

    def show_tick(self, row: int) -> None:
        """A track that is not ticked is grey."""
        on = self.tracks[row].id not in self.plan.unticked
        text = QColor(theme.current["text" if on else "disabled"])
        kinds = {COLORS.get(mode, "") for mode in self.tracks[row].modes}
        kind = kinds.pop() if len(kinds) == 1 else ""
        with QSignalBlocker(self.table):
            state = Qt.CheckState.Checked if on else Qt.CheckState.Unchecked
            self.table.item(row, TRACK).setCheckState(state)
            for column in (TRACK, LAYOUT, GOOD_FOR, LAPS_COLUMN, OWN):
                colored = on and kind and column == GOOD_FOR
                color = QColor(theme.current[kind]) if colored else text
                self.table.item(row, column).setForeground(color)

    def show_own(self) -> None:
        with QSignalBlocker(self.table):
            for row, track in enumerate(self.tracks):
                text = self.own_text(self.plan.own.get(track.id, {}))
                self.table.item(row, OWN).setText(text)
                self.table.item(row, OWN).setToolTip(plain(text))
        self.table.viewport().update()

    def own_text(self, own: dict[str, object]) -> str:
        """Only the settings of a track that differ from those for all races."""
        own = {name: v for name, v in own.items() if not same(name, v, self.plan.common[name])}
        found = []
        for name in ("bots", "minutes", "cars", "reset_delay", "runners"):
            if name in own:
                label, suffix = NUMBERS[name]
                found.append(f"{label} {own[name]}{suffix}")
        if "damage" in own:
            found.append(f"Damage {self.tab.damage.get(own['damage'], own['damage'])}")
        if "order" in own:
            found.append(f"Waypoints {ORDER_NAMES.get(own['order'], own['order']).lower()}")
        if "ai_set" in own:
            found.append(f"Bots drive {self.tab.ai_sets.get(own['ai_set'], own['ai_set'])}")
        if "flags" in own or "cars_allowed" in own:
            found.append(self.rules_of(self.plan.common | own) or "All allowed")
        return ", ".join(found)

    def rules_of(self, values: dict) -> str:
        event = Event("", "", "", "", "", values["flags"], values["cars_allowed"])
        return rules_text(event, self.tab.car_names, presets.saved())

    def show_names(self) -> None:
        """After a preset was saved or deleted."""
        self.show_rules()
        self.show_own()

    def show_rules(self) -> None:
        """The same words as on the button with the presets of a race."""
        name = presets.matching(presets.RACE, self.plan.common, APART, self.rules_preset)
        self.rules.setText(f"{name.replace('&', '&&') or 'Custom'}…")
        rules = {key: value for key, value in self.plan.common.items() if key not in APART}
        self.rules.setToolTip(plain(self.tab.loops_page.editor.preset_text(rules)))

    def check(self) -> None:
        """The total, the types that no track allows, and whether races can be made."""
        plan, tracks = self.plan, self.tracks
        impossible = plan.impossible(tracks)
        reason = ""
        for mode, box in self.counts.items():
            bad = mode in impossible
            text = f"No ticked track allows {self.names[mode]}." if bad else ""
            if bad and mode == DERBY and not plan.derbies:
                text = "Tick a type of derby."
            reason = reason or text
            box.setToolTip(text)
            if box.property("bad") != bad:
                box.setProperty("bad", bad)
                box.style().unpolish(box)
                box.style().polish(box)
        off = sum(track.id in plan.unticked for track in tracks)
        self.ticked.setText(f"{off} not ticked" if off else f"{len(tracks)} layouts")
        for check in self.derbies.values():
            check.setEnabled(plan.counts.get(DERBY, 0) > 0)
        problem = reason or self.name_problem()
        old = self.tab.loops.get(plan.target)
        kept = len(old.items) if old and not plan.replace else 0
        if self.strict and plan.total + kept > MAX_EVENTS:
            problem = f"An event loop has at most {MAX_EVENTS} races."
        ready = plan.total > 0 and not impossible and not problem
        self.problem.setText(problem or "Nothing is saved until you press Save in the main window.")
        allow(self.generate_button, (not ready, plain(problem) or "Choose how many races"))
        self.generate_button.setText(
            f"Generate {plan.total} race{'' if plan.total == 1 else 's'}"
        )

    def name_problem(self) -> str:
        if self.plan.target:
            return ""
        if not self.name.text().strip():
            return "Give the new event loop a name."
        try:
            self.tab.check_name(self.name.text().strip())
        except ValueError as error:
            return str(error)
        return ""


class RulesDialog(QDialog):
    """The race settings of the Events tab, for races that are not made yet."""

    def __init__(
        self, parent: GeneratorDialog, title: str, values: dict, hidden: tuple[str, ...]
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        tab = parent.tab
        self.loop = memory_loop(parent.strict)
        for name, value in values.items():
            if name == "cars_allowed":
                self.loop.set_cars(0, *value)
            else:
                self.loop.set(0, name, value)
        self.editor = EventEditor()
        self.editor.set_game_data(tab.tracks, tab.ai_sets, tab.damage)
        self.editor.car_names = tab.car_names
        self.editor.set_for_many(hidden)
        self.editor.set_wide(True)
        self.editor.load(self.loop, 0)
        self.editor.changed.connect(self.editor.show_flags)
        button = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(button.Ok | button.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        roomy(layout)
        layout.addWidget(self.editor, 1)
        layout.addWidget(buttons)
        add_presets(buttons, self.editor.presets)
        self.editor.changed.connect(self.editor.presets.show_name)
        self.resize(620, self.sizeHint().height())
        WheelGuard(self)

    def values(self) -> dict[str, object]:
        return {
            name: self.loop.cars(0) if name == "cars_allowed" else self.loop.get(0, name)
            for name in SETTINGS
        }


class LapsDelegate(QStyledItemDelegate):
    """A number field for the laps of a track."""

    def createEditor(self, parent, option, index) -> QWidget:  # noqa: N802
        box = QSpinBox(parent)
        box.setRange(*memory_loop(True).limits("laps"))
        return box


def track_table() -> QTableWidget:
    table = QTableWidget(0, len(HEADERS))
    table.setHorizontalHeaderLabels(HEADERS)
    table.horizontalHeaderItem(LAPS_COLUMN).setToolTip(
        f"As in the server's own event loop or cups, else {LAPS}"
    )
    table.verticalHeader().hide()
    fit_rows(table)
    table.setShowGrid(False)
    table.setTabKeyNavigation(False)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    triggers = QAbstractItemView.EditTrigger
    table.setEditTriggers(
        triggers.DoubleClicked | triggers.SelectedClicked | triggers.AnyKeyPressed
        | triggers.EditKeyPressed
    )
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    table.setItemDelegateForColumn(LAPS_COLUMN, LapsDelegate(table))
    header = table.horizontalHeader()
    header.setHighlightSections(False)
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    header.setSectionResizeMode(OWN, QHeaderView.ResizeMode.Stretch)
    return table


def memory_loop(strict: bool) -> EventLoop:
    """One race with the defaults. It is never saved."""
    loop = EventLoop(Path("generated-rules-without-a-file"), {"events": []})
    loop.strict = strict
    loop.append_default()
    return loop


def same(name: str, one: object, two: object) -> bool:
    """The file can leave the damage empty, which is normal."""
    return one == two or (name == "damage" and {one, two} == {"", "normal"})
