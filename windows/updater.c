#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <tlhelp32.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

static wchar_t g_log_path[MAX_PATH];
static wchar_t g_status[256] = L"Updating...";
static HWND g_window = NULL;
static HWND g_label = NULL;

static void log_line(const wchar_t *text) {
    if (!g_log_path[0]) {
        return;
    }
    HANDLE file = CreateFileW(g_log_path, FILE_APPEND_DATA, FILE_SHARE_READ, NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) {
        return;
    }
    SYSTEMTIME now;
    GetLocalTime(&now);
    wchar_t line[1400];
    int chars = _snwprintf(
        line,
        1400,
        L"%04d-%02d-%02d %02d:%02d:%02d %s\r\n",
        now.wYear,
        now.wMonth,
        now.wDay,
        now.wHour,
        now.wMinute,
        now.wSecond,
        text
    );
    if (chars > 0) {
        char utf8[4200];
        int bytes = WideCharToMultiByte(CP_UTF8, 0, line, chars, utf8, sizeof(utf8), NULL, NULL);
        if (bytes > 0) {
            DWORD written = 0;
            WriteFile(file, utf8, (DWORD)bytes, &written, NULL);
        }
    }
    CloseHandle(file);
}

static void set_status(const wchar_t *text) {
    wcsncpy(g_status, text, 255);
    g_status[255] = L'\0';
    if (g_label) {
        SetWindowTextW(g_label, g_status);
    }
    log_line(text);
    if (g_window) {
        UpdateWindow(g_window);
    }
}

static void pump(void) {
    MSG message;
    while (PeekMessageW(&message, NULL, 0, 0, PM_REMOVE)) {
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
}

static LRESULT CALLBACK window_proc(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    switch (message) {
        case WM_CLOSE:
            return 0;
        case WM_DESTROY:
            return 0;
        default:
            return DefWindowProcW(window, message, wparam, lparam);
    }
}

static void show_window(void) {
    WNDCLASSW cls;
    ZeroMemory(&cls, sizeof(cls));
    cls.lpfnWndProc = window_proc;
    cls.hInstance = GetModuleHandleW(NULL);
    cls.lpszClassName = L"FicNarratorUpdate";
    cls.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1);
    cls.hCursor = LoadCursor(NULL, IDC_ARROW);
    RegisterClassW(&cls);
    g_window = CreateWindowExW(
        WS_EX_TOPMOST,
        L"FicNarratorUpdate",
        L"Updating Fic Narrator",
        WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_VISIBLE,
        CW_USEDEFAULT,
        CW_USEDEFAULT,
        420,
        140,
        NULL,
        NULL,
        cls.hInstance,
        NULL
    );
    g_label = CreateWindowW(
        L"STATIC",
        g_status,
        WS_CHILD | WS_VISIBLE,
        20,
        36,
        370,
        40,
        g_window,
        NULL,
        cls.hInstance,
        NULL
    );
    ShowWindow(g_window, SW_SHOW);
    UpdateWindow(g_window);
    pump();
}

static int pid_running(DWORD pid) {
    HANDLE process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!process) {
        return 0;
    }
    DWORD code = 0;
    int running = GetExitCodeProcess(process, &code) && code == STILL_ACTIVE;
    CloseHandle(process);
    return running;
}

static void dirname_of(wchar_t *path) {
    wchar_t *slash = wcsrchr(path, L'\\');
    if (slash) {
        *slash = L'\0';
    }
}

static int starts_with_dir(const wchar_t *path, const wchar_t *dir) {
    size_t length = wcslen(dir);
    if (_wcsnicmp(path, dir, length) != 0) {
        return 0;
    }
    return path[length] == L'\\' || path[length] == L'\0';
}

