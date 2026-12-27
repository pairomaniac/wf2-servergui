"""Print the track names in the installed server and game. Changes nothing.

    python tools/probe_gamedata.py
"""

import sys

from wf2_servergui.core.steam import GAME_APP, SERVER_APP, find_install
from wf2_servergui.core.tracks import read_tracks


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    for label, app in (("server", SERVER_APP), ("game", GAME_APP)):
        install = find_install(app)
        print(f"== {label}: {install or 'not found'}")
        if not install:
            continue
        tracks, problems = read_tracks(install)
        print(f"  Tracks: {len(tracks)}")
        for track in tracks:
            print(f"    {track.id:18} {track.venue} - {track.layout}")
        for problem in problems:
            print(f"  Problem: {problem}")


if __name__ == "__main__":
    main()
