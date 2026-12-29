"""Make the races of an event loop from ticked tracks and a number for each race type."""

import random
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any

from .cars import ALL
from .events import NEW_MINUTES, SEQUENTIAL, EventLoop, read_events
from .tracks import DERBIES, Track

# What all races share, and what a track can have of its own. "cars_allowed" is CarRules.cars().
SETTINGS: dict[str, Any] = {
    "bots": 8,
    "minutes": NEW_MINUTES,
    "damage": "",
    "cars": 24,
    "reset_delay": 2,
    "runners": 0,
    "order": SEQUENTIAL,
    "ai_set": "",
    "flags": "",
    "cars_allowed": (ALL, set()),
}
PLAIN = "bangerrace"  # the usual race type. The others are the special ones.
DERBY = "derby"  # in Plan.counts: a race of any type in Plan.derbies
ORDERS = {
    "mixed": "Mixed, race types spread out",
    "random": "Random",
    "types": "One race type after another",
}
ATTEMPTS = 50  # orders to try until no track follows itself
LAPS = 3  # for a track that no known event loop has


@dataclass
class Plan:
    """The choices, kept so that the same can be generated again."""

    counts: dict[str, int] = field(default_factory=dict)  # by race type, or DERBY
    derbies: set[str] = field(default_factory=lambda: set(DERBIES))
    order: str = "mixed"  # one of ORDERS
    common: dict[str, Any] = field(default_factory=lambda: dict(SETTINGS))
    unticked: set[str] = field(default_factory=set)  # track ids
    laps: dict[str, int] = field(default_factory=dict)  # by track id
    own: dict[str, dict[str, Any]] = field(default_factory=dict)  # by track id
    target: str = ""  # an existing event loop, or empty for a new one
    replace: bool = False  # the races of the existing one

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    def tracks_for(self, mode: str, tracks: Iterable[Track]) -> list[Track]:
        modes = {m for m in DERBIES if m in self.derbies} if mode == DERBY else {mode}
        return [
            track for track in tracks
            if modes.intersection(track.modes) and track.id not in self.unticked
        ]

    def by_type(self, tracks: list[Track]) -> dict[str, int]:
        """The counts with the derbies shared out evenly among their race types."""
        wanted: Counter[str] = Counter()
        for mode, count in self.counts.items():
            modes = [mode]
            if mode == DERBY:
                modes = [m for m in DERBIES if m in self.derbies and self.tracks_for(m, tracks)]
                random.shuffle(modes)
            for number in range(count):
                wanted[modes[number % len(modes)]] += 1
        return dict(wanted)

    def impossible(self, tracks: list[Track]) -> list[str]:
        """The race types that are wanted, but that no ticked track allows."""
        return [
            mode for mode, count in self.counts.items()
            if count and not self.tracks_for(mode, tracks)
        ]


def usual_laps(paths: Iterable[Path]) -> dict[str, int]:
    """Laps by track id, from the first event loop that has the track."""
    laps: dict[str, int] = {}
    for path in paths:
        try:
            events = read_events(path)
        except (OSError, ValueError):
            continue
        for event in events:
            if event.mode not in DERBIES and event.laps.isdigit() and int(event.laps) > 0:
                laps.setdefault(event.track, int(event.laps))
    return laps


def choose(plan: Plan, tracks: list[Track], before: str = "") -> list[tuple[Track, str]]:
    """The races in order: (track, race type). `before` is the track that they come after.

    No ticked track comes again before all others that allow its race type have been used, and
    none comes twice in a row if the order allows it.
    """
    used: Counter[str] = Counter()
    races = []
    counts = plan.by_type(tracks)
    wanted = [(mode, plan.tracks_for(mode, tracks)) for mode in counts]
    # First the race types with the fewest tracks: the others have more to choose from.
    for mode, allowed in sorted(wanted, key=lambda each: len(each[1])):
        here: Counter[str] = Counter()  # in this race type
        for _ in range(counts[mode]):
            least = min((used[track.id], here[track.id]) for track in allowed)
            track = random.choice(
                [track for track in allowed if (used[track.id], here[track.id]) == least]
            )
            used[track.id] += 1
            here[track.id] += 1
            races.append((track, mode))
    if plan.order == "random":
        return _best(_shuffled, races, before)[0]
    if plan.order == "types":
        return _best(_grouped, races, before)[0]
    order, repeats = _best(_mixed, races, before)
    return _best(_derbies_apart, races, before)[0] if repeats else order


