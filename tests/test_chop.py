# -*- coding: utf-8 -*-
"""砍树：树出场 → 三斧子 → 倒 → 掉三个苹果 → 苹果能捡、能喂。

跑：python tests\test_chop.py
"""
from __future__ import annotations

import time

from harness import check_true as check, finish, pet, pump
from deskpet import timebase  # noqa: E402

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
    check("树是原版树冠宽度（84 = 树枝宽）", abs(tree_w / tree_h - 84 / 256.0) < 0.02,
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
    check("树是原版树冠宽度（84，树冠 82 + 左右各 1）",
          full.width == art.TREE_W,
          str(full.size))
    px = full.load()
    holes = [y for y in range(8, chop.TREE_GAME_H - 60)
             if not any(px[x, y][3] > 0 and px[x, y][:3] != (0, 0, 0)
                        for x in range(*art.TREE_TRUNK_X))]
    check("树干从树冠到树根没有断层", not holes, "断在 y=%s" % holes[:5])

    # 树干底格左右各贴一片官方斜根帧，底部比树干宽出一截
    y_bottom = chop.TREE_GAME_H - 3
    xs = [x for x in range(full.width) if px[x, y_bottom][3] > 0]
    check("树底有根（底宽明显大于树干）",
          bool(xs) and (max(xs) - min(xs)) >= 30,
          "底行宽 %s" % ((max(xs) - min(xs)) if xs else 0))

    # 被砍裂纹走原版现成 TileCracks 帧叠加：三斧分别叠第 0/1/2 行，
    # 帧随斧数变密；树干本身保持完整，不挖像素、不画裂痕线。
    check("三档裂纹帧取自裂纹表不同行",
          art._crack_frame(1).tobytes() != art._crack_frame(3).tobytes(),
          "1 斧和 3 斧裂纹帧相同")
    base = art.tree_art(chop.TREE_GAME_H, 1.0, 0)
    for d in (1, 2, 3):
        im = art.tree_art(chop.TREE_GAME_H, 1.0, d)
        diff = sum(1 for y in range(im.height - art.TREE_HIT_UP - art.CRACK_FRAME,
                                    im.height - art.TREE_HIT_UP + art.CRACK_FRAME // 2)
                   for x in range(*art.TREE_TRUNK_X)
                   if im.getpixel((x, y)) != base.getpixel((x, y)))
        check("第 %d 斧在树干上叠了裂纹" % d, diff > 0, "差异 %d 像素" % diff)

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
    check("斧头砍在树干最底那一格（离树根不到 2 格）",
          0 < art.TREE_HIT_UP <= 32, "TREE_HIT_UP=%d" % art.TREE_HIT_UP)
    # 判出生落点（birth_y）：chips 的 y 会随木屑上飞更新，读飞行后位置会在
    # 0.80 线附近压线偶发失败；出生点本就在树根最底一格，这里只守出生位置。
    ys = [c["birth_y"] for c in p.chop.chips]
    check("木屑从树根迸出来，不是半腰",
          bool(ys) and min(ys) > p.chop.h * 0.80,
          "最低 %s / 树高 %s" % ([round(v) for v in ys[:3]], p.chop.h))

    # 原版砍树树是图格，被砍时整棵树不晃（只有斧口崩 dust）——
    # 这里守住「进命中也纹丝不动」，防止又被人加回抖动。
    co0 = p.chop.canvas.coords(p.chop.item)
    pump(p, 0.06)
    co1 = p.chop.canvas.coords(p.chop.item)
    check("挨斧子树不晃（原版没有抖动）",
          not hasattr(p.chop, "shake_until") and not hasattr(p.chop, "_jx"),
          "还有 shake 字段")
    check("立绘坐标一直是 0,0",
          list(co0) == [0.0, 0.0] and list(co1) == [0.0, 0.0],
          "%s / %s" % (co0, co1))

    # ---- 2 三斧子后崩开（原版：树当场消失 + 木屑尘，不是整棵倒下）----
    # pump 是按真实时间推进的，一把全跑到「崩开之后」就抓不到那一瞬了，
    # 所以先跑到第三斧附近，再用 20ms 的小步逼近 burst 那一帧。
    pump(p, chop.CHOPS * chop.SWING - 0.6)
    t_end = timebase.now() + 2.0
    best = list(p.chop.chips)
    while timebase.now() < t_end and not (p.chop.phase == "burst" and p.chop.chips):
        pump(p, 0.02)
        if len(p.chop.chips) > len(best):
            best = list(p.chop.chips)
    check("砍够三下就进崩开", p.chop.hits >= chop.CHOPS, "hits=%d" % p.chop.hits)
    check("阶段是 burst 不是 fall", p.chop.phase == "burst",
          "phase=%s" % p.chop.phase)
    check("树当场消失了", p.chop.item is None)
    check("崩开时喷的是原版木屑", len(best) >= chop.BURST_N - 10,
          "木屑 %d 粒（喷 %d）" % (len(best), chop.BURST_N))
    full = int(round(8 * p.k))
    check("木屑用的是 Dust.png 的一颗 8x8", bool(best) and all(
        0 < c["photo"].width() <= full and 0 < c["photo"].height() <= full
        for c in best), "最大 %d" % full)
    vx = {round(c["vx"], 1) for c in best}
    check("木屑朝不同方向飞", len(vx) >= 3, "不同 vx：%d 种" % len(vx))
    check("崩开时整棵没有旋转", not hasattr(chop, "FALL_ANGLE"))
    pump(p, chop.BURST_TIME + 0.12)
    check("树收场了", not p.chop.active and p.chop.win is None)
    check("木屑也收干净了", not p.chop.chips)
    dropped = len(p.loot_sys.dots) + (p.apples - a_before)   # 当场被捡走的那颗也算
    check("掉了三个苹果", dropped == chop.APPLES,
          "地上 %d 件，已经捡 %d 个" % (len(p.loot_sys.dots), p.apples - a_before))
    kinds = {d.kind for d in p.loot_sys.dots}
    check("掉的是苹果（可能已按原版直接进兜）", (not kinds) or kinds == {"apple"}, str(kinds))

    # ---- 3 自己走过去捡 ----
    pump(p, 4.0)
    check("苹果进了苹果仓", p.apples == a_before + chop.APPLES,
          "%d -> %d" % (a_before, p.apples))
    check("地上收干净了", not p.loot_sys.dots)

    # ---- 4 喂食吃存货 ----
    # 原版 ItemCheck：起手同一 tick 扣物品 + AddBuff(Well Fed)，动画再播 17 tick
    before = p.apples
    p.feed()
    check("喂食起手立刻扣苹果并进入吃动画",
          p.mode == "eat" and p.apples == before - 1,
          "mode=%s apples %d -> %d" % (p.mode, before, p.apples))
    pump(p, 0.1)
    check("0.1s 仍在吃动画中且苹果不重复扣",
          p.mode == "eat" and p.apples == before - 1,
          "mode=%s %d -> %d" % (p.mode, before, p.apples))
    pump(p, 0.4)
    check("17 tick 后动画结束回待机",
          p.mode != "eat" and p.apples == before - 1,
          "mode=%s %d -> %d" % (p.mode, before, p.apples))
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

