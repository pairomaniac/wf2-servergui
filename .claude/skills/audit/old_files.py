"""Run with the code of an older release: makes the files that a user of it has.

old_files.py FOLDER, with a config of the server in FOLDER/save. Used by test_conditions.py.
"""

import json
import sys
from pathlib import Path

from wf2_servergui.core import platform, presets, settings
from wf2_servergui.core.server_config import ServerConfig

folder = Path(sys.argv[1])
platform.config_dir = lambda: folder / "config"
settings.save_settings(settings.Settings(
    server_dir=str(folder / "server"), save_dir=str(folder / "save"), extra_arguments="--a 'b c'",
    mode="online",
))
presets.save("points", "Ten", [10, 5, 1])
presets.save("cars", "Two", (presets.ONLY, {"car01", "car02"}))
presets.save("race", "Long", presets.RULES | {"laps": 20})
config = ServerConfig(folder / "save")
config.net["name"] = "From the old release"
config.save(lambda: False)
found = {kind: presets.read(kind) for kind in ("points", "cars", "race")}
print(json.dumps(found, default=sorted))
