# -*- coding: utf-8 -*-
"""拾取机制 = 原版 Player.GrabItems 逐 60Hz tick 复刻；投喂 = 原版 useStyle==2 吃食物动画。"""
import math
import sys
import time

from harness import ROOT, check, check_true, close, finish, info, pet, pump  # noqa: E402
from deskpet import timebase  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import app as petapp  # noqa: E402
from deskpet import art, config as og, input_hook, loot, player_rig, sprite  # noqa: E402


def _step_until_gone(p, dot, max_ticks=60):
    n = 0
    while dot in p.loot and n < max_ticks:
        p.loot_sys._step_tick()
        n += 1
    return n


def _clear_dots(p):
    for d in list(p.loot_sys.dots):
        try:
            d.destroy()
        except Exception:
            pass
    p.loot_sys.dots.clear()
    p.loot_sys.flying = []
    p.loot_sys.target = None


def main_():
    p = pet()
    p.x = 700.0
    p.y = p._ground_y()
    p._place()
    pump(p, 0.2)
    p.loot_sys.next_at = time.time() + 1e9
    w = p._win_size()[0]
    cx = p.x + w / 2
    k = p.k

    # ---------- 1. 原版常量与判定框 ----------
    info("常量", "grabRange=%s speed=%s max=%s pullX=%s itemHitbox=%s"
         % (loot.ITEM_GRAB_RANGE, loot.ITEM_GRAB_SPEED,
            loot.ITEM_GRAB_SPEED_MAX, loot.ITEM_PULL_SPEED_X,
            loot.WORLD_ITEM_HITBOX))
    check_true("defaultItemGrabRange=42", loot.ITEM_GRAB_RANGE == 42.0)
    check_true("itemGrabSpeed=0.45", loot.ITEM_GRAB_SPEED == 0.45)
    check_true("itemGrabSpeedMax=4", loot.ITEM_GRAB_SPEED_MAX == 4.0)
    check_true("PullItem_Common(0.75)", loot.ITEM_PULL_SPEED_X == 0.75)
    check_true("WorldItem hitbox 16x16", loot.WORLD_ITEM_HITBOX == 16.0)
    check_true("旧串行拾取常量/动作已移除",
               not hasattr(petapp, "PICKUP_FLY")
               and "pickup" not in sprite.CLIPS
               and not hasattr(petapp.DeskPet, "EAT_BITE"))
    _k, _pcx, _pcy, prect = p.loot_sys._player_geom()
    check("玩家 hitbox 宽 20k", 20.0 * k, prect[2] - prect[0], 0.01, "px")
    check("玩家 hitbox 高 42k", 42.0 * k, prect[3] - prect[1], 0.01, "px")

    # ---------- 2. 与玩家 hitbox 直接相交 → 立即 PickupItem，无抬手动画 ----------
    c0 = p.coins
    direct = p.loot_sys.drop(int(cx), int(p.ground), "coin")
    p.set_mode("walk")                      # 边走到边吸：原版允许，不能把动作顶成 pickup
    t0 = timebase.now()
    while direct in p.loot and timebase.now() - t0 < 0.5:
        p.root.update()
        time.sleep(0.004)
    check_true("hitbox 相交立即进兜", direct not in p.loot and p.coins == c0 + 1,
               "coins %d -> %d, 还在=%s" % (c0, p.coins, direct in p.loot))
    check_true("拾取不切 pickup 动作/不占手", p.mode != "pickup" and not hasattr(p.loot_sys, "hand_item"),
               "mode=%s" % p.mode)
    p.set_mode("idle")

    # ---------- 3. 外扩 42k 内：PullItem_Common 首 tick 数值 ----------
    d = p.loot_sys.drop(int(cx + 40), int(p.ground), "coin")
    d.vx = 0.0
    d.vy = 0.0
    p.loot_sys._prev_cx = p.x + w / 2.0
    p.loot_sys._step_tick()
    check("首 tick X 加速度 = -0.45", -0.45, d.vx, 0.001, "px/tick")
    check("首 tick Y 加速度 = -0.45", -0.45, d.vy, 0.001, "px/tick")
    check("同 tick WorldItem.Update 已按速度位移 X", -0.45 * k,
          d.x - (cx + 40 - d.size / 2.0), 0.02, "px")
    # 原版在速度反向时额外制动 0.45*0.75（一次 pull 最多 -0.7875）
    d.vx = 1.0
    d.vy = 0.0
    p.loot_sys._pull_common(d, cx, 0.0, 0.0)   # 玩家在左 → 物体会被往左拉
    check("反向 X 额外制动 0.45*0.75", 1.0 - 0.45 - 0.45 * 0.75, d.vx, 1e-6, "px/tick")
    # 上限 overshoot 与原版一致：条件 < 4，3.9 再加 0.45 → 4.35 后不再加
    d.vx = 3.9
    p.loot_sys._pull_common(d, cx + 1000.0, 0.0, 0.0)
    check("速度 3.9 → 4.35（原版 overshoot）", 4.35, d.vx, 1e-6, "px/tick")
    p.loot_sys._pull_common(d, cx + 1000.0, 0.0, 0.0)
    check("到 4.35 后不再加", 4.35, d.vx, 1e-6, "px/tick")

    # ---------- 4. 多件同时吸：不串行、不抬手，全部独立结算 ----------
    _clear_dots(p)
    p.set_mode("idle")
    c1 = p.coins
    a = p.loot_sys.drop(int(cx + 42), int(p.ground), "coin")
    b = p.loot_sys.drop(int(cx + 46), int(p.ground), "coin")
    p.loot_sys._prev_cx = p.x + w / 2.0
    p.loot_sys._step_tick()
    check_true("两件同 tick 同时进入牵引",
               len(p.loot_sys.flying) == 2 and a in p.loot_sys.flying
               and b in p.loot_sys.flying,
               "flying=%d" % len(p.loot_sys.flying))
    n = 0
    while (a in p.loot or b in p.loot) and n < 80:
        p.loot_sys._step_tick()
        n += 1
    check_true("多件并发都被原版速度吸进兜",
               a not in p.loot and b not in p.loot and p.coins == c1 + 2,
               "ticks=%d coins %d->%d" % (n, c1, p.coins))
    check_true("牵引过程从未切 pickup", p.mode == "idle", "mode=%s" % p.mode)

    # ---------- 5. 玩家速度参与 PullItem_Common 上限（边走边吸） ----------
    _clear_dots(p)
    p.x = 700.0
    p._place()
    w = p._win_size()[0]
    cx = p.x + w / 2
    m = p.loot_sys.drop(int(cx + 46), int(p.ground), "coin")
    m.vx = 0.0
    m.vy = 0.0
    p.loot_sys._prev_cx = cx
    p.x += 2.0 * k                         # 向右走 2 游戏 px / tick
    cx2 = p.x + w / 2
    p.loot_sys._step_tick()
    check("player.velocity.X 进入 X 上限：-4+2=-2",
          -0.45, m.vx, 1e-6, "px/tick（首 tick 仍为 -0.45）")
    m.vx = -1.9
    p.loot_sys._prev_cx = cx2
    p.x += 2.0 * k
    # 手动以 player_vx=2 调一次公式：vx(-1.9) > -2 → 再减 0.45
    m.vx = -1.9
    p.loot_sys._pull_common(m, p.x + w / 2, 0.0, 2.0)
    check("player_vx 影响拉速上限", -1.9 - 0.45, m.vx, 1e-6, "px/tick")
    _clear_dots(p)

    # ---------- 6. 离开抓取范围会落回原地面；范围外不吸 ----------
    p.x = 700.0
    p._place()
    w = p._win_size()[0]
    cx = p.x + w / 2
    far = p.loot_sys.drop(int(cx + (52.0 + 20.0) * k), int(p.ground), "coin")
    p.loot_sys._prev_cx = cx
    for _ in range(5):
        p.loot_sys._step_tick()
    check_true("外扩 42k 之外不吸", far.vx == 0.0 and far.vy == 0.0
               and not far.in_flight, "vx=%.2f vy=%.2f" % (far.vx, far.vy))
    # 把它抬高并给一点速度，再让玩家走远：应受重力落回 floor
    far.y -= 40.0
    far.vy = -1.0
    far.in_flight = True
    p.x = 100.0
    p._place()
    p.loot_sys._prev_cx = p.x + w / 2
    for _ in range(120):
        p.loot_sys._step_tick()
        if not far.in_flight:
            break
    check("离开范围后重力落回地面", far.base_y, far.y, 0.01, "px")
    check_true("落回后速度清零", abs(far.vx) < 1e-6 and abs(far.vy) < 1e-6)
    _clear_dots(p)

    # ---------- 7. 原版吃苹果动画（useStyle==2，17 tick @60fps） ----------
    seq, fps, loop, poser = sprite.CLIPS["eat"]
    check_true("eat=17 帧 @60fps 不循环", len(seq) == 17 and fps == 60.0 and not loop)
    rows = [poser(i, len(seq))["eat_row"] for i in range(len(seq))]
    check_true("composite arm 4 档伸缩：5/4/4/4",
               rows == [0] * 5 + [1] * 4 + [2] * 4 + [3] * 4, str(rows))
    check("原版 useTime 17 tick", og.EAT_TIME, 17.0 / 60.0, 1e-9, "s")
    # 4 档姿态图确实不同，且苹果随 4 档靠近嘴部（含左右镜像）
    frames = [art.render(form="ash", size=64, flip=True, eat_row=r) for r in range(4)]
    red_counts = []
    for r, fr in enumerate(frames):
        px = fr.load()
        red = sum(1 for yy in range(fr.height) for xx in range(fr.width)
                  if px[xx, yy][3] > 0 and px[xx, yy][0] > 140
                  and px[xx, yy][0] > px[xx, yy][1] * 1.8)
        red_counts.append(red)
    check_true("4 档都画出了原版苹果（红色像素）",
               all(c > 30 for c in red_counts), str(red_counts))
    check_true("4 档姿态渲染互不相同",
               len({fr.tobytes() for fr in frames}) == 4)
    for r in range(4):
        pair = player_rig.eat_layers(r, appearance=None, use_current=False)
        check_true("eat_layers row%d 返回 (身体,前臂) 40x56" % r,
                   pair is not None and pair[0].size == (40, 56) and pair[1].size == (40, 56))
    left = art.render(form="ash", size=64, flip=False, eat_row=0)
    right = art.render(form="ash", size=64, flip=True, eat_row=0)
    check_true("吃东西支持左右朝向", left.tobytes() != right.tobytes())

    # ---------- 8. 投喂流程：起手同 tick 结算、扣苹果；动画继续 17 tick ----------
    p.apples = 3
    p.hunger = 40.0
    p.mood = 50.0
    p.intimacy = 0.0
    p.set_mode("idle")
    p.feed()
    check_true("投喂切到 eat 且时长=17tick",
               p.mode == "eat" and abs((p.mode_until - p.mode_t0) - og.EAT_TIME) < 1e-3)
    check_true("点击瞬间已按原版起手结算（Well Fed/苹果-1）",
               abs(p.hunger - 66.0) < 1e-6 and abs(p.mood - 58.0) < 1e-6
               and p.intimacy == 1 and p.apples == 2,
               "hunger=%.1f mood=%.1f apples=%d" % (p.hunger, p.mood, p.apples))
    check_true("苹果不再走独立画布图层（画进玩家立绘）", p.food_item is None)
    pump(p, 0.12)
    check_true("0.12s 仍在吃动画中且不重复结算",
               p.mode == "eat" and abs(p.hunger - 66.0) < 1e-6 and p.apples == 2,
               "mode=%s hunger=%.1f apples=%d" % (p.mode, p.hunger, p.apples))
    pump(p, 0.30)
    check_true("17 tick 后回 idle，数值保持",
               p.mode == "idle" and abs(p.hunger - 66.0) < 1e-6
               and abs(p.mood - 58.0) < 1e-6 and p.intimacy == 1 and p.apples == 2,
               "mode=%s hunger=%.1f mood=%.1f apples=%d"
               % (p.mode, p.hunger, p.mood, p.apples))
    # 中途打断：原版起手已结算并扣苹果，打断只掐动画不回滚物品
    p.hunger = 40.0
    p.mood = 50.0
    p.apples = 2
    p.takeover = True
    p.keys.clear()
    p.feed()
    pump(p, 0.05)
    p.keys.add(input_hook.VK_D)
    t1 = timebase.now()
    while p.mode == "eat" and timebase.now() - t1 < 0.4:
        p.root.update()
        time.sleep(0.004)
    p.keys.discard(input_hook.VK_D)
    p.takeover = False
    check_true("吃东西被方向键打断：动画结束但起手效果保留",
               p.mode != "eat" and abs(p.hunger - 66.0) < 1e-6
               and p.apples == 1,
               "mode=%s hunger=%.1f apples=%d" % (p.mode, p.hunger, p.apples))

    # ---------- 8.5 铜币满 100 自动进位银币（原版 DoCoins） ----------
    _clear_dots(p)
    p.set_mode("idle")
    p.x = 700.0
    p._place()
    w = p._win_size()[0]
    cx = p.x + w / 2
    p.inventory.set_coin_value(99)
    last_coin = p.loot_sys.drop(int(cx), int(p.ground), "coin")
    t_coin = timebase.now()
    while last_coin in p.loot and timebase.now() - t_coin < 0.5:
        p.root.update()
        time.sleep(0.004)
    check_true("第 100 枚铜币拾取后进位成 1 银，不掉在脚下残留",
               last_coin not in p.loot and p.coins == 100
               and p.inventory.coins[2] == {"id": "silver_coin", "count": 1}
               and p.inventory.coins[3] is None,
               "coins=%s in_loot=%s" % (p.inventory.coins, last_coin in p.loot))
    # 兼容旧档里已经存成铜币 100 的情况：再捡 1 铜也会进位成 1 银 1 铜
    p.inventory.coins[2] = None
    p.inventory.coins[3] = {"id": "copper_coin", "count": 100}
    legacy_coin = p.loot_sys.drop(int(cx), int(p.ground), "coin")
    t_coin = timebase.now()
    while legacy_coin in p.loot and timebase.now() - t_coin < 0.5:
        p.root.update()
        time.sleep(0.004)
    check_true("旧档铜币 100 再捡 1 枚 → 1 银 1 铜且清掉掉落物",
               legacy_coin not in p.loot and p.coins == 101
               and p.inventory.coins[2] == {"id": "silver_coin", "count": 1}
               and p.inventory.coins[3] == {"id": "copper_coin", "count": 1},
               "coins=%s in_loot=%s" % (p.inventory.coins, legacy_coin in p.loot))

    # ---------- 9. 掉落物种类结算齐全 ----------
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