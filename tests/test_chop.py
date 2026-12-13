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
    check("树是原版 76x256（16 格高）的比例", abs(tree_w / tree_h - 76 / 256.0) < 0.02,
          "%dx%d" % (tree_w, tree_h))
    check("树高按游戏像素是 16 格", abs(tree_h / p.k - chop.TREE_GAME_H) <= 2,
          "%.1f 游戏像素 / %.2f 格" % (tree_h / p.k, tree_h / p.k / 16.0))
    check("树窗的置顶状态跟着人（人没开就沉底）",
          int(p.chop.win.attributes("-topmost")) == 0,
          str(p.chop.win.attributes("-topmost")))
    p.root.attributes("-topmost", True)
    p.chop.restack()
    check("人开了「总在最前」树也跟着置顶", int(p.chop.win.attributes("-topmost")) == 1)
    p.root.attributes("-topmost", False)
    p.chop.restack()
    check("人一关树就退回底层", int(p.chop.win.attributes("-topmost")) == 0)

    # 素材侧：树干往上接得严丝合缝，不许出现断层（否则高树中间会豁一条）
    import deskpet.art as art
    full = art.tree_art(chop.TREE_GAME_H, 1.0, 0)
    check("游戏像素 1:1：16 格高、76 宽", full.size == (76, chop.TREE_GAME_H),
          str(full.size))
    px = full.load()
    holes = [y for y in range(8, chop.TREE_GAME_H - 60)
             if not any(px[x, y][3] > 0 and px[x, y][:3] != (0, 0, 0)
                        for x in range(*art.TREE_TRUNK_X))]
    check("树干从树冠到树根没有断层", not holes, "断在 y=%s" % holes[:5])

    def trunk_solid(im):
        p2 = im.load()
        y = chop.TREE_GAME_H - art.TREE_HIT_UP
        return sum(1 for x in range(*art.TREE_TRUNK_X) if p2[x, y][3] > 0)

    s = [trunk_solid(art.tree_art(chop.TREE_GAME_H, 1.0, d)) for d in (0, 1, 2, 3)]
    check("每一斧都咬得更深（口子一斧比一斧宽）",
          s[0] > s[1] > s[2] > s[3], "实心像素 %s" % s)
    check("三斧后树干被咬掉一半以上", s[3] <= s[0] * 0.5, "%d -> %d" % (s[0], s[3]))
    im3 = art.tree_art(chop.TREE_GAME_H, 1.0, 3)
    cracked = sum(1 for y in range(im3.height - art.TREE_HIT_UP - 28, im3.height)
                  for x in range(30, 48) if im3.getpixel((x, y)) == art.TREE_CRACK)
    check("砍痕往上崩出裂缝", cracked >= 8, "%d 像素" % cracked)
    crack1 = sum(1 for y in range(im3.height - art.TREE_HIT_UP - 28, im3.height)
                 for x in range(30, 48)
                 if art.tree_art(chop.TREE_GAME_H, 1.0, 1).getpixel((x, y)) == art.TREE_CRACK)
    check("裂缝一斧比一斧长", cracked > crack1 * 1.5, "%d vs %d" % (crack1, cracked))

    # ---- 1.5 第一斧咬进树干：崩木屑 ----
    pump(p, chop.HIT_AT + 0.06)
    n_chips = len(p.chop.chips)
    check("砍中会崩木屑", n_chips > 0, "%d 片" % n_chips)
    check("木屑是画在树那扇窗上", p.chop.canvas is not None)
    check("第一斧树干上真的开了口子", p.chop.dmg == 1,
          "dmg=%d" % p.chop.dmg)
    check("换的是同一尺寸的受伤树",
          p.chop.img.size == (p.chop.w, p.chop.h),
          str(p.chop.img.size))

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

