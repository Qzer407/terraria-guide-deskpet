# -*- coding: utf-8 -*-
"""粒子效果：换色的光点、落地的扬灰、睡觉头顶的原版 Zzz。

都是「画在画布上、每帧挪一点、过一会儿自己消失」的小东西，
跟掉落物（会吸附、能捡、进兜里）不是一类，所以单独放这里。

调用方只认三个生成函数 + 一个每帧推进函数，函数第一个参数是桌宠实例。

坑：扬灰用的是画布矩形，`canvas.coords` 必须给齐四个角；只给两个坐标
     会抛 TclError，把整帧带崩（主循环有兜底，但会白掉一帧）。
"""
from __future__ import annotations

import math
import random
import time

from PIL import Image, ImageTk

import deskpet.art as pet_art
import deskpet.paths as pet_paths


def sparks(pet, n=10):
    """换配色时从脚下升起的光点。"""
    colors = [(255, 226, 140, 255), (255, 176, 58, 255), (255, 255, 255, 255)]
    w, h = pet._win_size()
    for _ in range(n):
        size = int(random.uniform(10, 22) * pet.zoom)
        img = pet_art.render_spark(size, random.choice(colors))
        photo = ImageTk.PhotoImage(pet._to_photo(img))
        ang = random.uniform(0, math.tau)
        r = random.uniform(w * 0.05, w * 0.3)
        x = w * 0.5 + math.cos(ang) * r
        y = h * 0.78 + math.sin(ang) * r * 0.5
        item = pet.canvas.create_image(x, y, image=photo, anchor="center")
        pet.particles.append({
            "item": item, "photo": photo, "x": x, "y": y,
            "vx": math.cos(ang) * 0.8 * pet.zoom,
            "vy": -random.uniform(1.4, 2.6) * pet.zoom,
            "life": random.uniform(0.8, 1.1),
        })


def dust(pet, n=5):
    """落地那一下从脚边扬起的一小撮灰：有这口灰，砸下来才有落地的分量。"""
    w, h = pet._win_size()
    cx = w * 0.5
    cy = h - 4.0 * pet.zoom * 6
    cols = ("#9a8f80", "#aea292", "#887d6f")
    for _ in range(n):
        r = max(1, int(random.uniform(1.2, 2.6) * pet.ui))
        side = random.choice((-1, 1))
        x0 = cx + random.uniform(2.0, 11.0) * pet.zoom * 3 * side
        # 用矩形不用椭圆：step() 每帧只给两个坐标，椭圆要四个会抛 TclError
        item = pet.canvas.create_rectangle(x0 - r, cy - r, x0 + r, cy + r,
                                           fill=random.choice(cols), width=0)
        pet.particles.append({
            "item": item, "photo": None, "x": x0, "y": cy, "r": r,
            "vx": side * random.uniform(0.8, 2.4) * pet.zoom * 2,
            "vy": -random.uniform(0.5, 1.6) * pet.zoom * 2,
            "life": random.uniform(0.30, 0.55),
        })


def hit_spark(pet, dx=0.0, n=7):
    """挨打那一下：身上崩出几粒白/红的小碎点，朝被打的反方向飞。

    原版挨打会飘一个伤害数字，桌宠没有血条，就让这几点代替「被打到了」的反馈。
    位置取窗口里的躯干（立绘贴在窗口底边、高 = 窗口宽，躯干约在 0.42 身高处）。
    """
    w, h = pet._win_size()
    side = -1.0 if dx >= 0 else 1.0          # 从哪边被打，就往另一边溅
    cols = ("#ffffff", "#ffd9d0", "#c8483f")
    for _ in range(n):
        r = max(1, int(random.uniform(1.2, 2.4) * pet.ui))
        x0 = w * 0.5 + random.uniform(-0.10, 0.10) * w
        y0 = h - w * 0.42 + random.uniform(-0.10, 0.10) * w
        item = pet.canvas.create_rectangle(x0 - r, y0 - r, x0 + r, y0 + r,
                                           fill=random.choice(cols), width=0)
        pet.particles.append({
            "item": item, "photo": None, "x": x0, "y": y0, "r": r,
            "vx": side * random.uniform(1.6, 4.2) * pet.zoom * 2,
            "vy": -random.uniform(0.6, 2.2) * pet.zoom * 2,
            "life": random.uniform(0.22, 0.40),
        })


