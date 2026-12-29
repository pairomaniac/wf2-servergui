"""Share the races of an event loop out among new cups."""

import copy
import random

from .cars import ALL
from .cups import CupFile
from .events import EventLoop
from .files import drop_count

VENUE, ORDER, RANDOM = "venue", "order", "random"
PICKS = {
    VENUE: "Keep venues together",
    ORDER: "In the order of the event loop",
    RANDOM: "Random",
}


SHORTER, LONGER, SPREAD = "shorter", "longer", "spread"
LEFT_OVER = {
    SHORTER: "Make a shorter last cup",
    LONGER: "Make the last cup longer",
    SPREAD: "Spread over the others",
}


def sizes(total: int, each: int, left_over: str) -> list[int]:
    """How many races each cup gets. `left_over` is one of LEFT_OVER."""
    count, rest = divmod(total, each)
    if not rest or not count or left_over == SHORTER:
        return [each] * count + [rest] * bool(rest)
    if left_over == LONGER:
        return [each] * (count - 1) + [each + rest]
    more, extra = divmod(rest, count)
    return [each + more + (cup < extra) for cup in range(count)]


def split(
    venues: list[str], each: int, pick: str, left_over: str, seed: int = 0
) -> list[list[int]]:
    """The races of each cup, as places in the event loop. `venues` has the venue of each race."""
    counts = sizes(len(venues), each, left_over)
    if pick == VENUE:
        return _together(venues, counts)
    races = list(range(len(venues)))
    if pick == RANDOM:
        random.Random(seed).shuffle(races)
    return [[races.pop(0) for _ in range(count)] for count in counts]


def _together(venues: list[str], counts: list[int]) -> list[list[int]]:
    """Fill each cup with the largest venues that fit. One is only split if none does."""
    left: dict[str, list[int]] = {}
    for race, venue in enumerate(venues):
        left.setdefault(venue, []).append(race)
    cups = []
    for count in counts:
        cup: list[int] = []
        while len(cup) < count:
            room = count - len(cup)
            fitting = [venue for venue in left if len(left[venue]) <= room]
            venue = max(fitting or left, key=lambda name: len(left[name]))
            cup += left[venue][:room]
            left[venue] = left[venue][room:]
            if not left[venue]:
                del left[venue]
        cups.append(cup)
    return cups


def shared_cars(loop: EventLoop, races: list[int]) -> tuple[str, set[str]] | None:
    """The list of cars that all these races have. None if they have none, or not the same."""
    rules = [loop.cars(race) for race in races]
    first = rules[0] if rules else None
    return first if first and first[0] != ALL and all(each == first for each in rules) else None


def loses_cars(loop: EventLoop, races: list[int]) -> bool:
    """Whether a race has a list of cars that the cup cannot take over."""
    return not shared_cars(loop, races) and any(
        (rules := loop.cars(race)) is None or rules[0] != ALL for race in races
    )


def make_cup(cups: CupFile, name: str, source: EventLoop, races: list[int], loop: EventLoop) -> int:
    """Copy the races into the new, empty `loop` and add a cup with it. Returns the cup's index.

    A list of cars that all races share goes to the cup: the server ignores that of a race in a cup.
    """
    loop.items.extend(copy.deepcopy(source.items[race]) for race in races)
    drop_count(loop.items)
    index = cups.append_default()
    cups.set(index, "name", name)
    cups.set(index, "loop", loop.path.name)
    if rules := shared_cars(source, races):
        cups.set_cars(index, *rules)
    return index
