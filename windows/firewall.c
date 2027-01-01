#define UNICODE
#define _UNICODE
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int run_netsh(const wchar_t *args) {
    wchar_t command[1024];
    STARTUPINFOW startup;
    PROCESS_INFORMATION process;
    DWORD code = 1;
    _snwprintf(command, 1024, L"netsh.exe %s", args);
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
}

int wmain(int argc, wchar_t **argv) {
    int port = 8787;
    const wchar_t *profiles = L"private,public";
    wchar_t tcp[512];
    wchar_t udp[512];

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

    delete_rules();
    _snwprintf(
        tcp,
        512,
        L"advfirewall firewall add rule name=\"Fic Narrator\" dir=in action=allow protocol=TCP localport=%d profile=%s",
        port,
        profiles
    );
    _snwprintf(
        udp,
        512,
        L"advfirewall firewall add rule name=\"Fic Narrator Discovery\" dir=in action=allow protocol=UDP localport=8788 profile=%s",
        profiles
    );
    if (run_netsh(tcp) != 0 || run_netsh(udp) != 0) {
        return 1;
    }
    return 0;
}
