"""The GUI's own settings. An empty value means automatic."""

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from . import platform, steam
from .files import write_atomic
from .process import EXECUTABLE

RESERVED = ("--server", "--local-server", "--save-dir")


@dataclass
class Settings:
    """The app's own settings, and the folders that follow from them."""

    server_dir: str = ""
    save_dir: str = ""
    proton_dir: str = ""  # Linux only
    extra_arguments: str = ""
    mode: str = "local"  # or "online"

    def find_server(self) -> Path | None:
        """The chosen folder or Steam's. None if the server is not in it, or not downloaded yet."""
        chosen = Path(self.server_dir) if self.server_dir else None
        folder = chosen or steam.find_install(steam.SERVER_APP)
        return folder if folder and (folder / EXECUTABLE).is_file() else None

    def find_save_dir(self) -> Path | None:
        if self.save_dir:
            return Path(self.save_dir)
        server = self.find_server()
        return steam.default_save_dir(server) if server else None

    def find_proton(self) -> Path | None:
        """Linux only: the chosen Proton, or the one that last ran the server."""
        if self.proton_dir:
            return Path(self.proton_dir)
        server = self.find_server()
        return platform.last_proton(server, steam.SERVER_APP) if server else None


def settings_path() -> Path:
    return platform.config_dir() / "settings.json"


def ask_for_shortcut() -> bool:
    """Whether to offer a shortcut in the application menu. True only once. Raises OSError."""
    path = platform.shortcut()
    asked = platform.config_dir() / "shortcut-asked"
    if not path or path.exists() or asked.exists():
        return False
    asked.parent.mkdir(parents=True, exist_ok=True)
    asked.touch()
    return True


def _stored() -> dict | None:
    """None if the file is damaged. Raises OSError."""
    try:
        stored = json.loads(settings_path().read_text("utf-8"))
    except ValueError:
        return None
    return stored if isinstance(stored, dict) else None


def put_aside_damaged() -> Path | None:
    """Rename a file that cannot be read, or the next save would replace it.

    Returns its new path, or None if it is not damaged. Raises OSError.
    """
    path = settings_path()
    if not path.is_file() or _stored() is not None:
        return None
    number = 1
    while (new := path.with_name(f"{path.stem}.damaged-{number}{path.suffix}")).exists():
        number += 1
    path.rename(new)
    return new


def load_settings() -> Settings:
    """Missing or damaged settings give the defaults."""
    try:
        stored = _stored() or {}
    except OSError:
        stored = {}
    names = [field.name for field in fields(Settings)]
    return Settings(**{name: stored[name] for name in names if isinstance(stored.get(name), str)})


def save_settings(settings: Settings) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path, (json.dumps(asdict(settings), indent=4) + "\n").encode())


def parse_extra_arguments(text: str) -> list[str]:
    """Raises ValueError for an unclosed quote or an argument that the GUI sets itself."""
    arguments = platform.split_arguments(text)
    for argument in arguments:
        if argument.split("=")[0].lower() in RESERVED:
            raise ValueError(f"{argument.split('=')[0]} is set by the app")
    return arguments
