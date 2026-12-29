"""cars.py [join [PORT]]: which car rules hold, outside and in cups. The log names each car.

Alone it checks the bots. With `join` it waits for a player, and goes on when they write `next` in
the game's chat. Their cars are printed to read, because they depend on what they pick.
"""

import re
import signal
import sys

from lab import Lab

ONLY, CUP, BANNED = "car25", "car12", "car01"  # Blade, Phaser, RoadSlayer
CLASS_D = "disable class a | disable class b | disable class c"
BOTS_D = "runtime/career/ai-class-d.aist"
BOTS_BANNED = f"data/property/career/ai_sets/singles/{BANNED}.aist"  # so that a ban shows
LOADED = re.compile(r"Car \d+ \((\w+):\w*\) loaded for player \d+ \((\*BOT)?")
NEXT = re.compile(r"Chat: .*\(id: [1-9]\d*\): *next\b", re.IGNORECASE)

player = "join" in sys.argv[1:]
port = int(sys.argv[2]) if player and len(sys.argv) > 2 else 30395
signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))  # so that the server ends too


def rule(car, ban=False):
    return [{"allowed car type": car, "flags": "reverse rule" if ban else ""}]


def race(track, cars=(), flags="", bots=""):
    level = {"level id": track, "game mode id": "bangerrace", "ai set path": bots}
    rules = {"laps": 3, "time limit": 5, "flags": flags}
    return {"level": [level], "rules": [rules], "bot count": 7, "car restriction": list(cars)}


def cup(name, cars=()):
    settings = {"point distribution": "3;2;1", "flags": "", "start order": "random"}
    return {"cup name": name, "cup description": "", "event loop": "rules.becl",
            "race settings": [settings], "car restriction": list(cars)}


only, ban, class_d = (
    race("track04_1", rule(ONLY)),
    race("track14_1", rule(BANNED, ban=True), bots=BOTS_BANNED),
    race("track05_1", flags=CLASS_D),
)
files = {
    "default_loop.becl": {"events": [race("track10_2"), race("track02_1", bots=BOTS_D)]},
    "rules.becl": {"events": [only, ban, class_d]},
    "server_cup_config.ccnl": {"cups": [
        cup("No list"), cup("Own list", rule(CUP)), cup("Ban", rule(BANNED, ban=True)),
    ]},
}


def in_class_d(cars):  # what bots with the set of class D drove in the first check
    return cars <= seen["class d"]


CHECKS = (  # name, command, what is right for the bots
    ("bots set to class D", "eventloop next", lambda cars: True),
    ("race allows one car", "eventloop load rules", lambda cars: cars == {ONLY}),
    ("race bans a car", "eventloop next", lambda cars: BANNED not in cars),
    ("race allows class D", "eventloop next", in_class_d),
    ("cup: race's one car is ignored", "cup start 1", lambda cars: cars != {ONLY}),
    ("cup: race's ban is ignored", "eventloop next", lambda cars: cars == {BANNED}),
    ("cup: race's class D holds", "eventloop next", in_class_d),
    ("cup allows one car", "cup start 2", lambda cars: cars == {CUP}),
    ("cup allows one car, race bans one", "eventloop next", lambda cars: cars == {CUP}),
    ("no car is left: any", "eventloop next", lambda cars: not cars <= {CUP}),
    ("cup bans a car", "cup start 3", lambda cars: BANNED not in cars),
    ("cup bans it, race too", "eventloop next", lambda cars: BANNED not in cars),
)
seen, wrong = {}, 0
with Lab(port, {"name": "CAR CHECK", "password": ""}, files) as lab:

    def cars(since, bots):
        found = LOADED.findall(lab.log[since:])
        return [car for car, bot in found if bool(bot) == bots]

    def wait_for_next():
        since = len(lab.log)
        lab.until(lambda: NEXT.search(lab.log[since:]), 3600)

    lab.start()
    print("READY on port", port, flush=True)
    if player:
        lab.until(lambda: cars(0, bots=False), 3600)
        lab.wait(10)
        lab.say("message Pick RoadSlayer, then write: next")
        wait_for_next()
    for name, command, right in CHECKS:
        if command.startswith("cup"):
            lab.say("cup abandon")
            lab.wait(1.5)
        since, levels = len(lab.log), len(lab.levels)
        answer = lab.say(command)
        if not lab.until(lambda levels=levels: len(lab.levels) > levels, 15):
            raise SystemExit(f"{name}: no track was loaded. {answer}")
        lab.wait(2)
        bots, own = set(cars(since, bots=True)), cars(since, bots=False)
        seen.setdefault("class d", bots)
        good = bool(bots) and right(bots)
        wrong += not good
        print("ok  " if good else "WRONG", name, "| bots:", *sorted(bots), flush=True)
        if player:
            lab.say(f"message {name}. Try RoadSlayer or another car, then write: next")
            wait_for_next()
            print("      player was given", *own, "| then took",
                  *cars(since, bots=False)[len(own):], flush=True)
    if player:
        lab.say("message Done. Thank you!")
        lab.wait(3)
print("All as before." if not wrong else f"{wrong} differ from docs/FORMATS.md.")
sys.exit(bool(wrong))
