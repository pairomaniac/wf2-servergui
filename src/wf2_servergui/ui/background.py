"""Slow work in a thread of its own, so that the window does not freeze."""

import threading
from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QObject, Signal

from wf2_servergui.core.control import ControlError

Done = Callable[[object, str], None]


class Background(QObject):
    """Runs functions in threads, and what follows from them in the window's thread."""

    finished = Signal(object)  # what to do with the result

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self.muted = False  # another window tells about the error
        self.finished.connect(self.finish)

    def run(self, work: Callable[[], object], done: Done) -> None:
        """`done` gets the result or None, and an error."""

        def in_thread() -> None:
            try:
                result, error = work(), ""
            except ControlError as problem:
                result, error = None, str(problem)
            except Exception as problem:
                self.finished.emit(partial(self.failed, done, problem))
                return
            self.finished.emit(partial(done, result, error))

        threading.Thread(target=in_thread, daemon=True).start()

    def failed(self, done: Done, problem: Exception) -> None:
        """An error that nobody expected. Whoever waits is told, and the error window shows it."""
        self.muted = True
        try:
            done(None, str(problem) or type(problem).__name__)
        finally:
            self.muted = False
        raise problem

    def finish(self, done: Callable[[], None]) -> None:
        """Runs in the window's own thread."""
        done()
