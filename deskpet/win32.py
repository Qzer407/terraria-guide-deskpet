# -*- coding: utf-8 -*-
"""Windows 底层小工具：屏幕/多显示器矩形、窗口矩形、置顶/穿透样式、单实例。

这里只放「跟 ctypes 打交道」的东西，不含任何桌宠语义。

ctypes 约定：所有涉及 HWND / HANDLE / HMONITOR 的 API 都显式声明 argtypes 和
restype，避免 64 位指针被默认 c_int 截断；错误码统一用 use_last_error=True
配合 ctypes.get_last_error() 读取。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import os

# 透明色：取一个接近描边色、又不会出现在图案内部的深棕色
KEY = "#965C38"
KEY_RGB = (150, 92, 56)

_u32 = ctypes.WinDLL("user32", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
try:
    _dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
except OSError:  # pragma: no cover - 极老系统没有 dwmapi
    _dwm = None
try:
    _shcore = ctypes.WinDLL("shcore", use_last_error=True)
except OSError:  # pragma: no cover
    _shcore = None

LRESULT = ctypes.c_ssize_t


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD),
                ("rcMonitor", _RECT), ("rcWork", _RECT),
                ("dwFlags", wintypes.DWORD)]


# --------------------------------------------------------------------------- #
# 函数签名（一次性配好）
# --------------------------------------------------------------------------- #
_u32.GetSystemMetrics.argtypes = [ctypes.c_int]
_u32.GetSystemMetrics.restype = ctypes.c_int
_u32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
_u32.GetCursorPos.restype = wintypes.BOOL
_u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(_RECT)]
_u32.GetWindowRect.restype = wintypes.BOOL
_u32.GetForegroundWindow.restype = wintypes.HWND
_u32.IsIconic.argtypes = [wintypes.HWND]
_u32.IsIconic.restype = wintypes.BOOL
_u32.IsWindowVisible.argtypes = [wintypes.HWND]
_u32.IsWindowVisible.restype = wintypes.BOOL
_u32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
_u32.GetWindowTextLengthW.restype = ctypes.c_int
_u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_u32.GetClassNameW.restype = ctypes.c_int
_u32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
_u32.GetAncestor.restype = wintypes.HWND
_u32.WindowFromPoint.argtypes = [wintypes.POINT]
_u32.WindowFromPoint.restype = wintypes.HWND
_u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_u32.GetWindowThreadProcessId.restype = wintypes.DWORD
_u32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
_u32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
_u32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
_u32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
_u32.SetWindowPos.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, ctypes.c_int,
                              wintypes.UINT]
_u32.SetWindowPos.restype = wintypes.BOOL
_u32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF,
                                            wintypes.BYTE, wintypes.DWORD]
_u32.SetLayeredWindowAttributes.restype = wintypes.BOOL
_u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_u32.ShowWindow.restype = wintypes.BOOL
_u32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT,
                                       ctypes.c_void_p, wintypes.UINT]
_u32.SystemParametersInfoW.restype = wintypes.BOOL
_u32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
_u32.MonitorFromPoint.restype = wintypes.HANDLE
_u32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MONITORINFO)]
_u32.GetMonitorInfoW.restype = wintypes.BOOL
_u32.GetAsyncKeyState.argtypes = [ctypes.c_int]
_u32.GetAsyncKeyState.restype = ctypes.c_short
if hasattr(_u32, "GetDpiForWindow"):
    _u32.GetDpiForWindow.argtypes = [wintypes.HWND]
    _u32.GetDpiForWindow.restype = wintypes.UINT

_k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
_k32.GetModuleHandleW.restype = wintypes.HMODULE
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_k32.CloseHandle.restype = wintypes.BOOL
_k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
_k32.CreateMutexW.restype = wintypes.HANDLE
if _dwm is not None:
    _dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                           ctypes.c_void_p, wintypes.DWORD]
    _dwm.DwmGetWindowAttribute.restype = ctypes.c_long
if _shcore is not None:
    _shcore.GetDpiForMonitor.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                         ctypes.POINTER(wintypes.UINT),
                                         ctypes.POINTER(wintypes.UINT)]
    _shcore.GetDpiForMonitor.restype = ctypes.c_long

_INSTANCE_MUTEX = None
_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


# --------------------------------------------------------------------------- #
# DPI 与显示器
# --------------------------------------------------------------------------- #
def enable_dpi_awareness():
    """优先 PerMonitorV2；系统不支持时逐级回退。"""
    try:
        if hasattr(_u32, "SetProcessDpiAwarenessContext"):
            fn = _u32.SetProcessDpiAwarenessContext
            fn.argtypes = [ctypes.c_void_p]
            fn.restype = wintypes.BOOL
            if fn(ctypes.c_void_p(-4)):     # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
                return
    except Exception:
        pass
    try:
        if _shcore is not None:
            if _shcore.SetProcessDpiAwareness(2) == 0:   # PROCESS_PER_MONITOR_DPI_AWARE
                return
    except Exception:
        pass
    try:
        _u32.SetProcessDPIAware()
    except Exception:
        pass


def _primary_work_area_fallback():
    w = max(1, int(_u32.GetSystemMetrics(0)))
    h = max(1, int(_u32.GetSystemMetrics(1)))
    return 0, 0, w, h


def work_area():
    """主屏工作区（排除任务栏）。"""
    r = _RECT()
    try:
        if _u32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):
            if r.right > r.left and r.bottom > r.top:
                return int(r.left), int(r.top), int(r.right), int(r.bottom)
    except Exception:
        pass
    return _primary_work_area_fallback()


def virtual_screen():
    """整个虚拟桌面（多屏也算进来）。"""
    try:
        g = _u32.GetSystemMetrics
        x, y = g(76), g(77)
        return x, y, x + g(78), y + g(79)
    except Exception:
        return 0, 0, 1920, 1080


def monitor_info_at(x, y):
    """点坐标所在显示器：返回 (monitor_rect, work_rect, hmonitor)。

    任一显示器都可以（负坐标也支持）；失败时回退主屏。
    """
    try:
        pt = wintypes.POINT(int(x), int(y))
        hmon = _u32.MonitorFromPoint(pt, 2)      # MONITOR_DEFAULTTONEAREST
        if hmon:
            mi = _MONITORINFO()
            mi.cbSize = ctypes.sizeof(_MONITORINFO)
            if _u32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                mr = (int(mi.rcMonitor.left), int(mi.rcMonitor.top),
                      int(mi.rcMonitor.right), int(mi.rcMonitor.bottom))
                wr = (int(mi.rcWork.left), int(mi.rcWork.top),
                      int(mi.rcWork.right), int(mi.rcWork.bottom))
                if mr[2] > mr[0] and mr[3] > mr[1]:
                    return mr, wr, int(hmon)
    except Exception:
        pass
    wa = work_area()
    return wa, wa, None


def work_area_at(x, y):
    """点 (x, y) 所在显示器的工作区（排除该屏任务栏）。"""
    return monitor_info_at(x, y)[1]


def monitor_rect_at(x, y):
    """点 (x, y) 所在显示器的完整矩形。"""
    return monitor_info_at(x, y)[0]


def monitor_dpi_at(x, y):
    """点所在显示器的有效 DPI 缩放（1.0 = 96 DPI）。拿不到返回 None。"""
    try:
        _mr, _wr, hmon = monitor_info_at(x, y)
        if hmon and _shcore is not None:
            dx, dy = wintypes.UINT(), wintypes.UINT()
            if _shcore.GetDpiForMonitor(hmon, 0, ctypes.byref(dx), ctypes.byref(dy)) == 0:
                dpi = int(dx.value or dy.value)
                if dpi > 0:
                    return dpi / 96.0
        if hasattr(_u32, "GetDpiForSystem"):
            dpi = int(_u32.GetDpiForSystem())
            if dpi > 0:
                return dpi / 96.0
    except Exception:
        pass
    return None


def cursor_pos():
    pt = wintypes.POINT()
    try:
        _u32.GetCursorPos(ctypes.byref(pt))
        return int(pt.x), int(pt.y)
    except Exception:
        return 0, 0


def async_key_state(vk: int) -> int:
    """GetAsyncKeyState 包装（低位=上次调用后按过，高位=此刻按着）。"""
    try:
        return int(_u32.GetAsyncKeyState(int(vk)))
    except Exception:
        return 0


# --------------------------------------------------------------------------- #
# 窗口查询与样式
# --------------------------------------------------------------------------- #
def window_rect(hwnd: int):
    """窗口的真实可见矩形（DWM 扩展边框，去掉 Win10 那圈透明边）。"""
    r = _RECT()
    try:
        if _dwm is not None:
            # DWMWA_EXTENDED_FRAME_BOUNDS = 9
            if (_dwm.DwmGetWindowAttribute(int(hwnd), 9, ctypes.byref(r),
                                           ctypes.sizeof(r)) == 0
                    and r.right > r.left):
                return int(r.left), int(r.top), int(r.right), int(r.bottom)
    except Exception:
        pass
    try:
        if _u32.GetWindowRect(int(hwnd), ctypes.byref(r)):
            return int(r.left), int(r.top), int(r.right), int(r.bottom)
    except Exception:
        pass
    return None


def foreground_window():
    """当前前台窗口：返回 (hwnd, (l, t, r, b))，拿不到就 None。"""
    try:
        hwnd = _u32.GetForegroundWindow()
        if not hwnd:
            return None
        if _u32.IsIconic(hwnd) or not _u32.IsWindowVisible(hwnd):
            return None
        if _u32.GetWindowTextLengthW(hwnd) <= 0:
            return None
        rect = window_rect(hwnd)
        if rect is None:
            return None
        l, t, r, b = rect
        if r - l < 320 or b - t < 160:
            return None
        return int(hwnd), rect
    except Exception:
        return None


def window_under_cursor():
    """鼠标指针底下那个顶层窗口（会被我们自己的窗口挡住，调用方自己排掉）。"""
    try:
        pt = wintypes.POINT()
        _u32.GetCursorPos(ctypes.byref(pt))
        hwnd = _u32.WindowFromPoint(pt)
        if not hwnd:
            return None
        hwnd = _u32.GetAncestor(hwnd, 2) or hwnd     # GA_ROOT
        if not _u32.IsWindowVisible(hwnd):
            return None
        rect = window_rect(hwnd)
        if rect is None:
            return None
        l, t, r, b = rect
        if r - l < 320 or b - t < 160:
            return None
        return int(hwnd), rect
    except Exception:
        return None


def window_class(hwnd: int) -> str:
    try:
        buf = ctypes.create_unicode_buffer(128)
        _u32.GetClassNameW(int(hwnd), buf, 128)
        return buf.value
    except Exception:
        return ""


def is_visible(hwnd: int) -> bool:
    try:
        return bool(_u32.IsWindowVisible(int(hwnd)))
    except Exception:
        return False


def is_iconic(hwnd: int) -> bool:
    try:
        return bool(_u32.IsIconic(int(hwnd)))
    except Exception:
        return False


def root_of(hwnd: int) -> int:
    try:
        return int(_u32.GetAncestor(int(hwnd), 2) or hwnd)
    except Exception:
        return int(hwnd or 0)


def text_length(hwnd: int) -> int:
    try:
        return int(_u32.GetWindowTextLengthW(int(hwnd)))
    except Exception:
        return 0


def enum_windows():
    """屏幕上从最前到最后的顶层窗口句柄。"""
    out = []
    try:
        cb = _WNDENUMPROC(lambda h, _l: (out.append(int(h)), True)[1])
        _u32.EnumWindows(cb, 0)
        return out, cb          # 回调一起返回，调用方要留引用
    except Exception:
        return out, None


def single_instance(name: str = "TerrariaGuideDeskPetMutex") -> bool:
    """用命名互斥量保证只跑一个实例；句柄保存在模块级防止被提前释放。"""
    global _INSTANCE_MUTEX
    if _INSTANCE_MUTEX is not None:
        return False            # 同一进程里重复调用也算已有实例
    try:
        ctypes.set_last_error(0)
        handle = _k32.CreateMutexW(None, False, str(name))
        err = ctypes.get_last_error()
        if not handle:
            return False        # 创建失败：宁可拒绝启动，也别放任多实例写存档
        if err == 183:          # ERROR_ALREADY_EXISTS
            _k32.CloseHandle(handle)
            return False
        _INSTANCE_MUTEX = handle
        return True
    except Exception:
        return False


def _get_window_long(hwnd: int, index: int) -> int:
    return int(_u32.GetWindowLongPtrW(int(hwnd), int(index)))


def _set_window_long(hwnd: int, index: int, value: int) -> None:
    _u32.SetWindowLongPtrW(int(hwnd), int(index), int(value))


def make_noactivate(hwnd: int):
    """置为不抢焦点的工具窗口，点击桌宠不会打断正在打字的程序。"""
    try:
        GWL_EXSTYLE = -20
        WS_EX_NOACTIVATE = 0x08000000
        WS_EX_TOOLWINDOW = 0x00000080
        style = _get_window_long(hwnd, GWL_EXSTYLE)
        _set_window_long(hwnd, GWL_EXSTYLE,
                         style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
    except Exception:
        pass


def make_click_through(hwnd: int, key_rgb=KEY_RGB):
    """掉落物窗口不吃鼠标：透传点击，且不进任务栏、不抢焦点。"""
    try:
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_TOOLWINDOW = 0x00000080
        WS_EX_NOACTIVATE = 0x08000000
        LWA_COLORKEY = 0x00000001
        style = _get_window_long(hwnd, GWL_EXSTYLE)
        _set_window_long(hwnd, GWL_EXSTYLE,
                         style | WS_EX_LAYERED | WS_EX_TRANSPARENT
                         | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        colorref = key_rgb[0] | (key_rgb[1] << 8) | (key_rgb[2] << 16)
        _u32.SetLayeredWindowAttributes(int(hwnd), colorref, 0, LWA_COLORKEY)
    except Exception:
        pass


def owns_window(hwnd: int) -> bool:
    try:
        pid = wintypes.DWORD(0)
        _u32.GetWindowThreadProcessId(int(hwnd), ctypes.byref(pid))
        return int(pid.value) == os.getpid()
    except Exception:
        return False


def top_window_at(x, y):
    try:
        hit = _u32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
        if not hit:
            return None
        return int(_u32.GetAncestor(hit, 2) or hit)
    except Exception:
        return None


def _set_window_pos(hwnd, insert_after, flags: int):
    _u32.SetWindowPos(int(hwnd), insert_after, 0, 0, 0, 0, flags)


def place_below(hwnd: int, hwnd_above: int):
    """把 hwnd 插到 hwnd_above 下面一层（两个都是置顶窗口时也管用）。"""
    try:
        SWP_NOSIZE = 0x0001
        SWP_NOMOVE = 0x0002
        SWP_NOACTIVATE = 0x0010
        below = root_of(hwnd) or hwnd
        above = root_of(hwnd_above) or hwnd_above
        _set_window_pos(below, ctypes.c_void_p(int(above)),
                        SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
    except Exception:
        pass


def place_at_bottom(hwnd: int):
    """把 hwnd 扔到整个 Z 序的最底下（桌面之上、所有普通窗口之下）。"""
    try:
        SWP_NOSIZE = 0x0001
        SWP_NOMOVE = 0x0002
        SWP_NOACTIVATE = 0x0010
        HWND_BOTTOM = ctypes.c_void_p(1)
        _set_window_pos(root_of(hwnd) or hwnd, HWND_BOTTOM,
                        SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
    except Exception:
        pass


def ensure_shown(hwnd: int, topmost: bool = True) -> bool:
    """自愈：窗口被藏起来了就显示出来，topmost 位真正丢了才补一次。

    Win+D / 某些全屏应用退出会把置顶窗口隐藏或抢走 topmost 位。只在
    `IsWindowVisible` 为假或 `WS_EX_TOPMOST` 丢失时才调用 Win32，避免每 1.5 秒
    无条件 SetWindowPos 与全屏程序抢 Z 序。
    返回是否真的动了手。
    """
    hwnd = root_of(hwnd) or int(hwnd)
    changed = False
    try:
        if not _u32.IsWindowVisible(hwnd):
            SW_SHOWNOACTIVATE = 4
            _u32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
            changed = True
        if topmost:
            GWL_EXSTYLE = -20
            WS_EX_TOPMOST = 0x00000008
            if not (_get_window_long(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST):
                SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0010
                SWP_NOOWNERZORDER = 0x0200
                _set_window_pos(
                    hwnd, ctypes.c_void_p(-1),
                    SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER)
                changed = True
    except Exception:
        pass
    return changed
# --------------------------------------------------------------------------- #
# 剪贴板（Win32，带重试）：原版角色创建模板 / HEX 复制粘贴
# --------------------------------------------------------------------------- #
_CF_UNICODETEXT = 13
_GMEM_MOVEABLE = 0x0002

_u32.OpenClipboard.argtypes = [wintypes.HWND]
_u32.OpenClipboard.restype = wintypes.BOOL
_u32.CloseClipboard.argtypes = []
_u32.CloseClipboard.restype = wintypes.BOOL
_u32.EmptyClipboard.argtypes = []
_u32.EmptyClipboard.restype = wintypes.BOOL
_u32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
_u32.IsClipboardFormatAvailable.restype = wintypes.BOOL
_u32.GetClipboardData.argtypes = [wintypes.UINT]
_u32.GetClipboardData.restype = ctypes.c_void_p
_u32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
_u32.SetClipboardData.restype = ctypes.c_void_p
_k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
_k32.GlobalAlloc.restype = ctypes.c_void_p
_k32.GlobalLock.argtypes = [ctypes.c_void_p]
_k32.GlobalLock.restype = ctypes.c_void_p
_k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
_k32.GlobalUnlock.restype = wintypes.BOOL
_k32.GlobalFree.argtypes = [ctypes.c_void_p]
_k32.GlobalFree.restype = ctypes.c_void_p


def clipboard_get_text(retries: int = 12, delay: float = 0.015):
    """读 CF_UNICODETEXT；成功返回 str（剪贴板为空返回 ""），拿不到剪贴板返回 None。

    剪贴板是全局独占资源，其它程序（输入法/剪贴板管理器/终端）短暂占有时
    Tk 的 clipboard_get 会直接抛 TclError；这里按 Win32 方式重试。
    """
    import time
    for i in range(max(1, int(retries))):
        if _u32.OpenClipboard(None):
            try:
                if not _u32.IsClipboardFormatAvailable(_CF_UNICODETEXT):
                    return ""
                handle = _u32.GetClipboardData(_CF_UNICODETEXT)
                if not handle:
                    return ""
                ptr = _k32.GlobalLock(handle)
                if not ptr:
                    return ""
                try:
                    return ctypes.wstring_at(ptr) or ""
                finally:
                    _k32.GlobalUnlock(handle)
            finally:
                _u32.CloseClipboard()
        if i + 1 < retries:
            time.sleep(delay)
    return None


def clipboard_set_text(text: str, retries: int = 12, delay: float = 0.015) -> bool:
    """写 CF_UNICODETEXT（系统接管内存副本）；剪贴板被占用时重试。"""
    import time
    data = (str(text) + "\0").encode("utf-16-le")
    for i in range(max(1, int(retries))):
        if _u32.OpenClipboard(None):
            try:
                _u32.EmptyClipboard()
                handle = _k32.GlobalAlloc(_GMEM_MOVEABLE, len(data))
                if not handle:
                    return False
                ptr = _k32.GlobalLock(handle)
                if not ptr:
                    _k32.GlobalFree(handle)
                    return False
                try:
                    ctypes.memmove(ptr, data, len(data))
                finally:
                    _k32.GlobalUnlock(handle)
                if not _u32.SetClipboardData(_CF_UNICODETEXT, handle):
                    _k32.GlobalFree(handle)
                    return False
                return True
            finally:
                _u32.CloseClipboard()
        if i + 1 < retries:
            time.sleep(delay)
    return False