# 原版 Sleeping Icon：32x18，斜排的 Zzz。图标是原样贴上去的，不调 alpha：
# Tk 的画布只有色键没有透明混合，半透明会糊出一圈棕边，抖动又会闪，不如原像素干净。
_SLEEP_SRC = None
_SLEEP_IMGS: dict[int, Image.Image] = {}


def _sleep_image(width: int) -> Image.Image:
    """把原版图标缩到 width 宽（最近邻，保持像素边）。"""
    global _SLEEP_SRC
    got = _SLEEP_IMGS.get(width)
    if got is not None:
        return got
    if _SLEEP_SRC is None:
        _SLEEP_SRC = Image.open(pet_paths.SLEEP_ICON).convert("RGBA")
    h = max(1, int(round(_SLEEP_SRC.height * width / float(_SLEEP_SRC.width))))
    im = _SLEEP_SRC.resize((width, h), Image.NEAREST)
    _SLEEP_IMGS[width] = im
    return im


def zzz(pet):
    """睡着时脑袋正上方挂原版的 Zzz 图标。

    原版只有一个图标（Sleeping Icon，32x18），是床头上方的两格宽；
    它不是一串各自变大的字母，也不跟着呼吸变形。桌宠窗口里按原版
    「半张床」挂会压过脑袋，这里取 1/3 张床、保留 32:18 的比例和像素边，
    浮在脑袋上方一像素、轻轻上下浮 1 像素，醒来就收掉。
    """
    for p in getattr(pet, "particles", []):
        if p.get("sleep_icon"):
            return
    w, h = pet._win_size()
    m = pet_art.lie_metrics(w)
    # 原版是「半个床宽」，这里取 38%：床按站立比例放大到满画布以后，
    # 34% 贴着脑袋显得小气，38% 比脑袋（12 游戏像素长）大约两倍，读得清又不压人。
    width = max(10, int(round(m["bed_w"] * 38 / 100.0)))
    img = _sleep_image(width)
    photo = ImageTk.PhotoImage(pet._to_photo(img))
    # 头顶位置按躺姿几何算（床头朝左）：脑袋中心 = 床头 + 帧顶透明边 + 半个头
    head_cx = (w * 0.5 - m["bed_w"] * 0.5 + m["head_pad"]
               + m["head_len"] * 0.5 + m["unit"] * 2)
    y = h - m["surface"] - m["body_t"] - img.height / 2.0 - m["unit"]
    item = pet.canvas.create_image(head_cx, y, image=photo, anchor="center")
    pet.particles.append({
        "item": item, "photo": photo, "x": head_cx, "y": y,
        "vx": 0.0, "vy": 0.0, "g": 0.0,
        "life": 1e9, "decay": 0.0, "sleep_icon": True,
        "born": time.time(), "ph": random.uniform(0, math.tau),
    })


def step(pet, dt):
    """推进一帧：活着的挪位置、到期的从画布上删掉。"""
    alive = []
    k = dt * 25.0          # 旧速度是按 40ms 一帧写的
    now = time.time()
    for p in pet.particles:
        if p.get("sleep_icon"):
            # 醒来的那一帧就收掉，不留在头顶
            if pet.mode != "sleep":
                pet.canvas.delete(p["item"])
                continue
            age = now - p["born"]
            bob = math.sin(p["ph"] + age * 1.2) * 1.0 * pet.zoom
            pet.canvas.coords(p["item"], p["x"], p["y"] + bob)
            alive.append(p)
            continue
        p["life"] -= dt * p.get("decay", 0.55)
        if p["life"] <= 0:
            pet.canvas.delete(p["item"])
            continue
        p["x"] += p["vx"] * k
        p["y"] += p["vy"] * k
        p["vy"] += p.get("g", 0.30 * pet.zoom) * k
        r = p.get("r")
        if r:
            # 扬灰是画布矩形，得给全四个坐标，给两个会抛 TclError
            pet.canvas.coords(p["item"], p["x"] - r, p["y"] - r,
                              p["x"] + r, p["y"] + r)
        else:
            pet.canvas.coords(p["item"], p["x"], p["y"])
        alive.append(p)
    pet.particles = alive
