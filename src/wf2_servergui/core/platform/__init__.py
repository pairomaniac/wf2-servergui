"""Windows and Linux differences. Both modules offer the same functions."""

import sys

if sys.platform == "win32":
    from .windows import (
        config_dir,
        kill,
        last_proton,
        local_appdata,
        processes,
        run_helper,
        set_app_id,
        split_arguments,
        start,
        steam_roots,
        windows_path,
    )
else:
    from .linux import (
        config_dir,
        kill,
        last_proton,
        local_appdata,
        processes,
        run_helper,
        set_app_id,
        split_arguments,
        start,
        steam_roots,
        windows_path,
    )

__all__ = [
    "config_dir",
    "kill",
    "last_proton",
    "local_appdata",
    "processes",
    "run_helper",
    "set_app_id",
    "split_arguments",
    "start",
    "steam_roots",
    "windows_path",
]
