#define UNICODE
#define _UNICODE
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int run_netsh(const wchar_t *args) {
    wchar_t command[2048];
    STARTUPINFOW startup;
    PROCESS_INFORMATION process;
    DWORD code = 1;
    _snwprintf(command, 2048, L"netsh.exe %s", args);
    ZeroMemory(&startup, sizeof(startup));
    ZeroMemory(&process, sizeof(process));
    startup.cb = sizeof(startup);
    if (!CreateProcessW(NULL, command, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, NULL, &startup, &process)) {
        return 1;
    }
    WaitForSingleObject(process.hProcess, 20000);
    GetExitCodeProcess(process.hProcess, &code);
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return (int)code;
}

static void delete_rules(void) {
    run_netsh(L"advfirewall firewall delete rule name=\"Fic Narrator\"");
    run_netsh(L"advfirewall firewall delete rule name=\"Fic Narrator Discovery\"");
    run_netsh(L"advfirewall firewall delete rule name=\"Fic Narrator Python\"");
    run_netsh(L"advfirewall firewall delete rule name=\"Fic Narrator Pythonw\"");
    run_netsh(L"advfirewall firewall delete rule name=\"Fic Narrator App\"");
}

static int add_program_rule(const wchar_t *name, const wchar_t *program) {
    wchar_t args[2048];
    if (!program || !program[0]) {
        return 0;
    }
    if (GetFileAttributesW(program) == INVALID_FILE_ATTRIBUTES) {
        return 0;
    }
    _snwprintf(
        args,
        2048,
        L"advfirewall firewall add rule name=\"%s\" dir=in action=allow program=\"%s\" enable=yes profile=any",
        name,
        program
    );
    return run_netsh(args);
}

int wmain(int argc, wchar_t **argv) {
    int port = 8787;
    const wchar_t *profiles = L"any";
    wchar_t tcp[1024];
    wchar_t udp[1024];
    wchar_t python[MAX_PATH];
    wchar_t pythonw[MAX_PATH];
    wchar_t app[MAX_PATH];
    wchar_t root[MAX_PATH];
    int failed = 0;

    if (argc >= 2 && wcscmp(argv[1], L"remove") == 0) {
        delete_rules();
        return 0;
    }
    if (argc >= 3 && wcscmp(argv[1], L"add") == 0) {
        port = _wtoi(argv[2]);
        if (port <= 0) {
            port = 8787;
        }
        if (argc >= 4 && argv[3][0]) {
            profiles = argv[3];
        }
    }

    GetModuleFileNameW(NULL, root, MAX_PATH);
    {
        wchar_t *slash = wcsrchr(root, L'\\');
        if (slash) {
            *slash = L'\0';
        }
    }
    _snwprintf(python, MAX_PATH, L"%s\\python\\python.exe", root);
    _snwprintf(pythonw, MAX_PATH, L"%s\\python\\pythonw.exe", root);
    _snwprintf(app, MAX_PATH, L"%s\\FicNarrator.exe", root);

    delete_rules();
    _snwprintf(
        tcp,
        1024,
        L"advfirewall firewall add rule name=\"Fic Narrator\" dir=in action=allow protocol=TCP localport=%d profile=%s",
        port,
        profiles
    );
    _snwprintf(
        udp,
        1024,
        L"advfirewall firewall add rule name=\"Fic Narrator Discovery\" dir=in action=allow protocol=UDP localport=8788 profile=%s",
        profiles
    );
    if (run_netsh(tcp) != 0) {
        failed = 1;
    }
    if (run_netsh(udp) != 0) {
        failed = 1;
    }
    if (add_program_rule(L"Fic Narrator Python", python) != 0) {
        failed = 1;
    }
    if (add_program_rule(L"Fic Narrator Pythonw", pythonw) != 0) {
        failed = 1;
    }
    if (add_program_rule(L"Fic Narrator App", app) != 0) {
        failed = 1;
    }
    return failed;
}
