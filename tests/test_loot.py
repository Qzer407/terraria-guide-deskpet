# -*- coding: utf-8 -*-
"""拾取：走多近才吸、吸的过程中人是不是已经停下了。

之前是「离 187px 就吸」，人物还隔着两个多身位东西就飞起来，
飞行动画和走路动作对不上。现在改成「走到手边（0.55 个身位）才吸」。
"""
import sys
import time

from harness import ROOT, check, check_true, close, finish, info, pet, pump  # noqa: E402

sys.path.insert(0, ROOT)

import main  # noqa: E402
from deskpet import app as petapp  # noqa: E402
from deskpet import config as og  # noqa: E402
from deskpet import input_hook  # noqa: E402


def main_():
    p = pet()
    p.x = 700.0
    pump(p, 0.3)
    w = p._win_size()[0]
    cx = p.x + w / 2
    # 原版拾取框：玩家 hitbox 半宽 10 + defaultItemGrabRange 42 = 52 游戏 px，乘世界缩放
    reach = (og.PLAYER_HITBOX_W / 2.0 + og.ITEM_GRAB_RANGE) * p.k
    info("窗口", "%d px，吸附半宽 %.1f px（%.2f 身位）" % (w, reach, reach / w))

    # 别让它自己走过去捡，这里只测「什么时候吸」
    p.next_loot_at = time.time() + 1e9

    # --- 远处（3 倍拾取半宽）不该吸 ---
    far = p.drop_loot(cx + reach * 3.0, p.ground, "coin")
    pump(p, 0.6)
    check_true("远处不吸", not getattr(far, "in_flight", False),
               "距离 %.0f px，上限 %.0f" % (reach * 3.0, reach))
    check_true("远处也没消失", far in p.loot)

    # --- 挪进吸附半径就该吸 ---
    far.move_to(cx + reach * 0.6 - far.size / 2, far.base_y)
    t0 = time.perf_counter()
    fly_seen = None
    while time.perf_counter() - t0 < 0.3 and not getattr(far, "in_flight", False):
        p.root.update()
        time.sleep(0.004)
        if far.in_flight and p._flying and fly_seen is None:
            fly_seen = p._flying[0]["fly"]
    check_true("走到手边才吸", getattr(far, "in_flight", False))
    if fly_seen is None and p._flying:
        fly_seen = p._flying[0]["fly"]

    # --- 吸完：进兜、从地上消失、总时长对得上 ---
    coins0 = p.coins
    t1 = time.perf_counter()
    # 顺手盯住两段的分界：① 东西还在飞的时候**不许**抬手（不然就是空手举起来）
    saw_stage1 = saw_stage2 = False
    lay_bad = ""
    while far in p.loot and time.perf_counter() - t1 < 2.5:
        p.root.update()
        time.sleep(0.004)
        f = next((x for x in p._flying if x["dot"] is far), None)
        if f is None:
            continue
        if f["stage"] == 1:
            saw_stage1 = True
            if p.mode == "pickup" and not lay_bad:
                lay_bad = "东西还在半路，人已经抬手了"
        else:
            saw_stage2 = True
            if p.mode != "pickup" and not lay_bad:
                lay_bad = "东西到手了，动作却没开始"
    cost = time.perf_counter() - t1
    check_true("吸完从地上消失", far not in p.loot)
    check_true("落了袋", p.coins > coins0, "%d -> %d" % (coins0, p.coins))
    # 0.22 吸到手边 + 3/9 抬手抓 + 0.10 定格 = 0.653，再加轮询误差
    check("吸附全程", 0.65, cost, 0.20, "s", "0.22 吸 + 0.333 抬手 + 0.10 定格")

    # --- 先后顺序契约：先吸到手边，再抬手；不能一边吸一边已经举着 ---
    check_true("先吸到手边再抬手", saw_stage1 and saw_stage2 and not lay_bad,
               lay_bad or "stage1 时 idle、stage2 时才 pickup")
    check("吸的时长", petapp.PICKUP_FLY, fly_seen or -1, 0.01, "s",
          "fly 必须 == PICKUP_FLY")

    # --- 手里那件必须画在立绘**之上** ---
    # 掉落物原本是个独立的 topmost 小窗口：点一下桌宠 / 拖一下它，主窗口就跑到
    # 小窗口上面，硬币变成「压在手下」。现在 stage2 改成画在主画布上并 tag_raise。
    c5 = p.drop_loot(cx + 6, p.ground, "coin")
    t6 = time.perf_counter()
    above = False
    layer_note = "没等到 stage2"
    while c5 in p.loot and time.perf_counter() - t6 < 2.5:
        p.root.update()
        time.sleep(0.004)
        if p._hand_item is not None and p.sprite_item is not None:
            order = list(p.canvas.find_all())
            if p._hand_item in order and p.sprite_item in order:
                hi = order.index(p._hand_item)
                si = order.index(p.sprite_item)
                above = hi > si
                layer_note = "hand@%d sprite@%d" % (hi, si)
                if above:
                    break
    check_true("手里那件画在立绘之上", above, layer_note)

    # --- 掉两枚：一次抬手只抓一件，剩下的排队（不再一起飞） ---
    c1 = p.drop_loot(cx + 8, p.ground, "coin")
    c2 = p.drop_loot(cx + 16, p.ground, "coin")
    flying_max = 0
    t2 = time.perf_counter()
    while time.perf_counter() - t2 < 2.5 and (c1 in p.loot or c2 in p.loot):
        p.root.update()
        time.sleep(0.004)
        flying_max = max(flying_max, sum(1 for d in p.loot if d.in_flight))
    check("一次只抓一件", 1, flying_max, 0, "件", "两枚金币串行，不并发")
    check_true("两枚都收了", c1 not in p.loot and c2 not in p.loot)

    # --- 接管时：拾取动作必须能播完，不能被接管主循环顶成 idle/walk ---
    # 接管的主循环每帧按按键算 want 再 set_mode，pickup 不在一次性动作白名单里时
    # 一动就被覆盖 —— 表现就是「接管理根本没有捡东西的动作」。
    p.takeover = True
    p.keys.clear()
    c3 = p.drop_loot(cx + 6, p.ground, "coin")
    first = last = None
    t3 = time.perf_counter()
    while c3 in p.loot and time.perf_counter() - t3 < 3.0:
        p.root.update()
        time.sleep(0.004)
        if p.mode == "pickup":
            now = time.perf_counter()
            first = first or now
            last = now
    dur = (last - first) if first else 0.0
    check("接管时也播拾取动作", 0.33, dur, 0.16, "s", "至少撑过整个抬手动作")
    check_true("接管时东西也进兜", p.coins > 0)

    # --- 接管时按方向键：动作立刻结束，东西直接进兜，别把人钉住 ---
    c4 = p.drop_loot(cx + 6, p.ground, "coin")
    t4 = time.perf_counter()
    while p.mode != "pickup" and time.perf_counter() - t4 < 2.0:
        p.root.update()
        time.sleep(0.004)
    started = p.mode == "pickup"
    p.keys.add(input_hook.VK_D)
    t5 = time.perf_counter()
    while p.mode == "pickup" and time.perf_counter() - t5 < 0.6:
        p.root.update()
        time.sleep(0.004)
    stuck = p.mode == "pickup"
    p.keys.discard(input_hook.VK_D)
    check_true("接管时按方向键能中断动作", started and not stuck,
               "动作开始 %s，0.6 秒内退出 %s" % (started, not stuck))
    check_true("中断时东西也进兜", c4 not in p.loot, "还在 %s" % (c4 in p.loot))

    # --- 接管时吃苹果：按方向键也得松口，人要走不能被 1.5 秒的吃东西钉住 ---
    p.feed()
    time.sleep(0.05)
    p.root.update()
    started_eat = p.mode == "eat"
    p.keys.add(input_hook.VK_D)
    t6 = time.perf_counter()
    while p.mode == "eat" and time.perf_counter() - t6 < 0.6:
        p.root.update()
        time.sleep(0.004)
    stuck_eat = p.mode == "eat"
    p.keys.discard(input_hook.VK_D)
    check_true("接管时按方向键能中断吃东西", started_eat and not stuck_eat,
               "开始 %s，0.6 秒内退出 %s" % (started_eat, not stuck_eat))
    check_true("中断后苹果从画布上收走", p.food_item is None)

    # --- 接管时点左键射箭：吃 / 摸头这些也得让路 ---
    p.feed()
    time.sleep(0.05)
    p.root.update()
    started_eat2 = p.mode == "eat"
    p._click = (p.x + 300.0, p.y + 40.0)
    t7 = time.perf_counter()
    while p.mode == "eat" and time.perf_counter() - t7 < 0.6:
        p.root.update()
        time.sleep(0.004)
    check_true("接管时点左键能顶掉吃东西", started_eat2 and p.mode != "eat",
               "开始 %s，现在 %s" % (started_eat2, p.mode))
    p._click = None

    # --- 动作播到一半切接管：画布上不许留残影 ---
    p.set_mode("idle")
    p.feed()
    time.sleep(0.05)
    p.root.update()
    had_apple = p.food_item is not None
    # 走菜单那条路（接管开关）；钩子换成假的，别真去装全局键盘钩子
    p.hook.install = lambda: True
    p.hook.uninstall = lambda: None
    p.takeover = False
    p.takeover_var.set(True)
    p._toggle_takeover()
    check_true("切接管时收掉半只苹果", had_apple and p.food_item is None,
               "切之前有苹果 %s，切之后 %s" % (had_apple, p.food_item))

    # --- 接管下菜单动作由 tests/test_takeover.py 统一验：能播、一动手就让路 ---
    p.takeover = False

    # --- 每个掉落物种类都要有到手结算（含 11 种墓碑物品）---
    from deskpet import paths as pp
    known_no_settle = set()
    for kind in pp.LOOT:
        check_true("掉落物 %s 有到手结算" % kind,
                   kind in p.loot_sys.take or kind in known_no_settle,
                   "未接 take 且不在已知清单")
    _before_tomb = p.tombstones
    _fake = type("D", (), {"kind": "tombstone_6"})()
    p.loot_sys.take_tombstone(_fake)
    check_true("收墓碑物品计数 +1", p.tombstones == _before_tomb + 1,
               "%s -> %s" % (_before_tomb, p.tombstones))

    close(p)


main_()
sys.exit(finish())
