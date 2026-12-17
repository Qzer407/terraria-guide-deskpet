# -*- coding: utf-8 -*-
"""接管模式用的全局输入旁听（Windows 低层键盘 / 鼠标钩子）。

**只在「接管操控」打开时安装**。老板键走系统 RegisterHotKey（boss_hotkey.py），
不再常驻全局钩子。安装后不拦截、不吞掉任何事件 —— 按键和点击照常传给原来的
程序，这里只是多听一份，转给桌宠做移动 / 跳跃 / 射箭。
所以就算忘了关接管，也不会影响别处正常打字或点鼠标。

回调里只记标志位，重活一律丢给 tkinter 主循环，避免让系统卡在钩子里。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14

WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_LBUTTONDOWN = 0x0201

VK_LEFT = 0x25
VK_RIGHT = 0x27
VK_SPACE = 0x20
VK_A = 0x41
VK_D = 0x44
VK_S = 0x53

LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, ctypes.c_size_t, ctypes.c_void_p)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class InputHook:
    """装/卸一对低层钩子。on_key(msg, vk)，on_click(x, y)。"""

    def __init__(self, on_key=None, on_click=None):
        self._on_key = on_key or (lambda msg, vk: None)
        self._on_click = on_click or (lambda x, y: None)
        self._kb = None
        self._ms = None
        self._kb_proc = None      # 必须留引用，否则回调会被回收
        self._ms_proc = None

        self.user32 = ctypes.windll.user32
        self.kernel32 = ctypes.windll.kernel32

        self.user32.SetWindowsHookExW.restype = ctypes.c_void_p
        self.user32.SetWindowsHookExW.argtypes = [
            ctypes.c_int, HOOKPROC, ctypes.c_void_p, wintypes.DWORD]
        self.user32.CallNextHookEx.restype = LRESULT
        self.user32.CallNextHookEx.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_void_p]
        self.user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
        self.kernel32.GetModuleHandleW.restype = ctypes.c_void_p

    @property
    def installed(self) -> bool:
        return self._kb is not None

    # ------------------------------------------------------------------ #
    def install(self) -> bool:
        if self._kb is not None:
            return True

        def kb_proc(nCode, wParam, lParam):
            try:
                if nCode >= 0:
                    kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    self._on_key(int(wParam), int(kb.vkCode))
            except Exception:
                pass
            return self.user32.CallNextHookEx(None, nCode, wParam, lParam)

        def ms_proc(nCode, wParam, lParam):
            try:
                if nCode >= 0 and int(wParam) == WM_LBUTTONDOWN:
                    ms = ctypes.cast(lParam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                    self._on_click(int(ms.pt.x), int(ms.pt.y))
            except Exception:
                pass
            return self.user32.CallNextHookEx(None, nCode, wParam, lParam)

        self._kb_proc = HOOKPROC(kb_proc)
        self._ms_proc = HOOKPROC(ms_proc)
        hmod = self.kernel32.GetModuleHandleW(None)

        self._kb = self.user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb_proc, hmod, 0)
        self._ms = self.user32.SetWindowsHookExW(WH_MOUSE_LL, self._ms_proc, hmod, 0)

        if not self._kb or not self._ms:
            self.uninstall()
            return False
        return True

    def uninstall(self):
        for handle in (self._kb, self._ms):
            if handle:
                try:
                    self.user32.UnhookWindowsHookEx(handle)
                except Exception:
                    pass
        self._kb = None
        self._ms = None
        self._kb_proc = None
        self._ms_proc = None