def _best(arrange: Callable, races: list[tuple[Track, str]], before: str) -> tuple[list, int]:
    """The order with the fewest tracks that follow themselves, and how many do."""
    best: list[tuple[Track, str]] = []
    fewest = len(races) + 1
    for _ in range(ATTEMPTS):
        order = arrange(races, before)
        names = [before, *(track.id for track, _ in order)]
        repeats = sum(one == two for one, two in pairwise(names))
        if repeats < fewest:
            best, fewest = order, repeats
        if not repeats:
            break
    return best, fewest


def _shuffled(races: list[tuple[Track, str]], before: str) -> list[tuple[Track, str]]:
    left, result = list(races), []
    while left:
        result.append(_next(left, before))
        before = result[-1][0].id
    return result


def _grouped(races: list[tuple[Track, str]], before: str) -> list[tuple[Track, str]]:
    """The race types one after another, the derbies last. Each one's tracks are mixed."""
    result = []
    for mode in sorted({mode for _, mode in races}, key=lambda mode: (mode in DERBIES, mode)):
        result += _shuffled([race for race in races if race[1] == mode], before)
        before = result[-1][0].id
    return result


def _mixed(races: list[tuple[Track, str]], before: str) -> list[tuple[Track, str]]:
    """The special races evenly among the plain ones, and their types in turn. Derbies are one."""
    kinds: dict[str, list[tuple[Track, str]]] = {}
    for race in races:
        kinds.setdefault(DERBY if race[1] in DERBIES else race[1], []).append(race)
    plain = kinds.pop(PLAIN, [])
    turns = _turns({kind: len(each) for kind, each in kinds.items()})
    places = _places(len(turns), len(races))
    result = []
    for place in range(len(races)):
        race = _next(kinds[turns.pop(0)] if place in places else plain, before)
        before = race[0].id
        result.append(race)
    return result


def _derbies_apart(races: list[tuple[Track, str]], before: str) -> list[tuple[Track, str]]:
    """Only the derbies evenly among the others. With few tracks more cannot be had."""
    derbies = [race for race in races if race[1] in DERBIES]
    others = [race for race in races if race[1] not in DERBIES]
    places = _places(len(derbies), len(races))
    result = []
    for place in range(len(races)):
        race = _next(derbies if place in places else others, before)
        before = race[0].id
        result.append(race)
    return result


def _places(count: int, total: int) -> set[int]:
    """Even distances."""
    return {int((number + 0.5) * total / count) for number in range(count)}


def _turns(counts: dict[str, int]) -> list[str]:
    """Each as often as its count, and as far from itself as it can be."""
    owed, result = dict.fromkeys(counts, 0), []
    for _ in range(sum(counts.values())):
        for kind, count in counts.items():
            owed[kind] += count
        kind = max(owed, key=lambda kind: (owed[kind], random.random()))
        owed[kind] -= sum(counts.values())
        result.append(kind)
    return result


def _next(races: list[tuple[Track, str]], before: str) -> tuple[Track, str]:
    """Take one of them, not on the track `before` if there is another."""
    left = Counter(track.id for track, _ in races)
    good = [race for race in races if race[0].id != before] or races
    most = max(good, key=lambda race: left[race[0].id])
    # A track that has more than half of the races left must come now, or it follows itself later.
    race = most if left[most[0].id] * 2 > len(races) else random.choice(good)
    races.remove(race)
    return race


def put(plan: Plan, races: list[tuple[Track, str]], loop: EventLoop) -> None:
    """Add the races to the event loop, or replace its races. Nothing is saved."""
    if plan.replace:
        loop.items.clear()
    for track, mode in races:
        index = loop.append_default()
        loop.set_track(index, track, None)
        loop.set(index, "mode", mode)
        loop.set(index, "laps", plan.laps.get(track.id, LAPS))
        for name, value in (plan.common | plan.own.get(track.id, {})).items():
            if name == "cars_allowed":
                loop.set_cars(index, *value)
            else:
                loop.set(index, name, value)
