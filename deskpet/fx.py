# -*- coding: utf-8 -*-
"""粒子效果：换色的光点、落地的扬灰、睡着冒的 Z。

都是「画在画布上、每帧挪一点、过一会儿自己消失」的小东西，
跟掉落物（会吸附、能捡、进兜里）不是一类，所以单独放这里。

调用方只认三个生成函数 + 一个每帧推进函数，函数第一个参数是桌宠实例。

坑：扬灰用的是画布矩形，`canvas.coords` 必须给齐四个角；只给两个坐标
     会抛 TclError，把整帧带崩（主循环有兜底，但会白掉一帧）。
"""
from __future__ import annotations

import math
import random

from PIL import ImageTk

import deskpet.art as pet_art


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


def zzz(pet):
    """睡觉时往上飘的 Z。"""
    size = int(14 * pet.zoom)
    w, h = pet._win_size()
    # 躺在床上时头在右边枕头上，Z 从枕头上方冒出来
    x = w * 0.74 + random.uniform(-4, 4)
    y = h * 0.40
    item = pet.canvas.create_text(x, y, text="Z", fill="#7a5236",
                                  font=("Segoe UI", max(8, int(size * 0.9)), "bold"))
    pet.particles.append({"item": item, "photo": None, "x": x, "y": y,
                          "vx": 0.35 * pet.zoom, "vy": -0.9 * pet.zoom, "life": 1.0})


def step(pet, dt):
    """推进一帧：活着的挪位置、到期的从画布上删掉。"""
    alive = []
    k = dt * 25.0          # 旧速度是按 40ms 一帧写的
    for p in pet.particles:
        p["life"] -= dt * 0.55
        if p["life"] <= 0:
            pet.canvas.delete(p["item"])
            continue
        p["x"] += p["vx"] * k
        p["y"] += p["vy"] * k
        p["vy"] += 0.30 * pet.zoom * k
        r = p.get("r")
        if r:
            # 扬灰是画布矩形，得给全四个坐标，给两个会抛 TclError
            pet.canvas.coords(p["item"], p["x"] - r, p["y"] - r,
                              p["x"] + r, p["y"] + r)
        else:
            pet.canvas.coords(p["item"], p["x"], p["y"])
        alive.append(p)
    pet.particles = alive
