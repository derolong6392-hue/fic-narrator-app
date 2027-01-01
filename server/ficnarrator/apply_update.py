from __future__ import annotations

import os
import subprocess
import sys
import time


def main() -> None:
    parent_pid = int(sys.argv[1])
    installer = sys.argv[2]
    exe = sys.argv[3]
    deadline = time.time() + 30
    while time.time() < deadline:
        if not _pid_running(parent_pid):
            break
        time.sleep(0.3)
    subprocess.run([installer, "/S"], check=False)
    if os.path.exists(exe):
        subprocess.Popen([exe], close_fds=True)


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
