import json
from collections import Counter
from itertools import pairwise

import pytest

from wf2_servergui.core.events import EventLoop
from wf2_servergui.core.generator import ORDERS, Plan, choose, put, usual_laps
from wf2_servergui.core.tracks import DERBIES, Track

RACING = ("bangerrace", "gauntlet")


def track(name, modes=RACING):
    return Track(name, name, name, "", "", "", "", modes)


TRACKS = [track(f"race{n}") for n in range(6)] + [track(f"arena{n}", DERBIES) for n in range(3)]


@pytest.mark.parametrize("attempt", range(20))
def test_tracks_are_used_evenly_and_never_twice_in_a_row(attempt):
    plan = Plan({"bangerrace": 14, "gauntlet": 4, "demolitionderby": 5})
    races = choose(plan, TRACKS, before="race0")
    assert Counter(mode for _, mode in races) == plan.counts
    names = [track.id for track, _ in races]
    assert all(one != two for one, two in zip(["race0", *names], names, strict=False))
    used = Counter(names)
    assert set(used) == {track.id for track in TRACKS}
    assert {used[f"race{n}"] for n in range(6)} == {3}
    assert {used[f"arena{n}"] for n in range(3)} == {1, 2}
    places = [place for place, (_, mode) in enumerate(races) if mode in DERBIES]
    assert all(4 <= two - one <= 5 for one, two in zip(places, places[1:], strict=False))


def test_one_number_for_the_derbies():
    plan = Plan({"bangerrace": 3, "derby": 7})
    found = Counter(mode for _, mode in choose(plan, TRACKS))
    assert found.pop("bangerrace") == 3
    assert set(found) == set(DERBIES) and sorted(found.values()) == [2, 2, 3]
    plan.derbies = {"deathmatch"}
    assert Counter(mode for _, mode in choose(plan, TRACKS)) == {"bangerrace": 3, "deathmatch": 7}
    plan.derbies = set()
    assert plan.impossible(TRACKS) == ["derby"]


@pytest.mark.parametrize("order", ORDERS)
def test_orders(order):
    plan = Plan({"gauntlet": 5, "derby": 6, "bangerrace": 7}, order=order)
    races = choose(plan, TRACKS, before="race0")
    names = ["race0", *(track.id for track, _ in races)]
    assert len(races) == 18 and all(one != two for one, two in pairwise(names))
    modes = [mode for _, mode in races]
    changes = sum(one != two for one, two in pairwise(modes))
    if order == "types":
        assert changes == 4 and modes[:12] == ["bangerrace"] * 7 + ["gauntlet"] * 5


@pytest.mark.parametrize("attempt", range(20))
def test_mixed_spreads_the_special_race_types(attempt):
    tracks = [track(f"r{n}", ("bangerrace", "gauntlet")) for n in range(9)]
    tracks += [track(f"s{n}", ("suiciderace",)) for n in range(6)]
    tracks += [track(f"w{n}", ("waypointrace",)) for n in range(3)]
    tracks += [track(f"d{n}", DERBIES) for n in range(5)]
    counts = {"bangerrace": 21, "gauntlet": 3, "suiciderace": 3, "waypointrace": 3, "derby": 5}
    modes = [mode for _, mode in choose(Plan(counts=counts), tracks)]
    kinds = ["derby" if mode in DERBIES else mode for mode in modes]
    assert Counter(kinds) == counts
    special = [place for place, kind in enumerate(kinds) if kind != "bangerrace"]
    assert {two - one for one, two in pairwise(special)} <= {2, 3}  # 14 of 35
    for kind in counts.keys() - {"bangerrace"}:
        places = [place for place, each in enumerate(kinds) if each == kind]
        assert min(two - one for one, two in pairwise(places)) >= 4, kinds


def test_mixed_with_few_or_only_special_races():
    tracks = [track(f"r{n}", ("bangerrace", "gauntlet")) for n in range(9)]
    tracks += [track(f"d{n}", DERBIES) for n in range(5)]
    for counts in ({"derby": 4, "gauntlet": 4}, {"bangerrace": 1, "derby": 6}, {"gauntlet": 1}):
        modes = [mode for _, mode in choose(Plan(counts=counts), tracks)]
        assert len(modes) == sum(counts.values())


def test_a_race_type_without_a_ticked_track():
    plan = Plan({"bangerrace": 1, "demolitionderby": 2, "waypointrace": 0})
    assert plan.impossible(TRACKS) == []
    plan.unticked = {"arena0", "arena1", "arena2"}
    assert plan.impossible(TRACKS) == ["demolitionderby"]


@pytest.mark.parametrize("attempt", range(10))
def test_only_ticked_tracks(attempt):
    plan = Plan({"bangerrace": 9}, unticked={"race1", "race2", "race3", "race4"})
    names = [track.id for track, _ in choose(plan, TRACKS)]
    assert names in (["race0", "race5"] * 4 + ["race0"], ["race5", "race0"] * 4 + ["race5"])


def test_one_track_repeats():
    plan = Plan({"bangerrace": 3})
    assert len(choose(plan, [track("one")])) == 3
    assert choose(Plan(), TRACKS) == []


def test_put(tmp_path):
    loop = EventLoop(tmp_path / "new.becl", {"events": []})
    plan = Plan(laps={"race1": 7})
    plan.common |= {"bots": 12, "flags": "disable tuning"}
    plan.own["race1"] = {"bots": 4, "cars_allowed": ("only", {"bus"})}
    put(plan, [(TRACKS[0], "bangerrace"), (TRACKS[1], "gauntlet")], loop)
    assert [(e.track, e.mode, e.laps, e.bots, e.flags) for e in loop.rows()] == [
        ("race0", "bangerrace", "3", "12", "disable tuning"),
        ("race1", "gauntlet", "7", "4", "disable tuning"),
    ]
    assert [loop.cars(0), loop.cars(1)] == [("all", set()), ("only", {"bus"})]
    assert loop.changed and not loop.path.exists() and not loop.problems()
    put(plan, [(TRACKS[2], "bangerrace")], loop)
    assert len(loop.items) == 3
    plan.replace = True
    put(plan, [(TRACKS[2], "bangerrace")], loop)
    assert [event.track for event in loop.rows()] == ["race2"]
    loop.save(lambda: False)
    assert json.loads(loop.path.read_text())["events"][0]["bot count"] == 12


def test_usual_laps(tmp_path):
    for name, laps in (("one", 6), ("two", 9)):
        race = {"level": [{"level id": "race0"}], "rules": [{"laps": laps}]}
        (tmp_path / f"{name}.becl").write_text(json.dumps({"events": [race]}))
    (tmp_path / "bad.becl").write_text("no")
    paths = [tmp_path / f"{name}.becl" for name in ("missing", "bad", "one", "two")]
    assert usual_laps(paths) == {"race0": 6}
