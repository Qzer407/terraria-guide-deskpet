# -*- coding: utf-8 -*-
"""砍树：树出场 → 三斧子 → 倒 → 掉三个苹果 → 苹果能捡、能喂。

跑：python tests\test_chop.py
"""
from __future__ import annotations

import time

from harness import check_true as check, finish, pet, pump

from deskpet import store
from deskpet.scenes import tree as chop


def main():
    p = pet()
    print("[info] 开始                       画布 %s，苹果 %d 个" % (p._win_size(), p.apples))

    # ---- 1 点一下 ----
    a_before = p.apples          # 脚边掉的苹果可能当场就被捡走，下面按「地上 + 已捡」合计
    p.chop_tree()
    pump(p, 0.12)
    check("点了就进砍树动作", p.mode == "chop")
    check("树上场了", p.chop.active and p.chop.win is not None)
    check("树站在人右边", p.chop.base_screen[0] > p.x + p._win_size()[0] * 0.5)
    check("树根踩在脚那条线上", abs(p.chop.base_screen[1] - p.stand_feet()) <= 2)
    tree_w, tree_h = p.chop.w, p.chop.h
    check("树是原版 76x142 的比例", abs(tree_w / tree_h - 76 / 142.0) < 0.05,
          "%dx%d" % (tree_w, tree_h))

    # ---- 1.5 第一斧咬进树干：崩木屑 ----
    pump(p, chop.HIT_AT + 0.06)
    n_chips = len(p.chop.chips)
    check("砍中会崩木屑", n_chips > 0, "%d 片" % n_chips)
    check("木屑是画在树那扇窗上", p.chop.canvas is not None)

    # 抖动改成了「画布里横移」：抖一下要看得见，抖完必须归零，不能一斧一斧累积。
    # 这里自己给一个确定的抖动窗口，不去赌「正好停在命中那几帧」。
    p.chop.shake_dir = 1.0
    p.chop.shake_until = time.perf_counter() + 0.3
    pump(p, 0.06)
    check("挨斧子抖了一格", p.chop._jx >= 1, "jx=%d" % p.chop._jx)
    co = p.chop.canvas.coords(p.chop.item)
    check("抖动落在 item 坐标上", abs(co[0] - p.chop._jx) < 0.01 and abs(co[1]) < 0.01,
          str([round(v, 1) for v in co]))
    p.chop.shake_until = 0.0        # 抖完
    pump(p, 0.08)
    check("抖完回到原位", p.chop._jx == 0, "jx=%d" % p.chop._jx)
    co = p.chop.canvas.coords(p.chop.item)
    check("item 也回到 0,0", abs(co[0]) < 0.01 and abs(co[1]) < 0.01,
          str([round(v, 1) for v in co]))

    # ---- 2 三斧子后倒下 ----
    pump(p, chop.CHOPS * chop.SWING + 0.15)
    check("砍够三下就进倒树", p.chop.hits >= chop.CHOPS, "hits=%d" % p.chop.hits)
    pump(p, chop.FALL_TIME + 0.12)
    check("树收场了", not p.chop.active and p.chop.win is None)
    dropped = len(p.loot_sys.dots) + (p.apples - a_before)   # 当场被捡走的那颗也算
    check("掉了三个苹果", dropped == chop.APPLES,
          "地上 %d 件，已经捡 %d 个" % (len(p.loot_sys.dots), p.apples - a_before))
    kinds = {d.kind for d in p.loot_sys.dots}
    check("掉的是苹果", kinds == {"apple"}, str(kinds))

    # ---- 3 自己走过去捡 ----
    pump(p, 4.0)
    check("苹果进了苹果仓", p.apples == a_before + chop.APPLES,
          "%d -> %d" % (a_before, p.apples))
    check("地上收干净了", not p.loot_sys.dots)

    # ---- 4 喂食吃存货 ----
    before = p.apples
    p.feed()
    pump(p, 0.1)
    check("喂一口消耗一个苹果", p.apples == before - 1, "%d -> %d" % (before, p.apples))
    pump(p, 1.6)

    # ---- 5 中途被打断：树跟着收，苹果一颗都不掉 ----
    p.set_mode("idle")
    p.chop_tree()
    pump(p, 0.3)
    check("又种了一棵", p.chop.active)
    n_before = len(p.loot_sys.dots)
    p.set_mode("idle")          # 模拟接管 / 别的动作抢走 mode
    pump(p, 0.15)
    check("被打断时树收掉", not p.chop.active and p.chop.win is None)
    pump(p, 2.2)
    check("被打断就不掉苹果", len(p.loot_sys.dots) == n_before,
          "地上 %d 件" % len(p.loot_sys.dots))

    # ---- 6 存档 ----
    class Fake:
        apples = 7
    payload = {}
    import json
    p.apples = 7
    store.save(p)
    try:
        with open(store.CONFIG_PATH, encoding="utf-8") as f:
            payload = json.load(f)
    except Exception:
        pass
    check("存档里记了苹果数", payload.get("apples") == 7, str(payload.get("apples")))

    finish()


if __name__ == "__main__":
    main()

