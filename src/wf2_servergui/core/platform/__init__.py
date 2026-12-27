"""Windows and Linux differences. Both modules offer the same functions."""

import sys

if sys.platform == "win32":
    from .windows import config_dir, local_appdata, process_paths, split_arguments, steam_roots
else:
    from .linux import config_dir, local_appdata, process_paths, split_arguments, steam_roots

__all__ = ["config_dir", "local_appdata", "process_paths", "split_arguments", "steam_roots"]
