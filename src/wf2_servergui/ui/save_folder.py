"""The export, the backups and the reset of the save folder, behind the buttons in Settings."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QFileDialog, QMessageBox

from wf2_servergui.core import backups, export, reset
from wf2_servergui.core.cups import FILE_NAME as CUPS
from wf2_servergui.core.files import SaveRefused
from wf2_servergui.core.privileges import FILE_NAME as ROLES
from wf2_servergui.core.server_config import FILE_NAME as CONFIG

from .backups_dialog import BackupsDialog, when
from .plain import plain
from .presets import stored

if TYPE_CHECKING:
    from .main_window import MainWindow


PARTS = {CONFIG: "server settings", CUPS: "cups", ROLES: "roles and bans"}


class SaveFolder:
    """Each asks first, and reads the files again afterwards."""

    def __init__(self, window: MainWindow) -> None:
        self.window = window

    def reset_server(self) -> None:
        button = QMessageBox.StandardButton
        answer = QMessageBox.warning(
            self.window,
            "Reset server",
            "Start over with the server's own settings, default_loop and cups?\n\n"
            "The name, password and port are reset too. Your other event loops, roles and bans "
            "stay. Copies of the old files are kept under Backups.\n\n"
            "The app switches to Local, so that the server is not listed without a password.",
            button.Yes | button.Cancel,
            button.Cancel,
        )
        if answer != button.Yes:
            return
        try:
            reset.reset(self.window.save_dir, self.window.runner.is_running)
        except (SaveRefused, OSError) as error:
            self.window.show_error("Not reset", str(error))
        else:
            self.window.bar.mode.setCurrentIndex(0)
            self.window.tell("Done. Start the server to make its new files.", "good")
        self.window.reload()

    def open_backups(self) -> None:
        try:
            dialog = BackupsDialog(self.window, self.window.save_dir)
        except OSError as error:
            self.window.show_error("Backups", str(error))
            return
        if not dialog.exec() or not (backup := dialog.backup()):
            return
        button = QMessageBox.StandardButton
        text = f"Put back {backup.name} as it was until {when(backup)}?"
        if backup.target.exists():
            text += "\n\nThe file as it is now becomes a backup."
        answer = QMessageBox.question(
            self.window, "Restore", plain(text), button.Yes | button.Cancel, button.Cancel
        )
        if answer != button.Yes:
            return
        try:
            backups.restore(backup, self.window.runner.is_running)
        except (SaveRefused, OSError) as error:
            self.window.show_error("Not restored", str(error))
        else:
            self.window.tell(f"Restored {backup.name} as it was until {when(backup)}.", "good")
        self.window.reload()

    def export_config(self) -> None:
        password = False
        if self.window.config.net.get("password"):
            button = QMessageBox.StandardButton
            answer = QMessageBox.question(
                self.window,
                "Export",
                "Include the server password? It is stored as plain text.",
                button.Yes | button.No | button.Cancel,
                button.No,
            )
            if answer not in (button.Yes, button.No):
                return
            password = answer == button.Yes
        name = Path.home() / f"wreckfest2-server-{date.today()}.zip"
        target, _ = QFileDialog.getSaveFileName(
            self.window, "Export", str(name), "Zip files (*.zip)"
        )
        if not target:
            return
        try:
            files = export.export(self.window.save_dir, Path(target), password)
        except (OSError, ValueError) as error:
            self.window.show_error("Not exported", str(error))
            return
        self.window.tell(f"Exported {len(files)} files to {target}", "good")

    def import_export(self) -> None:
        """Go back to an export, also one from another computer."""
        chosen, _ = QFileDialog.getOpenFileName(self.window, "Import", "", "Zip files (*.zip)")
        if not chosen:
            return
        folder = self.window.save_dir
        try:
            packed = export.read(Path(chosen))
            keeps = export.lacks_password(folder, packed)
        except (OSError, ValueError) as error:
            self.window.show_error("Not imported", str(error))
            return
        if not self.sure_to_import(packed, keeps):
            return
        try:
            names = export.bring_back(folder, packed, self.window.runner.is_running)
        except (SaveRefused, OSError, ValueError) as error:
            self.window.show_error("Not imported", str(error))
        else:
            stored.changed.emit()
            count = f"{len(names)} file{'' if len(names) == 1 else 's'}"
            self.window.tell(f"Imported {count}." if names else "Everything was the same.", "good")
        self.window.reload()

    def sure_to_import(self, packed: export.Packed, keeps_password: bool) -> bool:
        loops = sum(name.endswith(".becl") for name in packed.files)
        parts = [name for file, name in PARTS.items() if file in packed.files]
        if loops:
            parts.append(f"{loops} event loop{'' if loops == 1 else 's'}")
        text = (
            f"It has: {', '.join(parts)}.\n\nThey replace yours of the same name. Your other event "
            "loops stay. Copies of the old files are kept under Backups."
        )
        if packed.presets is not None:
            text += " Its presets are added to yours."
        if packed.unreadable:
            text += f"\n\nLeft out, because they cannot be read: {', '.join(packed.unreadable)}."
        if keeps_password:
            text += "\n\nThe zip has no server password, so yours stays."
        button = QMessageBox.StandardButton
        choices = button.Yes | button.Cancel
        title = "Import these files?"
        answer = QMessageBox.question(
            self.window, "Import", f"{title}\n\n{plain(text)}", choices, button.Cancel
        )
        return answer == button.Yes
