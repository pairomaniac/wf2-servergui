"""Facts for an audit that need no judgement: old versions, known holes, secrets, dead links.

    .venv/bin/python .claude/skills/audit/facts.py

Changes nothing. Lines that begin with "LOOK" need a look. Matches of secrets are not printed.
"""

import json
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
CI = REPO / ".github/workflows/ci.yml"
PINS = REPO / "tools/bundle-requirements.txt"
CONSOLE = REPO / "src/wf2_servergui/core/console"
SECRETS = {
    "private key": r"BEGIN [A-Z ]*PRIVATE KEY",
    "token": r"gh[pousr]_\w{30}|github_pat_\w{30}|sk-[\w-]{30}|AKIA[A-Z0-9]{16}",
    "otpauth": r"otpauth://\w+/\S*secret=",
    # New accounts begin with 765612. Not the dummies, nor the number of the first account.
    "Steam ID": r"\b(?!76561197960265728|76561200000000\d{3})(?:7656119[7-9]|7656120[0-2])\d{9}\b",
    "home folder": r"/home/(?!user\b|me\b|runner\b|an\b|anna\b|someone\b)[a-z]\w+/"
                   r"|C:\\+Users\\+(?!me\b|user\b)\w+",
}


def git(*arguments: str) -> str:
    result = subprocess.run(["git", *arguments], cwd=REPO, capture_output=True, check=True)
    return result.stdout.decode("utf-8", "replace")


