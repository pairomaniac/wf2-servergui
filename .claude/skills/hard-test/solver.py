"""solver.py SEED [SECONDS]: random plans for the generator, checked against all orders."""

import random
import sys
import time
from collections import Counter
from functools import cache
from itertools import pairwise

from wf2_servergui.core.generator import DERBY, ORDERS, Plan, choose
from wf2_servergui.core.tracks import DERBIES, Track

RACING = ("bangerrace", "gauntlet")
MODES = (*RACING, "demolitionderby", "deathmatch", "waypointrace", "suiciderace")


def track(name, modes):
    return Track(name, name, name, "", "", "", "", modes)


def take(pool, place):
    name, count = pool[place]
    return (*pool[:place], (name, count - 1), *pool[place + 1 :])


def avoidable(races, before):
    """Whether some order with derbies at the same places has no track twice in a row."""
    kinds = [mode in DERBIES for _, mode in races]
    pools = [
        tuple(Counter(t.id for t, mode in races if (mode in DERBIES) == derby).items())
        for derby in (False, True)
    ]

    @cache
    def possible(place, others, derbies, last):
        if place == len(kinds):
            return True
        pool = derbies if kinds[place] else others
        return any(
            count and name != last and (
                possible(place + 1, others, take(derbies, n), name) if kinds[place]
                else possible(place + 1, take(others, n), derbies, name)
            )
            for n, (name, count) in enumerate(pool)
        )

    return possible(0, *pools, before)


def check_orders(counts, tracks, before):
    """Every order, with one number for the derbies."""
    derbies = set(random.sample(DERBIES, random.randint(1, 3)))
    counts = {mode: count for mode, count in counts.items() if mode not in DERBIES}
    counts[DERBY] = random.randint(0, 7)
    order = random.choice(list(ORDERS))
    races = choose(Plan(counts, derbies, order), tracks, before)
    shown = f"{order}, {counts}, {derbies}: {[(t.id, mode) for t, mode in races]}"
    found = Counter(mode for _, mode in races)
    kinds = [found.pop(mode, 0) for mode in derbies]
    assert max(kinds) - min(kinds) <= 1 and sum(kinds) == counts.pop(DERBY), f"derbies: {shown}"
    assert found == +Counter(counts), f"counts: {shown}"
    assert all(mode in t.modes for t, mode in races), f"race type: {shown}"
    if order == "types":
        modes = [mode for _, mode in races]
        changes = sum(one != two for one, two in pairwise(modes))
        assert changes == max(len(set(modes)) - 1, 0), f"not grouped: {shown}"


def check():
    tracks = [
        *(track(f"race{n}", RACING) for n in range(random.randint(1, 4))),
        *(track(f"arena{n}", DERBIES) for n in range(random.randint(1, 3))),
        track("way", ("waypointrace",)),
        track("suicide", ("suiciderace",)),
    ]
    counts = {mode: random.randint(0, 5) for mode in MODES if random.random() < 0.6}
    before = random.choice(["", *(t.id for t in tracks)])
    races = choose(Plan(counts), tracks, before)
    check_orders(counts, tracks, before)
    shown = f"{counts}, after {before!r}: {[(t.id, mode) for t, mode in races]}"
    assert Counter(mode for _, mode in races) == +Counter(counts), f"counts: {shown}"
    assert all(mode in t.modes for t, mode in races), f"race type: {shown}"
    used = Counter(t.id for t, _ in races)
    for modes in {t.modes for t in tracks}:
        times = [used[t.id] for t in tracks if t.modes == modes]
        assert max(times) - min(times) <= 1, f"not even: {shown}"
    if any(one == two for one, two in pairwise([before, *(t.id for t, _ in races)])):
        assert not avoidable(races, before), f"twice in a row: {shown}"


random.seed(int(sys.argv[1]))
end, plans = time.monotonic() + float(sys.argv[2] if len(sys.argv) > 2 else 20), 0
while time.monotonic() < end:
    check()
    plans += 1
print(f"solver: {plans} plans passed")
