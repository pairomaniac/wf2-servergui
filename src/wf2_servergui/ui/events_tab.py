"""The Events tab: event loops, cups and all tracks on the left, the selected one on the right."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QRect, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QResizeEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QTreeWidgetItemIterator,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core import imports, presets
from wf2_servergui.core.cups import (
    MAX_CUPS,
    CupFile,
    cup_loop_path,
    race_warning,
    refusal,
    rename_loop,
    uses,
)
from wf2_servergui.core.events import (
    EventLoop,
    check_new_name,
    create_loop,
    event_loops,
    loop_path,
    read_events,
)
from wf2_servergui.core.files import JsonFile, ListFile, SaveRefused, stays_inside
from wf2_servergui.core.generator import Plan, choose, put
from wf2_servergui.core.history import Undone
from wf2_servergui.core.server_config import ServerConfig
from wf2_servergui.core.split import make_cup
from wf2_servergui.core.tracks import Track, weathers

from . import theme
from .allow import WAIT, allow, follow
from .context_menu import ContextMenu
from .cups_page import CupsPage
from .generator_dialog import GeneratorDialog
from .keys import DELETE, ENTER, on_key
from .loops_page import LoopsPage
from .plain import headed, plain
from .presets import stored
from .race_page import FULL, NO_TRACKS, RacePage
from .reorder import TIP, Reorder
from .row_button import selected
from .split_dialog import SplitDialog
from .tracks_page import TracksPage

SHOW = Qt.ItemDataRole.UserRole  # function that shows the entry on the right
EDGE = 38  # width of the second column
PLUS = 24  # size of the + buttons
HANDLE = "≡"
COMPACT = 670, 51  # pixels and digits: a narrower tab has the small window's layout
SMALLEST = 690
LIST_WIDTH = 210
SYMBOL = SHOW + 2  # the sign in front of a cup
KEY = SHOW + 1  # tells the entries apart, also after the files are read again


class EventsTab(QWidget):
    """The list on the left, the opened files, and what concerns more than one page."""

    changed = Signal()
    HINT = "Changes reach the running server after Save and Apply now."
    # Commands for the server's console, and the values that the race should have after them.
    change = Signal(list, dict)
    message = Signal(str)  # for the status bar

    def __init__(self) -> None:
        super().__init__()
        self.config: ServerConfig | None = None
        self.server_dir: Path | None = None
        self.tracks: list[Track] = []
        self.ai_sets: dict[str, str] = {}
        self.damage: dict[str, str] = {}
        self.car_names: dict[str, str] = {}
        self.loops: dict[str, EventLoop] = {}  # opened ones, with their unsaved changes
        self.cups: CupFile | None = None
        self.cups_error = ""
        self.counts: dict[Path, tuple[int, int | None]] = {}  # time of the file, its races
        self.loop_items: dict[str, QTreeWidgetItem] = {}
        self.loop_at_load = ""  # the loop in use according to the saved file
        self.plans: dict[str, Plan] = {}  # how event loops were generated, by name
        self.locked = False
        self.running = False  # then files are saved first and applied with a command
        self.unapplied: set[str] = set()  # "loop" and "cups", saved since the server read them
        self.can_send = False
        self.changing = False  # a command is on its way

        self.tree = QTreeWidget()
        self.tree.setObjectName("sidebar")
        self.tree.setAccessibleName("Event loops, cups and tracks")
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)  # the second has the + of a heading and a cup's handle
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.tree.setRootIsDecorated(False)
        self.tree.setItemsExpandable(False)
        self.tree.setIndentation(12)
        self.tree.currentItemChanged.connect(self.show_item)
        on_key(self.tree, ENTER, lambda: self.page.enter())
        on_key(self.tree, DELETE, self.delete_entry)
        on_key(self.tree, ("F2",), self.rename_entry)
        self.context_menu = ContextMenu(self.tree, lambda: self.page.entry_actions())

        self.compact = False
        self.entries_menu = QMenu(self)  # what the list on the left has, for a small window
        self.entries_menu.setToolTipsVisible(True)
        self.entries_menu.aboutToShow.connect(self.fill_entries_menu)
        self.loops_page = LoopsPage(self)
        self.cups_page = CupsPage(self)
        self.tracks_page = TracksPage(self)
        self.reorder = Reorder(
            self.tree,
            self.cup_rects,
            lambda: [cup] if (cup := self.cups_page.shown_cup) >= 0 else [],
            lambda cups, gap: self.cups_page.move_cup(cups[0], gap - (gap > cups[0])),
        )
        self.pages = (self.loops_page, self.cups_page, self.tracks_page)
        self.page: RacePage = self.loops_page  # the visible one
        right = QWidget()
        # Not a QStackedWidget: that one is as wide as its widest page.
        layout = QHBoxLayout(right)
        layout.setContentsMargins(0, 0, 0, 0)
        for page in self.pages:
            layout.addWidget(page)
        self.split = split = QSplitter()
        split.addWidget(self.tree)
        split.addWidget(right)
        split.setSizes([theme.px(LIST_WIDTH), 930])
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addWidget(split, 1)
        self.scale = theme.scale()
        theme.fit(self.tree, self.fit_list)
        stored.changed.connect(self.show_preset_names)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """Of the small window's layout, which a narrower window gets."""
        hint = super().minimumSizeHint()
        return QSize(min(hint.width(), theme.px(SMALLEST)), hint.height())

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.choose_layout()

    def choose_layout(self) -> None:
        """In a small window the list on the left becomes a dropdown."""
        pixels, digits = COMPACT
        room = theme.px(pixels) + digits * self.fontMetrics().horizontalAdvance("0")
        compact = self.width() < room
        if compact != self.compact:
            self.compact = compact
            self.tree.setVisible(not compact)
            for page in self.pages:
                page.set_compact(compact)
            self.update_buttons()

    def delete_entry(self) -> None:
        """The event loop, after a question, or the cup, which is not saved yet."""
        for page, action in (
            (self.loops_page, self.loops_page.delete_action),
            (self.cups_page, self.cups_page.remove_action),
        ):
            if self.page is page and action.isVisible() and action.isEnabled():
                action.trigger()
                break

    def rename_entry(self) -> None:
        if self.page is not self.tracks_page:
            self.page.rename_action.trigger()

    def fit_list(self) -> None:
        """The list on the left, for the size of the system's text."""
        header, edge = self.tree.header(), theme.px(EDGE)
        header.setMinimumSectionSize(edge)
        header.resizeSection(1, edge)
        self.tree.setMinimumWidth(theme.px(150))
        self.tree.setIconSize(QSize(theme.px(12), theme.px(12)))
        for button in self.tree.findChildren(QPushButton):
            button.setFixedSize(theme.px(PLUS), theme.px(PLUS))
        entries = QTreeWidgetItemIterator(self.tree)
        while item := entries.value():
            item.setSizeHint(0, self.entry_size())
            entries += 1
        self.tree.scheduleDelayedItemsLayout()  # rows are as high as their buttons too
        if theme.scale() != self.scale:  # else the user may have chosen the width
            self.scale = theme.scale()
            self.split.setSizes([theme.px(LIST_WIDTH), max(1, self.split.width())])
            self.choose_layout()

    def entry_size(self) -> QSize:
        return QSize(0, max(theme.px(PLUS) + 6, self.fontMetrics().height() + 14))

    def fill_entries_menu(self) -> None:
        menu = self.entries_menu
        menu.clear()
        for number in range(self.tree.topLevelItemCount()):
            heading = self.tree.topLevelItem(number)
            for item in (heading, *(heading.child(n) for n in range(heading.childCount()))):
                indent = "" if item is heading else "    "
                action = menu.addAction(indent + item.text(0).replace("&", "&&"))
                action.setFont(item.font(0))
                action.setIcon(item.icon(0))
                action.triggered.connect(lambda _=False, item=item: self.tree.setCurrentItem(item))
        menu.addSeparator()
        for text, source, act in (
            # Not the same actions: PySide drops those of a menu that is cleared.
            ("New event loop…", self.new_loop_action, self.new_loop_action.trigger),
            ("Generate…", self.generate_action, self.generate_action.trigger),
            ("New cup", self.new_cup_button, self.new_cup_button.click),
            ("Import…", self.import_action, self.import_action.trigger),
        ):
            follow(menu.addAction(text, act), source)

    def set_game_data(
        self,
        server_dir: Path | None,
        tracks: list[Track],
        ai_sets: dict[str, str],
        cars: dict[str, str],
        damage: dict[str, str],
    ) -> None:
        """The names from the server's files, which may be empty."""
        self.server_dir = server_dir
        self.tracks = tracks
        self.ai_sets = ai_sets
        self.damage = damage
        self.car_names = cars
        self.tracks_page.set_tracks(tracks)
        self.loops_page.editor.set_game_data(tracks, ai_sets, damage)
        self.loops_page.editor.car_names = cars
        self.cups_page.editor.car_names = cars

    def active_loop(self) -> str:
        name = self.config.game.get("event loop name") if self.config else None
        return name if isinstance(name, str) and stays_inside(name) else ""

    def load(self, config: ServerConfig, save_dir: Path) -> None:
        """Read the save folder again. What was selected stays selected."""
        self.config = config
        self.save_dir = save_dir
        current, table = self.tree.currentItem(), self.page.table
        shown = current.data(0, KEY) if current else ""
        row, position = selected(table), table.verticalScrollBar().value()
        with QSignalBlocker(self.tree):
            self.tree.clear()
        self.loops = {}
        active = self.active_loop()
        if active != self.loop_at_load:  # the server has read the other one now
            self.unapplied.discard("loop")
        self.loop_at_load = active

        page = self.loops_page
        self.loop_group = self.group("Event loops", page, page.show_loops)
        self.new_loop_button = self.plus(self.loop_group, "New event loop")
        menu = QMenu(self.new_loop_button)
        menu.setToolTipsVisible(True)
        self.new_loop_action = menu.addAction("New event loop…", lambda: self.create(None))
        self.generate_action = menu.addAction("Generate…", lambda: self.generate())
        self.import_action = menu.addAction("Import…", self.import_files)
        self.new_loop_button.setMenu(menu)
        names = {*event_loops(save_dir), active} - {""}
        self.loop_items = {name: self.loop_entry(name) for name in sorted(names)}
        self.plans = {name: plan for name, plan in self.plans.items() if name in names}
        self.mark_loops()

        page = self.cups_page
        self.cup_group = self.group("Cups", page, page.show_cups)
        self.new_cup_button = self.plus(self.cup_group, "New cup")
        self.new_cup_button.clicked.connect(page.new_cup)
        try:
            self.open_cups()
        except (OSError, ValueError) as error:
            self.cups = None
            self.cups_error = f"The cups cannot be read: {error}"
        self.fill_cups()

        self.group("Tracks", self.tracks_page, self.tracks_page.show_tracks)
        same = self.find(shown)
        self.tree.setCurrentItem(same or self.loop_items.get(active) or self.loop_group)
        if same and not table.isHidden() and 0 <= row < table.rowCount():
            table.selectRow(row)
            table.verticalScrollBar().setValue(position)

    def open_cups(self) -> None:
        """Raises OSError or ValueError."""
        self.cups = CupFile(self.save_dir)
        self.cups.strict = self.config.strict
        self.cups_error = ""

    def find(self, key: str) -> QTreeWidgetItem | None:
        entries = QTreeWidgetItemIterator(self.tree)
        while item := entries.value():
            if item.data(0, KEY) == key:
                return item
            entries += 1
        return None

    def group(self, title: str, page: RacePage, show: Callable) -> QTreeWidgetItem:
        item = self.entry(self.tree, title, page, show, f"group {title}")
        font = item.font(0)
        font.setBold(True)
        item.setFont(0, font)
        item.setExpanded(True)
        return item

    def plus(self, heading: QTreeWidgetItem, name: str) -> QPushButton:
        button = QPushButton("+")
        button.setObjectName("plus")
        button.setAccessibleName(name)
        button.setToolTip(name)
        button.setFixedSize(theme.px(PLUS), theme.px(PLUS))
        place = QWidget()
        row = QHBoxLayout(place)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(button)
        self.tree.setItemWidget(heading, 1, place)
        return button

    def cup_rects(self) -> list[QRect]:
        """Where the cups are in the list."""
        rects = [
            self.tree.visualItemRect(self.cup_group.child(index))
            for index in range(self.cup_group.childCount())
        ]
        return [rect.adjusted(0, 0, theme.px(EDGE), 0) for rect in rects]

    def open_tracks(self) -> None:
        self.tree.setCurrentItem(self.find("group Tracks"))

    def entry(
        self,
        parent: QTreeWidget | QTreeWidgetItem,
        text: str,
        page: RacePage,
        show: Callable,
        key: str,
    ) -> QTreeWidgetItem:
        """A row on the left. It knows how to show its page."""
        item = QTreeWidgetItem(parent, [text])
        item.setSizeHint(0, self.entry_size())
        item.setData(0, SHOW, lambda: self.open_page(page, show))
        item.setData(0, KEY, key)
        return item

    def loop_entry(self, name: str) -> QTreeWidgetItem:
        page = self.loops_page
        return self.entry(
            self.loop_group, name, page, lambda: page.show_loop(name), f"loop {name}"
        )

    def mark_loops(self) -> None:
        for name, item in self.loop_items.items():
            in_use = " (in use)" if name == self.active_loop() else ""
            changed = " *" if name in self.loops and self.loops[name].changed else ""
            item.setText(0, name + in_use + changed)

    def show_item(self, item: QTreeWidgetItem | None) -> None:
        if item is not None:
            item.data(0, SHOW)()

    def open_page(self, page: RacePage, show: Callable) -> None:
        for each in self.pages:
            each.leave()
        self.page = page
        show()
        page.update_buttons()
        self.update_list()
        for each in self.pages:  # first the others, or the window grows for two pages
            if each is not page:
                each.hide()
        page.show()

    def fill_cups(self) -> None:
        page = self.cups_page
        with QSignalBlocker(self.tree):
            self.cup_group.takeChildren()
            for index in range(len(self.cups.items) if self.cups else 0):
                self.entry(
                    self.cup_group,
                    "",
                    page,
                    lambda index=index: page.show_cup(index),
                    f"cup {index}",
                )
        self.mark_cups()

    def mark_cups(self) -> None:
        for index in range(self.cup_group.childCount()):
            text = self.cups.get(index, "name") or "(no name)"
            item, problem = self.cup_group.child(index), self.cup_problem(index)
            item.setText(0, text)
            item.setToolTip(0, plain("\n".join(part for part in (text, problem, TIP) if part)))
            symbol = theme.symbols.get("warning", "") if problem else ""
            if item.data(0, SYMBOL) != symbol:  # else the list is painted at every refresh
                item.setData(0, SYMBOL, symbol)
                icon = QIcon(symbol)
                if symbol:
                    selected = theme.symbols["warning_selected"]
                    icon.addFile(selected, mode=QIcon.Mode.Selected)
                item.setIcon(0, icon)
        self.cup_group.setText(0, "Cups *" if self.cups and self.cups.changed else "Cups")

    def cups_restructured(self, index: int) -> None:
        self.fill_cups()
        item = self.cup_group.child(min(index, len(self.cups.items) - 1)) or self.cup_group
        self.tree.setCurrentItem(item)
        self.show_item(item)
        self.changed.emit()

    def open(self, name: str) -> EventLoop:
        """Raises OSError or ValueError."""
        if name not in self.loops:
            self.loops[name] = EventLoop(loop_path(self.save_dir, name))
            self.loops[name].strict = self.config.strict
        return self.loops[name]

    def show_preset_names(self) -> None:
        """In the lists, after a preset was saved or deleted. The buttons do it themselves."""
        self.loops_page.show_again()
        if self.page is self.cups_page and self.cups and self.cups_page.shown_cup >= 0:
            self.cups_page.show_races()

    def edited(self) -> None:
        """After a change to an event loop."""
        self.loops_page.show_again()
        self.mark_loops()
        self.update_buttons()
        self.changed.emit()

    def fill_loops(self, menu: QMenu, act: Callable[[str], None], without: str = "") -> None:
        """All event loops, the one in use first."""
        menu.clear()
        items, active = self.loop_items, self.active_loop()
        for name in sorted(items.keys() - {without}, key=lambda name: (name != active, name)):
            menu.addAction(items[name].text(0).replace("&", "&&"), lambda name=name: act(name))

    def add_to(self, target: str, add: Callable[[EventLoop], int]) -> None:
        """`add` puts races at the end and returns the index of the first."""
        try:
            loop = self.open(target)
        except (OSError, ValueError) as error:
            self.message.emit(f"{target} cannot be read: {error}")
            return
        first, last = add(loop) + 1, len(loop.items)
        races = f"race {first}" if first == last else f"races {first}-{last}"
        self.edited()
        self.message.emit(f"Added to {target} as {races}. Not saved yet.")

    def forget_loop(self, name: str) -> None:
        """Its file is gone. The one in use stays in the list."""
        self.loops.pop(name, None)
        self.plans.pop(name, None)
        if name == self.active_loop():
            self.show_item(self.loop_items[name])
        else:
            item = self.loop_items.pop(name)
            self.tree.setCurrentItem(self.loop_group)
            self.loop_group.removeChild(item)
        self.mark_loops()
        self.changed.emit()

    def create(self, source: Path | None, label: str = "Name of the new event loop") -> str:
        """Returns the new event loop's name, or an empty text."""
        title = "Duplicate event loop" if source else "New event loop"
        name, ok = QInputDialog.getText(self, title, label)
        if not ok:
            return ""
        try:
            self.check_name(name.strip())
            create_loop(self.save_dir, name.strip(), source)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Not created", headed("Not created", str(error)))
            return ""
        name = name.strip()
        self.show_new_loop(name)
        if not source:
            self.message.emit("Add races to it from Tracks, on the left.")
        return name

    def rename_loop(self, old: str) -> None:
        """At once, as with Duplicate. The cups and settings that use it get the new name too."""
        name, ok = QInputDialog.getText(self, "Rename event loop", "New name", text=old)
        name = name.strip()
        if not ok or name == old:
            return
        used, active = bool(self.cups_with(old)), old == self.active_loop()
        try:
            self.check_name(name, old)
            rename_loop(self.save_dir, old, name, self.cups, self.config, lambda: self.running)
        except (SaveRefused, OSError, ValueError) as error:
            if used:
                self.open_cups()
                self.fill_cups()
            QMessageBox.critical(self, "Not renamed", headed("Not renamed", str(error)))
            return
        if active:
            self.loop_at_load = name
        self.loops.pop(old, None)
        if plan := self.plans.pop(old, None):
            self.plans[name] = replace(plan, target=name)
        with QSignalBlocker(self.tree):
            self.loop_group.removeChild(self.loop_items.pop(old))
        self.show_new_loop(name)
        self.fill_cups()
        if used and self.running:
            self.saved(self.cups)
        self.edited()
        self.message.emit(f"Renamed to {name}{', also in its cups' if used else ''}.")

    def undone(self, done: list[Undone]) -> None:
        """Show what a step back or forward has changed. The files are as they should be already."""
        for each in done:
            if each.back:
                name = each.path.stem
                self.loops[name] = each.back
                self.loop_items[name] = self.loop_entry(name)
        gone = [each.path.stem for each in done if each.gone]
        for name in gone:  # first all: forgetting one tells the window
            self.loops.pop(name, None)
        for name in gone:
            self.forget_loop(name)
        left = [each for each in done if not each.gone]
        for each in left:
            self.plans.pop(each.path.stem, None)
        if cups := [each for each in left if self.cups and each.path == self.cups.path]:
            self.cups_restructured(cups[0].item)
        elif left:
            self.show_undone(left[0])
        self.edited()

    def show_undone(self, undone: Undone) -> None:
        """Keeps the selected races if the change was in them."""
        page, name = self.loops_page, undone.path.stem
        rows = page.selected_races() if page.shown_loop == name else []
        self.tree.setCurrentItem(self.loop_items[name])
        self.show_item(self.loop_items[name])
        page.select_races(rows if undone.item in rows else [undone.item], undone.item)
        page.select_race()

    def check_name(self, name: str, old: str = "") -> None:
        """Raises ValueError. A generated event loop may have no file yet."""
        check_new_name(self.save_dir, name, old)
        if name.lower() in {loop.lower() for loop in self.loop_items} - {old.lower()}:
            raise ValueError(f"{name} exists already.")

    def import_files(self) -> None:
        """Event loops and presets are copied at once, as with Duplicate. Cups are not saved."""
        kinds = "Event loops, cups and presets (*.becl *.ccnl *.json);;All files (*)"
        chosen, _ = QFileDialog.getOpenFileNames(self, "Import", "", kinds)
        # First the event loops: cups from the same choice then use them.
        cup_files = {path for path in map(Path, chosen) if imports.has_cups(path)}
        paths = sorted(map(Path, chosen), key=lambda path: path in cup_files)
        renamed: dict[str, str] = {}
        done, notes = [], []
        for path in paths:
            try:
                if self.locked:
                    raise ValueError("the server is starting. Try again when it runs.")
                if path in cup_files:
                    done += self.import_cups(path, renamed, notes)
                elif presets.is_file(path):
                    if new := presets.bring(path):
                        done.append(f"the preset{'' if len(new) == 1 else 's'} {', '.join(new)}")
                        stored.changed.emit()
                    else:
                        notes.append(f"You already have all presets in {path.name}.")
                elif name := self.import_loop(path, notes):
                    renamed[path.name.lower()] = name
                    done.append(name)
            except (OSError, ValueError) as error:
                notes.append(f"{path.name} was not imported: {error}")
        self.mark_loops()
        self.update_buttons()
        self.changed.emit()
        if done:
            self.message.emit(f"Imported {', '.join(done)}.")
        if notes:
            QMessageBox.information(self, "Import", plain("\n\n".join(notes)))

    def import_loop(self, path: Path, notes: list[str]) -> str:
        """Returns its name here, or an empty text. Raises OSError or ValueError."""
        taken = {name.lower() for name in self.loop_items}
        wanted = imports.usual_name(path)
        name = imports.free_name(self.save_dir, wanted, taken)
        if name != wanted:
            label = f"You have an event loop {wanted} already. Name for the imported one:"
            name, ok = QInputDialog.getText(self, "Import", label, text=name)
            if not ok:
                return ""
            name = name.strip()
            self.check_name(name)
        tracks = imports.import_loop(self.save_dir, path, name)
        self.show_new_loop(name)
        known = {track.id for track in self.tracks}
        if known and (unknown := sorted(set(tracks) - known)):
            notes.append(
                f"{name} has unknown tracks: {', '.join(unknown)}. Without their mod the "
                "server skips these races."
            )
        return name

    def import_cups(self, path: Path, renamed: dict[str, str], notes: list[str]) -> list[str]:
        """Returns what was imported, for showing. Raises OSError or ValueError."""
        if self.cups is None:
            raise ValueError(self.cups_error)
        found = imports.read_cups(path)
        if not found.items:
            raise ValueError("it has no cups.")
        replace = self.ask_replace(path.name, len(found.items))
        if replace is None:
            return []
        taken = {name.lower() for name in self.loop_items}
        new, missing = imports.bring_loops(self.save_dir, found, taken, renamed)
        for name in new:
            self.show_new_loop(name)
        if missing:
            notes.append(
                f"Event loops missing or unreadable: {', '.join(missing)}. No cup can be started "
                "until each has its races."
            )
        first = imports.put_cups(self.cups, found, replace)
        for cup in range(first, len(self.cups.items)):
            notes += self.cup_warning(cup)
        self.cups_restructured(first)
        count = len(found.items)
        return [f"{count} cup{'' if count == 1 else 's'} (not saved yet)", *new]

    def cup_warning(self, cup: int) -> list[str]:
        """If the server may refuse the cup for the number of its races."""
        count = self.cup_races(cup)
        text = "" if count is None else race_warning(count)
        return [f"{self.cups.get(cup, 'name')}: {text}"] if text else []

    def cup_races(self, cup: int) -> int | None:
        """How many races the cup has, also unsaved ones. None if that is not known."""
        path = cup_loop_path(self.cups.get(cup, "loop"), self.save_dir, self.server_dir)
        return self.races_in(path) if path else None

    def races_in(self, path: Path) -> int | None:
        """Of an event loop, also unsaved ones. None if it cannot be read."""
        if path.parent == self.save_dir and path.stem in self.loops:
            return len(self.loops[path.stem].items)
        try:
            time = path.stat().st_mtime_ns
            if self.counts.get(path, (0, 0))[0] != time:
                self.counts[path] = time, None
                self.counts[path] = time, len(read_events(path))
            return self.counts[path][1]
        except (OSError, ValueError):
            return None

    def cup_problem(self, cup: int) -> str:
        """Why the server may refuse the cup, and with it all cups."""
        loop, count = self.cups.get(cup, "loop"), self.cup_races(cup)
        if not loop:
            return "This cup has no races yet."
        if count is None:
            return f"{loop.rpartition('/')[2]} is missing or cannot be read."
        return race_warning(count)

    def show_refused(self, number: int, loop: str, reason: str) -> str:
        """Open the cup that the server did not take. Returns why, for showing."""
        cups = range(len(self.cups.items) if self.cups else 0)
        same = [
            cup for cup in cups
            if self.cups.get(cup, "loop").rpartition("/")[2].lower() == loop.lower()
        ]
        if not same:
            return ""
        cup = number if number in same else same[0]
        self.tree.setCurrentItem(self.cup_group.child(cup))
        self.cups_page.open_side()
        name = loop.removesuffix(".becl")
        return refusal(self.cups.get(cup, "name"), name, reason, self.cup_races(cup))

    def ask_replace(self, name: str, count: int) -> bool | None:
        """Whether imported cups replace the old ones. None to import nothing."""
        old = len(self.cups.items)
        if not old:
            return False
        fits = not self.cups.strict or old + count <= MAX_CUPS
        text = f"{name} has {count} cup{'' if count == 1 else 's'}, and you have {old}."
        if not fits:
            text += f" The server takes {MAX_CUPS} at most, so they cannot be added to yours."
        box = QMessageBox(QMessageBox.Icon.Question, "Import cups", plain(text), parent=self)
        role = QMessageBox.ButtonRole
        add = box.addButton("Add to mine", role.AcceptRole) if fits else None
        swap = box.addButton("Replace mine", role.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        clicked = box.clickedButton()
        return clicked is swap if clicked in (add, swap) and clicked else None

    def show_new_loop(self, name: str) -> None:
        self.loop_items[name] = self.loop_entry(name)
        self.tree.setCurrentItem(self.loop_items[name])

    def generate(self, target: str = "") -> None:
        """Open the window that makes the races, with the last choices. The result is not saved."""
        dialog = GeneratorDialog(self, self.plans.get(target) or Plan(target=target))
        if not dialog.exec():
            return
        plan, name = dialog.plan, dialog.target()
        try:  # the server and the files can have changed while the window was open
            if self.locked:
                raise ValueError("The server is starting. Try again when it runs.")
            if plan.target:
                loop = self.open(name)
            else:
                self.check_name(name)
                loop = EventLoop(loop_path(self.save_dir, name), {"events": []})
                loop.strict = self.config.strict
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Not generated", headed("Not generated", str(error)))
            return
        count = 0 if plan.replace else len(loop.items)
        before = loop.get(count - 1, "track") if count else ""
        put(plan, choose(plan, dialog.tracks, before), loop)
        self.loops[name] = loop
        if name not in self.loop_items:
            self.loop_items[name] = self.loop_entry(name)
        # The next time means other races instead of these, not more of them.
        self.plans[name] = replace(plan, target=name, replace=True)
        self.tree.setCurrentItem(self.loop_items[name])
        self.show_item(self.loop_items[name])
        self.edited()
        self.loops_page.table.selectRow(count)
        self.loops_page.table.scrollToItem(self.loops_page.table.item(count, 0))
        self.message.emit(f"Generated {plan.total} races. Not saved yet.")

    def split_loop(self, name: str = "") -> None:
        """Open the window that makes cups from an event loop. Nothing is saved."""
        dialog = SplitDialog(self, name or self.active_loop())
        if dialog.exec() and dialog.loop:
            self.make_cups(dialog.loop, dialog.cups(), dialog.replace.isChecked())

    def make_cups(
        self, source: EventLoop, parts: list[tuple[str, list[int]]], replace_old: bool = False
    ) -> None:
        """Each gets an event loop of its own with copies of the races, named after the cup."""
        if self.locked or self.cups is None:  # it can have changed while a window was open
            text = "The server is starting. Try again when it runs."
            QMessageBox.critical(self, "Not made", headed("Not made", self.cups_error or text))
            return
        if replace_old:
            self.cups.items.clear()
        first = len(self.cups.items)
        for title, races in parts:
            taken = {loop.lower() for loop in self.loop_items}
            name = imports.free_name(self.save_dir, imports.clean_name(title) or "cup", taken)
            loop = EventLoop(loop_path(self.save_dir, name), {"events": []})
            loop.strict = self.config.strict
            make_cup(self.cups, title, source, races, loop)
            self.loops[name] = loop
            self.loop_items[name] = self.loop_entry(name)
        self.mark_loops()
        self.cups_restructured(first)
        count = len(parts)
        self.message.emit(f"Made {count} cup{'' if count == 1 else 's'}. Not saved yet.")

    def confirmed(self, title: str, text: str, usual: bool = False) -> bool:
        """`usual` makes Enter a yes. For what is often done several times and has a backup."""
        button = QMessageBox.StandardButton
        choices = button.Yes | button.Cancel
        default = button.Yes if usual else button.Cancel
        return QMessageBox.question(self, title, plain(text), choices, default) == button.Yes

    def cups_with(self, *names: str) -> list[int]:
        """The cups that use one of the event loops."""
        return sorted(cup for name in names for cup in uses(self.cups, name))

    def saved_cups_use(self, name: str) -> bool:
        """Also before a removed cup is saved."""
        file = f"{name}.becl".lower()
        items = self.cups.loaded.get("cups", []) if self.cups else []
        return any(str(cup.get("event loop")).lower() == file for cup in items)

    def remove_cups_with(self, *names: str) -> None:
        """Saves the cups at once, or a revert would bring back a cup without its races.

        Raises SaveRefused, OSError or ValueError.
        """
        for cup in reversed(self.cups_with(*names)):
            self.cups.remove(cup)
        try:
            self.cups.save(lambda: self.running)
            if self.running:
                self.saved(self.cups)
        except (SaveRefused, OSError, ValueError):
            self.open_cups()
            raise
        finally:
            self.fill_cups()

    def used_by(self, *names: str) -> str:
        """Which cups use the event loops. Without its loop, one cup stops them all."""
        cups = [self.cups.get(cup, "name") or "(no name)" for cup in self.cups_with(*names)]
        return f"Used by the cup{'s' if len(cups) > 1 else ''} {', '.join(cups)}" if cups else ""

    def old_names_in_use(self) -> bool:
        """Whether the event loop in use names bot cars that the server does not know."""
        name = self.active_loop()
        if name not in self.loop_items:
            return False
        try:
            return bool(self.loops_page.bad_ai_sets(self.open(name)))
        except (OSError, ValueError):
            return False

    def fix_loop_in_use(self) -> None:
        """Show the event loop in use and update its names. Saving is left to the user."""
        self.tree.setCurrentItem(self.loop_items[self.active_loop()])
        self.loops_page.fix_ai_sets()

    def weathers(self, track_id: str) -> dict[str, str]:
        track = next((track for track in self.tracks if track.id == track_id), None)
        return weathers(self.server_dir, track) if track and self.server_dir else {}

    def saved(self, file: JsonFile) -> None:
        """Remember what the running server has not read yet."""
        if file is self.cups or self.used_by(file.path.stem):
            self.unapplied.add("cups")
        if file.path.stem == self.active_loop() and file is not self.cups:
            self.unapplied.add("loop")

    def waits(self, kind: str, unsaved: bool) -> str:
        """Why the server cannot be sent to a race or cup yet: its list is not the one shown."""
        if unsaved:
            return "Save first"
        return "Press Apply now first" if kind in self.unapplied else ""

    def files(self) -> list[ListFile]:
        return [*self.loops.values(), *([self.cups] if self.cups else [])]

    def clear(self) -> None:
        """Forget the opened files and their unsaved changes."""
        self.loops = {}
        self.cups = None

    def set_locked(self, locked: bool) -> None:
        self.locked = locked
        self.update_buttons()

    def set_running(self, running: bool) -> None:
        self.running = running
        if not running:  # the next start reads all files
            self.unapplied.clear()

    def set_can_send(self, can_send: bool, changing: bool) -> None:
        self.can_send = can_send
        self.changing = changing
        self.update_buttons()

    def update_buttons(self) -> None:
        if self.page.isHidden():  # until the first entry is shown
            return
        self.page.update_buttons()
        self.update_list()

    def update_list(self) -> None:
        can_edit = self.cups is not None and not self.locked
        wait = self.locked, WAIT
        for each in (self.new_loop_button, self.new_loop_action, self.import_action):
            allow(each, wait)
        allow(self.generate_action, wait, (not self.tracks, NO_TRACKS))
        full = self.cups is not None and self.cups.full
        allow(self.new_cup_button, wait, (self.cups is None, self.cups_error), (full, FULL))
        self.reorder.set_enabled(can_edit)
        for index in range(self.cup_group.childCount()):
            self.cup_group.child(index).setText(1, HANDLE if can_edit else "")
        if self.cups and self.cup_group.childCount() == len(self.cups.items):
            self.mark_cups()  # an event loop may have got other races
