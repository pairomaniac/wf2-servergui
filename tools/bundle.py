"""Assemble the Windows release. Run on Windows with the Python that the release should carry.

    python tools/bundle.py WHEEL OUT

OUT gets _internal/: that Python as python.org ships it, with the standard library in one zip,
PySide6 cut down to the parts the GUI uses, and the wheel. bundle-requirements.txt pins
PySide6. python3XY._pth makes it use nothing else. The launcher (launcher/) goes beside _internal/.
"""

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
SKIP = {
    "test", "tests", "idle_test", "idlelib", "turtledemo", "tkinter", "ensurepip", "venv",
    "lib2to3", "site-packages", "__pycache__",
}  # fmt: skip
SKIP_DLLS = ("_test", "_tkinter", "tcl", "tk")
MODULES = ("Core", "Gui", "Widgets")
PLUGINS = {
    "platforms/qwindows.dll",
    "platforms/qoffscreen.dll",
    "styles/qmodernwindowsstyle.dll",
    "imageformats/qico.dll",
}


def keep_library(path: str) -> bool:
    return not set(Path(path).parts) & SKIP


def keep_qt(path: Path) -> bool:
    """path is relative to the PySide6 folder."""
    name = path.name.lower()
    if path.parts[0] == "plugins":
        return path.relative_to("plugins").as_posix() in PLUGINS
    if len(path.parts) > 1:
        return path.parts[0] == "support"
    if name.endswith((".pyd", ".dll")) and name.startswith("qt"):
        return path.name in {f"Qt{m}.pyd" for m in MODULES} | {f"Qt6{m}.dll" for m in MODULES}
    return name.endswith(".py") or name.startswith(("pyside6.abi3", "msvcp", "vcruntime"))


def main() -> None:
    if len(sys.argv) != 3 or sys.platform != "win32":
        raise SystemExit(__doc__)
    wheel, out = sys.argv[1], Path(sys.argv[2])
    home = Path(sys.base_prefix)
    tag = f"python{sys.version_info[0]}{sys.version_info[1]}"
    internal = out / "_internal"
    packages = internal / "Lib/site-packages"
    (internal / "DLLs").mkdir(parents=True)

    for file in home.iterdir():
        if file.name.lower() in ("python.exe", "pythonw.exe", "license.txt") or (
            file.suffix.lower() == ".dll"
        ):
            shutil.copy2(file, internal)
    for file in (home / "DLLs").iterdir():
        if file.suffix.lower() in (".pyd", ".dll") and not file.name.startswith(SKIP_DLLS):
            shutil.copy2(file, internal / "DLLs")

    with zipfile.PyZipFile(internal / f"{tag}.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted((home / "Lib").iterdir()):
            if keep_library(path.name) and (
                path.suffix == ".py" or (path / "__init__.py").exists()
            ):
                archive.writepy(str(path), filterfunc=keep_library)
    (internal / f"{tag}._pth").write_text(f"{tag}.zip\n.\nDLLs\nLib\\site-packages\n")

    install = [sys.executable, "-m", "pip", "install", "-q", "--no-compile", "--no-deps"]
    pinned = ROOT / "tools/bundle-requirements.txt"
    for what in (["--require-hashes", "-r", pinned], [wheel]):
        subprocess.run([*install, "--target", packages, *what], check=True)
    shutil.rmtree(packages / "bin", ignore_errors=True)
    qt = packages / "PySide6"
    for file in [path for path in qt.rglob("*") if path.is_file()]:
        if not keep_qt(file.relative_to(qt)):
            file.unlink()
    for folder in ("include", "lib"):
        shutil.rmtree(packages / "shiboken6" / folder, ignore_errors=True)
    for folder in sorted((path for path in qt.rglob("*") if path.is_dir()), reverse=True):
        if not any(folder.iterdir()):
            folder.rmdir()
    shutil.copytree(ROOT / "licenses", out / "licenses")
    shutil.copy2(ROOT / "LICENSE", out / "licenses/wf2-servergui.txt")

    files = [path for path in out.rglob("*") if path.is_file()]
    print(f"{out}: {len(files)} files, {sum(f.stat().st_size for f in files) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
