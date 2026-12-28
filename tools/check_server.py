"""Compare the installed server with what this program assumes about it. For after a server update.

    python tools/check_server.py

Starts throwaway servers with save folders of their own (on Linux also a Proton prefix), gives
them every value that the GUI can write and compares what they keep. Ends with code 1 if something
differs. Your own server must be stopped.
"""

import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from wf2_servergui.core import control, cups, events, platform, server_config, steam
from wf2_servergui.core.logfile import STARTED, LogReader
from wf2_servergui.core.privileges import ROLES
from wf2_servergui.core.process import EXECUTABLE, find_server
from wf2_servergui.core.settings import load_settings
from wf2_servergui.core.track_map import read_map
from wf2_servergui.core.tracks import (
    ALL_CARS,
    BUILT_IN_AI_SETS,
    MODES,
    ai_sets,
    damage_types,
    read_tracks,
)

PORT = 30390
START_SECONDS = 60
NOT_ENFORCED = ("bots",)  # the server keeps higher values in the file
COMMANDS = ("cup", "damage", "eventloop", "level", "roles", "shutdown")  # what the GUI sends
HEADER = "telemetry/TelemetryDataFormatPino.h"  # Bugbear numbers the game's race types in it
LAST_IN_HEADER = 10  # team deathmatch. 255 is "other".
NOT_YET = ("folkrace", "timetrial", "teamderby", "teamdeathmatch")  # guessed ids, not accepted
NOT_GIVEN = ("invalid", "default")  # listed by the server, but not roles to give
CUP_FLAGS = " | ".join(cups.FLAGS)
CONFIG = {
    "net server config": [{"name": "Check", "log file name": "server.log", "game port": PORT}],
    "game server config": [
        {"event loop name": "check", "flags": " | ".join(server_config.FLAGS)}
    ],
}


TEXTS = server_config.MAX_LENGTH
TIMES = {"countdown time": server_config.COUNTDOWN, "voting time": server_config.VOTING}


def make_config(loop, limit, extra):
    """A config with every number at its limit (0 = lowest, 1 = highest) plus `extra`."""
    config = json.loads(json.dumps(CONFIG).replace('"check"', f'"{loop}"'))
    config["net server config"][0].update({k: "x" * (n + extra) for k, n in TEXTS.items()})
    game = config["game server config"][0]
    game.update({key: limits[limit] + extra for key, limits in TIMES.items()})
    kinds = server_config.BAN_KINDS
    reports = server_config.REPORT_LIMIT[limit] + extra
    game[server_config.REPORT_LIMITS] = [{f"{kind} report limit": reports for kind in kinds}]
    for key in server_config.DURATIONS:
        minutes = server_config.BAN_DURATION[limit] + extra
        game[key] = [{f"{kind} duration": minutes for kind in kinds}]
    return config


def compare_config(sent, kept, stays):
    """Compare texts and numbers, also those in nested sections."""
    found = []
    for key, value in sent.items():
        got = kept.get(key)
        if isinstance(value, list):
            part = got[0] if isinstance(got, list) and got else {}
            found += compare_config(value[0], part, stays)
        elif key in TEXTS or key in TIMES or key.endswith((" report limit", " duration")):
            shown = [f"{len(v)} characters" if isinstance(v, str) else v for v in (value, got)]
            if stays and got != value:
                found.append(f"{key} {shown[0]}: the server changes it to {shown[1]}")
            elif not stays and got == value:
                found.append(f"{key} {shown[0]}: the server accepts it, the GUI does not")
    return found


class Failed(Exception):
    """The server did not start or did not write its files."""