def fetch(url: str, data: object = None) -> bytes:
    body = None if data is None else json.dumps(data).encode()
    request = urllib.request.Request(url, body, {"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as answer:
        return answer.read()


def say(fine: bool, text: str) -> None:
    print(f"{'ok  ' if fine else 'LOOK'} {text}")


def python() -> None:
    """After its "active" time a Python gets fixes as source only, without Windows files."""
    pinned = re.search(r'python-version: "(\d+\.\d+)\.(\d+)"', CI.read_text("utf-8"))
    cycles = json.loads(fetch("https://endoflife.date/api/python.json"))
    cycle = next(each for each in cycles if each["cycle"] == pinned[1])
    today, version = date.today().isoformat(), f"{pinned[1]}.{pinned[2]}"
    fine = version == cycle["latest"] and today < cycle["support"]
    say(fine, f"Python {version} in the bundle. Newest {cycle['latest']}, Windows files until "
              f"about {cycle['support']}, fixes until {cycle['eol']}")
    oldest = re.search(r'requires-python = ">=([\d.]+)"', (REPO / "pyproject.toml").read_text())[1]
    end = next(each["eol"] for each in cycles if each["cycle"] == oldest)
    say(today < end, f"Python {oldest} is the oldest supported, with fixes until {end}")


def packages() -> None:
    for name, version in re.findall(r"^([\w-]+)==([\d.]+)", PINS.read_text("utf-8"), re.M):
        newest = json.loads(fetch(f"https://pypi.org/pypi/{name}/json"))["info"]["version"]
        question = {"version": version, "package": {"name": name, "ecosystem": "PyPI"}}
        holes = json.loads(fetch("https://api.osv.dev/v1/query", question)).get("vulns", [])
        ids = ", ".join(hole["id"] for hole in holes) or "none"
        say(version == newest and not holes,
            f"{name} {version}. Newest {newest}. Known holes on osv.dev: {ids}")


def actions() -> None:
    text = CI.read_text("utf-8")
    for name in sorted(set(re.findall(r"uses: ([\w./-]+)@(?![0-9a-f]{40}\b)", text))):
        say(False, f"{name} is not pinned to a commit")
    for name, commit, tag in sorted(set(
        re.findall(r"uses: ([\w./-]+)@([0-9a-f]{40})\s+# (\S+)", text)
    )):
        found = git("ls-remote", "--tags", f"https://github.com/{name}")
        tags = {ref.removesuffix("^{}"): sha for sha, ref in  # the commit behind a tag comes last
                re.findall(r"(\w+)\trefs/tags/(v\d+\.\d+\.\d+(?:\^\{\})?)$", found, re.M)}
        newest = max(tags, key=lambda each: [int(n) for n in each[1:].split(".")])
        say(tags.get(tag) == commit, f"{name}: the commit is that of {tag}")
        say(tag == newest, f"{name} {tag}. Newest {newest}")


def secrets() -> None:
    """In all that was ever committed."""
    found, commit, file = set(), "", ""
    for line in git("log", "--all", "-p", "--no-color", "--format=commit %h").splitlines():
        if line.startswith("commit "):
            commit = line.split()[1]
        elif line.startswith("+++ "):
            file = line[6:]
        elif line.startswith("+"):
            found |= {(kind, file, commit) for kind, known in SECRETS.items()
                      if re.search(known, line)}
    for kind, file, commit in sorted(found):
        say(False, f"looks like a {kind}: {file} in {commit}")
    say(not found, "no more secrets in the history" if found else "no secrets in the history")


def helper() -> None:
    """The committed console.exe has to come from the source beside it."""
    line = re.search(r"i686-w64-mingw32-gcc .*", (REPO / "docs/DEVELOPING.md").read_text("utf-8"))
    with tempfile.TemporaryDirectory() as folder:
        built = Path(folder) / "console.exe"
        command = line[0].replace("-o console.exe", f"-o {built}").split()
        subprocess.run(command, cwd=CONSOLE, check=True)
        same = built.read_bytes() == (CONSOLE / "console.exe").read_bytes()
    say(same, "console.exe is what console.c gives" if same else
        "console.exe differs from a new build. Another compiler version does that too")


def links() -> None:
    texts = [REPO / "README.md", *(REPO / "docs").glob("*.md")]
    where = {}
    for path in texts:
        text = path.read_text("utf-8")
        for url in re.findall(r"https?://[^\s)>`\"']+", text):
            where.setdefault(url.rstrip(".,;:"), path.name)
        for target in re.findall(r"\]\((?!http|#|mailto)([^)#]+)|src=\"(?!http)([^\"]+)", text):
            target = "".join(target)
            if not (path.parent / target).exists():
                say(False, f"{path.name} names a file that is not there: {target}")

    def problem(url: str) -> str:
        try:
            fetch(url)
        except urllib.error.HTTPError as error:
            return "" if error.code in (401, 403, 405, 429) else str(error.code)
        except (OSError, ValueError) as error:
            return str(error)
        return ""

    with ThreadPoolExecutor(8) as pool:
        bad = [(url, why) for url, why in zip(where, pool.map(problem, where)) if why]
    for url, why in bad:
        say(False, f"{where[url]}: {url} ({why})")
    say(not bad, f"{len(where)} links asked, {len(bad)} without an answer")


def names() -> None:
    """A button that was renamed since the last release, and has its old name in the README."""

    def plain(code: str) -> str:
        return re.sub(r'"\s*\n\s*f?"', "", code).replace("&&", "&").lower()

    last = git("tag", "--sort=-v:refname").split()[0]
    paths = git("ls-tree", "-r", "--name-only", last, "src").splitlines()
    old = plain("\n".join(git("show", f"{last}:{path}") for path in paths if path.endswith(".py")))
    now = plain("\n".join(path.read_text("utf-8") for path in (REPO / "src").rglob("*.py")))
    readme = (REPO / "README.md").read_text("utf-8")
    bold = {" ".join(name.split()) for name in re.findall(r"\*\*(?=\S)([^*]+)(?<=\S)\*\*", readme)}
    left = sorted(name for name in bold if (key := name.strip(" .:…").lower()) in old
                  and key not in now)
    say(not left, f"{len(bold)} names in the README. In {last} but gone since: "
                  f"{', '.join(left) or 'none'}")


def main() -> None:
    for check in (python, packages, actions, secrets, helper, links, names):
        print(f"\n{check.__name__}")
        try:
            check()
        except Exception as error:  # the others can still run
            say(False, f"not checked: {type(error).__name__}: {error}")


if __name__ == "__main__":
    main()
