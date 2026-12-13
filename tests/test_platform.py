# -*- coding: utf-8 -*-
"""跨平台落地 + 所有交互跟着「人站在哪条线」走。

以前只有两条落脚线：当前 perch 的顶边，和屏幕底部的工作区地面。
于是：
  · 从任务栏往上一跳，中间那块标题栏明明能站，却直接穿过去掉回桌面；
  · 怪的出生线、瞄准线、掉落线全写死 `pet.ground`（工作区地面），
    人站到窗口 / 任务栏上以后，怪还在屏幕最底下刷。
这里把这几条线钉住。
"""
import sys
import time
from types import SimpleNamespace

from harness import ROOT, check, check_true, close, finish, info, pet, pump  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import win32 as win32mod  # noqa: E402
from deskpet import mobs  # noqa: E402

FAKE_A = 700001          # 假窗口句柄：真机不一定有，行为只认 window_rect 的返回
FAKE_B = 700002
PLAT_A = (200, 500, 900, 540)
PLAT_B = (200, 300, 900, 340)
REAL_WINDOW_RECT = win32mod.window_rect


def main():
    p = pet()
    p.x = 300.0
    pump(p, 0.2)
    w, h = p._win_size()

    # --- 1. 脚线：平地时就是工作区地面 ---
    check("平地脚线=地面", p.ground, p.stand_feet(), 0.01, "px",
          "两值都该是 %s" % p.ground)

    # --- 2. 站平台上，脚线就是平台顶边 ---
    win32mod.window_rect = lambda hwnd: PLAT_A if hwnd == FAKE_A else None
    p.perch = {"hwnd": FAKE_A, "rect": PLAT_A, "until": time.time() + 60}
    check("站平台上脚线=顶边", PLAT_A[1], p.stand_feet(), 0.01, "px")
    p.perch = None

    # --- 3. 怪瞄的脚线也跟着平台走 ---
    stage = SimpleNamespace(canvas=None, vl=0, vt=0)
    mob = mobs.Mob(mobs.SPECS["slime"], p, stage, None, 100.0, PLAT_A[1])
    p.perch = {"hwnd": FAKE_A, "rect": PLAT_A, "until": time.time() + 60}
    _cx, feet = mob.pet_center()
    check("怪瞄准的脚线跟着平台", PLAT_A[1], feet, 0.01, "px")
    p.perch = None
    _cx, feet = mob.pet_center()
    check("没平台时怪瞄准回地面", p.ground, feet, 0.01, "px")

    # --- 4. 下落跨过下面的顶边：踩住，不要穿过去 ---
    win32mod.window_rect = lambda hwnd: {FAKE_A: PLAT_A, FAKE_B: PLAT_B}.get(hwnd)
    p.x = 300.0
    p.perch = None
    p._perch_candidates = lambda: [(FAKE_B, PLAT_B)]
    landed = p._try_land_platform(PLAT_B[1] - 20.0, PLAT_B[1] + 12.0)
    check_true("下落跨过顶边会踩住", landed,
               "perch=%s y+h=%.0f 顶边=%d" % (p.perch and p.perch["hwnd"],
                                              p.y + h, PLAT_B[1]))
    check("踩上去脚贴顶边", PLAT_B[1], p.y + h, 2.0, "px")

    # --- 5. 还没落到顶边就不该粘上去 ---
    p.perch = None
    p.y = PLAT_B[1] - h - 80
    landed = p._try_land_platform(p.y + h - 10.0, p.y + h)
    check_true("没到顶边不粘", not landed and p.perch is None,
               "perch=%s" % (p.perch and p.perch["hwnd"]))

    # --- 6. 水平不在平台范围内就不踩 ---
    p.x = 1500.0
    landed = p._try_land_platform(PLAT_B[1] - 20.0, PLAT_B[1] + 12.0)
    check_true("不在平台上方就不踩", not landed and p.perch is None)
    p.x = 300.0

    # --- 7. 掉落物落在怪脚下那条线，不是屏幕底部 ---
    dot = p.drop_loot(600.0, PLAT_B[1], "coin")
    check("掉落物落在怪脚下", PLAT_B[1], dot.y + dot.size, 1.5, "px")
    for d in p.loot:
        try:
            d.destroy()
        except Exception:
            pass
    p.loot.clear()

    # --- 8. 拖动时怪不消失（以前 slime._step 直接 stop 整场戏） ---
    win32mod.window_rect = REAL_WINDOW_RECT
    p.perch = None
    b = p.battle
    b.start()
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < 0.4:
        p.root.update()
        time.sleep(0.004)
    check_true("战斗已开打", b.active and b.mob is not None)
    p.set_mode("drag")
    for _ in range(6):
        b._step(time.perf_counter())
        time.sleep(0.02)
    check_true("拖动时怪还在", b.active and b.mob is not None,
               "active=%s mob=%s" % (b.active, b.mob is not None))
    p.set_mode("idle")
    for _ in range(6):
        b._step(time.perf_counter())
        time.sleep(0.02)
    check_true("放下后怪继续", b.active and b.mob is not None,
               "active=%s mob=%s" % (b.active, b.mob is not None))
    b.stop()

    # --- 9. 按 S 下来：不能落一帧又被同一块平台接住 ---
    win32mod.window_rect = lambda hwnd: PLAT_A if hwnd == FAKE_A else None
    p._perch_candidates = lambda: []
    p.perch = {"hwnd": FAKE_A, "rect": PLAT_A, "until": time.time() + 60}
    p.x = 300.0
    p.y = float(PLAT_A[1] - h)
    p.set_mode("idle")
    p.takeover = True
    p.keys.clear()
    p._down_queued = True
    t1 = time.perf_counter()
    while time.perf_counter() - t1 < 0.3:
        p.root.update()
        time.sleep(0.004)
    check_true("按 S 真的开始下落", p.perch is None and p.mode in ("fall", "land"),
               "mode=%s perch=%s" % (p.mode, p.perch and p.perch["hwnd"]))
    t2 = time.perf_counter()
    while p.mode in ("fall", "land") and time.perf_counter() - t2 < 3.0:
        p.root.update()
        time.sleep(0.004)
    check("按 S 落到地面不回弹", p._ground_y(), p.y, 6.0, "px",
          "mode=%s" % p.mode)
    p.takeover = False
    win32mod.window_rect = REAL_WINDOW_RECT

    # --- 10. 跳过界落到平台：以前只在落回原地那一帧问一次，永远判不到 ---
    from deskpet import config as og     # noqa: E402
    p.perch = None
    p.y = float(p._ground_y())
    top_j = p.stand_feet() - 14.0      # 只有 14px 高：跳高（约 20px）之内，一定够得着
    PLAT_J = (200, int(top_j), 900, int(top_j + 40))
    win32mod.window_rect = lambda hwnd: PLAT_J if hwnd == FAKE_A else None
    p._perch_candidates = lambda: [(FAKE_A, PLAT_J)]
    p._start_jump()
    t3 = time.perf_counter()
    while p.mode == "jump" and time.perf_counter() - t3 < 2.0:
        p.root.update()
        time.sleep(0.004)
    check_true("跳过界会落到平台上", p.perch is not None,
               "perch=%s mode=%s 跳高=%.1f" % (p.perch and p.perch["hwnd"], p.mode,
                                               og.v(og.JUMP_V_EQ, p.zoom)))
    check("落到平台脚贴顶边", top_j, p.y + h, 2.0, "px")

    # --- 11. 站在平台上也照样跟随鼠标 ---
    # 任务栏做成平台之后，人站在上面点「跟随鼠标」纹丝不动：跟随那段条件里排掉了
    # perch，看着就像整个功能失效。走到平台边沿要能自己掉下去，掉完接着跟。
    import deskpet.app as appmod          # noqa: E402
    from deskpet import store as storemod  # noqa: E402
    real_cursor = appmod.cursor_pos
    real_covered = p._covered_at
    win32mod.window_rect = lambda hwnd: PLAT_A if hwnd == FAKE_A else None
    p._perch_candidates = lambda: [(FAKE_A, PLAT_A)]
    # 假句柄在真屏幕上当然「被别的窗口盖着」，这里得把它当没盖住，
    # 否则站上去第一帧就被赶下来，根本轮不到跟随那段
    p._covered_at = lambda *a: False
    p.perch = {"hwnd": FAKE_A, "rect": PLAT_A, "until": time.time() + 60}
    p.x = 300.0
    p.y = float(PLAT_A[1] - h)
    p.set_mode("idle")
    p.follow = True
    appmod.cursor_pos = lambda: (1400, 600)
    x0 = p.x
    pump(p, 0.7)
    check_true("站在平台上也会跟着鼠标走", p.x > x0 + 20,
               "x %.0f → %.0f，perch=%s" % (x0, p.x, p.perch and p.perch["hwnd"]))
    p.follow = False
    appmod.cursor_pos = real_cursor
    p._covered_at = real_covered
    p.perch = None
    win32mod.window_rect = REAL_WINDOW_RECT

    # --- 12. 勾选跟随立刻落盘 ---
    # 只等退出 / 60 秒自动存档的话，改完代码直接杀进程重启，刚勾的跟随就没了。
    saved = []
    real_save = storemod.save
    storemod.save = lambda q: saved.append(q is p)
    p.follow_var.set(True)
    p._toggle_follow()
    ok_save = saved == [True] and p.follow
    p.follow_var.set(False)
    p._toggle_follow()
    storemod.save = real_save
    p.follow = False
    check_true("勾选跟随立刻存档", ok_save, "saved=%s" % saved)

    # --- 13. 站在任务栏 / 窗口上也能刷怪，而且怪刷在平台顶面 ---
    win32mod.window_rect = lambda hwnd: PLAT_A if hwnd == FAKE_A else None
    p._perch_candidates = lambda: [(FAKE_A, PLAT_A)]
    p._covered_at = lambda *a: False
    p.perch = {"hwnd": FAKE_A, "rect": PLAT_A, "until": time.time() + 120}
    p.x = 300.0
    p.y = float(PLAT_A[1] - h)
    p.set_mode("idle")
    p.follow = False
    p.battle.stop()
    p.battle_on = True                 # 假存档里这条可能被别的测试关过
    p.next_scene["battle"] = 0.0
    p.next_scene["event"] = time.time() + 1e9
    t4 = time.perf_counter()
    while not p.battle.active and time.perf_counter() - t4 < 1.5:
        p.root.update()
        time.sleep(0.004)
    mob = p.battle.mob
    ok_line = bool(mob) and abs(mob.ground - PLAT_A[1]) < 0.01
    ok_inside = bool(mob) and (PLAT_A[0] <= mob.x <= PLAT_A[2])
    check_true("站在平台上也会刷怪", p.battle.active and mob is not None,
               "active=%s perch=%s" % (p.battle.active, p.perch is not None))
    check_true("怪刷在平台顶面、且在平台里", ok_line and ok_inside,
               "ground=%s x=%.0f 平台=%s" % (mob and mob.ground, mob.x if mob else -1,
                                            PLAT_A))
    p.battle.stop()
    p.perch = None
    p._covered_at = real_covered
    win32mod.window_rect = REAL_WINDOW_RECT

    close(p)


main()
sys.exit(finish())