class Server:
    """One run of the server in a folder below `root`."""

    def __init__(self, root, name, folder, proton, config):
        self.save, self.folder = root / name, folder
        self.save.mkdir()
        self.log = LogReader(self.save / "server.log")
        self.text = ""
        self.proton = proton
        self.config = config
        self.write("server_config.scnf", config)

    def write(self, name, data):
        (self.save / name).write_text(json.dumps(data), "utf-8")

    def read(self, name):
        return json.loads((self.save / name).read_text("utf-8-sig"))

    def config_differences(self, stays):
        """The server writes its config when it starts."""
        if (self.save / "server_config.scnf").read_text("utf-8") == json.dumps(self.config):
            raise Failed("The server did not write its config, so it cannot be compared.")
        return compare_config(self.config, self.read("server_config.scnf"), stays)

    def __enter__(self):
        save = platform.windows_path(self.save)
        self.process = platform.start(
            control.HELPER,
            self.folder / EXECUTABLE,
            ["--local-server", f"--save-dir={save}"],
            steam.SERVER_APP,
            steam.GAME_APP,
            self.proton,
        )
        end = time.monotonic() + START_SECONDS
        try:
            while f"{STARTED}\n" not in self.text:
                if self.process.poll() is not None:
                    raise Failed(f"The server ended with code {self.process.returncode}.")
                if time.monotonic() > end:
                    raise Failed("The server did not start in time.")
                time.sleep(0.3)
                if self.log.path.exists():
                    self.text += self.log.read()[0]
        except BaseException:
            self.stop()
            raise
        return self

    def __exit__(self, *_):
        self.stop()

    def send(self, command):
        return control.send(self.folder, command) or ""

    def stop(self):
        if self.process.poll() is None:
            try:
                self.send("shutdown")
                self.process.wait(20)
            except (control.ControlError, subprocess.TimeoutExpired):
                save = platform.windows_path(self.save)
                for pid, arguments in platform.processes():
                    if pid == self.process.pid or any(save in text for text in arguments):
                        platform.kill(pid)


def race(track, mode, part="", key="", value=None):
    level = {"level id": track, "game mode id": mode, "ai set path": ALL_CARS}
    rules = {"laps": 3, "time limit": 5, "max number of participants": 24, "flags": ""}
    event = {"level": [level], "rules": [rules], "bot count": 0}
    if key:
        (event[part][0] if part else event)[key] = value
    return event


def make_races(tracks, sets, damage):
    """Return [(what is tested, track, event, part, key, value sent, whether it should stay)]."""
    modes = {mode for track in tracks for mode in track.modes}.union(*MODES.values(), NOT_YET)
    result = []
    for track in tracks:
        for mode in sorted(modes):
            result.append((f"{mode} on {track.id} ({track.venue}: {track.layout})",
                           race(track.id, mode), "level", "game mode id", mode,
                           mode in track.modes))
    plain = next(track for track in tracks if track.modes == MODES[1])
    values = [("bot cars", "level", "ai set path", path, True) for path in sets]
    values += [("race flag", "rules", "flags", flag, True) for flag in events.FLAGS]
    values += [("damage", "rules", "vehicle damage id", kind, True) for kind in damage]
    for name, (low, high) in events.EventLoop.LIMITS.items():
        part, key, _ = events.EventLoop.FIELDS[name]
        values += [("limit", part, key, value, True) for value in (low, high)]
        if name not in NOT_ENFORCED:
            values.append(("limit", part, key, high + 1, False))
    for what, part, key, value, stays in values:
        event = race(plain.id, plain.modes[0], part, key, value)
        result.append((f"{what}: {key} {value}".strip(), event, part, key, value, stays))
    return result


def make_cups():
    result = []
    for number in range(cups.MAX_CUPS):
        order = cups.START_ORDERS[number % len(cups.START_ORDERS)]
        settings = {"point distribution": "3;2;1", "flags": CUP_FLAGS, "start order": order}
        result.append({"cup name": f"cup {number}", "event loop": "short.becl",
                       "race settings": [settings]})
    return result


