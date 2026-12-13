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
import time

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
    """睡觉时从枕头上飘起来的 Z。

    以前是每帧 6% 概率直接甩一个固定大小的粗体 Z，一秒钟能冒两三个，
    大小一样、颜色一样、直上直下，看着像冒泡不像睡着。现在：
      · 1.0~1.6 秒才放一个（pet._zzz_at 节流），偶尔换成小写 z
      · 一边升一边慢慢变大、颜色从深棕褪到浅棕，末尾自己消失
      · 走一点很轻的横向摆动，像呼气带出来的
    """
    now = time.time()
    if now < getattr(pet, "_zzz_at", 0.0):
        return
    pet._zzz_at = now + random.uniform(0.75, 1.15)

    w, h = pet._win_size()
    base = max(7, int(round(w * 0.105)))
    x = w * 0.76 + random.uniform(-0.8, 0.8)
    y = h * 0.54 + random.uniform(-1.0, 1.0)
    text = "Z" if random.random() < 0.7 else "z"
    item = pet.canvas.create_text(
        x, y, text=text, fill="#8a6a52",
        font=("Segoe UI", base, "bold"))
    pet.particles.append({
        "item": item, "photo": None, "x": x, "y": y,
        "vx": 0.12 * pet.zoom, "vy": -1.0 * pet.zoom, "g": 0.0,
        "life": 1.0, "decay": 0.30,
        "fs": (base * 0.55, base * 1.0),
        "c0": (122, 82, 54), "c1": (190, 170, 148),
        "ph": random.uniform(0, math.tau), "sway": 0.45 * pet.zoom,
    })


def step(pet, dt):
    """推进一帧：活着的挪位置、到期的从画布上删掉。"""
    alive = []
    k = dt * 25.0          # 旧速度是按 40ms 一帧写的
    for p in pet.particles:
        p["life"] -= dt * p.get("decay", 0.55)
        if p["life"] <= 0:
            pet.canvas.delete(p["item"])
            continue
        p["x"] += p["vx"] * k
        p["y"] += p["vy"] * k
        p["vy"] += p.get("g", 0.30 * pet.zoom) * k
        t = max(0.0, min(1.0, 1.0 - p["life"]))
        r = p.get("r")
        if r:
            # 扬灰是画布矩形，得给全四个坐标，给两个会抛 TclError
            pet.canvas.coords(p["item"], p["x"] - r, p["y"] - r,
                              p["x"] + r, p["y"] + r)
        elif p.get("fs"):
            # 睡觉的 Z：一边升一边长大、颜色褪浅，再带一点左右轻摆
            fs = p["fs"]
            sz = max(6, int(round(fs[0] + (fs[1] - fs[0]) * t)))
            c0, c1 = p["c0"], p["c1"]
            fill = "#%02x%02x%02x" % tuple(
                max(0, min(255, int(c0[i] + (c1[i] - c0[i]) * t))) for i in range(3))
            pet.canvas.itemconfig(p["item"], font=("Segoe UI", sz, "bold"), fill=fill)
            sx = math.sin(p["ph"] + t * 4.0) * p["sway"]
            pet.canvas.coords(p["item"], p["x"] + sx, p["y"])
        else:
            pet.canvas.coords(p["item"], p["x"], p["y"])
        alive.append(p)
    pet.particles = alive
