#define UNICODE
#define _UNICODE
#include <windows.h>
#include <string.h>

static void dirname_of(wchar_t *path) {
    wchar_t *slash = wcsrchr(path, L'\\');
    if (slash) {
        *slash = L'\0';
    }
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE prev, PWSTR cmd, int show) {
    (void)instance;
    (void)prev;
    (void)cmd;
    (void)show;

    wchar_t exe[MAX_PATH];
    wchar_t root[MAX_PATH];
    wchar_t pythonw[MAX_PATH];
    wchar_t script[MAX_PATH];
    wchar_t ffmpeg[MAX_PATH];
    wchar_t path[32768];
    wchar_t command[MAX_PATH * 2];

    GetModuleFileNameW(NULL, exe, MAX_PATH);
    wcsncpy(root, exe, MAX_PATH);
    dirname_of(root);

    wsprintfW(pythonw, L"%s\\python\\pythonw.exe", root);
    wsprintfW(script, L"%s\\app\\desktop_main.py", root);
    wsprintfW(ffmpeg, L"%s\\ffmpeg", root);

    SetEnvironmentVariableW(L"FIC_NARRATOR_HOME", root);
    SetEnvironmentVariableW(L"FIC_NARRATOR_EXE", exe);
    SetEnvironmentVariableW(L"FIC_NARRATOR_TTS", L"indextts");
    SetEnvironmentVariableW(L"FIC_NARRATOR_OPEN_BROWSER", L"0");

    GetEnvironmentVariableW(L"PATH", path, 32768);
    wchar_t merged[32768];
    wsprintfW(merged, L"%s\\python;%s;%s", root, ffmpeg, path);
    SetEnvironmentVariableW(L"PATH", merged);

    wsprintfW(command, L"\"%s\" \"%s\"", pythonw, script);

    STARTUPINFOW startup;
    PROCESS_INFORMATION process;
    ZeroMemory(&startup, sizeof(startup));
    ZeroMemory(&process, sizeof(process));
    startup.cb = sizeof(startup);

    if (!CreateProcessW(pythonw, command, NULL, NULL, FALSE, 0, NULL, root, &startup, &process)) {
        MessageBoxW(NULL, L"Fic Narrator could not start its bundled Python runtime. Reinstall Fic Narrator.", L"Fic Narrator", MB_ICONERROR);
        return 1;
    }
    CloseHandle(process.hThread);
    WaitForSingleObject(process.hProcess, INFINITE);
    CloseHandle(process.hProcess);
    return 0;
}
