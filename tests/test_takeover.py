# -*- coding: utf-8 -*-
"""接管 × 菜单动作：接管里动作能整段播，玩家一动手立刻交还。

以前接管主循环每帧按按键重算 want 再 set_mode，菜单里的动作起一帧就被顶回
idle（点了没反应）；后来的改法是「接管时干脆不吃这些指令」，同样等于点不动。
现在统一成：动作照播，但 A/D / 空格 / S / 左键任意一个落下就当场收摊。
"""
import sys
import time

from harness import check_true, close, finish, info, pet  # noqa: E402
from deskpet import timebase  # noqa: E402

import deskpet.input_hook as input_hook  # noqa: E402


def tick(p, sec, until=None):
    """跑 sec 秒；给了 until 就一到条件成立立刻返回 True。"""
    t_end = timebase.now() + sec
    while timebase.now() < t_end:
        try:
            p.root.update()
        except Exception:
            return False
        if until is not None and until():
            return True
        time.sleep(0.004)
    return True if until is None else bool(until())


def press(p, vk, sec=0.4, until=None):
    p.keys.add(vk)
    ok = tick(p, sec, until)
    p.keys.discard(vk)
    return ok


def main_():
    p = pet()
    # 真去装全局钩子会在测试机上抢键盘，换成假的；要走的是 _toggle_takeover 本身
    p.hook.install = lambda: True
    p.hook.uninstall = lambda: None
    p.takeover_var.set(True)
    p._toggle_takeover()
    info("接管", p.takeover)

    # ---- 蜷成一团：能卷，一按方向键就站起来走 ----
    p.set_mode("idle")
    p.curl_up()
    tick(p, 1.2, lambda: p.mode == "curl")
    check_true("接管里能蜷起来", p.mode == "curl", "mode=%s" % p.mode)
    ok = press(p, input_hook.VK_D, 0.9, lambda: p.mode == "walk")
    check_true("蜷着时按 D 立刻交还", ok, "mode=%s" % p.mode)

    # ---- 打个滚 ----
    p.set_mode("idle")
    p.roll()
    tick(p, 1.2, lambda: p.mode == "roll")
    check_true("接管里能打滚", p.mode == "roll", "mode=%s" % p.mode)
    ok = press(p, input_hook.VK_A, 0.9, lambda: p.mode == "walk")
    check_true("打滚时按 A 立刻交还", ok, "mode=%s" % p.mode)

    # ---- 睡觉：睡着不走，按一下键就醒 ----
    p.set_mode("idle")
    p.sleep()
    tick(p, 1.2, lambda: p.mode == "sleep")
    check_true("接管里能睡", p.mode == "sleep", "mode=%s" % p.mode)
    ok = press(p, input_hook.VK_D, 0.9, lambda: p.mode == "walk")
    check_true("睡着时按键就醒", ok, "mode=%s" % p.mode)

    # ---- 摸摸头 ----
    p.set_mode("idle")
    p.pet_head()
    tick(p, 1.2, lambda: p.mode == "pet")
    check_true("接管里能摸头", p.mode == "pet", "mode=%s" % p.mode)
    ok = press(p, input_hook.VK_D, 0.9, lambda: p.mode == "walk")
    check_true("摸头时按 D 立刻交还", ok, "mode=%s" % p.mode)

    # ---- 散步：自己不按键也会走过去，到了回 idle ----
    p.set_mode("idle")
    p.wander()
    p.target_x = p.x + 40.0          # 目标写近一点，别真等到屏幕那头
    started = p.mode in ("walk", "turn")
    x0 = p.x
    ok = tick(p, 3.5, lambda: p.mode == "idle" and abs(p.x - x0) > 15)
    moved = abs(p.x - x0)
    check_true("接管里能自己散步", started and moved > 15 and ok,
               "起步 %s，挪了 %.0f px，收尾 %s" % (started, moved, p.mode))

    # ---- 散步途中一按方向键：立刻改由按键驱动，松手就站住 ----
    p.set_mode("idle")
    p.wander()
    p.target_x = p.x + 400.0         # 一个走不完的目标
    tick(p, 0.25)
    press(p, input_hook.VK_A, 0.3)
    tick(p, 0.1)
    # 原版松手后按 runSlowdown=0.2 px/tick² 滑停，0.1s 时还在减速是正常的
    x_a = p.x
    tick(p, 0.5)
    check_true("散步被打断后松手按原版减速停下",
               p.mode == "idle" and abs(p.x - x_a) < 3.0
               and abs(p.vx_tick) < 1e-4,
               "mode=%s，松手后又挪了 %.1f px，vx_tick=%.3f"
               % (p.mode, p.x - x_a, p.vx_tick))

    # ---- 接管里点左键射箭时，吃东西也得让路（test_loot 里已验，这里补摸头） ----
    p.set_mode("idle")
    p.pet_head()
    tick(p, 0.4, lambda: p.mode == "pet")
    p._click = (p.x + 260.0, p.y + 30.0)
    ok = tick(p, 1.0, lambda: p.mode != "pet")
    p._click = None
    check_true("摸头时点左键也能打断", ok, "mode=%s" % p.mode)

    # ---- 回到不接管：动作、散步都照旧 ----
    p.takeover_var.set(False)
    p._toggle_takeover()
    p.set_mode("idle")
    p.curl_up()
    tick(p, 0.8, lambda: p.mode == "curl")
    non_takeover_curl = p.mode == "curl"
    p.set_mode("idle")
    p.wander()
    non_takeover_walk = p.mode in ("walk", "turn")
    check_true("不接管时动作照旧", non_takeover_curl and non_takeover_walk,
               "curl=%s wander=%s" % (non_takeover_curl, non_takeover_walk))

    close(p)


main_()
sys.exit(finish())
