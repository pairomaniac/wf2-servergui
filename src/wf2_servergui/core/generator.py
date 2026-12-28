"""Make the races of an event loop from ticked tracks and a number for each race type."""

import random
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

from .cars import ALL
from .events import EventLoop, read_events
from .tracks import DERBIES, Track

# What all races share, and what a track can have of its own. "cars_allowed" is CarRules.cars().
SETTINGS = {
    "bots": 8,
    "minutes": 5,
    "damage": "",
    "cars": 24,
    "reset_delay": 2,
    "runners": 0,
    "ai_set": "",
    "flags": "",
    "cars_allowed": (ALL, set()),
}
ATTEMPTS = 50  # orders to try until no track follows itself
LAPS = 3  # for a track that no known event loop has


@dataclass
class Plan:
    """The choices, kept so that the same can be generated again."""

    counts: dict[str, int] = field(default_factory=dict)  # by race type
    common: dict[str, object] = field(default_factory=lambda: dict(SETTINGS))
    unticked: set[str] = field(default_factory=set)  # track ids
    laps: dict[str, int] = field(default_factory=dict)  # by track id
    own: dict[str, dict[str, object]] = field(default_factory=dict)  # by track id
    target: str = ""  # an existing event loop, or empty for a new one
    replace: bool = False  # the races of the existing one

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    def tracks_for(self, mode: str, tracks: Iterable[Track]) -> list[Track]:
        return [track for track in tracks if mode in track.modes and track.id not in self.unticked]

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
    none comes twice in a row if that can be avoided. The derbies are spread out evenly.
    """
    used: Counter[str] = Counter()
    races = []
    wanted = [(mode, plan.tracks_for(mode, tracks)) for mode, n in plan.counts.items() if n]
    # First the race types with the fewest tracks: the others have more to choose from.
    for mode, allowed in sorted(wanted, key=lambda each: len(each[1])):
        for _ in range(plan.counts[mode]):
            least = min(used[track.id] for track in allowed)
            track = random.choice([track for track in allowed if used[track.id] == least])
            used[track.id] += 1
            races.append((track, mode))
    best: list[tuple[Track, str]] = []
    fewest = len(races) + 1
    for _ in range(ATTEMPTS):
        order = _mixed(races, before)
        names = [before, *(track.id for track, _ in order)]
        repeats = sum(one == two for one, two in pairwise(names))
        if repeats < fewest:
            best, fewest = order, repeats
        if not repeats:
            break
    return best


def _mixed(races: list[tuple[Track, str]], before: str) -> list[tuple[Track, str]]:
    """A random order with the derbies spread out."""
    derbies = [race for race in races if race[1] in DERBIES]
    others = [race for race in races if race[1] not in DERBIES]
    count = len(derbies)
    places = {int((number + 0.5) * len(races) / count) for number in range(count)}
    result = []
    for place in range(len(races)):
        race = _next(derbies if place in places else others, before)
        before = race[0].id
        result.append(race)
    return result


def _next(races: list[tuple[Track, str]], before: str) -> tuple[Track, str]:
    """Take one of them, not on the track `before` if there is another."""
    left = Counter(track.id for track, _ in races)
    good = [race for race in races if race[0].id != before] or races
    most = max(good, key=lambda race: left[race[0].id])
    # A track that has half of the places left must come now, or it follows itself later.
    race = most if left[most[0].id] * 2 >= len(races) else random.choice(good)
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
