# -*- coding: utf-8 -*-
"""Windows 底层小工具：屏幕矩形、窗口矩形、置顶/穿透样式、单实例。

这里只放「跟 ctypes 打交道」的东西，不含任何桌宠语义。
两个注意事项（都踩过）：

* `window_rect` 用 DWM 的 EXTENDED_FRAME_BOUNDS，Win10 的窗口外面有一圈
  看不见的透明边，直接 GetWindowRect 算出来的顶边会高 8 像素左右，
  站上去就悬空。
* `make_click_through` 改完扩展样式必须把透明色键重新设一遍，
  否则 Tk 原来设的 SetLayeredWindowAttributes 失效，窗口变成一块黑方块。
"""
from __future__ import annotations

import ctypes
import os


# 透明色：取一个接近描边色、又不会出现在图案内部的深棕色
KEY = "#965C38"
KEY_RGB = (150, 92, 56)


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def enable_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def work_area():
    """主屏工作区（排除任务栏）。"""
    r = _RECT()
    try:
        ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)
        if r.right > 0 and r.bottom > 0:
            return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    w = ctypes.windll.user32.GetSystemMetrics(0)
    h = ctypes.windll.user32.GetSystemMetrics(1)
    return 0, 0, w, h


def virtual_screen():
    """整个虚拟桌面（多屏也算进来）。"""
    try:
        g = ctypes.windll.user32.GetSystemMetrics
        x, y = g(76), g(77)
        return x, y, x + g(78), y + g(79)
    except Exception:
        return 0, 0, 1920, 1080


def cursor_pos():
    import ctypes.wintypes as wt

    pt = wt.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def window_rect(hwnd: int):
    """窗口的真实可见矩形（DWM 扩展边框，去掉 Win10 那圈透明边）。"""
    r = _RECT()
    try:
        # DWMWA_EXTENDED_FRAME_BOUNDS = 9
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(
                hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) == 0 and r.right > r.left:
            return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    try:
        if ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r)):
            return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    return None


def foreground_window():
    """当前前台窗口：返回 (hwnd, (l, t, r, b))，拿不到就 None。"""
    try:
        u = ctypes.windll.user32
        hwnd = u.GetForegroundWindow()
        if not hwnd:
            return None
        if u.IsIconic(hwnd) or not u.IsWindowVisible(hwnd):
            return None
        if u.GetWindowTextLengthW(hwnd) <= 0:
            return None
        rect = window_rect(hwnd)
        if rect is None:
            return None
        l, t, r, b = rect
        if r - l < 320 or b - t < 160:
            return None
        return hwnd, rect
    except Exception:
        return None


def window_under_cursor():
    """鼠标指针底下那个顶层窗口（会被我们自己的窗口挡住，调用方自己排掉）。"""
    try:
        import ctypes.wintypes as wt
        u = ctypes.windll.user32
        pt = wt.POINT()
        u.GetCursorPos(ctypes.byref(pt))
        hwnd = u.WindowFromPoint(pt)
        if not hwnd:
            return None
        GA_ROOT = 2
        hwnd = u.GetAncestor(hwnd, GA_ROOT) or hwnd
        if not u.IsWindowVisible(hwnd):
            return None
        rect = window_rect(hwnd)
        if rect is None:
            return None
        l, t, r, b = rect
        if r - l < 320 or b - t < 160:
            return None
        return hwnd, rect
    except Exception:
        return None


def window_class(hwnd: int) -> str:
    """窗口类名（任务栏、桌面这类特殊窗口就靠它认）。"""
    try:
        buf = ctypes.create_unicode_buffer(128)
        ctypes.windll.user32.GetClassNameW(hwnd, buf, 128)
        return buf.value
    except Exception:
        return ""


def is_visible(hwnd: int) -> bool:
    try:
        return bool(ctypes.windll.user32.IsWindowVisible(hwnd))
    except Exception:
        return False


def is_iconic(hwnd: int) -> bool:
    try:
        return bool(ctypes.windll.user32.IsIconic(hwnd))
    except Exception:
        return False


def root_of(hwnd: int) -> int:
    """往上归一化到顶层窗口。"""
    try:
        u = ctypes.windll.user32
        GA_ROOT = 2
        return u.GetAncestor(hwnd, GA_ROOT) or hwnd
    except Exception:
        return hwnd


def text_length(hwnd: int) -> int:
    try:
        return int(ctypes.windll.user32.GetWindowTextLengthW(hwnd))
    except Exception:
        return 0


def enum_windows():
    """屏幕上从最前到最后的顶层窗口句柄。"""
    out = []
    try:
        import ctypes.wintypes as wt
        u = ctypes.windll.user32
        # 回调得挂住，不然被 gc 掉了枚举会中断
        cb = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(
            lambda h, _l: (out.append(h), True)[1])
        u.EnumWindows(cb, 0)
        return out, cb          # 回调一起返回，调用方要留引用
    except Exception:
        return out, None


def single_instance() -> bool:
    """用命名互斥量保证只跑一个实例。"""
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW(None, False, "TerrariaGuideDeskPetMutex")
        return kernel32.GetLastError() != 183
    except Exception:
        return True


