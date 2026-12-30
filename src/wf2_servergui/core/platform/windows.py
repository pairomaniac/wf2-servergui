"""Windows: Steam's folders, processes and starting the server."""

import ctypes
import os
import shlex
import signal
import subprocess
from collections.abc import Iterator
from contextlib import suppress
from ctypes import wintypes
from pathlib import Path

TH32CS_SNAPPROCESS = 2
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
COMMAND_LINE = 60  # ProcessCommandLineInformation, since Windows 8.1
STEAMCMD = "https://steamcdn-a.akamaihd.net/client/installer/steamcmd.zip", "steamcmd.exe"
INVALID_HANDLE = ctypes.c_void_p(-1).value


class ProcessEntry(ctypes.Structure):
    """PROCESSENTRY32W from tlhelp32.h."""

    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class UnicodeString(ctypes.Structure):
    """UNICODE_STRING from winternl.h."""

    _fields_ = [
        ("Length", wintypes.USHORT),  # in bytes
        ("MaximumLength", wintypes.USHORT),
        ("Buffer", ctypes.c_void_p),
    ]


def config_dir() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming") / "wf2-servergui"


def cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local"
    return Path(base) / "wf2-servergui"


def shortcut() -> Path | None:
    """Only Linux has it: there the app is installed as a command."""
    return None


def add_shortcut(name: str, icon: Path) -> None:
    """Only on Linux."""


def remove_shortcut() -> None:
    """Only on Linux."""


def set_app_id() -> None:
    """Otherwise the taskbar shows Python's icon and groups the window with Python's."""
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("pairomaniac.wf2-servergui")


def steam_roots() -> list[Path]:
    import winreg

    roots = []
    for hive, key, value in (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
    ):
        try:
            with winreg.OpenKey(hive, key) as handle:
                roots.append(Path(winreg.QueryValueEx(handle, value)[0]))
        except OSError:
            pass
    return roots


def local_appdata(server_dir: Path, app_id: str) -> Path | None:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")


def processes(program: str = "") -> Iterator[tuple[int, list[str]]]:
    """The id and full path of the processes with this file name, or of all.

    Without access to the path, only the file name. process_arguments() gives the rest.
    This runs every second, so only the processes that are wanted are opened.
    """
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    for function in (kernel32.Process32FirstW, kernel32.Process32NextW):
        function.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    def full_path(pid: int) -> str | None:
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return None
        try:
            buffer = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(buffer))
            ok = kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size))
            return buffer.value if ok else None
        finally:
            kernel32.CloseHandle(handle)

    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot == INVALID_HANDLE:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        entry = ProcessEntry(dwSize=ctypes.sizeof(ProcessEntry))
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        if not more:
            raise ctypes.WinError(ctypes.get_last_error())
        while more:
            pid, name = entry.th32ProcessID, entry.szExeFile
            if not program or name.lower() == program.lower():
                yield pid, [full_path(pid) or name]
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)


def process_arguments(pid: int) -> list[str]:
    """What a program was started with, without its own name. Empty if Windows does not tell.

    Wine and Proton do not have this query (tried on 29 December 2026).
    """
    kernel32, shell32 = ctypes.WinDLL("kernel32"), ctypes.WinDLL("shell32")
    query = ctypes.WinDLL("ntdll").NtQueryInformationProcess
    query.argtypes = [
        wintypes.HANDLE, wintypes.ULONG, wintypes.LPVOID, wintypes.ULONG, wintypes.PULONG
    ]
    query.restype = wintypes.LONG
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.LocalFree.argtypes = [wintypes.LPVOID]
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)
    shell32.CommandLineToArgvW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]

    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return []
    try:
        # The text follows the structure. It has at most 65534 bytes.
        buffer = ctypes.create_string_buffer(ctypes.sizeof(UnicodeString) + 65536)
        if query(handle, COMMAND_LINE, buffer, len(buffer), None) != 0:
            return []
        found = UnicodeString.from_buffer(buffer)
        line = ctypes.wstring_at(found.Buffer, found.Length // 2) if found.Buffer else ""
    finally:
        kernel32.CloseHandle(handle)
    if not line.strip():
        return []
    count = ctypes.c_int()
    parts = shell32.CommandLineToArgvW(line, ctypes.byref(count))
    if not parts:
        return []
    try:
        return [parts[index] for index in range(1, count.value)]
    finally:
        kernel32.LocalFree(parts)


def split_arguments(text: str) -> list[str]:
    """Split on spaces outside double quotes. Backslashes are ordinary characters."""
    lexer = shlex.shlex(text, posix=True, punctuation_chars=False)
    lexer.whitespace_split = True
    lexer.escape = ""
    lexer.quotes = '"'
    lexer.commenters = ""
    return list(lexer)


def windows_path(path: Path) -> str:
    return str(path)


def real_folder(program: str, server_dir: Path, app_id: str) -> Path | None:
    """The folder of a running program. None without access to its path."""
    path = Path(program)
    return path.parent if path.is_absolute() else None


def last_proton(server_dir: Path, app_id: str) -> Path | None:
    return None


def start(
    helper: Path,
    executable: Path,
    arguments: list[str],
    app_id: str,
    steam_app_id: str,
    proton_dir: str,
) -> subprocess.Popen:
    """The server makes its own console window, which stays hidden."""
    hidden = subprocess.STARTUPINFO(
        dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=subprocess.SW_HIDE
    )
    return subprocess.Popen(
        [str(executable), *arguments],
        cwd=executable.parent,
        env={**os.environ, "SteamAppId": steam_app_id},
        creationflags=subprocess.CREATE_NEW_CONSOLE,
        startupinfo=hidden,
    )


def run_helper(
    helper: Path, arguments: list[str], server_dir: Path, app_id: str
) -> tuple[int, str]:
    result = subprocess.run(
        [str(helper), *arguments],
        stdout=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=20,
    )
    return result.returncode, result.stdout.decode("utf-8", "replace")


def start_hidden(command: list[str], home: Path) -> subprocess.Popen:
    """Run a console program without its window and read what it prints."""
    return subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def end_hidden(process: subprocess.Popen) -> None:
    """End what start_hidden() started, with the programs that it started itself."""
    program = Path(os.environ.get("SYSTEMROOT") or r"C:\Windows") / "System32/taskkill.exe"
    with suppress(OSError, subprocess.SubprocessError):
        subprocess.run(
            [str(program), "/T", "/F", "/PID", str(process.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=10,
        )
    process.kill()  # does nothing if it has ended


def kill(pid: int) -> None:
    os.kill(pid, signal.SIGTERM)  # on Windows this ends the process at once
