# -*- coding: utf-8 -*-
"""任务栏当平台：能不能站上去、会不会被误判成「被盖住」掉下来、S 能不能下来。

任务栏是 Shell_TrayWnd：没标题、贴在屏幕边上，普通窗口那几条筛子
（要有标题、顶边别太靠屏幕底部）本来会把它全部筛掉。
"""
import ctypes
import sys
import time

from harness import ROOT, check, check_true, close, finish, info, pet, pump  # noqa: E402
from deskpet import timebase  # noqa: E402

sys.path.insert(0, ROOT)

import main  # noqa: E402


def taskbar_hwnd():
    return ctypes.windll.user32.FindWindowW("Shell_TrayWnd", None)


def main_():
    p = pet()
    p.x = 600.0
    pump(p, 0.3)

    tb = taskbar_hwnd()
    if not tb:
        info("任务栏", "这台机器没找到 Shell_TrayWnd（可能被换成了别的壳），跳过")
        close(p)
        return
    got = p._perchable(tb)
    check_true("任务栏能被选中当平台", bool(got),
               "hwnd=%s" % tb)
    if not got:
        close(p)
        return
    _hwnd, (l, t, r, b) = got
    info("任务栏", "rect=(%d,%d,%d,%d) 高 %d" % (l, t, r, b, b - t))

    w, h = p._win_size()
    p.perch = {"hwnd": tb, "rect": (l, t, r, b), "until": time.time() + 60}
    p.x = float(max(l + 20, min(r - w - 20, (l + r) / 2 - w / 2)))
    p.y = float(t - h)
    p._place()
    pump(p, 0.5)
    check_true("站上去不会立刻掉下来", p.perch is not None,
               "perch=%s" % (p.perch and p.perch["hwnd"]))
    feet = p.y + h
    # 任务栏的 rect 会变（弹出面板 / 悬停时它会临时长高），所以拿「此刻」的顶边比，
    # 而不是开头读到的那个 t
    from deskpet.app import window_rect
    now_rect = window_rect(tb) or (l, t, r, b)
    check("脚踩在任务栏顶边", float(now_rect[1]), feet, 3.0, "px", "误差来自平滑跟随")

    # --- 接管时按 S：从平台上下去 ---
    p.takeover = True
    p.keys.clear()
    p._down_queued = True                    # 模拟按下 S
    t0 = timebase.now()
    while p.perch is not None and timebase.now() - t0 < 1.0:
        p.root.update()
        time.sleep(0.004)
    check_true("按 S 离开平台", p.perch is None)

    # 下落 + 落地（接管模式下 fall 的物理是 _tick_takeover 里自己走的）
    t1 = timebase.now()
    while p.mode in ("fall", "land") and timebase.now() - t1 < 3.0:
        p.root.update()
        time.sleep(0.004)
    ground = p._ground_y()
    check_true("落回地面", abs(p.y - ground) < 6.0,
               "y=%.1f 地面=%.1f 模式=%s" % (p.y, ground, p.mode))
    p.takeover = False

    close(p)


main_()
sys.exit(finish())