def make_noactivate(hwnd: int):
    """置为不抢焦点的工具窗口，点击桌宠不会打断正在打字的程序。"""
    try:
        GWL_EXSTYLE = -20
        WS_EX_NOACTIVATE = 0x08000000
        WS_EX_TOOLWINDOW = 0x00000080
        u = ctypes.windll.user32
        style = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
        u.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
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
        u = ctypes.windll.user32
        style = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
        u.SetWindowLongW(hwnd, GWL_EXSTYLE,
                         style | WS_EX_LAYERED | WS_EX_TRANSPARENT
                         | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        colorref = key_rgb[0] | (key_rgb[1] << 8) | (key_rgb[2] << 16)
        u.SetLayeredWindowAttributes(hwnd, colorref, 0, LWA_COLORKEY)
    except Exception:
        pass


def owns_window(hwnd: int) -> bool:
    """这个句柄是不是本进程的窗口（菜单、弹窗也算）。"""
    try:
        pid = ctypes.c_ulong(0)
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value == os.getpid()
    except Exception:
        return False


def top_window_at(x, y):
    """屏幕点 (x, y) 上最上层的窗口句柄（归一化到顶层窗口）。"""
    try:
        import ctypes.wintypes as wt
        u = ctypes.windll.user32
        hit = u.WindowFromPoint(wt.POINT(int(x), int(y)))
        if not hit:
            return None
        GA_ROOT = 2
        return u.GetAncestor(hit, GA_ROOT) or hit
    except Exception:
        return None


def place_below(hwnd: int, hwnd_above: int):
    """把 hwnd 插到 hwnd_above 下面一层（两个都是置顶窗口时也管用）。

    兔子 / 掉落物是独立的小窗口，建得比桌宠晚，Windows 就把它压在人上面 ——
    这里直接排一次 Z 序，别指望 lift() 抢得过。
    """
    try:
        u = ctypes.windll.user32
        SWP_NOSIZE = 0x0001
        SWP_NOMOVE = 0x0002
        SWP_NOACTIVATE = 0x0010
        below = root_of(hwnd) or hwnd
        above = root_of(hwnd_above) or hwnd_above
        u.SetWindowPos(below, above, 0, 0, 0, 0,
                       SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
    except Exception:
        pass


def place_at_bottom(hwnd: int):
    """把 hwnd 扔到整个 Z 序的最底下（桌面之上、所有普通窗口之下）。

    砍树那棵树就该在最下面：向导、斧子、兔子、掉的苹果都得压在它前面。
    用 `HWND_BOTTOM` 直接钉底，比「压在谁下面」稳 —— 后建的窗口不会再翻上来。
    """
    try:
        u = ctypes.windll.user32
        SWP_NOSIZE = 0x0001
        SWP_NOMOVE = 0x0002
        SWP_NOACTIVATE = 0x0010
        HWND_BOTTOM = 1
        u.SetWindowPos(root_of(hwnd) or hwnd, HWND_BOTTOM, 0, 0, 0, 0,
                       SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
    except Exception:
        pass


def ensure_shown(hwnd: int, topmost: bool = True) -> bool:
    """自愈：窗口被藏起来了就显示出来，topmost 位丢了就补上。

    Windows 上有三种情况会把桌宠「弄丢」，都跟代码逻辑无关：
      · 按 Win+D（显示桌面）：shell 会把所有顶层窗口一起隐藏，topmost 也藏；
      · 别的程序 Alt+Tab / 最小化最大化时抢掉 topmost 位；
      · 某些全屏应用退出后，原先挂在它上面的 owner 窗口被连带隐藏。
    这里只做两件事：`IsWindowVisible` 为假就 `ShowWindow(SW_SHOWNOACTIVATE)`
    （不抢焦点），`WS_EX_TOPMOST` 掉了就在自己这一层重新置顶。
    返回是否真的动了手，方便测试和日志。

    注意：独占全屏（exclusive fullscreen，比如某些游戏/播放器）会绕过 DWM 合成，
    那种状态下任何普通窗口都画不上去 —— 这一层修不了，别指望它。
    """
    u = ctypes.windll.user32
    hwnd = root_of(hwnd) or hwnd
    changed = False
    try:
        if not u.IsWindowVisible(hwnd):
            SW_SHOWNOACTIVATE = 4
            u.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
            changed = True
        if topmost:
            GWL_EXSTYLE = -20
            WS_EX_TOPMOST = 0x00000008
            SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0010
            SWP_NOOWNERZORDER = 0x0200
            HWND_TOPMOST = -1
            # 每个周期都重新置顶一次，而不是「丢了才补」：
            # 全屏/最大化的应用（浏览器 F11、全屏播放器）自己也会置顶，
            # 只在丢位时才补的话，会被它们一直压在自己上面。SWP_NOACTIVATE
            # 保证不会把焦点从用户正在用的窗口抢走。
            if not (u.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST):
                changed = True
            u.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                           SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER)
    except Exception:
        pass
    return changed
