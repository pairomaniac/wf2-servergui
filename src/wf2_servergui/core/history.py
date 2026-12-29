"""The steps back and forward through changes that are not saved yet."""

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .files import ListFile

LIMIT = 100  # steps


class Tracked(Protocol):
    """What has steps: the server's files, and the app's settings."""

    data: dict
    path: Path

    @property
    def loaded(self) -> dict: ...

    @property
    def new(self) -> bool: ...

    def restore(self, data: dict) -> None: ...

    def same(self, one: dict, other: dict) -> bool: ...


@dataclass
class Undone:
    """What a step back or forward changed in one file."""

    path: Path
    gone: bool = False  # the file was new and never saved
    back: Tracked | None = None  # such a file, which is there again
    item: int = -1  # the first race or cup that is different now


@dataclass
class _Seen:
    file: Tracked
    loaded: dict  # a save replaces it
    text: str


class History:
    """Compares the files with how they were at the last look.

    The steps of a file end when it is saved or read again.
    """

    def __init__(self) -> None:
        self.steps: list[dict[Path, str | None]] = []  # the data before, or None for a new file
        self.undone: list[dict[Path, tuple[str, Tracked]]] = []  # the data after, to do it again
        self._seen: dict[Path, _Seen] = {}

    def reset(self, files: Iterable[Tracked]) -> None:
        self.steps, self.undone, self._seen = [], [], {}
        self.record(files)
        self.steps = []

    def record(self, files: Iterable[Tracked], same_field: bool = False) -> None:
        """Remember what has changed. `same_field` adds it to the last step, as while typing.

        A step that changes only the text of a file and not its meaning is none.
        """
        step: dict[Path, str | None] = {}
        now = {}
        for file in files:
            path, text = file.path, json.dumps(file.data)
            seen = self._seen.get(path)
            before: str | None
            if seen and seen.file is file and seen.loaded is file.loaded:
                before = seen.text
            else:
                self._forget(path)
                before = None if file.new and not seen else json.dumps(file.loaded)
            if before is None or (
                before != text and not file.same(json.loads(before), file.data)
            ):
                step[path] = before
            now[path] = _Seen(file, file.loaded, text)
        for path in self._seen.keys() - now.keys():
            self._forget(path)
        self._seen = now
        if step:
            self.undone = []
        if step and same_field and self.steps and self.steps[-1].keys() == step.keys():
            if all(
                old is not None and now[path].file.same(json.loads(old), now[path].file.data)
                for path, old in self.steps[-1].items()
            ):
                self.steps.pop()  # typed, and back to what it was
        elif step:
            self.steps.append(step)
            del self.steps[:-LIMIT]

    def undo(self) -> list[Undone]:
        """Put the files back to how they were before the last step."""
        done = []
        after: dict[Path, tuple[str, Tracked]] = {}
        for path, text in self.steps.pop().items():
            seen = self._seen[path]
            after[path] = seen.text, seen.file
            if text is None:
                del self._seen[path]
                done.append(Undone(path, gone=True))
                continue
            data = json.loads(text)
            done.append(Undone(path, item=_first_change(seen.file, data)))
            seen.file.restore(data)
            seen.text = text
        self.undone.append(after)
        return done

    def redo(self) -> list[Undone]:
        """Make the change again that was taken back last."""
        done = []
        before: dict[Path, str | None] = {}
        for path, (text, file) in self.undone.pop().items():
            data, seen = json.loads(text), self._seen.get(path)
            if seen is None:
                file.restore(data)
                self._seen[path] = _Seen(file, file.loaded, text)
                before[path] = None
                done.append(Undone(path, back=file))
                continue
            before[path] = seen.text
            done.append(Undone(path, item=_first_change(seen.file, data)))
            seen.file.restore(data)
            seen.text = text
        self.steps.append(before)
        del self.steps[:-LIMIT]
        return done

    def _forget(self, path: Path) -> None:
        for step in self.steps:
            step.pop(path, None)
        for after in self.undone:
            after.pop(path, None)
        self.steps = [step for step in self.steps if step]
        self.undone = [after for after in self.undone if after]


def _first_change(file: Tracked, data: dict) -> int:
    if not isinstance(file, ListFile):
        return -1
    old, new = ([_untagged(item) for item in items] for items in (file.items, data[file.LIST]))
    pairs = enumerate(zip(old, new, strict=False))
    return next((n for n, (a, b) in pairs if a != b), min(len(old), len(new)))


def _untagged(item: dict) -> dict:
    """Without the number of items, which goes with any change to the list."""
    return {key: value for key, value in item.items() if key != "bbmeta"}
