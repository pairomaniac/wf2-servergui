import sys
from importlib.metadata import version

from PySide6.QtWidgets import QApplication

from wf2_servergui.core.control import HELPER
from wf2_servergui.ui.main_window import LOGO, MainWindow
from wf2_servergui.ui.theme import follow_system


def main() -> int:
    if "--version" in sys.argv:
        print(version("wf2-servergui"))
        return 0
    app = QApplication(sys.argv)
    follow_system(app)
    window = MainWindow()
    window.setWindowTitle(f"{window.windowTitle()} {version('wf2-servergui')}")
    window.show()
    if "--selfcheck" in sys.argv:  # used by the build: everything loads and the window opens
        app.processEvents()
        return 0 if HELPER.is_file() and LOGO.is_file() else 1
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
