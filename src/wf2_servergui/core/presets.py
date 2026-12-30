"""Values that the user has saved under a name, to use again: `presets.json` beside the settings."""

import json
from pathlib import Path
from typing import Any

from . import platform
from .cars import ALL, EXCEPT, ONLY
from .cups import POINTS, parse_points
from .events import FLAGS, SEQUENTIAL
from .files import write_atomic
from .generator import LAPS, SETTINGS
from .server_config import split_flags
from .tracks import ALL_CARS

DEFAULT = "Default"
MAX_NAME = 64
POINTS_KIND, CARS, RACE = "points", "cars", "race"
# Of a race: all but its track, race type and weather.
RULES: dict[str, Any] = {"laps": LAPS} | SETTINGS
DEFAULTS: dict[str, Any] = {POINTS_KIND: parse_points(POINTS), CARS: (ALL, set()), RACE: RULES}


def path() -> Path:
    return platform.config_dir() / "presets.json"


def read(kind: str) -> dict[str, Any]:
    """The saved ones by name. Those that do not fit are left out, and stay in the file."""
    try:
        stored = _load().get(kind)
    except (OSError, ValueError):
        return {}
    found = {}
    for name, value in (stored if isinstance(stored, dict) else {}).items():
        try:
            found[name] = _decode(kind, value)
        except (TypeError, ValueError, AttributeError):
            continue
    return dict(sorted(found.items(), key=lambda entry: entry[0].lower()))


def save(kind: str, name: str, value: Any) -> None:
    """Raises OSError, or ValueError if the name does not do or the file is damaged."""
    if not name or len(name) > MAX_NAME:
        raise ValueError(f"A name has 1-{MAX_NAME} characters.")
    if name.lower() == DEFAULT.lower():
        raise ValueError(f"{DEFAULT} is always there. Choose another name.")
    data = _load()
    if not isinstance(data.get(kind), dict):
        data[kind] = {}
    data[kind][name] = _encode(kind, value)
    _write(data)


def rename(kind: str, old: str, new: str) -> None:
    """Raises OSError, or ValueError if the name does not do or is taken."""
    if new in read(kind):
        raise ValueError(f"{new} exists already.")
    value = read(kind)[old]
    save(kind, new, value)
    delete(kind, old)


def delete(kind: str, name: str) -> None:
    """Raises OSError or ValueError."""
    data = _load()
    if isinstance(data.get(kind), dict) and data[kind].pop(name, None) is not None:
        _write(data)


def is_file(source: Path) -> bool:
    """Whether it has presets, by what is in it."""
    try:
        data = json.loads(source.read_text("utf-8-sig"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and any(isinstance(data.get(kind), dict) for kind in DEFAULTS)


def bring(source: Path) -> list[str]:
    """Add the presets of another file. Raises OSError or ValueError."""
    return add(source.read_bytes())


def add(raw: bytes) -> list[str]:
    """Add the presets in the contents of another file. Returns the names of the new ones.

    One with a name that is taken gets a number, unless it is the same. Raises OSError or
    ValueError.
    """
    found, data, new = json.loads(raw.decode("utf-8-sig")), _load(), []
    if not isinstance(found, dict):
        raise ValueError("it has no presets")
    for kind in DEFAULTS:
        theirs = found.get(kind)
        if not isinstance(theirs, dict):
            continue
        if not isinstance(data.get(kind), dict):
            data[kind] = {}
        ours = data[kind]
        for name, value in theirs.items():
            try:
                plain = _encode(kind, _decode(kind, value))
            except (TypeError, ValueError, AttributeError):
                continue
            name = name.strip()[:MAX_NAME] or "Imported"
            free, number = name, 2
            while free in ours and ours[free] != plain or free.lower() == DEFAULT.lower():
                ending = f" {number}"
                free, number = name[: MAX_NAME - len(ending)] + ending, number + 1
            if free not in ours:
                ours[free] = plain
                new.append(free)
    if new:
        _write(data)
    return new


def same(kind: str, value: Any, now: Any, skip: tuple[str, ...] = ()) -> bool:
    """Whether `now` has all that the preset sets. For a race, `skip` names what does not count."""
    if kind == RACE:
        names = value.keys() - set(skip)
        return bool(names) and all(
            name in now and _plain(name, value[name]) == _plain(name, now[name]) for name in names
        )
    return _plain(kind, value) == _plain(kind, now)


def saved() -> dict[str, dict[str, Any]]:
    """All that the user has saved, by kind."""
    return {kind: read(kind) for kind in DEFAULTS}


def name_of(
    kind: str, now: Any, own: dict[str, dict[str, Any]], skip: tuple[str, ...] = ()
) -> str:
    """The saved preset with these values. Nothing for the usual values, which need no name."""
    if now is None or same(kind, DEFAULTS[kind], now, skip):
        return ""
    return next((name for name, value in own[kind].items() if same(kind, value, now, skip)), "")


def matching(kind: str, now: Any, skip: tuple[str, ...] = (), last: str = "") -> str:
    """The preset with these values, also Default. Of several the one that was chosen `last`."""
    every = {DEFAULT: DEFAULTS[kind], **read(kind)}
    found = [name for name, value in every.items() if same(kind, value, now, skip)]
    return last if last in found else found[0] if found else ""


def _plain(name: str, value: Any) -> Any:
    """The same for all ways to write one thing."""
    if name == POINTS_KIND:  # positions without points can be left out
        used = [place for place, points in enumerate(value, 1) if points]
        return value[: max(used, default=0)]
    if name in (CARS, "cars_allowed") and isinstance(value, tuple):
        return value if value[0] != ALL and value[1] else (ALL, set())
    if name == "flags":  # a preset leaves unknown ones alone
        return set(split_flags(value or "", FLAGS)[0])
    if name == "damage":
        return value or "normal"
    if name == "order":
        return value or SEQUENTIAL
    if name == "ai_set":
        return value or ALL_CARS
    return value


def _load() -> dict:
    try:
        data = json.loads(path().read_text("utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as error:
        raise ValueError(f"{path()} cannot be read: {error}") from error
    if not isinstance(data, dict):
        raise ValueError(f"{path()} cannot be read.")
    return data


def _write(data: dict) -> None:
    path().parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path(), (json.dumps(data, indent=4, ensure_ascii=False) + "\n").encode())


def _encode(kind: str, value: Any) -> Any:
    if kind == CARS:
        return {"rule": value[0], "cars": sorted(value[1])}
    if kind == RACE:
        return {
            name: _encode(CARS, each) if name == "cars_allowed" else each
            for name, each in value.items()
        }
    return value


def _decode(kind: str, value: Any) -> Any:
    """Raises TypeError, ValueError or AttributeError for something else than was saved."""
    if kind == CARS:
        rule, cars = value.get("rule"), value.get("cars")
        if rule not in (ALL, ONLY, EXCEPT) or not isinstance(cars, list):
            raise ValueError
        if not all(isinstance(car, str) for car in cars):
            raise ValueError
        return rule, set(cars)
    if kind == RACE:
        found = {}
        for name, default in RULES.items():
            if name == "cars_allowed" and name in value:
                found[name] = _decode(CARS, value[name])
            elif type(value.get(name)) is type(default):
                found[name] = value[name]
        if not found:
            raise ValueError
        return found
    if not isinstance(value, list) or not value or not all(type(n) is int for n in value):
        raise ValueError
    return value
