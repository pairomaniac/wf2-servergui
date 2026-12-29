/* console.exe FOLDER TEXT [TEXT...]
 *
 * Types each TEXT and Enter into the console of the running Wreckfest2.exe that is in FOLDER.
 * The game client has the same file name, and there can be several servers, so the folder must match. If the console is hidden, it is
 * emptied first, and what the server answers is printed as UTF-8.
 * Exit codes: 0 sent, 1 sent but the console is visible, so its text was left alone, 2 usage,
 * 3 no such server, 4 no console, 5 console not opened, 6 not written.
 *
 * console.exe --start PROGRAM [ARGUMENTS]
 *
 * Runs PROGRAM with its console hidden and returns its exit code, or 90 if it does not start.
 */
#define _WIN32_WINNT 0x0600
#include <windows.h>
#include <tlhelp32.h>

#define WIDTH 250
#define HEIGHT 2000
#define STEP 50     /* ms between looks at the console */
#define QUIET 6     /* steps without a change that mean the answer is complete */
#define LIMIT 60    /* steps at most */

/* The number that the file system gave the folder: a path can lead to it in several ways. */
static BOOL folder_id(const wchar_t *path, ULONGLONG *id) {
    BY_HANDLE_FILE_INFORMATION info;
    HANDLE folder = CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL,
                                OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, NULL);
    if (folder == INVALID_HANDLE_VALUE) return FALSE;
    BOOL ok = GetFileInformationByHandle(folder, &info);
    CloseHandle(folder);
    if (ok) *id = (ULONGLONG)info.nFileIndexHigh << 32 | info.nFileIndexLow;
    return ok;
}

/* Under Proton the same folder can be on two drives. The names decide if a folder cannot be opened. */
static BOOL same_folder(const wchar_t *one, const wchar_t *two) {
    ULONGLONG first, second;
    const wchar_t *name = wcsrchr(one, L'\\'), *other = wcsrchr(two, L'\\');
    if (_wcsicmp(name ? name + 1 : one, other ? other + 1 : two)) return FALSE;
    return !folder_id(one, &first) || !folder_id(two, &second) || first == second;
}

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
            match = same_folder(path, folder);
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

/* The command line after this program's name and --start, quotes and all. */
static wchar_t *after_start(void) {
    wchar_t *text = GetCommandLineW();
    for (int skip = 0; skip < 2; skip++) {
        for (BOOL quoted = FALSE; *text && (quoted || *text != L' '); text++)
            if (*text == L'"') quoted = !quoted;
        while (*text == L' ') text++;
    }
    return text;
}

static int start(void) {
    STARTUPINFOW hidden = { .cb = sizeof hidden, .dwFlags = STARTF_USESHOWWINDOW, .wShowWindow = SW_HIDE };
    PROCESS_INFORMATION process;
    DWORD code = 90;
    if (!CreateProcessW(NULL, after_start(), NULL, NULL, FALSE, 0, NULL, NULL, &hidden, &process)) return 90;
    WaitForSingleObject(process.hProcess, INFINITE);
    GetExitCodeProcess(process.hProcess, &code);
    return code;
}

static HANDLE open_console(const wchar_t *name) {
    return CreateFileW(name, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL,
                       OPEN_EXISTING, 0, NULL);
}

static BOOL type(HANDLE input, const wchar_t *text) {
    DWORD written;
    for (const wchar_t *p = text;; p++) {
        INPUT_RECORD keys[2] = {{0}};
        for (int i = 0; i < 2; i++) {
            keys[i].EventType = KEY_EVENT;
            keys[i].Event.KeyEvent.bKeyDown = !i;
            keys[i].Event.KeyEvent.wRepeatCount = 1;
            keys[i].Event.KeyEvent.wVirtualKeyCode = *p ? 0 : VK_RETURN;
            keys[i].Event.KeyEvent.uChar.UnicodeChar = *p ? *p : L'\r';
        }
        if (!WriteConsoleInputW(input, keys, 2, &written) || written != 2) return FALSE;
        if (!*p) return TRUE;
    }
}

static void empty(HANDLE screen) {
    COORD size = { WIDTH, HEIGHT }, home = { 0, 0 };
    CONSOLE_SCREEN_BUFFER_INFO info;
    DWORD done;
    if (!GetConsoleScreenBufferInfo(screen, &info)) return;
    if (info.dwSize.X < WIDTH || info.dwSize.Y < HEIGHT) {
        SetConsoleScreenBufferSize(screen, size);
        Sleep(200);     /* what the server was writing meanwhile is broken in two */
        if (!GetConsoleScreenBufferInfo(screen, &info)) return;
    }
    FillConsoleOutputCharacterW(screen, L' ', info.dwSize.X * info.dwSize.Y, home, &done);
    SetConsoleCursorPosition(screen, home);
}

static void print_answer(HANDLE screen, HANDLE out) {
    static wchar_t row[WIDTH];
    static char text[WIDTH * 4 + 1];
    CONSOLE_SCREEN_BUFFER_INFO info;
    COORD last = { 0, 0 };
    DWORD count;
    for (int step = 0, quiet = 0; step < LIMIT && quiet < QUIET; step++) {
        Sleep(STEP);
        if (!GetConsoleScreenBufferInfo(screen, &info)) return;
        BOOL same = info.dwCursorPosition.X == last.X && info.dwCursorPosition.Y == last.Y;
        quiet = same && last.Y > 0 ? quiet + 1 : 0;
        last = info.dwCursorPosition;
    }
    for (COORD at = { 0, 0 }; at.Y <= last.Y; at.Y++) {
        DWORD width = info.dwSize.X < WIDTH ? info.dwSize.X : WIDTH;
        if (!ReadConsoleOutputCharacterW(screen, row, width, at, &count)) return;
        while (count && row[count - 1] == L' ') count--;
        int size = WideCharToMultiByte(CP_UTF8, 0, row, count, text, sizeof text - 1, NULL, NULL);
        text[size++] = '\n';
        WriteFile(out, text, size, &count, NULL);
    }
}

int wmain(int argc, wchar_t **argv) {
    if (argc > 2 && !wcscmp(argv[1], L"--start")) return start();
    if (argc < 3) return 2;
    DWORD pid = find_server(argv[1]);
    if (!pid) return 3;
    HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE);
    FreeConsole();
    /* A server that has just started may not have its console yet. */
    for (int tries = 0; !AttachConsole(pid); tries++) {
        if (tries == 30) return 4;
        Sleep(100);
    }
    HANDLE input = open_console(L"CONIN$"), screen = open_console(L"CONOUT$");
    if (input == INVALID_HANDLE_VALUE || screen == INVALID_HANDLE_VALUE) return 5;
    BOOL visible = IsWindowVisible(GetConsoleWindow());
    if (!visible) empty(screen);
    for (int i = 2; i < argc; i++)
        if (!type(input, argv[i])) return 6;
    if (visible) return 1;
    print_answer(screen, out);
    return 0;
}