def check(root, folder, proton):
    """Return (the differences as texts, the number of races compared)."""
    found = []
    tracks, problems = read_tracks(folder)
    found += [f"game data: {problem}" for problem in problems]
    found += [f"{track.id}: the kind of race is not known" for track in tracks if not track.modes]
    found += [f"{track.id}: no map" for track in tracks if not read_map(folder, track)]
    if not any(track.modes == MODES[1] for track in tracks):
        raise Failed("No racing track could be read, so nothing can be compared.")
    header = (folder / HEADER).read_text("utf-8", "replace")
    found += [
        f"new race type in the telemetry header: {name}"
        for name, number in re.findall(r"GAME_MODE_(\w+) = (\d+)", header)
        if LAST_IN_HEADER < int(number) < 255
    ]
    sets = {**BUILT_IN_AI_SETS, **ai_sets(folder), **events.shipped_ai_sets(folder)}

    server = Server(root, "values", folder, proton, make_config("check", 1, 0))
    damage = damage_types(folder)
    races = make_races(tracks, sets, damage)
    server.write("check.becl", {"events": [event for _, event, *_ in races]})
    server.write("short.becl", {"events": [race(tracks[0].id, "")]})  # a cup takes fewer races
    server.write(cups.FILE_NAME, {"cups": make_cups()})
    with server:
        listed = re.findall(r"^ - (\w+)$", server.send("roles"), re.M)
        expected = {*ROLES, *NOT_GIVEN}
        if set(listed) != expected:
            found.append(f"roles: {sorted(listed)}, not {sorted(expected)}")
        listed = dict(re.findall(r"^[> ] (\w+): (\S.*)$", server.send("damage"), re.M))
        if listed != damage:
            found.append(f"damage types: {listed}, not {damage}")
        commands = re.findall(r"^ ~ (.+?)(?:  |$)", server.send("help"), re.M)
        names = {name.strip() for line in commands for name in line.split(",")}
        found += [f"console command is gone: {name}" for name in COMMANDS if name not in names]
        server.send("eventloop save out")
        end = time.monotonic() + 10
        while not (server.save / "out.becl").exists() and time.monotonic() < end:
            time.sleep(0.2)
        time.sleep(0.5)
    kept = server.read("out.becl")["events"]
    if len(kept) != len(races):
        raise Failed(f"The server kept {len(kept)} of {len(races)} races.")
    for (what, _, part, key, value, stays), event in zip(races, kept, strict=True):
        got = (event[part][0] if part else event).get(key)
        if stays and got != value:
            found.append(f"{what}: the server changes it to {got!r}")
        elif not stays and got == value:
            found.append(f"{what}: the server accepts it, the GUI does not")
    found += server.config_differences(True)
    flags = server.read("server_config.scnf")["game server config"][0]["flags"]
    lost = set(server_config.FLAGS) - set(server_config.split_flags(flags)[0])
    found += [f"server flag is dropped: {flag}" for flag in sorted(lost)]
    cup_errors = [error for error in server.log.errors if cups.FILE_NAME in error]
    found += [f"cups: {error}" for error in cup_errors]

    server = Server(root, "too much", folder, proton, make_config("check", 1, 1))
    server.write("check.becl", {"events": [race(tracks[0].id, "")]})
    server.write("short.becl", {"events": [race(tracks[0].id, "")]})
    server.write(cups.FILE_NAME, {"cups": [*make_cups(), make_cups()[0]]})
    with server:
        if not any(cups.FILE_NAME in error for error in server.log.errors):
            found.append(f"cups: the server accepts more than {cups.MAX_CUPS}")

    found += server.config_differences(False)

    server = Server(root, "lowest", folder, proton, make_config("check", 0, 0))
    server.write("check.becl", {"events": [race(tracks[0].id, "")]})
    with server:
        pass
    found += server.config_differences(True)

    # The server does not write its config when it has to make the event loop.
    config = make_config(events.DEFAULT_LOOP, 0, 0)
    server = Server(root, "defaults", folder, proton, config)
    with server:
        pass
    shipped = []
    for name in (f"{events.DEFAULT_LOOP}.becl", cups.FILE_NAME):
        if not (server.save / name).exists():
            found.append(f"{name}: the server does not make it")
        elif name.endswith(".becl"):
            shipped += events.read_events(server.save / name)
    for path in sorted((folder / events.SHIPPED).glob("*.becl")):
        shipped += events.read_events(path)
    modes = {mode for track in tracks for mode in track.modes}
    new = {event.mode for event in shipped} - modes - {""}
    found += [f"race type in the server's own event loops is not known: {mode}" for mode in new]
    return found, len(races)


def main():
    settings = load_settings()
    folder = settings.find_server()
    if not folder:
        sys.exit("The server was not found.")
    if find_server(folder):
        sys.exit("The server is running. Stop it first.")
    proton = ""
    if sys.platform != "win32":
        proton = str(settings.find_proton() or "")
        if not proton:
            sys.exit("Proton was not found. Start the server once in Steam.")
    build = steam.server_build(folder)
    print(f"Server build {build or 'not known'}, last tested {steam.TESTED_BUILD}")
    with tempfile.TemporaryDirectory(prefix="wf2-check-", ignore_cleanup_errors=True) as name:
        root = Path(name).resolve()
        if sys.platform != "win32":
            from wf2_servergui.core.platform import linux

            linux.compat_dir = lambda *_: root / "proton"  # not the prefix of your own server
        try:
            found, count = check(root, folder, proton)
        except Failed as error:
            sys.exit(f"Not finished: {error}")
    print("\n".join(found) or f"No differences ({count} races, cups, config, commands).")
    if build != steam.TESTED_BUILD and not found:
        print(f'Set TESTED_BUILD in core/steam.py to "{build}".')
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
