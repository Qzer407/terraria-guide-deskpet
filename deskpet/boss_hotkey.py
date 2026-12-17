# -*- coding: utf-8 -*-
"""老板键监听：Win32 RegisterHotKey + 独立消息窗口线程。

旧实现靠常驻的 WH_KEYBOARD_LL 全局键盘钩子听老板键，既会一直旁听系统所有
按键，也会被键盘自动连发重复触发。这里改用系统热键注册：

* 只注册用户配置的那一组组合键，Windows 命中时发 WM_HOTKEY；
* `MOD_NOREPEAT` 让长按不连发；
* 消息循环在后台线程的 message-only window 上，不碰 Tk（避免重入）；
* 回调只置一个布尔标志，真正显隐仍在主循环里做。
"""
from __future__ import annotations

import ctypes
import threading
import ctypes.wintypes as wintypes

import deskpet.hotkey as hotkey

WM_HOTKEY = 0x0312
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000

HWND_MESSAGE = ctypes.c_void_p(-3)
_HOTKEY_ID = 0x4B50  # 'KP'

_LRESULT = ctypes.c_ssize_t
_WNDPROC = ctypes.WINFUNCTYPE(_LRESULT, wintypes.HWND, wintypes.UINT,
                              wintypes.WPARAM, wintypes.LPARAM)


class _WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", _WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HANDLE),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HANDLE),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HANDLE),
    ]


def _load_user32():
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.RegisterClassExW.argtypes = [ctypes.POINTER(_WNDCLASSEXW)]
    u.RegisterClassExW.restype = wintypes.ATOM
    u.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
    u.UnregisterClassW.restype = wintypes.BOOL
    u.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
    u.CreateWindowExW.restype = wintypes.HWND
    u.DestroyWindow.argtypes = [wintypes.HWND]
    u.DestroyWindow.restype = wintypes.BOOL
    u.PostQuitMessage.argtypes = [ctypes.c_int]
    u.PostQuitMessage.restype = None
    u.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int,
                                 wintypes.UINT, wintypes.UINT]
    u.RegisterHotKey.restype = wintypes.BOOL
    u.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    u.UnregisterHotKey.restype = wintypes.BOOL
    u.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                              wintypes.UINT, wintypes.UINT]
    u.GetMessageW.restype = ctypes.c_int
    u.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    u.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    u.DispatchMessageW.restype = _LRESULT
    u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                               wintypes.WPARAM, wintypes.LPARAM]
    u.PostMessageW.restype = wintypes.BOOL
    u.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT,
                                 wintypes.WPARAM, wintypes.LPARAM]
    u.DefWindowProcW.restype = _LRESULT
    return u


_U32 = _load_user32()
_CLASS_SEQ = 0


def _register_flags(cfg: dict) -> int:
    flags = MOD_NOREPEAT
    if cfg.get("ctrl"):
        flags |= MOD_CONTROL
    if cfg.get("alt"):
        flags |= MOD_ALT
    if cfg.get("shift"):
        flags |= MOD_SHIFT
    return flags


class BossHotkeyListener:
    """注册一组全局老板键；命中时调用 `on_hotkey()`（在监听线程里）。"""

    def __init__(self, on_hotkey=None):
        self._on_hotkey = on_hotkey or (lambda: None)
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._hwnd = None
        self._ready = threading.Event()
        self._active = False
        self._config = None

    @property
    def active(self) -> bool:
        return self._active and self._thread is not None and self._thread.is_alive()

    # ---------------- 启停 ---------------- #
    def start(self, cfg: dict) -> bool:
        cfg = hotkey.normalize(cfg)
        self.stop()
        self._config = dict(cfg)
        self._ready.clear()
        self._active = False
        self._thread = threading.Thread(
            target=self._run, args=(dict(cfg),),
            name="DeskPetBossHotkey", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout=2.0):
            return False
        return self.active

    def update(self, cfg: dict) -> bool:
        return self.start(cfg)

    def stop(self) -> None:
        t = self._thread
        self._thread = None
        hwnd = self._hwnd
        self._hwnd = None
        self._active = False
        if t is not None and t.is_alive():
            try:
                if hwnd:
                    self._post_close(hwnd)
                else:
                    t.join(timeout=0.2)
                t.join(timeout=1.0)
            except Exception:
                pass

    # ---------------- 线程与窗口过程 ---------------- #
    def _post_close(self, hwnd):
        try:
            _U32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        except Exception:
            pass

    def _run(self, cfg: dict) -> None:
        global _CLASS_SEQ
        u = _U32
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetModuleHandleW.restype = wintypes.HMODULE
        hinst = k32.GetModuleHandleW(None)
        _CLASS_SEQ += 1
        class_name = "DeskPetBossHotkey_%d_%d" % (id(self), _CLASS_SEQ)
        wndproc_ref = _WNDPROC(self._wndproc)
        self._wndproc_ref = wndproc_ref
        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = class_name
        atom = u.RegisterClassExW(ctypes.byref(wc))
        if not atom:
            self._ready.set()
            return
        hwnd = u.CreateWindowExW(0, class_name, "DeskPetBossHotkey", 0,
                                 0, 0, 0, 0, HWND_MESSAGE, None, hinst, None)
        if not hwnd:
            try:
                u.UnregisterClassW(class_name, hinst)
            except Exception:
                pass
            self._ready.set()
            return
        self._hwnd = hwnd
        ok = bool(u.RegisterHotKey(hwnd, _HOTKEY_ID,
                                   _register_flags(cfg), int(cfg["vk"])))
        self._active = ok
        self._ready.set()
        msg = wintypes.MSG()
        try:
            while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                u.TranslateMessage(ctypes.byref(msg))
                u.DispatchMessageW(ctypes.byref(msg))
        finally:
            self._active = False
            try:
                u.UnregisterHotKey(hwnd, _HOTKEY_ID)
            except Exception:
                pass
            try:
                u.DestroyWindow(hwnd)
            except Exception:
                pass
            try:
                u.UnregisterClassW(class_name, hinst)
            except Exception:
                pass
            if self._hwnd == hwnd:
                self._hwnd = None

    def _wndproc(self, hwnd, msg, wparam, lparam):
        u = _U32
        if msg == WM_HOTKEY and int(wparam) == _HOTKEY_ID:
            try:
                self._on_hotkey()
            except Exception:
                pass
            return 0
        if msg == WM_CLOSE:
            u.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            u.PostQuitMessage(0)
            return 0
        return u.DefWindowProcW(hwnd, msg, wparam, lparam)