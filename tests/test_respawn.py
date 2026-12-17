# -*- coding: utf-8 -*-
"""复活点（原版床出生点语义）：上次睡觉处复活；没睡过则屏幕正中掉落。"""
import sys
import time

from harness import ROOT, check_true, close, finish, info, pet, pump  # noqa: E402
from deskpet import timebase  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import app as petapp  # noqa: E402


def _wait_land(p, limit=3.0):
    t0 = timebase.now()
    while timebase.now() - t0 < limit and p.mode in ("fall", "land"):
        pump(p, 0.05)


def main():
    p = pet()
    # 复活下落测的是「回地面」，别被用户桌面上显隐不定的任务栏/窗口平台截胡
    p._perch_candidates = lambda: []
    pump(p, 0.2)
    w, h = p._win_size()
    vl, vt, vr, vb = petapp.virtual_screen()
    check_true("新档没有睡觉出生点", p.sleep_spawn is None)

    # ---------- 1. 没睡过床：屏幕正中生成，然后受重力掉下来 ----------
    p.invuln_until = 0.0
    p._die()
    p.revive_at = timebase.now() - 0.01
    pump(p, 0.08)
    cx = p.x + p._win_size()[0] / 2.0
    mid_x = (vl + vr) / 2.0
    mid_y = (vt + vb) / 2.0
    check_true("没睡过床：从屏幕水平正中复活", abs(cx - mid_x) <= 2.0,
               "x=%.1f 屏中=%.1f" % (cx, mid_x))
    check_true("没睡过床：从屏幕垂直中间开始下落",
               p.mode == "fall" and abs(p.y - (mid_y - h / 2.0)) < 90.0,
               "mode=%s y=%.1f 目标=%.1f" % (p.mode, p.y, mid_y - h / 2.0))
    check_true("复活后已排上挖墓碑", p.grave_dig.active or p.grave_dig.grave is not None,
               "state=%s" % p.grave_dig.state)
    x_before = p.x
    pump(p, 0.12)
    check_true("下落期间挖碑逻辑不把角色瞬移到碑旁",
               p.mode in ("fall", "land") and abs(p.x - x_before) < 2.0,
               "mode=%s dx=%.1f" % (p.mode, p.x - x_before))
    p.grave_dig.clear()
    _wait_land(p)
    check_true("落地到地面落脚线", p.mode not in ("fall", "land")
               and abs(p.stand_feet() - p.ground) <= 3.0,
               "mode=%s feet=%.1f ground=%.1f" % (p.mode, p.stand_feet(), p.ground))

    # ---------- 2. 睡过床：记下床的位置当复活点，死后回到床的位置 ----------
    p.x = max(vl + 20.0, min(400.0, vr - w - 20.0))
    p.y = float(p._ground_y())
    p._place()
    p.set_mode("idle")
    p.sleep(False)
    spot = p.sleep_spawn
    check_true("睡觉记录出生点（中心 x + 脚底 y）",
               isinstance(spot, dict)
               and abs(spot["x"] - (p.x + w / 2.0)) < 1.0
               and abs(spot["y"] - p.stand_feet()) < 1.0,
               str(spot))
    check_true("出生点写进存档 state", isinstance(p.state.get("sleep_spawn"), dict)
               and abs(p.state["sleep_spawn"]["x"] - spot["x"]) < 1e-6,
               str(p.state.get("sleep_spawn")))

    # 挪去别处再死；复活应回到床的位置，而不是死亡处 / 屏幕中间
    p.x = max(vl + 20.0, min(900.0, vr - w - 20.0))
    p.y = float(p._ground_y())
    p._place()
    p.invuln_until = 0.0
    p._die()
    p._revive()
    p.grave_dig.clear()
    check_true("睡过床：复活回到上次睡觉处",
               p.mode == "idle"
               and abs((p.x + p._win_size()[0] / 2.0) - spot["x"]) <= 2.0
               and abs(p.stand_feet() - spot["y"]) <= 2.0,
               "mode=%s x=%.1f/%.1f feet=%.1f/%.1f" % (
                   p.mode, p.x + w / 2.0, spot["x"], p.stand_feet(), spot["y"]))

    # ---------- 3. 床在半空（窗口顶）但窗口不在了：从床高度掉下来 ----------
    p.grave_dig.clear()
    p.sleep_spawn = {"x": spot["x"], "y": p.ground - 220.0}
    p._die()
    p._revive()
    p.grave_dig.clear()
    check_true("床位置悬空且平台没了：从床高度掉落",
               p.mode == "fall" and abs((p.y + h) - (p.ground - 220.0)) < 2.0,
               "mode=%s feet=%.1f" % (p.mode, p.y + h))
    _wait_land(p)
    check_true("悬空出生最终落回地面",
               p.mode not in ("fall", "land") and abs(p.stand_feet() - p.ground) <= 3.0,
               "mode=%s" % p.mode)

    info("复活点", "无床 → 屏幕正中(%.0f,%.0f) 掉落；有床 → 回睡觉处" % (mid_x, mid_y))
    close(p)


main()
sys.exit(finish())