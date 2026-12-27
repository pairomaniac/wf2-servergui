from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.settings import Settings

FOLDERS = (
    ("server_dir", "Server", Settings.find_server),
    ("save_dir", "Save folder", Settings.find_save_dir),
)


class SettingsTab(QWidget):
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.edits: dict[str, QLineEdit] = {}
        self.buttons = []
        folders = QGroupBox("Folders (empty = automatic)")
        form = QFormLayout(folders)
        for key, label, _ in FOLDERS:
            edit = QLineEdit()
            edit.setClearButtonEnabled(True)
            edit.textChanged.connect(self.changed)
            button = QPushButton("Browse…")
            button.clicked.connect(lambda _, key=key: self.browse(key))
            row = QHBoxLayout()
            row.addWidget(edit)
            row.addWidget(button)
            form.addRow(label, row)
            self.edits[key] = edit
            self.buttons.append(button)
        layout = QVBoxLayout(self)
        layout.addWidget(folders)
        layout.addStretch()

    def load(self, settings: Settings) -> None:
        self.settings = settings
        for key, _, find in FOLDERS:
            found = find(replace(settings, **{key: ""}))
            self.edits[key].setPlaceholderText(f"Automatic: {found or 'not found'}")
            self.edits[key].setText(getattr(settings, key))

    def edited(self) -> Settings:
        return replace(self.settings, **{key: edit.text() for key, edit in self.edits.items()})

    def problems(self) -> list[str]:
        return [
            f"{label}: not a folder"
            for key, label, _ in FOLDERS
            if self.edits[key].text() and not Path(self.edits[key].text()).is_dir()
        ]

    def browse(self, key: str) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose folder", self.edits[key].text())
        if folder:
            self.edits[key].setText(str(Path(folder)))

    def set_locked(self, locked: bool) -> None:
        for edit in self.edits.values():
            edit.setReadOnly(locked)
        for button in self.buttons:
            button.setEnabled(not locked)
