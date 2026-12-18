# -*- coding: utf-8 -*-
"""粒子效果：换色的光点、落地的扬灰、睡觉头顶的原版 Zzz。

都是「画在画布上、每帧挪一点、过一会儿自己消失」的小东西，
跟掉落物（会吸附、能捡、进兜里）不是一类，所以单独放这里。

调用方只认三个生成函数 + 一个每帧推进函数，函数第一个参数是桌宠实例。

坑：扬灰用的是画布矩形，`canvas.coords` 必须给齐四个角；只给两个坐标
     会抛 TclError，把整帧带崩（主循环有兜底，但会白掉一帧）。

粒子的寿命(life)、初速、重力、Zzz 延迟/浮动频率都是桌面观感值：原版 Dust 是
8×8 单帧贴图靠漂移渐隐，wiki 未公开每颗颗粒的物理参数；下列区间未照搬原版，
列入待评估。
"""
from __future__ import annotations
from deskpet import timebase

import math
import os
import random
import time

from PIL import Image, ImageTk

import deskpet.art as pet_art
import deskpet.paths as pet_paths
import deskpet.scaling as scaling

# 原版 PC 1.4.5.8 源码里 Sleeping Icon(ItemID 5013)只作为床的鼠标悬停光标
# （Player.cs: cursorItemIconID = 5013），不悬浮在床内玩家头顶；因此桌宠睡觉时
# 不再绘制头顶 Zzz，也不再做上下浮动。

def sparks(pet, n=10):
    """换配色时从脚下升起的光点。"""
    colors = [(255, 226, 140, 255), (255, 176, 58, 255), (255, 255, 255, 255)]
    w, h = pet._win_size()
    for _ in range(n):
        size = int(random.uniform(2.7, 5.9) * pet.k)
        img = pet_art.render_spark(size, random.choice(colors))
        photo = ImageTk.PhotoImage(pet._to_photo(img))
        ang = random.uniform(0, math.tau)
        r = random.uniform(w * 0.05, w * 0.3)
        x = w * 0.5 + math.cos(ang) * r
        y = h * 0.78 + math.sin(ang) * r * 0.5
        item = pet.canvas.create_image(x, y, image=photo, anchor="center")
        pet.particles.append({
            "item": item, "photo": photo, "x": x, "y": y,
            "vx": math.cos(ang) * 0.21 * pet.k,
            "vy": -random.uniform(0.37, 0.69) * pet.k,
            "life": random.uniform(0.8, 1.1),
        })


def dust(pet, n=5):
    """落地那一下从脚边扬起的一小撮灰：有这口灰，砸下来才有落地的分量。"""
    w, h = pet._win_size()
    cx = w * 0.5
    cy = h - 6.4 * pet.k
    cols = ("#9a8f80", "#aea292", "#887d6f")
    for _ in range(n):
        r = max(1, int(round(random.uniform(1.2, 2.6) * scaling.of(pet).k)))
        side = random.choice((-1, 1))
        x0 = cx + random.uniform(1.6, 8.8) * pet.k * side
        # 用矩形不用椭圆：step() 每帧只给两个坐标，椭圆要四个会抛 TclError
        item = pet.canvas.create_rectangle(x0 - r, cy - r, x0 + r, cy + r,
                                           fill=random.choice(cols), width=0)
        pet.particles.append({
            "item": item, "photo": None, "x": x0, "y": cy, "r": r,
            "vx": side * random.uniform(0.43, 1.28) * pet.k,
            "vy": -random.uniform(0.27, 0.85) * pet.k,
            "life": random.uniform(0.30, 0.55),
        })


# 原版食物粒子（Player.ItemCheck_EmitFoodParticles，Player.cs L48389）：
# * 每 tick 在 itemAnimation > 0 时调用，50% 概率喷一粒；
# * 嘴部位置 MouthPosition + RandomVector2Square(-4,4)（游戏像素）；
# * 速度 1.3 px/tick，方向 = (direction, -0.8) 旋转 ±π/5 随机量；
# * Dust 类型固定 284，缩放 0.8~1.0，颜色取该食物的 FoodParticleColors。
# 苹果 4009 的粒子颜色源码集在未反编译的 ItemID.Sets 里，这里直接取苹果贴图
# 主色（红/亮红/浅红）做染色，与贴图调色板一致。
_FOOD_COLORS_APPLE = ((234, 54, 62, 255), (247, 116, 107, 255),
                      (185, 27, 42, 255))
_FOOD_DUST_TEX: dict[int, Image.Image] = {}


