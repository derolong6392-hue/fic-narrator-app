from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path


def main() -> None:
    parent_pid = int(sys.argv[1])
    installer = sys.argv[2]
    exe = sys.argv[3]
    deadline = time.time() + 20
    while time.time() < deadline:
        if not _pid_running(parent_pid):
            break
        time.sleep(0.3)
    _close_running_app(Path(exe).resolve().parent)
    _run_installer(installer)
    if os.path.exists(exe):
        subprocess.Popen([exe], close_fds=True)


def _run_installer(installer: str) -> None:
    if os.name != "nt":
        subprocess.run([installer, "/S"], check=False)
        return
    import ctypes

    # The 1.1.3 installer is elevated so it can add the firewall rules during a silent update.
    result = ctypes.windll.shell32.ShellExecuteW(None, "runas", installer, "/S", None, 1)
    if result <= 32:
        subprocess.run([installer, "/S"], check=False)


def _close_running_app(install_dir: Path) -> None:
    if os.name != "nt":
        return
    subprocess.run(["taskkill", "/IM", "FicNarrator.exe", "/T"], capture_output=True, check=False)
    time.sleep(0.8)
    subprocess.run(["taskkill", "/IM", "FicNarrator.exe", "/T", "/F"], capture_output=True, check=False)
    script = (
        "Get-CimInstance Win32_Process | "
        "Where-Object { $_.ExecutablePath -and $_.ExecutablePath -like '*\\Programs\\FicNarrator\\*' } | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True,
        check=False,
    )
    # Also stop a bundled interpreter whose path is this install, even if the folder name differs.
    root = str(install_dir).replace("'", "''")
    script = (
        "Get-CimInstance Win32_Process | "
        f"Where-Object {{ $_.ExecutablePath -and $_.ExecutablePath.StartsWith('{root}') }} | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True,
        check=False,
    )
    time.sleep(1.0)


def _pid_running(pid: int) -> bool:
    if os.name == "nt":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


if __name__ == "__main__":
    main()
