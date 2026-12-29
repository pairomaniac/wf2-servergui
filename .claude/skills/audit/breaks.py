"""Breaks one thing at a time in a copy and runs the tests. A break that no test notices is a gap.

    .venv/bin/python .claude/skills/audit/breaks.py [SEED] [COUNT]
    .venv/bin/python .claude/skills/audit/breaks.py all RESULTS.jsonl [AT_ONCE]

Each break is in one place of core/ or ui/: a comparison turned round, `and` for `or`, a `not` left
out, a number one higher, or a refusal that does nothing. Not each gap matters: some breaks change
nothing that can be seen.

`all` breaks every place once, which takes long. It writes each result to the file as it comes, with
the test that noticed it, and goes on from there if it is started again. First it runs the tests on
whole code that often at once: if they fail then, the computer is too busy for a result.
"""

import ast
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
AT_ONCE = min(8, (os.cpu_count() or 2) // 2)
TURNED = {
    ast.Eq: "!=", ast.NotEq: "==", ast.Lt: ">=", ast.GtE: "<", ast.Gt: "<=", ast.LtE: ">",
    ast.In: "not in", ast.NotIn: "in", ast.Is: "is not", ast.IsNot: "is",
}  # fmt: skip


def places(path: Path) -> list[tuple[int, int, int, str]]:
    """(line, first column, last column, new text), all within one line."""
    source = path.read_text("utf-8")
    lines, found = source.splitlines(), []

    def put(node: ast.AST, text: str) -> None:
        if node.lineno == node.end_lineno and lines[node.lineno - 1].isascii():
            found.append((node.lineno, node.col_offset, node.end_col_offset, text))

    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            left, right = (ast.unparse(each) for each in (node.left, node.comparators[0]))
            put(node, f"({left} {TURNED[type(node.ops[0])]} {right})")
        elif isinstance(node, ast.BoolOp):
            word = " or " if isinstance(node.op, ast.And) else " and "
            put(node, "(" + word.join(f"({ast.unparse(each)})" for each in node.values) + ")")
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            put(node, f"bool({ast.unparse(node.operand)})")
        elif isinstance(node, ast.Raise) and node.exc:
            put(node, "pass")
        elif isinstance(node, ast.Constant) and type(node.value) is int:
            if "core" in path.parts and node.value < 1000:  # not sizes of files
                put(node, str(node.value + 1))
    return found


def run(work: Path, name: str, path: Path | None, place: tuple | None) -> dict:
    """Break one place, or nothing, and run the tests. `test` is the one that failed, if any."""
    copy = work / name
    shutil.copytree(REPO / "src", copy / "src", ignore=shutil.ignore_patterns("__pycache__"))
    result = {}
    if path and place:
        line, first, last, text = place
        target = copy / path.relative_to(REPO)
        lines = target.read_text("utf-8").splitlines(keepends=True)
        old = lines[line - 1]
        lines[line - 1] = old[:first] + text + old[last:]
        target.write_text("".join(lines), "utf-8")
        result = {"where": f"{path.relative_to(REPO)}:{line}", "place": [first, last, text],
                  "old": old.strip(), "new": lines[line - 1].strip()}
    environment = {**os.environ, "PYTHONPATH": str(copy / "src"), "QT_QPA_PLATFORM": "offscreen",
                   "PYTHONDONTWRITEBYTECODE": "1"}
    command = [sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider",
               f"--basetemp={copy / 'temp'}", str(REPO / "tests")]
    try:
        done = subprocess.run(command, cwd=REPO, env=environment, capture_output=True, timeout=120)
        lines = done.stdout.decode("utf-8", "replace").splitlines()
        failed = [each for each in lines if each.startswith(("FAILED", "ERROR"))]
        result["test"] = "" if done.returncode == 0 else (failed or [f"code {done.returncode}"])[0]
    except subprocess.TimeoutExpired:
        result["test"] = "it hangs"
    shutil.rmtree(copy, ignore_errors=True)
    return result


def every_place() -> list[tuple[Path, tuple]]:
    # The other system's code cannot run here.
    other = "linux.py" if sys.platform == "win32" else "windows.py"
    return [(path, place) for path in sorted((REPO / "src").rglob("*.py")) if path.name != other
            for place in places(path)]


def some(seed: int, count: int) -> None:
    every = every_place()
    chosen = random.Random(seed).sample(every, count)
    with tempfile.TemporaryDirectory() as work, ThreadPoolExecutor(AT_ONCE) as pool:
        jobs = [pool.submit(run, Path(work), str(n), *each) for n, each in enumerate(chosen)]
        gaps = [found for job in jobs if not (found := job.result())["test"]]
    print(f"{len(every)} places, {count} broken (seed {seed}), {len(gaps)} not noticed by any test")
    for gap in gaps:
        print(f"LOOK {gap['where']}\n    - {gap['old']}\n    + {gap['new']}")


def all_of_them(results: Path, at_once: int) -> None:
    known = [json.loads(line) for line in results.read_text("utf-8").splitlines()
             ] if results.exists() else []
    done = {(each["where"], *each["place"]) for each in known}
    left = [(path, place) for path, place in every_place()
            if (f"{path.relative_to(REPO)}:{place[0]}", *place[1:]) not in done]
    with tempfile.TemporaryDirectory() as work, ThreadPoolExecutor(at_once) as pool:
        whole = [pool.submit(run, Path(work), f"whole{n}", None, None) for n in range(2 * at_once)]
        if failed := [test for job in whole if (test := job.result()["test"])]:
            sys.exit(f"LOOK whole code fails {len(failed)} of {len(whole)} times: {set(failed)}")
        print(f"{len(whole)} runs on whole code passed. {len(left)} places to break", flush=True)
        jobs = [pool.submit(run, Path(work), str(n), *each) for n, each in enumerate(left)]
        with results.open("a", encoding="utf-8") as file:
            for job in as_completed(jobs):
                print(json.dumps(job.result()), file=file, flush=True)
    every = [json.loads(line) for line in results.read_text("utf-8").splitlines()]
    print(f"{len(every)} broken, {sum(not each['test'] for each in every)} not noticed")


def main() -> None:
    if sys.argv[1:2] == ["all"]:
        all_of_them(Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else AT_ONCE)
    else:
        numbers = [int(each) for each in sys.argv[1:3]]
        some(*numbers, *(1, 24)[len(numbers):])


if __name__ == "__main__":
    main()
