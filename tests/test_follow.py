# -*- coding: utf-8 -*-
"""跟随鼠标：只在他闲着的时候才接管方向。

以前跟随那段只排除了拖拽 / 平台 / 战斗，「他自己的事」全被抢：
  · 宁芙那场戏每帧 walk_to(她)，跟随同帧又改 target_x 指向鼠标 —— 一边抖一边挪
  · 捡东西（loot_sys.target）、走位（_fleeing）、散步（_auto_walk）同理
这里把「谁说了算」钉住：他自己的事优先，跟随只填空闲。
"""
import sys
import time

from harness import ROOT, check_true, close, finish, info, pet, pump  # noqa: E402
from deskpet import timebase  # noqa: E402

sys.path.insert(0, ROOT)

import deskpet.app as appmod  # noqa: E402
import deskpet.input_hook as hooks  # noqa: E402


class FakeEvent:
    """一场永远在演的戏：只提供主循环会碰到的 active / tick。"""

    active = True

    def tick(self, t, dt):
        pass


def main():
    real_cursor = appmod.cursor_pos
    p = pet()
    p.x = 400.0
    pump(p, 0.2)
    w, h = p._win_size()

    # ---------- 1. 闲着就朝鼠标走，而且走得连贯 ----------
    p.set_mode("idle")
    p.follow = True
    appmod.cursor_pos = lambda: (1300, 600)
    x0 = p.x
    modes = []
    t0 = timebase.now()
    while timebase.now() - t0 < 1.0:
        p.root.update()
        time.sleep(0.004)
        modes.append(p.mode)
    moved = p.x - x0
    walks = sum(1 for m in modes if m in ("walk", "run"))
    flips = sum(1 for a, b in zip(modes, modes[1:]) if (a == "idle") != (b == "idle"))
    info("跟随", "位移 %.0f px，走/跑 %d 帧，idle 来回切换 %d 次" % (moved, walks, flips))
    check_true("闲着就朝鼠标走", moved > 40, "x %.0f → %.0f" % (x0, p.x))
    check_true("走起来不抖（不反复回 idle）", flips <= 2, "切换 %d 次" % flips)

    # ---------- 2. 他的事优先：有事在身时跟随一动不动 ----------
    real_event = p.event
    p.event = FakeEvent()
    p.set_mode("idle")
    p.x = 400.0
    appmod.cursor_pos = lambda: (1300, 600)
    x0 = p.x
    pump(p, 0.5)
    check_true("戏在演的时候跟随不动", abs(p.x - x0) < 2.0,
               "x %.0f → %.0f，event.active=%s" % (x0, p.x, p.event.active))
    p.event = real_event

    # ---------- 3. 脚下有钱先捡钱，别为了追鼠标把钱丢在那儿 ----------
    for d in list(p.loot):
        try:
            d.destroy()
        except Exception:
            pass
    p.loot.clear()
    p.loot_sys.target = None
    p.loot_sys.next_at = 0.0
    p.set_mode("idle")
    p.x = 700.0
    coin_x = 480.0
    p.drop_loot(coin_x, float(p.ground), "coin")
    appmod.cursor_pos = lambda: (1500, 600)
    x0 = p.x
    saw_target = False
    t0 = timebase.now()
    while timebase.now() - t0 < 1.0:
        p.root.update()
        time.sleep(0.004)
        saw_target = saw_target or p.loot_sys.target is not None
    check_true("有钱先捡钱（跟随让路）", saw_target and p.x < x0 - 10,
               "target=%s x %.0f → %.0f（钱在 %.0f）"
               % (p.loot_sys.target is not None, x0, p.x, coin_x))

    # ---------- 4. 捡到一半不许被跟随自己掐断 ----------
    # 跟随那段以前只判「这段走是不是我起的」，没管当前是不是一次性动作：
    # 蹲下捡东西那一帧 mode 已经是 pickup，跟随照样 set_mode("walk")，
    # 于是捡起动作被顶掉、重来一遍，看着就是「一直捡不起来」。
    # 现在量的是「pickup 有没有被换成走」——start_pickup 每帧都会被 check_pickup
    # 叫一次（里面自己早退），所以不能数它。
    for d in list(p.loot):
        try:
            d.destroy()
        except Exception:
            pass
    p.loot.clear()
    p.loot_sys.target = None
    p.loot_sys.next_at = 0.0
    p.set_mode("idle")
    p.x = 700.0
    p.drop_loot(700.0, float(p.ground), "coin")
    coins_before = p.coins
    cuts = []
    modes = []
    t0 = timebase.now()
    while timebase.now() - t0 < 3.2 and p.coins == coins_before:
        p.root.update()
        time.sleep(0.004)
        if not modes or modes[-1][1] != p.mode:
            modes.append((timebase.now() - t0, p.mode))
    for (ta, ma), (tb, mb) in zip(modes, modes[1:]):
        if ma == "pickup" and mb in ("walk", "run") and tb - ta < 0.2:
            cuts.append("%s@%.2f" % (mb, tb))
    check_true("跟随不掐断捡东西", not cuts and p.coins == coins_before + 1,
               "被打断 %s，金币 %d→%d"
               % (", ".join(cuts) or "无", coins_before, p.coins))

    # ---------- 5. 那条阶梯本身：接管有操作 ＞ 动作 ＞ 向导AI ＞ 接管无操作 ＞ 跟随 ----------
    p.follow = True
    p.set_mode("idle")
    p.takeover = False
    ladder = [("闲着", p._direction_owner(), "follow")]
    p.takeover = True
    ladder.append(("接管、没按键", p._direction_owner(), "takeover"))
    p.keys.add(hooks.VK_D)
    ladder.append(("接管、按着 D", p._direction_owner(), "input"))
    p.keys.clear()
    p.takeover = False
    p.set_mode("curl", 2.0)
    ladder.append(("正在蜷缩", p._direction_owner(), "action"))
    p.set_mode("idle")
    p.battle.active = True
    ladder.append(("打着架", p._direction_owner(), "ai"))
    p.battle.active = False
    bad = ["%s=%s(应 %s)" % (n, got, want) for n, got, want in ladder if got != want]
    check_true("优先级阶梯：跟随垫底", not bad, "；".join(bad) or
               " / ".join("%s→%s" % (n, got) for n, got, _w in ladder))

    p.follow = False
    appmod.cursor_pos = real_cursor
    close(p)


main()
sys.exit(finish())
