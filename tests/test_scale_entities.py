# -*- coding: utf-8 -*-
"""大小缩放审计回归：换档时在场实体、画布留白、自定义起点。"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import pet, pump, check, check_true, finish, info, close  # noqa: E402

import deskpet.art as art  # noqa: E402
from deskpet.ui import actions as act  # noqa: E402
from deskpet import loot  # noqa: E402
from deskpet import timebase  # noqa: E402
from deskpet.scenes import bunny as bunny_mod  # noqa: E402
from deskpet.scenes import grave as grave_mod  # noqa: E402
from deskpet.scenes import tree as tree_mod  # noqa: E402


def _reset_idle(p):
    try:
        p.chop.stop(drop_apples=False)
    except Exception:
        pass
    try:
        p.bunny.stop()
    except Exception:
        pass
    try:
        p.event.stop()
    except Exception:
        pass
    try:
        p.graveyard.clear()
    except Exception:
        pass
    try:
        p.loot_sys.abort()
    except Exception:
        pass
    for d in list(getattr(p.loot_sys, "dots", [])):
        try:
            d.destroy()
        except Exception:
            pass
    try:
        p.loot_sys.dots.clear()
    except Exception:
        pass
    if getattr(p, "food_item", None):
        try:
            p.canvas.delete(p.food_item)
        except Exception:
            pass
        p.food_item = None
    p._set_pad(0, 0, 0)
    p.set_mode("idle")
    p.root.update()


def main() -> int:
    p = pet(hidden=True, boss=True)

    # 1) 从「大」打开自定义面板：应以当前 4.95 为起点，而不是突然跳回 1.0
    p.set_scale("大")
    p.open_scale_panel(4000, 4000)
    check("从大档进自定义保持 4.95", 4.95, p.scale_custom, 0.01, note="custom=%.2f" % p.scale_custom)
    check("自定义缩放值即时同步（zoom = 档位 × DPI）",
          p.scale_factor, p.zoom / p.ui, 0.001,
          note="factor=%.3f zoom=%.3f ui=%.3f" % (p.scale_factor, p.zoom, p.ui))
    p.step_custom_scale(0.1)
    check("自定义 + 步进", 5.05, p.scale_custom, 0.01)
    check_true("面板保持打开", p.scale_panel is not None)
    p._close_scale_panel()
    p.set_scale("小")
    p.root.update()

    # 2) 换档时画布高度包含 pad_bottom（挖矿/挖碑脚下留白不能被裁）
    p.set_scale("小")
    p._set_pad(10, 5, 20)
    act.set_scale(p, "中")
    check_true("换档后画布高度含 pad_bottom",
               int(p.canvas.cget("height")) == p._win_h(),
               "%s vs _win_h=%d" % (p.canvas.cget("height"), p._win_h()))
    check_true("换档后画布宽度含左右 pad",
               int(p.canvas.cget("width")) == p._win_size()[0])
    _reset_idle(p)
    p.set_scale("小")

    # 3) 吃东西换档：原版 useStyle==2 动画（苹果画进玩家立绘，无独立画布图层）
    #    换档后吃食帧按新 k 重烘，不能留旧尺寸
    act.feed(p)
    eat_photo_before = p.sprite.frame_for(timebase.now())
    check_true("喂食进入原版吃动画", p.mode == "eat" and p.food_item is None,
               "mode=%s food_item=%s" % (p.mode, p.food_item))
    act.set_scale(p, "中")
    eat_photo_after = p.sprite.frame_for(timebase.now())
    check_true("换档后吃食立绘按新 k 重烘",
               eat_photo_after.width() > eat_photo_before.width()
               and eat_photo_after.height() > eat_photo_before.height(),
               "%dx%d -> %dx%d" % (
                   eat_photo_before.width(), eat_photo_before.height(),
                   eat_photo_after.width(), eat_photo_after.height()))
    _reset_idle(p)
    p.set_scale("小")

    # 4) 掉落物换档：尺寸/贴图/底边线跟随
    p.loot_sys.next_at = time.time() + 1e9
    dot = p.loot_sys.drop(int(p.x + 50), int(p.ground - 20), "coin")
    check_true("掉落物落地生成", dot is not None)
    old_size = dot.size
    old_bottom = dot.base_y + old_size
    old_cx = dot.x + old_size / 2.0
    act.set_scale(p, "中")
    new_size = int(max(6.0, loot.icon_edge("coin") * p.k))
    check_true("换档后掉落物尺寸跟随", dot.size == new_size,
               "%d -> %d expected=%d" % (old_size, dot.size, new_size))
    check("换档后掉落物底边不变", old_bottom, dot.base_y + dot.size, 1.0)
    check("换档后掉落物水平中心不变", old_cx, dot.x + dot.size / 2.0, 1.5)
    check_true("换档后掉落物贴图同步", dot.photo.width() == dot.size)
    dot.destroy()
    p.loot_sys.dots.clear()
    p.set_scale("小")

    # 5) 兔子换档：帧表/窗口/脚底位置按新 k 重建
    p.bunny_on = True
    started = p.bunny.start()
    check_true("兔子启动", started and p.bunny.active)
    old_w, old_h = p.bunny.w, p.bunny.h
    old_bottom = p.bunny.y + old_h
    act.set_scale(p, "中")
    exp_w = max(10, int(round(bunny_mod.SRC_W * p.k)))
    exp_h = max(10, int(round(bunny_mod.SRC_H * p.k)))
    check_true("换档后兔子宽高跟随", (p.bunny.w, p.bunny.h) == (exp_w, exp_h),
               "%sx%s vs %sx%s" % (p.bunny.w, p.bunny.h, exp_w, exp_h))
    check("换档后兔子脚底不变", old_bottom, p.bunny.y + p.bunny.h, 1.5)
    check_true("换档后兔子帧表重烘",
               len(p.bunny.photos) == 7 and p.bunny.photos[0].width() == p.bunny.w)
    check_true("换档后兔子画布尺寸跟随",
               int(p.bunny.canvas.cget("width")) == p.bunny.w
               and int(p.bunny.canvas.cget("height")) == p.bunny.h)
    p.bunny.stop()
    _reset_idle(p)
    p.set_scale("小")

    # 6) 砍树换档：树按新 k 重烘，并重新对齐到人手边
    p.chop_tree()
    check_true("树启动", p.chop.active and p.chop.win is not None)
    old_tree_h = p.chop.h
    act.set_scale(p, "中")
    exp_img = tree_mod.pet_art.tree_art(tree_mod.TREE_GAME_H, p.k, 0)
    check_true("换档后树图跟随新 k", p.chop.img.size == exp_img.size,
               "%s vs %s" % (p.chop.img.size, exp_img.size))
    check_true("换档后树窗跟随新尺寸",
               p.chop.win is not None and (p.chop.w, p.chop.h) == exp_img.size
               and int(p.chop.canvas.cget("width")) == p.chop.cw
               and p.chop.cw == p.chop.w + 2 * (p.chop.h + 12))
    exp_cx = p.x + p._win_size()[0] * 0.5 + tree_mod.TREE_GAP * p.k
    check("换档后树仍站在手边", exp_cx, p.chop.base_screen[0], 2.0)
    check("换档后树根仍踩脚线", p.stand_feet(), p.chop.base_screen[1], 2.0)
    p.chop.stop(drop_apples=False)
    _reset_idle(p)
    p.set_scale("小")

    # 7) 墓碑换档：贴图/尺寸/位置跟随，且保留当前受损档位
    cx = p.x + p._win_size()[0] * 0.5 + 120
    feet = p.stand_feet()
    g = p.graveyard.spawn(cx, feet, "测试墓碑\n2026年12月17日", style=0)
    g._plant()
    g.set_damage(2)
    old_cx, old_feet = g.cx, g.feet
    old_damage = g.damage
    act.set_scale(p, "中")
    exp0 = grave_mod.tombstone_image(p.k, 0, g.style)
    exp2 = grave_mod.tombstone_image(p.k, g.damage, g.style)
    check_true("换档后墓碑尺寸跟随新 k", (g.w, g.h) == exp0.size,
               "%sx%s vs %s" % (g.w, g.h, exp0.size))
    check_true("换档后墓碑受损贴图仍按新 k 重烘",
               g.damage == old_damage and g._photo.width() == exp2.width,
               "photo=%d expected=%d" % (g._photo.width() if g._photo else -1, exp2.width))
    check("换档后墓碑水平位置不变", old_cx, g.cx, 1.0)
    check("换档后墓碑脚线不变", old_feet, g.feet, 1.5)
    check_true("换档后墓碑仍立着", g.alive() and g.placed and g.state == "placed")
    p.graveyard.clear()
    _reset_idle(p)
    p.set_scale("小")

    # 8) 迷失女孩 / 宁芙换档：伪装态 k 与变身后的 Mob 体型同步
    ev = p.event
    started = ev.start()
    check_true("迷失女孩事件启动", started and ev.active)
    act.set_scale(p, "中")
    check("换档后女孩伪装态 k 同步", p.k, ev.k, 0.001)
    ev._become_nymph()
    mob = ev.mob
    check_true("已变成宁芙 Mob", mob is not None)
    old_mob_w = mob.w
    old_mob_h = mob.h
    act.set_scale(p, "大")
    body_h = art.BASE * p.k * 0.875
    exp_w = max(10, int(body_h * mob.spec.w_ratio))
    exp_k = exp_w / float(mob.spec.sprite.fw)
    exp_h = max(7, int(mob.spec.sprite.fh * exp_k))
    check_true("换档后宁芙 Mob 体型重算",
               (mob.w, mob.h, mob.k) == (exp_w, exp_h, exp_k),
               "old=%dx%d new=%dx%d exp=%dx%d" % (old_mob_w, old_mob_h, mob.w, mob.h, exp_w, exp_h))
    check("换档后宁芙射程同步", max(150.0, p._win_size()[0] * 1.9), ev.ai.range, 0.01)
    ev.stop()
    _reset_idle(p)
    p.set_scale("小")

    info("缩放审计", "自定义起点 / 画布留白 / 苹果 / 掉落物 / 兔子 / 树 / 墓碑 / 宁芙")
    close(p)
    return finish()


if __name__ == "__main__":
    sys.exit(main())