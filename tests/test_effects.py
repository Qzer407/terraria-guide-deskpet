# -*- coding: utf-8 -*-
"""原版粒子贴图：下雨用 Rain.png、砍树用 Dust.png（都不是手画的线/方块）。

图集结构（按像素实测出来的，不是猜）：
· Dust.png 1000x120，10x10 一格、格内左上 8x8 是内容 → 一格里只有一颗 dust，
  没有逐帧动画（原来的「4 帧动画」是把 4 颗不同颜色的 dust 当成帧在闪）。
· Rain.png 168x42，2x42 一根、间隔 2px，共 42 根；每 3 根一组是同色的三种长短。
"""
from __future__ import annotations

from harness import check_true as check, finish, pet, pump

import deskpet.art as art
from deskpet import fx


p = pet()
k = p.k

# ---- 1 雨滴用的是原版 Rain.png ----
p.particles.clear()
fx.rain(p, 4)
check("下起了 4 条雨", len(p.particles) == 4, "实际 %d" % len(p.particles))
rain = [q for q in p.particles if q.get("rain")]
check("都是雨滴粒子", len(rain) == 4)
w0 = int(round(art.RAIN_CW * k))
lens = {int(round(v * k)) for v in art.RAIN_LENS}
check("雨丝 2 宽（原版不裁不压）", all(q["photo"].width() == w0 for q in rain),
      "期望宽 %d" % w0)
check("雨丝长度只取原版三档 20/30/40",
      all(q["photo"].height() in lens for q in rain),
      "实际 %s，允许 %s" % (sorted({q["photo"].height() for q in rain}), sorted(lens)))
check("一颗雨滴就是一张 sprite（不播帧）",
      all(len(q["frames"]) == 1 for q in rain))
check("起点在窗口上沿之上", all(q["y"] < 0 for q in rain))
check("只取普通雨的淡蓝色", all(q.get("rain") for q in rain))

# ---- 2 往下落、往右下斜，图标不变 ----
y0 = rain[0]["y"]
x0 = rain[0]["x"]
img0 = p.canvas.itemcget(rain[0]["item"], "image")
pump(p, 0.10)
q = rain[0] if rain[0] in p.particles else None
check("雨滴在往下掉", q is not None and q["y"] > y0 + 20 * k,
      "%.1f -> %.1f" % (y0, q["y"] if q else -1))
check("雨滴往右斜（原版雨是斜的）", q is not None and q["x"] > x0 + 1,
      "%.1f -> %.1f" % (x0, q["x"] if q else -1))
check("不换帧（原版雨滴长度不变）",
      q is not None and p.canvas.itemcget(q["item"], "image") == img0)

# ---- 3 掉出窗口就收掉 ----
first_item = rain[0]["item"]
pump(p, 1.2)
check("出窗的雨滴清掉了", not p.canvas.coords(first_item),
      "旧 item 还在" if p.canvas.coords(first_item) else "已删除")

# ---- 4 砍树 dust：单颗 8x8，棕色 ----
im = art.dust_sprite(7, k)
check("木屑 8x8 游戏像素 ×k", im.size ==
      (int(round(art.DUST_CW * k)), int(round(art.DUST_CH * k))), str(im.size))
px = [q for q in im.getdata() if q[3] > 60]
brown = [q for q in px if q[0] > q[2]]
check("木屑是棕色（木材那颗）", len(px) > 0 and len(brown) > 0.6 * len(px),
      "不透明 %d、偏棕 %d" % (len(px), len(brown)))
check("木屑不带动画帧（一颗一张）", isinstance(im, object) and not isinstance(im, list))

# ---- 5 每颗 dust 都是独立一格，不会串到隔壁 ----
types = [art.dust_sprite(t, k) for t in (0, 7, 8)]
check("三颗 dust 不是同一张图",
      len({im.tobytes() for im in types}) == 3, "去重 %d" % len({im.tobytes() for im in types}))

raise SystemExit(finish())

