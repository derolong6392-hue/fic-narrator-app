from __future__ import annotations

import ctypes
import json
import threading
import urllib.request
from ctypes import WINFUNCTYPE, byref, c_void_p, windll, wintypes

user32 = windll.user32
kernel32 = windll.kernel32
gdi32 = windll.gdi32

WM_DESTROY = 0x0002
WM_COMMAND = 0x0111
WM_TIMER = 0x0113
WM_SETFONT = 0x0030
WS_OVERLAPPEDWINDOW = 0x00CF0000
WS_VISIBLE = 0x10000000
WS_CHILD = 0x40000000
BS_PUSHBUTTON = 0x00000000
SS_LEFT = 0x00000000
SW_SHOW = 5
COLOR_WINDOW = 5
IDC_ARROW = 32512

WNDPROC = WINFUNCTYPE(c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
LRESULT = c_void_p

class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt_x", wintypes.LONG),
        ("pt_y", wintypes.LONG),
    ]


user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.CreateWindowExW.restype = wintypes.HWND
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.SetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


def _api(base: str, path: str, method: str = "GET") -> dict:
    request = urllib.request.Request(base + path, method=method)
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def show_setup_window(base_url: str) -> None:
    """Native first-run window used when WebView2 is unavailable."""
    state = {"started": False}

    def refresh(hwnd_message, hwnd_error, hwnd_progress) -> None:
        try:
            if not state["started"]:
                _api(base_url, "/api/setup/start", "POST")
                state["started"] = True
            setup = _api(base_url, "/api/setup")
        except Exception as exc:
            user32.SetWindowTextW(hwnd_error, f"Could not read setup status: {exc}")
            return
        error = setup.get("error") or ""
        user32.SetWindowTextW(hwnd_message, error or setup.get("message") or "Setting up Fic Narrator…")
        user32.SendMessageW(hwnd_progress, 0x0402, int(float(setup.get("progress") or 0) * 100), 0)
        user32.SetWindowTextW(hwnd_error, "")
        if setup.get("status") == "ready":
            user32.SetWindowTextW(hwnd_message, "Setup finished. Fic Narrator is ready.")

    class INITCOMMONCONTROLSEX(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("dwICC", wintypes.DWORD)]

    controls = INITCOMMONCONTROLSEX(8, 0x00004000 | 0x00000020)
    windll.comctl32.InitCommonControlsEx(byref(controls))

    # A compact Win32 window is enough to show first-run progress and errors.
    class_name = "FicNarratorSetupWindow"
    handles: dict[str, int] = {}

    @WNDPROC
    def wndproc(hwnd, msg, wparam, lparam):
        if msg == WM_TIMER:
            refresh(handles["message"], handles["error"], handles["progress"])
            return 0
        if msg == WM_COMMAND and (wparam & 0xFFFF) == 1001:
            state["started"] = False
            refresh(handles["message"], handles["error"], handles["progress"])
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    wndclass = WNDCLASSW()
    wndclass.style = 0
    wndclass.lpfnWndProc = wndproc
    wndclass.cbClsExtra = 0
    wndclass.cbWndExtra = 0
    wndclass.hInstance = kernel32.GetModuleHandleW(None)
    wndclass.hIcon = None
    wndclass.hCursor = user32.LoadCursorW(None, IDC_ARROW)
    wndclass.hbrBackground = COLOR_WINDOW + 1
    wndclass.lpszMenuName = None
    wndclass.lpszClassName = class_name
    user32.RegisterClassW(byref(wndclass))

    hwnd = user32.CreateWindowExW(
        0,
        class_name,
        "Fic Narrator",
        WS_OVERLAPPEDWINDOW | WS_VISIBLE,
        120,
        120,
        680,
        320,
        None,
        None,
        wndclass.hInstance,
        None,
    )
    font = gdi32.GetStockObject(17)
    handles["title"] = user32.CreateWindowExW(
        0, "STATIC", "Setting up Fic Narrator", WS_CHILD | WS_VISIBLE | SS_LEFT,
        24, 20, 620, 28, hwnd, None, wndclass.hInstance, None,
    )
    handles["message"] = user32.CreateWindowExW(
        0, "STATIC", "Checking this PC…", WS_CHILD | WS_VISIBLE | SS_LEFT,
        24, 64, 620, 60, hwnd, None, wndclass.hInstance, None,
    )
    handles["progress"] = user32.CreateWindowExW(
        0, "msctls_progress32", "", WS_CHILD | WS_VISIBLE,
        24, 140, 620, 22, hwnd, None, wndclass.hInstance, None,
    )
    handles["error"] = user32.CreateWindowExW(
        0, "STATIC", "", WS_CHILD | WS_VISIBLE | SS_LEFT,
        24, 176, 620, 48, hwnd, None, wndclass.hInstance, None,
    )
    handles["retry"] = user32.CreateWindowExW(
        0, "BUTTON", "Try again", WS_CHILD | WS_VISIBLE | BS_PUSHBUTTON,
        24, 232, 120, 32, hwnd, 1001, wndclass.hInstance, None,
    )
    for key in ("title", "message", "error", "retry"):
        user32.SendMessageW(handles[key], WM_SETFONT, font, 1)

    user32.ShowWindow(hwnd, SW_SHOW)
    user32.SetTimer(hwnd, 1, 500, None)
    refresh(handles["message"], handles["error"], handles["progress"])

    msg = MSG()
    while user32.GetMessageW(byref(msg), None, 0, 0) != 0:
        user32.TranslateMessage(byref(msg))
        user32.DispatchMessageW(byref(msg))


def show_setup_window_async(base_url: str) -> threading.Thread:
    thread = threading.Thread(target=show_setup_window, args=(base_url,), daemon=False)
    thread.start()
    return thread
