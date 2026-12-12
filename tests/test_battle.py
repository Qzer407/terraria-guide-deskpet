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

sys.path.insert(0, ROOT)

from deskpet import mobs  # noqa: E402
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
        shots.append(time.perf_counter())
        return orig_shoot(self, hx, hy, tx, ty)

    def spy_hit(self, x, y):
        hits.append(time.perf_counter())
        return orig_hit(self, x, y)

    def spy_slap(dist):
        slaps.append(time.perf_counter())
        return orig_slap(dist)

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
    t0 = time.perf_counter()
    b.start()
    dist0 = abs(b.mob.x - (p.x + p._win_size()[0] / 2))
    while b.active and time.perf_counter() - t0 < 25.0:
        p.root.update()
        time.sleep(0.004)
    total = time.perf_counter() - t0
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
        check("开火间隔(中位)", 0.90, gaps[len(gaps) // 2], 0.18, "s")
    else:
        check_true("至少开两枪", False, "只开了 %d 枪" % len(shots))

    dead = b.mob is None or b.mob.dead
    check_true("把史莱姆打死", len(hits) > 0 and dead, "剩血 %s" % (b.mob.hp if b.mob else "已收场"))
    check("战斗总时长", 4.9, total, 2.6, "s", "4 箭 + 倒下 1 秒")

    # 走位：贴到极近才侧移躲一下（0.55 身位、散步速度），
    # 主要位移来自「拉扯」——每射一箭退开 0.75 身位。
    # 位移量会被「被撞到」打断，不稳定，所以按调用次数判。
    # 7 箭 × 0.7 身位（retreat_step）= 4.9 身位，所以 4.0 本来就不够；
    # 这条断言的真意是「不会一路退到天边」，不是「不许动」。留到 8 身位。
    w = p._win_size()[0]
    check_true("战斗中会走位", len(kites) >= 1, "%d 次，一步 %.0f px" % (len(kites), w * 0.55))
    check_true("走位没跑远", drift <= w * 8.0, "位移 %.1f px" % drift)
    info("被撞", "%d 次" % len(slaps))

    # --- 打赢之后：先捡战利品，再庆祝 ---
    # 以前 kill() 一调就 set_mode("pet", 1.1)，而掉落物要到 die_drop 才生成，
    # 结果怪一倒先挥 1.1 秒、钱躺在地上没人捡。庆祝必须排到拾取后面。
    # 这里自己补一枚硬币在脚边，别指望战场上剩的那几枚（有时已经被捡完了，测试会飘）。
    p.next_loot_at = time.time()
    p.drop_loot(p.x + p._win_size()[0] / 2 + 8 * p.ui, p.ground, "coin")
    seq = []
    t1 = time.perf_counter()
    while time.perf_counter() - t1 < 15.0:
        p.root.update()
        time.sleep(0.004)
        if not seq or seq[-1] != p.mode:
            seq.append(p.mode)
        if "cheer" in seq:
            break
    info("收尾动作序列", " -> ".join(seq[-8:]))
    got = "pickup" in seq
    check_true("收尾先捡东西", got, "序列：" + " -> ".join(seq[-8:]))
    if got:
        check_true("庆祝排在拾取之后", "cheer" in seq and seq.index("pickup") < seq.index("cheer"),
                   "pickup@%s, cheer@%s" % (seq.index("pickup") if "pickup" in seq else "-",
                                            seq.index("cheer") if "cheer" in seq else "-"))
        check_true("庆祝不摆摸头那套（会张嘴像在嚼空气）", "pet" not in seq,
                   "序列：" + " -> ".join(seq[-8:]))

    close(p)


main()
sys.exit(finish())