def _tinted_dust_284(k: float, color) -> Image.Image:
    key = int(round(k * 1000))
    base = _FOOD_DUST_TEX.get(key)
    if base is None:
        base = pet_art.dust_sprite(284, k).convert("RGBA")
        _FOOD_DUST_TEX[key] = base
    r, g, b, _a = color
    im = base.copy()
    px = im.load()
    for yy in range(im.height):
        for xx in range(im.width):
            pr, pg, pb, pa = px[xx, yy]
            if pa:
                # 乘法染色 + 保留原 alpha（原版 Dust.color 与贴图相乘）
                px[xx, yy] = (pr * r // 255, pg * g // 255,
                              pb * b // 255, pa)
    return im


def mouth_position(pet):
    """玩家嘴部在窗口画布里的坐标（px）。

    锚点用 art.mouth_point 的归一化坐标（按立绘正方形算，约定朝左），
    再按窗口宽度/高度和当前朝向镜像回画布坐标。
    """
    w, h = pet._win_size()
    s = float(getattr(pet, "art_size", lambda: min(w, h))())
    nx, ny = pet_art.mouth_point(getattr(pet, "form", "ash"))
    if int(getattr(pet, "dir", -1) or -1) > 0:
        nx = 1.0 - nx
    x = w * 0.5 + (float(nx) - 0.5) * s
    y = (h - s) + float(ny) * s
    return x, y


def food_dust(pet, n=1, direction=None):
    """在嘴边喷原版 Dust 284 食物碎屑（每粒对应一次 50% 判定成功的 tick）。"""
    k = float(pet.k)
    mx, my = mouth_position(pet)
    side = int(direction if direction is not None else getattr(pet, "dir", -1))
    if side == 0:
        side = -1
    tick_to_frame = 60.0 / 25.0   # 1.3 px/tick → fx 每 40ms 速度单位
    for _ in range(max(1, int(n))):
        color = random.choice(_FOOD_COLORS_APPLE)
        scale = random.uniform(0.8, 1.0)
        im = _tinted_dust_284(k * scale, color)
        photo = ImageTk.PhotoImage(pet._to_photo(im))
        # RandomVector2Square(-4, 4) 游戏像素
        x = mx + random.uniform(-4.0, 4.0) * k
        y = my + random.uniform(-4.0, 4.0) * k
        # spinningpoint=(direction, -0.8) 旋转 ±π/5 * RandomFloatDirection()
        base = math.atan2(-0.8, float(side))
        ang = base + random.uniform(-1.0, 1.0) * (math.pi / 5.0)
        speed = 1.3 * tick_to_frame
        vx = math.cos(ang) * speed
        vy = math.sin(ang) * speed
        item = pet.canvas.create_image(x, y, image=photo, anchor="center")
        pet.particles.append({
            "item": item, "photo": photo, "x": x, "y": y,
            "vx": vx, "vy": vy,
            "g": 0.055 * k,
            "life": random.uniform(0.35, 0.55),
            "decay": 0.9,
            "food_dust": True,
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
        r = max(1, int(round(random.uniform(1.2, 2.4) * scaling.of(pet).k)))
        x0 = w * 0.5 + random.uniform(-0.10, 0.10) * w
        y0 = h - w * 0.42 + random.uniform(-0.10, 0.10) * w
        item = pet.canvas.create_rectangle(x0 - r, y0 - r, x0 + r, y0 + r,
                                           fill=random.choice(cols), width=0)
        pet.particles.append({
            "item": item, "photo": None, "x": x0, "y": y0, "r": r,
            "vx": side * random.uniform(0.85, 2.24) * pet.k,
            "vy": -random.uniform(0.32, 1.17) * pet.k,
            "life": random.uniform(0.22, 0.40),
        })


def splash(pet, x, y, n=7):
    """浮标咬钩：在浮标那儿溅起一小簇水花（x/y 是画布坐标）。

    速度单位跟 dust 一样是「每 40ms 走多少像素」（fx.step 里 k = dt*25），
    所以别拿 px/s 直接填进来。
    """
    cols = ("#dff2ff", "#a8dcf2", "#77bcd8", "#f6fdff")
    for _ in range(n):
        r = max(1, int(round(random.uniform(0.7, 1.4) * scaling.of(pet).k)))
        item = pet.canvas.create_rectangle(x - r, y - r, x + r, y + r,
                                           fill=random.choice(cols), width=0)
        pet.particles.append({
            "item": item, "photo": None, "x": x, "y": y, "r": r,
            "vx": random.uniform(-0.9, 0.9) * pet.k,
            "vy": -random.uniform(0.45, 1.3) * pet.k,
            "life": random.uniform(0.30, 0.50),
        })


def stone(pet, n=8):
    """镐子啃地：脚边崩起来的碎石（石头灰 + 一点点铜矿的赤）。"""
    w, h = pet._win_size()
    cx = w * 0.5 + 5.0 * pet.k
    cy = h - 4.0 * pet.k
    cols = ("#8b8b8b", "#6e6e6e", "#a9a49b", "#c07a3a")
    for _ in range(n):
        r = max(1, int(round(random.uniform(1.0, 2.2) * scaling.of(pet).k)))
        side = random.choice((-1, 1))
        x0 = cx + random.uniform(0.0, 6.0) * pet.k * side
        item = pet.canvas.create_rectangle(x0 - r, cy - r, x0 + r, cy + r,
                                           fill=random.choice(cols), width=0)
        pet.particles.append({
            "item": item, "photo": None, "x": x0, "y": cy, "r": r,
            "vx": side * random.uniform(0.5, 1.5) * pet.k,
            "vy": -random.uniform(0.6, 1.6) * pet.k,
            "life": random.uniform(0.28, 0.50),
        })


def rain(pet, n=3):
    """下雨：原版 Rain.png 的雨丝（2×42 一根，淡蓝色那组，向右下斜着落）。

    只在他这一小块窗里下 —— 全屏铺一层透明窗去画雨，代价是每秒几十次
    全屏重绘，为了天气把桌宠拖成卡顿不划算（性能那一轮刚把稳态压到 2.4%）。
    """
    w, h = pet._win_size()
    for _ in range(n):
        sprite = random.choice(pet_art.RAIN_BLUE)
        im = pet_art.rain_sprite(sprite, pet.k)
        photo = ImageTk.PhotoImage(pet._to_photo(im))
        x = random.uniform(-2.0, w)
        y = -photo.height()
        item = pet.canvas.create_image(x, y, image=photo, anchor="nw")
        vy = random.uniform(15.0, 22.0) * pet.k
        pet.particles.append({
            "item": item, "photo": photo, "frames": [photo], "f": 0,
            "born": timebase.now(),
            "x": x, "y": y,
            "vx": 0.18 * vy,           # 原版雨是斜的：向右下
            "vy": vy,
            "g": 0.0,                  # 匀速下坠，别越掉越快
            "life": 1e9, "rain": True,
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


# ---------------- 原版表情气泡（EmoteBubble） ---------------- #
# 原版 MakeLocalPlayerEmote(emoteId) → NewBubble(..., 360)，即 360 tick = 6 秒；
# 气泡画在玩家头顶，比例 1 游戏像素 = k 桌面像素。
# 素材统一取自原版 Images/Extra_48.png（8 列 × 39 行，34×28/格）：
#   row 0 col 1 = 正常气泡底框；row 0 col 0 = 首尾 6 tick 的空白小气泡；
#   row 1 + eid/4，col = eid%4*2 + frame = 两帧表情。
# 原版 EmoteBubble.Draw：生命 <6 tick 或已过 <6 tick 时只画 col0 空白气泡且不画表情；
# Update 每 8 tick 切换表情帧；lifeTime 360 tick；此处逐条照搬。
_EMOTE_BUBBLE_LIFE = 360.0 / 60.0
_EMOTE_FRAME_SEC = 8.0 / 60.0
_EMOTE_FADE_TICKS = 6
_EMOTE_IMG: dict = {}


def _emote_cell(eid: int, frame: int, fade: bool, k: float):
    """原版 Extra_48 单元格按 k 最近邻放大（返回独立副本，不保留透明边）。"""
    key = (int(eid), int(frame), bool(fade), round(float(k), 3))
    im = _EMOTE_IMG.get(key)
    if im is not None:
        return im
    base_dir = os.path.join(pet_paths.UI_DIR, "emotes")
    atlas = Image.open(os.path.join(base_dir, "extra_48.png")).convert("RGBA")
    cw = atlas.width // 8
    ch = atlas.height // 39
    if fade:
        comp = atlas.crop((0, 0, cw, ch))
    else:
        eid = int(eid)
        col = eid % 4 * 2 + (1 if int(frame) else 0)
        row = 1 + eid // 4
        comp = atlas.crop((cw, 0, cw * 2, ch)).copy()
        comp.alpha_composite(atlas.crop((col * cw, row * ch,
                                         (col + 1) * cw, (row + 1) * ch)))
    kk = float(k)
    if abs(kk - 1.0) > 1e-6:
        w = max(1, int(round(comp.width * kk)))
        h = max(1, int(round(comp.height * kk)))
        comp = comp.resize((w, h), Image.NEAREST)
    _EMOTE_IMG[key] = comp
    return comp


def _emote_frames(eid: int, k: float):
    """原版两帧表情（含正常气泡底框，34×28 单元格）。"""
    return [_emote_cell(eid, 0, False, k), _emote_cell(eid, 1, False, k)]


def _emote_fade(k: float):
    """首尾 6 tick 的空白气泡（Extra_48 row0 col0，34×28 单元格）。"""
    return _emote_cell(0, 0, True, k)


def _bubble_anchor(pet):
    """气泡底边中点（原版 origin=(frame.Width/2, frame.Height)）。

    Extra_48 单元格 34×28，可见气泡占左上 32×26；为了保持与原有可见气泡
    「底边中心对齐玩家头顶」的位置一致，画布锚点需补 (k, 2k)。
    """
    w, h = pet._win_size()
    art = pet.art_size()
    k = pet.k
    return w / 2.0 + k, h - art + 5.0 * k


def clear_emote_bubble(pet):
    st = getattr(pet, "emote_bubble_state", None)
    if st is not None:
        try:
            pet.canvas.delete(st["item"])
        except Exception:
            pass
        pet.emote_bubble_state = None


def emote_bubble(pet, eid: int):
    """在玩家头顶显示原版表情气泡 6 秒（重复调用会替换上一个）。"""
    clear_emote_bubble(pet)
    now = timebase.now()
    frames = _emote_frames(eid, pet.k)
    photos = [ImageTk.PhotoImage(pet._to_photo(im)) for im in frames]
    fade_photo = ImageTk.PhotoImage(pet._to_photo(_emote_fade(pet.k)))
    cx, cy = _bubble_anchor(pet)
    # 原版 lifeTimeStart - lifeTime = 0 < 6：起始前 6 tick 显示空白小气泡
    item = pet.canvas.create_image(cx, cy, image=fade_photo, anchor="s")
    pet.emote_bubble_state = {
        "item": item, "photo": fade_photo, "photos": photos,
        "fade_photo": fade_photo, "fade": True,
        "frame_idx": 0, "start": now, "eid": int(eid),
        "until": now + _EMOTE_BUBBLE_LIFE,
    }
    try:
        pet.canvas.tag_raise(item)
    except Exception:
        pass
    return item


def _step_emote_bubble(pet):
    st = getattr(pet, "emote_bubble_state", None)
    if st is None:
        return
    now = timebase.now()
    if now >= st["until"]:
        clear_emote_bubble(pet)
        return
    start = st.get("start", now)
    until = st.get("until", now)
    elapsed_ticks = int(max(0.0, now - start) * 60.0 + 1e-9)
    remain_ticks = int(max(0.0, until - now) * 60.0 + 1e-9)
    fade = elapsed_ticks < _EMOTE_FADE_TICKS or remain_ticks < _EMOTE_FADE_TICKS
    photos = st.get("photos") or [st.get("photo")]
    if fade:
        if not st.get("fade"):
            st["fade"] = True
            st["photo"] = st.get("fade_photo") or photos[0]
            try:
                pet.canvas.itemconfigure(st["item"], image=st["photo"])
            except Exception:
                pass
    else:
        idx = int(elapsed_ticks // 8) % len(photos)
        if st.get("fade") or idx != st.get("frame_idx"):
            st["fade"] = False
            st["frame_idx"] = idx
            st["photo"] = photos[idx]
            try:
                pet.canvas.itemconfigure(st["item"], image=photos[idx])
            except Exception:
                pass
    cx, cy = _bubble_anchor(pet)
    try:
        pet.canvas.coords(st["item"], cx, cy)
        pet.canvas.tag_raise(st["item"])
    except Exception:
        pass


def step(pet, dt):
    """推进一帧：活着的挪位置、到期的从画布上删掉。"""
    _step_emote_bubble(pet)
    alive = []
    k = dt * 25.0          # 旧速度是按 40ms 一帧写的
    now = timebase.now()
    for p in pet.particles:
        p["life"] -= dt * p.get("decay", 0.55)
        if p["life"] <= 0:
            pet.canvas.delete(p["item"])
            continue
        p["x"] += p["vx"] * k
        p["y"] += p["vy"] * k
        p["vy"] += p.get("g", 0.08 * pet.k) * k
        if p.get("frames"):
            # 原版雨滴：一张 2×42 的 sprite 落到底就删（原版雨滴不做帧动画）
            pet.canvas.coords(p["item"], p["x"], p["y"])
            if p.get("rain") and p["y"] > pet._win_size()[1] + 4:
                pet.canvas.delete(p["item"])
                continue
            alive.append(p)
            continue
        r = p.get("r")
        if r:
            # 扬灰是画布矩形，得给全四个坐标，给两个会抛 TclError
            pet.canvas.coords(p["item"], p["x"] - r, p["y"] - r,
                              p["x"] + r, p["y"] + r)
        else:
            pet.canvas.coords(p["item"], p["x"], p["y"])
        alive.append(p)
    pet.particles = alive




