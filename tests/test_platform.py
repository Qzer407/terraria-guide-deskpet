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

from harness import ROOT, check, check_true, close, finish, pet, pump  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import app as appmod  # noqa: E402
from deskpet import mobs  # noqa: E402

FAKE_A = 700001          # 假窗口句柄：真机不一定有，行为只认 window_rect 的返回
FAKE_B = 700002
PLAT_A = (200, 500, 900, 540)
PLAT_B = (200, 300, 900, 340)
REAL_WINDOW_RECT = appmod.window_rect


def main():
    p = pet()
    p.x = 300.0
    pump(p, 0.2)
    w, h = p._win_size()

    # --- 1. 脚线：平地时就是工作区地面 ---
    check("平地脚线=地面", p.ground, p.stand_feet(), 0.01, "px",
          "两值都该是 %s" % p.ground)

    # --- 2. 站平台上，脚线就是平台顶边 ---
    appmod.window_rect = lambda hwnd: PLAT_A if hwnd == FAKE_A else None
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
    appmod.window_rect = lambda hwnd: {FAKE_A: PLAT_A, FAKE_B: PLAT_B}.get(hwnd)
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
    appmod.window_rect = REAL_WINDOW_RECT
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

    close(p)


main()
sys.exit(finish())
