"""The real window with a throwaway server. See SKILL.md.

    with Lab(port=30391) as lab:
        lab.start()
        print(lab.say("players"))
        lab.stop()
"""

import copy
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

if os.environ.get("WAYLAND_DISPLAY") or os.environ.get("XAUTHORITY", "").startswith("/run/user"):
    raise SystemExit("Run this through run.sh: Wine would open windows on the user's desktop.")
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QBrush, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from wf2_servergui.core import platform  # noqa: E402
from wf2_servergui.core.platform import linux  # noqa: E402
from wf2_servergui.core.settings import Settings, load_settings, save_settings  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
CORNER = 10  # of the pictures, in the window's pixels


def started_with(pid):
    try:
        return Path(f"/proc/{pid}/environ").read_bytes().decode("utf-8", "replace")
    except OSError:
        return ""


class Lab:
    def __init__(self, port, config=None, files=None, dark=False):
        """`config` goes into the net server config, `files` ({name: data}) into the save folder."""
        assert port != 30100, "the user's own server uses 30100"
        self.port, self.config, self.files, self.dark = port, config or {}, files or {}, dark

    def __enter__(self):
        self.root = Path(tempfile.mkdtemp(prefix="wf2-lab-")).resolve()
        self.save = self.root / "save"
        self.save.mkdir()
        self.proton = Path(load_settings().find_proton())  # before the settings are swapped
        data = copy.deepcopy(json.loads((REPO / "tests/fixtures/server_config.scnf").read_text()))
        data["net server config"][0].update(
            {"game port": self.port, "log file name": "server.log", **self.config}
        )
        for name, content in {"server_config.scnf": data, **self.files}.items():
            (self.save / name).write_text(json.dumps(content), "utf-8")
        self.originals = linux.compat_dir, platform.config_dir, linux.processes
        linux.compat_dir = lambda *_: self.root / "compat"
        platform.config_dir = lambda: self.root / "cfg"
        self.all_processes = linux.processes
        platform.processes = self.processes
        save_settings(Settings(save_dir=str(self.save), proton_dir=str(self.proton)))
        self.open()
        return self

    def processes(self, *program):
        """Only this lab's server: the user's own may be running."""
        mark = self.root.name
        for pid, arguments in self.all_processes(*program):
            # Without a save folder of its own, only the prefix in its environment tells.
            if any(mark in text for text in arguments) or mark in started_with(pid):
                yield pid, arguments

    def open(self):
        """Open the window. Call it again after `self.window.close()` to test a restart."""
        from wf2_servergui.ui import theme
        from wf2_servergui.ui.main_window import MainWindow

        self.app = QApplication.instance() or QApplication([])
        theme.apply(self.app, self.dark)
        self.window = MainWindow()
        self.window.show_error = lambda *text: print("ERROR", *text)  # a dialog would block
        self.window.resize(1200, 860)  # the virtual screen is lower than a real one
        self.window.show()

    def until(self, condition, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.05)
            if condition():
                return True
        return False

    def wait(self, seconds):
        self.until(lambda: False, seconds)

    @property
    def log(self):
        path = self.save / "server.log"
        return path.read_text("utf-8", "replace") if path.exists() else ""

    @property
    def levels(self):
        lines = self.log.splitlines()
        return [line.split("Level loaded: ")[1] for line in lines if "Level loaded: " in line]

    def start(self):
        before = len(self.levels)
        self.window.bar.start_button.click()
        if not self.until(lambda: self.window.runner.running and len(self.levels) > before, 45):
            raise RuntimeError(
                f"The server did not start. Button on: {self.window.bar.start_button.isEnabled()}, "
                f"{self.window.foot.changes.text()}, notice: {self.window.notice.text()!r}. "
                f"Log:\n{self.log[-1500:]}"
            )
        self.wait(1.5)

    def stop(self):
        self.window.bar.stop_button.click()
        if not self.until(lambda: not self.window.runner.running, 15):
            raise RuntimeError("The server did not stop.")

    def say(self, command):
        """Send a console command from the Log tab and return the answer."""
        page = self.window.log
        before = len(page.text.toPlainText())
        page.line.setText(command)
        page.button.click()
        self.until(lambda: f"> {command}" in page.text.toPlainText()[before:], 8)
        return page.text.toPlainText()[before:].split(f"> {command}")[-1].strip()

    def picture(self, tab, path):
        self.window.tabs.setCurrentWidget(tab)
        assert self.window.tabs.currentWidget() is tab, "not a page of the window"
        self.window.foot.message = ""
        self.wait(0.3)
        self.save_picture(path)

    def save_picture(self, path):
        """The window as it is now, with round and see-through corners."""
        shot = self.window.grab()
        whole, ratio = QRectF(shot.rect()), shot.devicePixelRatio()
        shot.setDevicePixelRatio(1)
        picture = QImage(shot.size(), QImage.Format.Format_ARGB32_Premultiplied)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(shot))
        painter.drawRoundedRect(whole, CORNER * ratio, CORNER * ratio)
        painter.end()
        picture.save(str(path))

    def __exit__(self, *_):
        for pid, _arguments in list(self.processes()):
            platform.kill(pid)
        linux.compat_dir, platform.config_dir, platform.processes = self.originals
        prefix = self.root / "compat/pfx"
        if prefix.exists():
            env = {**os.environ, "WINEPREFIX": str(prefix)}
            subprocess.run([str(self.proton / "files/bin/wineserver"), "-k"], env=env, timeout=10)
        shutil.rmtree(self.root, ignore_errors=True)
