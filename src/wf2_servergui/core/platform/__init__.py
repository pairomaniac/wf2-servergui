"""Windows and Linux differences. Both modules offer the same functions."""

import sys

if sys.platform == "win32":
    from .windows import (
        STEAMCMD,
        cache_dir,
        config_dir,
        end_hidden,
        kill,
        last_proton,
        local_appdata,
        process_arguments,
        processes,
        real_folder,
        run_helper,
        set_app_id,
        split_arguments,
        start,
        start_hidden,
        steam_roots,
        windows_path,
    )
else:
    from .linux import (
        STEAMCMD,
        cache_dir,
        config_dir,
        end_hidden,
        kill,
        last_proton,
        local_appdata,
        process_arguments,
        processes,
        real_folder,
        run_helper,
        set_app_id,
        split_arguments,
        start,
        start_hidden,
        steam_roots,
        windows_path,
    )

__all__ = [
    "STEAMCMD",
    "cache_dir",
    "config_dir",
    "end_hidden",
    "kill",
    "last_proton",
    "local_appdata",
    "process_arguments",
    "processes",
    "real_folder",
    "run_helper",
    "set_app_id",
    "split_arguments",
    "start",
    "start_hidden",
    "steam_roots",
    "windows_path",
]
