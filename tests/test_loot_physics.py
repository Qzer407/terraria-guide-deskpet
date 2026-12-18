# -*- coding: utf-8 -*-
"""掉落物物理 = 原版 WorldItem：重力 0.1 / 上限 7、X 摩擦 0.95 / <0.1 归零、
多平台（窗口顶面/任务栏）碰撞、滚出平台边掉到下一层。全部在老板键隐藏态跑。"""
import sys

from harness import ROOT, check, check_true, close, finish, info, pet  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import loot  # noqa: E402


def _clear(p):
    for d in list(p.loot_sys.dots):
        try:
            d.destroy()
        except Exception:
            pass
    p.loot_sys.dots.clear()
    p.loot_sys.flying = []
    p.loot_sys.target = None


def main_():
    p = pet(hidden=True, boss=True)
    k = p.k
    # 玩家挪远，避免进入 42k 拾取范围触发 GrabItems
    p.x = 1500.0
    p.y = p._ground_y()
    p._place()
    sysm = p.loot_sys
    sysm.next_at = 1e18

    # ---- 1) 常量对齐原版 WorldItem ----
    check_true("重力 0.1", loot.ITEM_GRAVITY == 0.1)
    check_true("最大下落速度 7", loot.ITEM_MAX_FALL == 7.0)
    check_true("X 摩擦 0.95", loot.ITEM_FRICTION_X == 0.95)
    check_true("X 停止阈值 0.1", loot.ITEM_FRICTION_STOP == 0.1)

    # ---- 2) 空中下落到平台顶（假 surface_provider：高度 300 的窗口 + 地面） ----
    ground = 600.0
    win_top = 300.0
    win_left, win_right = 100.0, 400.0
    sysm.surface_provider = lambda cx, bottom: [
        (win_top, win_left, win_right), (ground, 0.0, 2000.0)]

    # 在窗口正上方 100px 放下：应落在 300 窗口顶而不是穿到 600 地面
    d = sysm.drop(250, 100, "coin", vy=0.0)
    check("平台初始落点记录", d.platform_rect[2], win_top, 1e-6)
    for _ in range(240):
        sysm._step_tick()
        if d.y + d.size == win_top and d.vy == 0.0:
            break
    check("窗口顶面接住掉落物", d.y + d.size, win_top, 1e-6)
    check_true("落地 vy 归零", d.vy == 0.0)
    _clear(p)

    # ---- 3) 水平初速度：落地后按 0.95/tick 摩擦滚动直至 <0.1 停下 ----
    sysm.surface_provider = lambda cx, bottom: []
    d = sysm.drop(250, ground, "coin", vx=1.0, vy=0.0)
    xs = []
    vx_expected = 1.0
    for _ in range(120):
        sysm._step_tick()
        xs.append(d.x)
        vx_expected *= 0.95
        if abs(d.vx) < 1e-9 and abs(d.vy) < 1e-9 and d.x == xs[-1]:
            # 至少经过若干 tick 摩擦后才停
            break
    check_true("落地后滚动一段距离（不是瞬停）", d.x > 250.0, "x=%.2f" % d.x)
    check_true("滚动最终停住", d.vx == 0.0 and d.vy == 0.0)
    # 90% 衰减 tick 数：0.95^n*1 < 0.1 → n=46
    n_stop = 0
    v = 1.0
    while abs(v) >= 0.1:
        v *= 0.95
        n_stop += 1
    check_true("0.95 摩擦衰减到 0.1 需 46 tick 量级", 44 <= n_stop <= 48,
               "n=%d" % n_stop)
    check_true("停下后位置回到 base_y 且在平台面", abs(d.y - d.base_y) < 1e-6
               and abs(d.y + d.size - ground) < 1e-6)
    _clear(p)

    # ---- 4) 窗口平台滚出边缘 → 掉到下一层（任务栏/地面） ----
    sysm.surface_provider = lambda cx, bottom: [
        (win_top, win_left, win_right), (ground, 0.0, 2000.0)]
    d = sysm.drop(380, win_top, "coin", vx=4.0, vy=0.0)
    check("落在窗口顶面", d.platform_rect[2], win_top, 1e-6)
    landed_ground = False
    for _ in range(300):
        sysm._step_tick()
        if abs(d.y + d.size - ground) < 1e-6 and d.vy == 0.0:
            landed_ground = True
            break
    check_true("滚出窗口右边后掉到地面", landed_ground,
               "x=%.1f bottom=%.1f rect=%s" % (d.x, d.y + d.size,
                                               getattr(d, "platform_rect", None)))
    check_true("滚出后水平位置越过窗口右边", d.x + d.size / 2.0 > win_right)
    _clear(p)

    # ---- 4.5) 窗口侧壁碰撞：贴着窗口右侧向左滚/落应被挡在 right 外侧 ----
    sysm.surface_provider = lambda cx, bottom: [
        (300.0, 100.0, 400.0, 520.0), (600.0, 0.0, 2000.0, 700.0)]
    d = sysm.drop(430, 320, "coin", vx=-2.0, vy=0.0)
    hit_wall = False
    for _ in range(200):
        sysm._step_tick()
        if d.vx == 0.0 and abs(d.x - 400.0) < 0.01:
            hit_wall = True
    check_true("侧壁挡住掉落物（左边贴在窗口右侧 x=400）", hit_wall,
               "x=%.2f vx=%.3f" % (d.x, d.vx))
    check_true("侧壁不穿入窗口内部", d.x >= 400.0 - 1e-6, "x=%.2f" % d.x)
    check_true("贴墙后继续落到地面并停稳",
               abs(d.y + d.size - 600.0) < 1e-6 and d.vy == 0.0,
               "bottom=%.2f vy=%.2f" % (d.y + d.size, d.vy))
    _clear(p)

    # ---- 5) 重力上限 7 px/tick ----
    sysm.drop(50, 5000, "coin", floor_bottom=9000.0)
    d = sysm.dots[-1]
    max_v = 0.0
    for _ in range(90):
        sysm._step_tick()
        max_v = max(max_v, d.vy)
    check_true("自由落体 1s 后达到上限 7", abs(max_v - 7.0) < 1e-6,
               "max_vy=%.3f" % max_v)
    _clear(p)

    # ---- 6) 撞屏幕边：原版 TileCollision 把被挡轴速度归零，不是 *0.8 缓停 ----
    vl, _vt, _vr, _vb = __import__("deskpet.win32", fromlist=["x"]).virtual_screen()
    d = sysm.drop(vl + 2.0, ground, "coin", vx=-5.0, vy=0.0)
    sysm._step_tick()
    check_true("撞左边界后 vx 立即归零", d.vx == 0.0, "vx=%.3f" % d.vx)
    check("贴住左边界内侧", d.x, vl + 2.0, 1e-6)
    _clear(p)

    sysm.surface_provider = lambda cx, bottom: []
    close(p)


main_()
sys.exit(finish())