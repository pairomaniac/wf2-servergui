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
        self.closed = False  # the window is gone, and this goes next
        self.lock = threading.Lock()
        parent.destroyed.connect(self.close)

    def close(self) -> None:
        """What still runs is not told any more. Without this the app could crash as it closes."""
        with self.lock:
            self.closed = True

    def tell(self, what: Callable[[], None]) -> None:
        """Called in the thread."""
        with self.lock:
            if not self.closed:
                self.finished.emit(what)

    def run(self, work: Callable[[], object], done: Done) -> None:
        """`done` gets the result or None, and an error."""

        def in_thread() -> None:
            try:
                result, error = work(), ""
            except ControlError as problem:
                result, error = None, str(problem)
            except Exception as problem:
                self.tell(partial(self.failed, done, problem))
                return
            self.tell(partial(done, result, error))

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
