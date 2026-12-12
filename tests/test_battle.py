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


def main():
    p = pet()
    p.x = 700.0
    pump(p, 0.3)

    b = p.battle
    shots = []
    hits = []
    slaps = []
    orig_shoot, orig_dmg, orig_hit = b._shoot, b._damage, p.hit_by_slime

    def spy_shoot(s):
        shots.append(time.perf_counter())
        return orig_shoot(s)

    def spy_dmg(s, x, y):
        hits.append(time.perf_counter())
        return orig_dmg(s, x, y)

    def spy_hit(dist):
        slaps.append(time.perf_counter())
        return orig_hit(dist)

    b._shoot, b._damage, p.hit_by_slime = spy_shoot, spy_dmg, spy_hit

    # 走位：位移量会被「被撞到」打断，不稳定，所以直接数 flee_to 成功调用了几次
    kites = []
    orig_flee = p.flee_to

    def spy_flee(tx):
        ok = orig_flee(tx)
        if ok:
            kites.append(tx)
        return ok
    p.flee_to = spy_flee

    x_at_start = p.x
    t0 = time.perf_counter()
    b.start()
    dist0 = abs(b.slime["x"] - (p.x + p._win_size()[0] / 2))
    while b.active and time.perf_counter() - t0 < 25.0:
        p.root.update()
        time.sleep(0.004)
    total = time.perf_counter() - t0
    drift = abs(p.x - x_at_start)

    b._shoot, b._damage, p.hit_by_slime = orig_shoot, orig_dmg, orig_hit
    p.flee_to = orig_flee

    info("出场距离", "%.0f px（射程 %.0f）" % (dist0, b.range))
    info("开火次数", "%d  命中 %d  撞到向导 %d 次" % (len(shots), len(hits), len(slaps)))
    if len(shots) > 1:
        gaps = sorted(b - a for a, b in zip(shots, shots[1:]))
        info("开火时刻", "、".join("%.2fs" % (t - t0) for t in shots))
        info("开火间隔", "、".join("%.2f" % g for g in gaps))
        check("开火间隔(中位)", 0.90, gaps[len(gaps) // 2], 0.18, "s")
    else:
        check_true("至少开两枪", False, "只开了 %d 枪" % len(shots))

    check_true("把史莱姆打死", bool(hits) and b.slime is None or not (b.slime or {}).get("hp"),
               "剩血 %s" % ((b.slime or {}).get("hp")))
    check("战斗总时长", 4.9, total, 2.6, "s", "4 箭 + 倒下 1 秒")

    # 走位：贴脸就往一侧挪 0.55 个身位，散步速度（0.6 秒走完）。
    # 位移量会被「被撞到」打断，不稳定，所以按调用次数判。
    w = p._win_size()[0]
    check_true("战斗中会走位", len(kites) >= 1, "%d 次，一步 %.0f px" % (len(kites), w * 0.55))
    check_true("走位没跑远", drift <= w * 2.2, "位移 %.1f px" % drift)
    info("被撞", "%d 次" % len(slaps))

    close(p)


main()
sys.exit(finish())
