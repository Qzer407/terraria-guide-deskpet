# -*- coding: utf-8 -*-
"""战斗节奏：开火间隔、总时长、是否真能打死、向导会不会被一路推着跑。

这一项当初出过两次问题，都是「数值对、观感不对」：
  · 开火条件写错 -> 间隔 2.6 秒抽风，贴脸又突变 0.5 秒连发
  · 有 _kite 后撤 -> 史莱姆永远追不上，等于打靶
所以这里把时间线整个录下来，间隔看中位数（偶发一次被走位打断不算失败）。
"""
import sys
import time

from harness import ROOT, check, check_true, close, finish, info, pet, pump  # noqa: E402
from deskpet import timebase  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import config as og  # noqa: E402
from deskpet import mobs  # noqa: E402
from deskpet import world  # noqa: E402
from deskpet.combat import projectile  # noqa: E402


def main():
    p = pet()
    p.x = 700.0
    pump(p, 0.3)

    b = p.battle
    shots = []
    hits = []
    slaps = []
    # 重构后箭和命中都收进了通用层，spy 打在类上，实例照常走原逻辑
    orig_shoot = projectile.Arrows.shoot_at
    orig_hit = mobs.Mob.on_hit

    def spy_shoot(self, hx, hy, tx, ty):
        shots.append(timebase.now())
        return orig_shoot(self, hx, hy, tx, ty)

    def spy_hit(self, x, y, damage=None):
        hits.append(timebase.now())
        return orig_hit(self, x, y, damage)

    def spy_slap(dist, damage=None, **kw):
        slaps.append(timebase.now())
        return orig_slap(dist, damage, **kw)

    orig_slap = p.hit_by_mob
    projectile.Arrows.shoot_at = spy_shoot
    mobs.Mob.on_hit = spy_hit
    p.hit_by_mob = spy_slap

    # 走位：位移量会被「被撞到」打断，不稳定，所以直接数 walk_to 成功调用了几次
    # （走位、凑近都走 walk_to；这一场里只有走位会调它）
    kites = []
    orig_walk = p.walk_to

    def spy_walk(tx, min_gap=24.0):
        ok = orig_walk(tx, min_gap)
        if ok:
            kites.append(tx)
        return ok
    p.walk_to = spy_walk

    x_at_start = p.x
    t0 = timebase.now()
    # 固定史莱姆：本用例的时长/箭数/位移断言都按史莱姆（HP25/防2，4 箭）写。
    # 不传 spec 会走 random_mob_key，夜里偏刷僵尸（HP45/防6，约 15 箭），与基准不符。
    b.start("slime")
    dist0 = abs(b.mob.x - (p.x + p._win_size()[0] / 2))
    while b.active and timebase.now() - t0 < 25.0:
        p.root.update()
        time.sleep(0.004)
    total = timebase.now() - t0
    drift = abs(p.x - x_at_start)

    projectile.Arrows.shoot_at = orig_shoot
    mobs.Mob.on_hit = orig_hit
    p.hit_by_mob = orig_slap
    p.walk_to = orig_walk

    info("出场距离", "%.0f px（射程 %.0f）" % (dist0, b.ai.range))
    info("开火次数", "%d  命中 %d  撞到向导 %d 次" % (len(shots), len(hits), len(slaps)))
    if len(shots) > 1:
        gaps = sorted(b - a for a, b in zip(shots, shots[1:]))
        info("开火时刻", "、".join("%.2fs" % (t - t0) for t in shots))
        info("开火间隔", "、".join("%.2f" % g for g in gaps))
        # Item.cs case 3480 木弓 useTime = 25 tick = 0.4167s（旧 0.9 是手感值）
        check("开火间隔(中位)", og.BOW_USE, gaps[len(gaps) // 2], 0.14, "s")
    else:
        check_true("至少开两枪", False, "只开了 %d 枪" % len(shots))

    dead = b.mob is None or b.mob.dead
    check_true("把史莱姆打死", len(hits) > 0 and dead, "剩血 %s" % (b.mob.hp if b.mob else "已收场"))
    check("战斗总时长", 4.9, total, 2.6, "s", "4 箭 + 倒下 1 秒")

    # 走位/拉扯是贴脸才触发的条件行为：史莱姆刷得远、或被速杀（4 箭内射死）时，
    # 向导根本没退成，kites 为 0 属正常，不当失败。这里只记录次数。
    # 真正硬守的是「不会一路退到天边」：位移上限 8 身位。
    w = p._win_size()[0]
    info("走位次数", "%d 次，一步 %.0f px" % (len(kites), w * 0.55))
    check_true("走位没跑远", drift <= w * 8.0, "位移 %.1f px" % drift)
    info("被撞", "%d 次" % len(slaps))

    # --- 打赢之后：战利品按原版 GrabItems 直接进兜，**不要任何附赠动作** ---
    # 原版拾取没有抬手/伏身动画：hitbox 相交立即 PickupItem，所以只允许
    # 「走 → 站 → 落地/转身」，绝不能出现 pickup/挥拳/庆祝。
    p.next_loot_at = time.time() + 1e9
    coins_before = p.coins
    p.drop_loot(p.x + p._win_size()[0] / 2, p.ground, "coin")
    seq = []
    t1 = timebase.now()
    while p.coins == coins_before and timebase.now() - t1 < 1.5:
        p.root.update()
        time.sleep(0.004)
        if not seq or seq[-1] != p.mode:
            seq.append(p.mode)
    picked = p.coins > coins_before
    t2 = timebase.now()
    while timebase.now() - t2 < 0.6:
        p.root.update()
        time.sleep(0.004)
        if not seq or seq[-1] != p.mode:
            seq.append(p.mode)
    info("收尾动作序列", " -> ".join(seq[-8:]))
    extra = [m for m in seq if m not in ("idle", "walk", "run", "land", "turn")]
    check_true("收尾原版拾取直接进兜", picked, "coins %d -> %d" % (coins_before, p.coins))
    check_true("捡完没有附赠动作（无 pickup/攻击/庆祝）", not extra,
               "序列：" + " -> ".join(seq[-8:]) + "，多的：%s" % extra)

    # 菜单点「叫一只史莱姆来」：不管几点都必须是史莱姆。
    # 按系统时钟挑怪是「随机刷怪」那条的事（以前这里没传 spec，晚上一点蹦只僵尸出来）。
    b = p.battle
    if b.active:
        b.stop()
        pump(p, 0.2)
    real_night = world.is_night
    world.is_night = lambda *a, **k: True
    p.summon_slime()
    pump(p, 0.2)
    check_true("夜里点史莱姆也给史莱姆", b.active and b.spec_key == "slime",
               "spec=%s active=%s" % (getattr(b, "spec_key", None), b.active))
    b.stop()
    pump(p, 0.2)

    # 「僵尸」单独一项，手点不看钟点（大白天的也能叫出来）
    world.is_night = lambda *a, **k: False
    p.summon_zombie()
    pump(p, 0.2)
    check_true("白天点僵尸也给僵尸", b.active and b.spec_key == "zombie",
               "spec=%s active=%s" % (getattr(b, "spec_key", None), b.active))
    b.stop()
    world.is_night = real_night
    pump(p, 0.2)

    close(p)


main()
sys.exit(finish())