static void close_install_processes(const wchar_t *install_dir) {
    DWORD self = GetCurrentProcessId();
    HANDLE snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snapshot == INVALID_HANDLE_VALUE) {
        log_line(L"Could not list processes.");
        return;
    }
    PROCESSENTRY32W entry;
    entry.dwSize = sizeof(entry);
    if (Process32FirstW(snapshot, &entry)) {
        do {
            if (entry.th32ProcessID == self || entry.th32ProcessID == 0) {
                continue;
            }
            HANDLE process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_TERMINATE, FALSE, entry.th32ProcessID);
            if (!process) {
                continue;
            }
            wchar_t path[MAX_PATH];
            DWORD size = MAX_PATH;
            if (QueryFullProcessImageNameW(process, 0, path, &size) && starts_with_dir(path, install_dir)) {
                wchar_t line[512];
                _snwprintf(line, 512, L"Closing %s", path);
                log_line(line);
                TerminateProcess(process, 1);
            }
            CloseHandle(process);
        } while (Process32NextW(snapshot, &entry));
    }
    CloseHandle(snapshot);
}

static void unblock_file(const wchar_t *path) {
    wchar_t zone[MAX_PATH + 32];
    _snwprintf(zone, MAX_PATH + 32, L"%s:Zone.Identifier", path);
    if (DeleteFileW(zone)) {
        log_line(L"Removed the downloaded-file block.");
    }
}

static int wait_for_process(HANDLE process, DWORD timeout_ms) {
    DWORD start = GetTickCount();
    while (GetTickCount() - start < timeout_ms) {
        DWORD wait = WaitForSingleObject(process, 200);
        pump();
        if (wait == WAIT_OBJECT_0) {
            return 1;
        }
    }
    return 0;
}

static int run_installer(const wchar_t *installer, DWORD *exit_code) {
    SHELLEXECUTEINFOW info;
    ZeroMemory(&info, sizeof(info));
    info.cbSize = sizeof(info);
    info.fMask = SEE_MASK_NOCLOSEPROCESS;
    info.lpVerb = L"runas";
    info.lpFile = installer;
    info.lpParameters = L"/S";
    info.nShow = SW_HIDE;
    log_line(L"Requesting permission to run the installer.");
    if (ShellExecuteExW(&info) && info.hProcess) {
        log_line(L"Installer started with elevation.");
        if (!wait_for_process(info.hProcess, 15 * 60 * 1000)) {
            log_line(L"Installer did not finish in time.");
            CloseHandle(info.hProcess);
            return 0;
        }
        GetExitCodeProcess(info.hProcess, exit_code);
        CloseHandle(info.hProcess);
        return 1;
    }
    DWORD error = GetLastError();
    wchar_t line[128];
    _snwprintf(line, 128, L"Elevated installer start failed (%lu).", error);
    log_line(line);
    if (error == ERROR_CANCELLED) {
        return 0;
    }

    wchar_t command[MAX_PATH + 16];
    _snwprintf(command, MAX_PATH + 16, L"\"%s\" /S", installer);
    STARTUPINFOW startup;
    PROCESS_INFORMATION process;
    ZeroMemory(&startup, sizeof(startup));
    ZeroMemory(&process, sizeof(process));
    startup.cb = sizeof(startup);
    log_line(L"Starting the installer without a second prompt.");
    if (!CreateProcessW(NULL, command, NULL, NULL, FALSE, 0, NULL, NULL, &startup, &process)) {
        _snwprintf(line, 128, L"Installer start failed (%lu).", GetLastError());
        log_line(line);
        return 0;
    }
    CloseHandle(process.hThread);
    int finished = wait_for_process(process.hProcess, 15 * 60 * 1000);
    GetExitCodeProcess(process.hProcess, exit_code);
    CloseHandle(process.hProcess);
    return finished;
}

static void write_result(const wchar_t *path, int ok, const wchar_t *message, const wchar_t *url) {
    HANDLE file = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) {
        log_line(L"Could not write the update result.");
        return;
    }
    char message_utf8[1024];
    char url_utf8[1024];
    WideCharToMultiByte(CP_UTF8, 0, message, -1, message_utf8, sizeof(message_utf8), NULL, NULL);
    WideCharToMultiByte(CP_UTF8, 0, url, -1, url_utf8, sizeof(url_utf8), NULL, NULL);
    char body[2400];
    int length = snprintf(
        body,
        sizeof(body),
        "{\"ok\":%s,\"message\":\"%s\",\"url\":\"%s\"}\n",
        ok ? "true" : "false",
        message_utf8,
        url_utf8
    );
    DWORD written = 0;
    if (length > 0) {
        WriteFile(file, body, (DWORD)length, &written, NULL);
    }
    CloseHandle(file);
}

