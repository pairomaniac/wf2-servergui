/* console.exe FOLDER TEXT
 *
 * Types TEXT and Enter into the console of the running Wreckfest2.exe whose folder is named FOLDER.
 * The game client has the same file name, so the folder must match.
 * Exit codes: 0 sent, 2 usage, 3 no such server, 4 no console, 5 console not opened, 6 not written.
 */
#define _WIN32_WINNT 0x0600
#include <windows.h>
#include <tlhelp32.h>

static BOOL is_server(DWORD pid, const wchar_t *folder) {
    static wchar_t path[32768];
    DWORD size = 32768;
    BOOL match = FALSE;
    HANDLE process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!process) return FALSE;
    if (QueryFullProcessImageNameW(process, 0, path, &size)) {
        wchar_t *file = wcsrchr(path, L'\\');
        if (file) {
            *file = 0;
            wchar_t *parent = wcsrchr(path, L'\\');
            match = parent && !_wcsicmp(parent + 1, folder);
        }
    }
    CloseHandle(process);
    return match;
}

static DWORD find_server(const wchar_t *folder) {
    PROCESSENTRY32W entry = { .dwSize = sizeof entry };
    DWORD pid = 0;
    HANDLE list = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (list == INVALID_HANDLE_VALUE) return 0;
    for (BOOL more = Process32FirstW(list, &entry); more && !pid; more = Process32NextW(list, &entry))
        if (!_wcsicmp(entry.szExeFile, L"Wreckfest2.exe") && is_server(entry.th32ProcessID, folder))
            pid = entry.th32ProcessID;
    CloseHandle(list);
    return pid;
}

int wmain(int argc, wchar_t **argv) {
    if (argc != 3) return 2;
    DWORD pid = find_server(argv[1]), written;
    if (!pid) return 3;
    FreeConsole();
    /* A server that has just started may not have its console yet. */
    for (int tries = 0; !AttachConsole(pid); tries++) {
        if (tries == 30) return 4;
        Sleep(100);
    }
    HANDLE input = CreateFileW(L"CONIN$", GENERIC_READ | GENERIC_WRITE,
                               FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL);
    if (input == INVALID_HANDLE_VALUE) return 5;
    for (const wchar_t *p = argv[2];; p++) {
        INPUT_RECORD keys[2] = {{0}};
        for (int i = 0; i < 2; i++) {
            keys[i].EventType = KEY_EVENT;
            keys[i].Event.KeyEvent.bKeyDown = !i;
            keys[i].Event.KeyEvent.wRepeatCount = 1;
            keys[i].Event.KeyEvent.wVirtualKeyCode = *p ? 0 : VK_RETURN;
            keys[i].Event.KeyEvent.uChar.UnicodeChar = *p ? *p : L'\r';
        }
        if (!WriteConsoleInputW(input, keys, 2, &written) || written != 2) return 6;
        if (!*p) return 0;
    }
}
