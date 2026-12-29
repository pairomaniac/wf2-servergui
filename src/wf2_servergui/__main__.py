"""Starts the app: `wf2-servergui`, or `python -m wf2_servergui`."""

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from wf2_servergui.core import platform
from wf2_servergui.core.control import HELPER
from wf2_servergui.core.update import VERSION
from wf2_servergui.ui.error_window import ErrorReporter
from wf2_servergui.ui.main_window import MainWindow
from wf2_servergui.ui.settings_tab import ICON
from wf2_servergui.ui.theme import follow_system
from wf2_servergui.ui.top_bar import LOGO


def main() -> int:
    if "--version" in sys.argv:
        print(VERSION)
        return 0
    platform.set_app_id()
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(ICON)))
    app.setDesktopFileName("wf2-servergui")  # the window id on Wayland, matches the .desktop file
    follow_system(app)
    window = MainWindow()
    window.show()
    if "--selfcheck" in sys.argv:  # used by the build: everything loads and the window opens
        app.processEvents()
        icon = app.windowIcon().availableSizes()  # empty without the file or Qt's ico plugin
        return 0 if HELPER.is_file() and LOGO.is_file() and icon else 1
    reporter = ErrorReporter(window.about)
    reporter.install()
    window.updates.check(window.server_dir, window.build)
    window.settings.offer_shortcut()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
