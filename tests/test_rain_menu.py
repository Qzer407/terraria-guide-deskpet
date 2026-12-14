# -*- coding: utf-8 -*-
"""菜单「天气 → 雨天」：点一下手动下 50 秒雨，到点自己停，不改世界真天气。"""
from __future__ import annotations

from harness import ROOT, check_true as check, finish, pet, pump  # noqa: E402

import deskpet.world as world  # noqa: E402

p = pet()

# ---- 1 菜单里有一级「天气」，下面挂「雨天」 ----
labels = {}
end = p.menu.index("end")
if end is not None:
    for i in range(end + 1):
        if p.menu.type(i) == "cascade":
            labels[p.menu.entrycget(i, "label")] = p.menu.nametowidget(p.menu.entrycget(i, "menu"))
check("一级菜单里有「天气」", "天气" in labels, "实际 %s" % list(labels))
sky = labels.get("天气")
items = []
if sky is not None:
    for i in range(sky.index("end") + 1):
        items.append(sky.entrycget(i, "label"))
check("「天气」下面是「雨天」", "雨天" in items, "实际 %s" % items)

# ---- 2 点雨天：立刻算在下雨 ----
real = world.raining
world.raining = lambda *a, **k: False          # 把真天气钉成晴，只看手动那场
try:
    p._rain_until = 0.0
    check("没点之前不是雨天", not p.raining())
    p.rain_now(0.6)
    check("点了雨天就开始下", p.raining())
    check("剩的时间在 0~0.6 秒之间", 0 < p.rain_left() <= 0.6,
          "剩 %.2f 秒" % p.rain_left())
    check("立刻飘了雨丝", len([q for q in p.particles if q.get("rain")]) > 0,
          "雨滴 %d" % len([q for q in p.particles if q.get("rain")]))

    # ---- 3 到点自己停 ----
    pump(p, 0.9)
    check("到点就停了", not p.raining())
    check("rain_left 归零", p.rain_left() == 0.0, "%.2f" % p.rain_left())

    # ---- 4 真天气在下雨时，手动那场停没停都算下 ----
    world.raining = lambda *a, **k: True
    check("真天气下雨也认", p.raining())
finally:
    world.raining = real

raise SystemExit(finish())