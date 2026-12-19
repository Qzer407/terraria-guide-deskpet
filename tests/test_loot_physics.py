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
        if d.vx == 0.0 and abs(sysm._dot_hitbox(d)[0] - 400.0) < 0.01:
            hit_wall = True
    # 原版 WorldItem 碰撞体是固定 16×16 游戏 px hitbox（图标 12px 居中贴底）
    check_true("侧壁挡住掉落物 hitbox 左边贴窗口右侧 x=400", hit_wall,
               "x=%.2f body_left=%.2f vx=%.3f" % (
                   d.x, sysm._dot_hitbox(d)[0], d.vx))
    check_true("侧壁不穿入窗口内部", sysm._dot_hitbox(d)[0] >= 400.0 - 1e-6,
               "body_left=%.2f" % sysm._dot_hitbox(d)[0])
    check_true("贴墙后继续落到地面并停稳",
               abs(d.y + d.size - 600.0) < 1e-6 and d.vy == 0.0,
               "bottom=%.2f vy=%.2f" % (d.y + d.size, d.vy))
    _clear(p)

    # ---- 4.6) 原版分轴 AABB：角落落顶 / 墙侧贴边 / 平台仅顶面 / 底面 ----
    box = [(300.0, 100.0, 400.0, 520.0)]
    # 旧 body (82,274,98,290)，dx=4 dy=20：目标 (86,294,102,310) 同时
    # 水平越过左壁、竖直落过顶面；原版先判「脚在顶面之上」→ 落顶且保留 x 滑行
    rx, ry, land, _ceil = loot.LootSystem._tile_collision(
        (82.0, 274.0, 98.0, 290.0), 4.0, 20.0, box, 1.0)
    check_true("角落斜落：落顶轴优先且不挡 X", land == 300.0 and abs(rx - 4.0) < 1e-6
               and abs(ry - 10.0) < 1e-6, "rx=%.2f ry=%.2f land=%s" % (rx, ry, land))
    # 侧面：旧 body 已在顶面之下，向右撞左壁 → X 贴边 2px，Y 照常下落
    rx, ry, land, _ceil = loot.LootSystem._tile_collision(
        (82.0, 304.0, 98.0, 320.0), 4.0, 2.0, box, 1.0)
    check_true("左壁侧撞：X 贴边且 Y 继续", land is None and abs(rx - 2.0) < 1e-6
               and abs(ry - 2.0) < 1e-6, "rx=%.2f ry=%.2f" % (rx, ry))
    # 从右侧向左撞右壁 → X 贴边 -2px，Y 继续
    rx, ry, land, _ceil = loot.LootSystem._tile_collision(
        (402.0, 304.0, 418.0, 320.0), -4.0, 2.0, box, 1.0)
    check_true("右壁侧撞：X 贴边且 Y 继续", land is None and abs(rx + 2.0) < 1e-6
               and abs(ry - 2.0) < 1e-6, "rx=%.2f ry=%.2f" % (rx, ry))
    # 只有顶面的平台（bottom=inf）：不挡侧面，横向穿过
    rx, ry, land, _ceil = loot.LootSystem._tile_collision(
        (402.0, 304.0, 418.0, 320.0), -4.0, 2.0,
        [(300.0, 100.0, 400.0, loot.math.inf)], 1.0)
    check_true("顶面平台不挡侧壁", land is None and abs(rx + 4.0) < 1e-6
               and abs(ry - 2.0) < 1e-6, "rx=%.2f ry=%.2f" % (rx, ry))
    # 从下方顶到底面：向上被挡（原版 +0.01 px 防粘）
    rx, ry, land, ceil = loot.LootSystem._tile_collision(
        (150.0, 526.0, 166.0, 542.0), 0.0, -12.0, box, 1.0)
    check_true("底面顶头：向上位移被夹到 underside+0.01",
               land is None and abs(ry - (-5.99)) < 1e-6,
               "ry=%.4f" % ry)

    # ---- 4.7) 完整 AABB 支撑：中心在平台外但 hitbox 压边也能站住 ----
    sysm.surface_provider = lambda cx, bottom: [
        (win_top, win_left, win_right), (ground, 0.0, 2000.0)]
    d = sysm.drop(96, 250, "coin")
    for _ in range(240):
        sysm._step_tick()
        if d.y + d.size == win_top and d.vy == 0.0:
            break
    center_x = d.x + d.size / 2.0
    check_true("平台边缘 4px 悬挑仍接住（旧逻辑看中心点会漏）",
               center_x < win_left and abs(d.y + d.size - win_top) < 1e-6
               and d.platform_rect is not None and d.platform_rect[2] == win_top,
               "center=%.1f bottom=%.1f" % (center_x, d.y + d.size))
    _clear(p)

    # ---- 4.8) 多平台 + 缝隙：hitbox 任意水平重叠才接住，落进缝隙穿到下一层 ----
    # 两平台间距取 30px，大于原版 16 游戏像素 × 当前 k（125% DPI 时约 20px），
    # 否则缝隙比物品碰撞盒还窄，按原版 AABB 本来就该被接住。
    sysm.surface_provider = lambda cx, bottom: [
        (300.0, 100.0, 200.0), (350.0, 230.0, 330.0), (600.0, 0.0, 2000.0)]
    d1 = sysm.drop(195, 100, "coin")
    for _ in range(240):
        sysm._step_tick()
        if d1.y + d1.size == 300.0 and d1.vy == 0.0:
            break
    check_true("第一条平台压边 3px 接住", abs(d1.y + d1.size - 300.0) < 1e-6,
               "bottom=%.2f" % (d1.y + d1.size))
    _clear(p)
    d2 = sysm.drop(260, 100, "coin")
    for _ in range(240):
        sysm._step_tick()
        if d2.y + d2.size == 350.0 and d2.vy == 0.0:
            break
    check_true("第二条平台接住", abs(d2.y + d2.size - 350.0) < 1e-6,
               "bottom=%.2f" % (d2.y + d2.size))
    _clear(p)
    d3 = sysm.drop(215, 100, "coin")
    for _ in range(240):
        sysm._step_tick()
        if d3.y + d3.size == 600.0 and d3.vy == 0.0:
            break
    check_true("缝隙中的物品穿过两平台落到地面",
               abs(d3.y + d3.size - 600.0) < 1e-6,
               "bottom=%.2f" % (d3.y + d3.size))
    _clear(p)

    # ---- 4.9) 移动窗口：平台从脚下移走，物品开始下落并落到下一层 ----
    win = {"l": 100.0, "r": 400.0}
    sysm.surface_provider = lambda cx, bottom: [
        (300.0, win["l"], win["r"]), (600.0, 0.0, 2000.0)]
    d = sysm.drop(250, 250, "coin")
    for _ in range(240):
        sysm._step_tick()
        if d.y + d.size == 300.0 and d.vy == 0.0:
            break
    check_true("移动窗口测试：先站在窗口顶面", abs(d.y + d.size - 300.0) < 1e-6)
    win["l"], win["r"] = 320.0, 620.0  # 窗口右移，完全离开 hitbox
    landed = False
    for _ in range(240):
        sysm._step_tick()
        if abs(d.y + d.size - 600.0) < 1e-6 and d.vy == 0.0:
            landed = True
            break
    check_true("窗口移走后掉到下一层地面", landed,
               "bottom=%.2f rect=%s" % (d.y + d.size, d.platform_rect))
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