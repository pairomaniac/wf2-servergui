"""Breaks one thing at a time in a copy and runs the tests. A break that no test notices is a gap.

    .venv/bin/python .claude/skills/audit/breaks.py [SEED] [COUNT]

Each break is in one place of core/ or ui/: a comparison turned round, `and` for `or`, a `not` left
out, a number one higher, or a refusal that does nothing. Not each gap matters: some breaks change
nothing that can be seen.
"""

import ast
import os
import random
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 1
COUNT = int(sys.argv[2]) if len(sys.argv) > 2 else 24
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


def noticed(work: Path, number: int, path: Path, place: tuple[int, int, int, str]) -> str:
    """Empty if a test failed."""
    copy = work / str(number)
    shutil.copytree(REPO / "src", copy / "src", ignore=shutil.ignore_patterns("__pycache__"))
    line, first, last, text = place
    target = copy / path.relative_to(REPO)
    lines = target.read_text("utf-8").splitlines(keepends=True)
    old = lines[line - 1]
    lines[line - 1] = old[:first] + text + old[last:]
    target.write_text("".join(lines), "utf-8")
    environment = {**os.environ, "PYTHONPATH": str(copy / "src"), "QT_QPA_PLATFORM": "offscreen",
                   "PYTHONDONTWRITEBYTECODE": "1"}
    command = [sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider",
               f"--basetemp={copy / 'temp'}", str(REPO / "tests")]
    try:
        code = subprocess.run(command, cwd=REPO, env=environment, capture_output=True,
                              timeout=90).returncode
    except subprocess.TimeoutExpired:  # it hangs, so it is noticed
        code = 1
    shutil.rmtree(copy, ignore_errors=True)
    if code == 1 or code == 2:
        return ""
    where = f"{path.relative_to(REPO)}:{line}"
    return f"{where}\n    - {old.strip()}\n    + {lines[line - 1].strip()}"


def main() -> None:
    # The other system's code cannot run here.
    other = "linux.py" if sys.platform == "win32" else "windows.py"
    every = [(path, place) for path in sorted((REPO / "src").rglob("*.py")) if path.name != other
             for place in places(path)]
    chosen = random.Random(SEED).sample(every, COUNT)
    with tempfile.TemporaryDirectory() as work, ThreadPoolExecutor(AT_ONCE) as pool:
        jobs = [pool.submit(noticed, Path(work), n, *each) for n, each in enumerate(chosen)]
        gaps = [gap for job in jobs if (gap := job.result())]
    print(f"{len(every)} places, {COUNT} broken (seed {SEED}), {len(gaps)} not noticed by any test")
    for gap in gaps:
        print(f"LOOK {gap}")


if __name__ == "__main__":
    main()