static void relaunch(const wchar_t *exe) {
    if (GetFileAttributesW(exe) == INVALID_FILE_ATTRIBUTES) {
        log_line(L"Fic Narrator is missing, so it was not restarted.");
        return;
    }
    wchar_t command[MAX_PATH + 4];
    _snwprintf(command, MAX_PATH + 4, L"\"%s\"", exe);
    wchar_t folder[MAX_PATH];
    wcsncpy(folder, exe, MAX_PATH);
    folder[MAX_PATH - 1] = L'\0';
    dirname_of(folder);
    STARTUPINFOW startup;
    PROCESS_INFORMATION process;
    ZeroMemory(&startup, sizeof(startup));
    ZeroMemory(&process, sizeof(process));
    startup.cb = sizeof(startup);
    if (CreateProcessW(exe, command, NULL, NULL, FALSE, 0, NULL, folder, &startup, &process)) {
        log_line(L"Restarted Fic Narrator.");
        CloseHandle(process.hThread);
        CloseHandle(process.hProcess);
    } else {
        wchar_t line[128];
        _snwprintf(line, 128, L"Restart failed (%lu).", GetLastError());
        log_line(line);
    }
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR cmd, int show) {
    (void)instance;
    (void)previous;
    (void)cmd;
    (void)show;

    int argc = 0;
    wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv || argc < 6) {
        return 2;
    }
    DWORD parent_pid = (DWORD)_wtoi(argv[1]);
    const wchar_t *installer = argv[2];
    const wchar_t *exe = argv[3];
    wcsncpy(g_log_path, argv[4], MAX_PATH - 1);
    const wchar_t *result_path = argv[5];
    const wchar_t *url = argc > 6 ? argv[6] : L"";

    log_line(L"Updater started.");
    show_window();
    set_status(L"Updating...");

    wchar_t install_dir[MAX_PATH];
    wcsncpy(install_dir, exe, MAX_PATH - 1);
    install_dir[MAX_PATH - 1] = L'\0';
    dirname_of(install_dir);

    set_status(L"Waiting for Fic Narrator to close...");
    DWORD start = GetTickCount();
    while (pid_running(parent_pid) && GetTickCount() - start < 30000) {
        pump();
        Sleep(200);
    }
    if (pid_running(parent_pid)) {
        log_line(L"The app was still running, so the updater closed the install folder processes.");
    }
    close_install_processes(install_dir);
    Sleep(800);

    int ok = 0;
    wchar_t message[512] = L"The update did not finish.";
    if (GetFileAttributesW(installer) == INVALID_FILE_ATTRIBUTES) {
        wcsncpy(message, L"The downloaded installer is missing.", 511);
        log_line(message);
    } else {
        unblock_file(installer);
        set_status(L"Installing the update...");
        DWORD exit_code = 1;
        if (!run_installer(installer, &exit_code)) {
            wcsncpy(message, L"Windows did not finish the installer. Download the installer and run it.", 511);
        } else if (exit_code != 0) {
            _snwprintf(message, 512, L"The installer exited with code %lu.", exit_code);
            log_line(message);
        } else if (GetFileAttributesW(exe) == INVALID_FILE_ATTRIBUTES) {
            wcsncpy(message, L"The installer finished, but Fic Narrator is missing.", 511);
            log_line(message);
        } else {
            ok = 1;
            wcsncpy(message, L"Update installed.", 511);
            log_line(message);
        }
    }

    write_result(result_path, ok, message, url);
    set_status(ok ? L"Starting Fic Narrator..." : L"Update failed. Starting Fic Narrator...");
    relaunch(exe);
    log_line(ok ? L"Updater finished." : L"Updater finished with a failure.");
    if (g_window) {
        DestroyWindow(g_window);
    }
    LocalFree(argv);
    return ok ? 0 : 1;
}
