"""Values that the user has saved under a name, to use again: `presets.json` beside the settings."""

import json
from pathlib import Path

from . import platform
from .cars import ALL, EXCEPT, ONLY
from .cups import POINTS, parse_points
from .files import write_atomic
from .generator import LAPS, SETTINGS

DEFAULT = "Default"
MAX_NAME = 64
POINTS_KIND, CARS, RACE = "points", "cars", "race"
RULES = {"laps": LAPS} | SETTINGS  # of a race: all but its track, race type and weather
DEFAULTS = {POINTS_KIND: parse_points(POINTS), CARS: (ALL, set()), RACE: RULES}


def path() -> Path:
    return platform.config_dir() / "presets.json"


def read(kind: str) -> dict[str, object]:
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


def save(kind: str, name: str, value: object) -> None:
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


def delete(kind: str, name: str) -> None:
    """Raises OSError or ValueError."""
    data = _load()
    if isinstance(data.get(kind), dict) and data[kind].pop(name, None) is not None:
        _write(data)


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


def _encode(kind: str, value: object) -> object:
    if kind == CARS:
        return {"rule": value[0], "cars": sorted(value[1])}
    if kind == RACE:
        return {
            name: _encode(CARS, each) if name == "cars_allowed" else each
            for name, each in value.items()
        }
    return value


def _decode(kind: str, value: object) -> object:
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
