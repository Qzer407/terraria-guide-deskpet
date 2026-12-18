# -*- coding: utf-8 -*-
"""迷失女孩事件：出场 -> 靠近触发变身 -> 宁芙追击 -> 挨箭倒下 -> 掉金币。

宁芙按原版 Fighter AI：上限 2 px/tick，只有接触伤害，没有远程、没有冲刺。
所以这里量的是「走过来的速度」和「贴身多久打你一次」。

注意：金币掉了之后向导会立刻去捡（PICKUP_RADIUS 内），所以别在 p.loot 里找，
直接看 p.coins 有没有增加。
"""
import sys
import time

from harness import ROOT, check, check_true, close, finish, info, pet, pump  # noqa: E402
from deskpet import timebase  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import mobs  # noqa: E402
from deskpet.scenes import nymph  # noqa: E402
from deskpet import config as og  # noqa: E402


def main():
    p = pet()
    p.x = 800.0
    pump(p, 0.3)

    ev = p.event
    # 本组只量「向导木箭」的射击/减伤节奏：默认桌宠现在会带雀宝宝，
    # 它的 15 tick 命中会插进 HP 变化里，测得的间隔就不是箭的间隔了。
    # 雀宝宝对宁芙的伤害/击退在 test_minion.py 单独覆盖。
    try:
        p.minion.despawn()
        p.buffs.remove(216)
    except Exception:
        pass
    states = []
    orig_set = ev._set_state

    def spy_set(s):
        states.append((s, round(timebase.now(), 2)))
        return orig_set(s)

    ev._set_state = spy_set

    dropped = []
    orig_drop = p.drop_loot

    def spy_drop(x, y, kind="coin"):
        got = orig_drop(x, y, kind)
        dropped.append(kind)
        return got
    p.drop_loot = spy_drop

    coins0 = p.coins
    check_true("事件能启动", ev.start() or ev.active)
    # 女孩阶段血量 / 防御接线：原版 250 HP / 30 防；木箭 9 撞 30 防保底 1 点。
    check_true("女孩初始血量接线=原版 250", ev.girl_hp == og.LOST_GIRL_HP,
               "hp=%d" % ev.girl_hp)
    check_true("女孩减防按 outgoing 减半口径",
               og.reduce_outgoing(og.ARROW_DMG, og.LOST_GIRL_DEFENSE) == 1,
               "算出 %d" % og.reduce_outgoing(og.ARROW_DMG, og.LOST_GIRL_DEFENSE))

    # 女孩在远处出现，向导看见会自己走过去看 —— 走的过程里一进 TRIGGER 就变身。
    # 这里不手动挪 p.x，纯靠主循环驱动，量的是「有没有真的走过去」。
    cx = p.x + p._win_size()[0] / 2.0
    d0 = abs(ev.x - cx)
    dmin = d0
    t0 = timebase.now()
    while ev.state not in ("fight", "die", "done") and timebase.now() - t0 < 14.0:
        p.root.update()
        time.sleep(0.002)
        cx = p.x + p._win_size()[0] / 2.0
        dmin = min(dmin, abs(ev.x - cx))
    dt_walk = timebase.now() - t0
    info("靠近", "初始 %.0f px -> 最近 %.0f px，走了 %.1fs（变身线 %.0f px）"
         % (d0, dmin, dt_walk, ev._girl_trigger()))
    check_true("向导自己走过去", d0 - dmin > 100, "只缩了近 %.0f px" % (d0 - dmin))
    check_true("靠近触发变身", ev.state in ("fight", "die", "done"), "状态 %s" % ev.state)

    # ---- 追击速度：只量「还离得远」的那一段，贴到身上就会被 gap 钳住 ----
    cx = p.x + p._win_size()[0] / 2.0
    ev.x = cx + 260
    samples = []
    vx_peak = 0.0
    t0 = timebase.now()
    while (timebase.now() - t0 < 2.6 and ev.state == "fight"
           and abs(ev.x - cx) > 60):
        p.root.update()
        time.sleep(0.002)
        # 只在真的位移了才记一笔：主循环 30fps，采样 500Hz，多数采样落在同一帧
        if not samples or ev.x != samples[-1][1]:
            samples.append((timebase.now(), ev.x))
        # 顶速直接读运动速度：原版 Fighter AI 有 0.07 px/tick² 的爬坡，
        # 按位移中位数会被起步加速段拉低；峰值才对应 2 px/tick 上限。
        if ev.mob is not None:
            vx_peak = max(vx_peak, abs(ev.mob.motion.vx))
    if len(samples) > 10:
        # 逐帧差分取中位数：最后几帧会被 gap 钳住慢慢收尾，平均速度会被拉低
        vel = sorted(abs(b[1] - a[1]) / max(1e-6, b[0] - a[0])
                     for a, b in zip(samples, samples[1:]))
        v = vel[len(vel) // 2]
        # 顶速取 spec 里写的（原版 AI_003_Fighters 上限就是 2 px/tick）
        vmax = mobs.SPECS["nymph"].params.get("vmax", og.FIGHT_VMAX)
        expect = og.v(vmax, p.zoom)
        # 位移中位数受爬坡 / 目标撤退影响，只做下限参考；顶速以 vx 峰值为准。
        check_true("宁芙顶速接近 spec 上限（2 px/tick）",
                   vx_peak >= expect * 0.85,
                   "峰值 %.1f / 上限 %.1f px/s，位移中位 %.1f" % (vx_peak, expect, v))
    else:
        check_true("采到宁芙位移", False, "%d 帧" % len(samples))

    # ---- 挨箭：HP 血，0.9 秒一箭 ----
    hps = []
    t0 = timebase.now()
    slaps = 0
    orig_hit = p.hit_by_slime

    def spy_hit(d=0.0, damage=None):
        nonlocal slaps
        slaps += 1
        return orig_hit(d, damage)
    p.hit_by_slime = spy_hit

    last = ev.hp
    hp0 = ev.hp                  # 记录基准：她出场时的血（原版 300）
    # 这一段只量「箭伤多少、多久一箭」：给向导挂无敌。
    # 宁芙现在按原版 2 px/tick 追（以前 1.5 追不上人），35 接触伤害三下就能把
    # 100 血的向导打死 —— 人一倒她就离场，场景收场后 ev.hp 变成 0，下面几条
    # 「每箭稳定掉 1 滴血」会全崩（那量的就不是减伤公式了）。
    p.invuln_until = time.time() + 1e9
    while ev.active and timebase.now() - t0 < 22.0:
        p.root.update()
        time.sleep(0.004)
        if ev.mob is None:       # 她已经收场：别再记 0
            break
        if ev.hp != last:
            hps.append((round(timebase.now() - t0, 2), ev.hp))
            last = ev.hp
    total = timebase.now() - t0
    p.hit_by_slime = orig_hit

    info("状态轨迹", " -> ".join("%s@%.1f" % (s, t - t0) for s, t in states))
    info("挨箭", "%d 下  用时 %.1fs  撞向导 %d 次" % (len(hps), total, slaps))
    # 数值全照原版（用户定的口径）：宁芙 300 HP / 16 防，木弓木箭一发 9 伤，
    # Classic 防御减半：9 - ceil(16/2)=9-8=1，保底 1 点 —— 每箭稳定掉 1 滴血，
    # 22 秒打不死是**正确结果**。这里守的是「减伤公式真的在跑」，不是「必须打死」。
    expected_per = og.reduce_outgoing(og.ARROW_DMG, 16)
    info("每箭伤害", "%d（木弓木箭 %d 伤 - ceil(16/2)=8，保底 1）"
         % (expected_per, og.ARROW_DMG))
    check_true("减伤按 outgoing 减半口径算", expected_per == 1, "算出 %d" % expected_per)
    if hps:
        drop = hp0 - hps[-1][1]
        # 普通箭 9-ceil(16/2)=1 滴；暴击先减防到 1 再 ×2=2 滴，每箭掉 1~2 滴。
        check_true("每箭掉 1~2 滴（暴击减防后翻倍）", len(hps) <= drop <= 2 * len(hps),
                   "%d -> %d，掉 %d 滴 / 挨 %d 箭" % (hp0, hps[-1][1], drop, len(hps)))
    check_true("原版 300 血 22 秒打不死", bool(hps) and hps[-1][1] > 0,
               "剩 %d 血" % (hps[-1][1] if hps else ev.hp))
    if len(hps) > 2:
        gaps = sorted(b[0] - a[0] for a, b in zip(hps, hps[1:]))
        # HP 变化的间隔 = 射击间隔（0.9）+ 可选的「撤退半步」+ 箭飞到她身上的时间。
        # 撤退能不能做要看那一侧还有没有地方（`_begin_retreat` 里 room < 0.4 身位就站着打），
        # 所以这个间隔本来就在 0.9（站桩）~1.9（退了半步）之间摆，不该钉死一个中位数。
        # 原版玩家 15 mph 比宁芙 10 mph 快，撤退后她要追一段才能再扑上来，
        # 挨一扑的硬直 + 这段追路会把间隔顶到 3.7 秒左右 —— 是接触战该有的停顿。
        # 只钉两头：不能快过射击间隔（不然是连发 bug），也不能慢到 5.0 秒（战斗卡住）。
        check_true("挨箭间隔在 0.7~5.0 秒之间（撤退半步 / 挨一扑硬直）",
                   0.70 <= gaps[0] and gaps[-1] <= 5.00,
                   "中位 %.2fs，范围 %.2f~%.2f（共 %d 下）"
                   % (gaps[len(gaps) // 2], gaps[0], gaps[-1], len(hps)))

    pump(p, 1.2)
    info("掉落", "%s" % (dropped,))
    # 她还有血（原版 300 血、一发只扣 1），所以这一局不掉钱是对的：
    # 掉落挂在「血空了」上，不是挂在「打了几箭」上。
    check_true("没打死就不掉钱", not dropped, "实际 %d 件" % len(dropped))
    info("金币", "%s -> %s" % (coins0, p.coins))

    # ---- 站在任务栏 / 窗口上也能遇到她：不再先把自己跳回地面 ----
    from deskpet import win32 as win32mod  # noqa: E402
    PLAT, FAKE = (200, 500, 900, 540), 700001
    real_rect = win32mod.window_rect
    win32mod.window_rect = lambda hwnd: PLAT if hwnd == FAKE else None
    p._perch_candidates = lambda: [(FAKE, PLAT)]
    p._covered_at = lambda *a: False
    p.perch = {"hwnd": FAKE, "rect": PLAT, "until": time.time() + 120}
    p.y = float(PLAT[1] - p._win_size()[1])
    p.set_mode("idle")
    ev.stop()
    started = ev.start()
    check_true("平台上也能遇到迷失女孩", started and ev.active, "start=%s" % started)
    check_true("她出现在平台顶面、人还站在平台上",
               abs(ev.ground - PLAT[1]) < 0.01 and p.perch is not None,
               "她脚 %.0f / 平台顶 %d / perch=%s"
               % (ev.ground, PLAT[1], p.perch is not None))
    check_true("她夹在平台左右边之间", PLAT[0] <= ev.x <= PLAT[2],
               "x %.0f 平台 %s" % (ev.x, PLAT))
    ev.stop()
    p.perch = None
    win32mod.window_rect = real_rect

    ev._set_state = orig_set
    close(p)


main()
sys.exit(finish())
