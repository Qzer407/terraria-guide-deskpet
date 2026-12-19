# -*- coding: utf-8 -*-
"""木箭：谁都能射，谁都能挨。

以前箭的飞行、重力、碰撞全塞在 `battle.py` 里，而且写死只认「史莱姆」一种目标，
宁芙只好自己写一套去偷 `battle.arrows` 判命中。现在目标只要求两件事：

    target.hit_test(x, y) -> bool     这一箭是不是打中了
    target.on_hit(x, y)               打中了做什么（扣血、闪白、碎块）

怪是哪种、有几只、在哪，箭这边完全不管。

原版数值（`original.py`）：箭总速 9.1 px/tick（弓 6.1 + 箭 3.0），长 32 源像素，
带很弱的重力。这里箭沿「出手那一刻」的方向直线飞，所以重点是「从哪指向哪」。
"""
from __future__ import annotations

import math

from PIL import Image

import deskpet.config as og

ARROW_PATH = None  # 由场景注入，见 bind()


def bind(path: str):
    """告诉这一层木箭贴图在哪。放一个 bind() 是为了不 import battle（会循环）。"""
    global ARROW_PATH
    ARROW_PATH = path


_FRAMES: dict[tuple, Image.Image] = {}
_IMGS: dict[tuple, Image.Image] = {}


def _source() -> Image.Image:
    if ARROW_PATH is None:
        raise RuntimeError("projectile.bind() 还没调用")
    return Image.open(ARROW_PATH).convert("RGBA")


def arrow_frame(length: int, right: bool) -> Image.Image:
    """水平朝左 / 朝右的箭（缓存）。"""
    length = max(16, int(length))
    key = (length, right)
    got = _FRAMES.get(key)
    if got is not None:
        return got
    im = _source()
    # 原图箭尖在底下（0 行是箭羽，31 行是尖），所以朝右要逆时针转 90°
    im = im.rotate(90 if right else -90, resample=Image.NEAREST, expand=True)
    k = length / max(1, im.width)
    im = im.resize((length, max(4, int(im.height * k))), Image.NEAREST)
    _FRAMES[key] = im
    return im


def arrow_frame_aim(length: int, dx: float, dy: float) -> Image.Image:
    """朝屏幕方向 (dx, dy) 飞的箭。

    原图箭尖朝下（屏幕角度 +90°）。要指到 ang，得逆时针补 (ang - 90)，
    PIL 的 rotate 逆时针为正，所以取它的负数。
    """
    length = max(12, int(length))
    ang = math.degrees(math.atan2(dy, dx))
    pil = int(round((90.0 - ang) / 6.0)) * 6        # 量化到 6°，别把缓存撑爆
    key = (length, pil)
    got = _IMGS.get(key)
    if got is not None:
        return got
    im = _source()
    k = length / float(im.height)
    im = im.resize((max(3, int(im.width * k)), length), Image.NEAREST)
    im = im.rotate(pil, resample=Image.NEAREST, expand=True)
    _IMGS[key] = im
    return im


class Arrows:
    """台面上在飞的所有箭。一只实例跟着一个 Stage 走。"""

    def __init__(self, stage, pet):
        self.stage = stage
        self.pet = pet
        self.arrows: list[dict] = []
        #: 场景把自己的粒子系统挂进来（血点、烟、gore 都跑在它上面）。
        #: 兔子被射死时要用它冒烟，所以跟着箭走——箭一定在场景里，粒子一定在。
        self.particles = None

    # ---------------- 发射 ---------------- #
    def _length(self) -> int:
        return max(12, int(og.dist(og.ARROW_DRAW, self.pet.zoom)))

    def clear(self):
        canvas = self.stage.canvas
        for a in self.arrows:
            if canvas is not None:
                try:
                    canvas.delete(a["item"])
                except Exception:
                    pass
        self.arrows = []

    def launch(self, hx, hy, vx, vy, team="guide", damage=None):
        """按给定速度射一箭（屏幕坐标出手点）。

        team 决定这一箭打谁：`"guide"` 的箭只打 `team="mob"` 的目标，
        反过来也一样。以前没有这个字段，怪一旦会远程就会被自己的箭打中。
        damage 是这一箭的伤害值；留空时 guide 阵营用木弓+木箭的原版伤害。
        """
        canvas = self.stage.canvas
        if canvas is None:
            return
        d = math.hypot(vx, vy) or 1.0
        ux, uy = vx / d, vy / d
        length = self._length()
        img = arrow_frame_aim(length, ux, uy)
        ang = int(round(math.degrees(math.atan2(uy, ux)) / 6.0)) * 6
        photo = self.stage.photo(img, ("aim", length, ang))
        # 箭尾搭在弓心：箭整体沿飞行方向前推半个身位，否则后半截会压在脸上
        ax = hx + ux * length * 0.5
        ay = hy + uy * length * 0.5
        item = canvas.create_image(ax - self.stage.vl, ay - self.stage.vt,
                                   image=photo, anchor="center")
        if damage is None:
            damage = og.ARROW_DMG if team == "guide" else 0
        self.arrows.append({"x": ax, "y": ay, "vx": vx, "vy": vy,
                            "item": item, "trav": 0.0, "age": 0.0,
                            "team": team, "dmg": damage})

    def shoot_at(self, hx, hy, tx, ty, team="guide", damage=None):
        """从 (hx,hy) 朝 (tx,ty) 直线射一箭，速度用原版箭速。"""
        dx, dy = tx - hx, ty - hy
        d = math.hypot(dx, dy)
        if d < 1e-3:
            dx, dy, d = float(1 if self.pet.dir >= 0 else -1), 0.0, 1.0
        speed = og.v(og.ARROW_V_TOTAL, self.pet.zoom)
        self.launch(hx, hy, dx / d * speed, dy / d * speed, team=team, damage=damage)

    # ---------------- 飞行 ---------------- #
    def step(self, dt, targets=(), ground=None):
        if not self.arrows:
            return
        canvas = self.stage.canvas
        if canvas is None:
            return
        # 兔子也会挨箭。箭在屏幕坐标上飞，兔子是独立窗口、也在屏幕坐标上 ——
        # 天然对得上，不用换算。场景各自组 targets 表（史莱姆 / 宁芙各一份），
        # 统一在这里补上，省得每加一场戏都要记得手动加兔子。
        bunny = getattr(self.pet, "bunny", None)
        if (bunny is not None and getattr(bunny, "active", False)
                and not getattr(bunny, "dying", False)):
            # 顺手把粒子系统塞给它：兔子死在哪儿就往哪儿冒烟，走同一层画布
            bunny.fx = self.particles
            targets = tuple(targets) + (bunny,)
        grav = og.acc(og.ARROW_G, self.pet.zoom)
        vl, vt, vw, vh = self.stage.vl, self.stage.vt, self.stage.vw, self.stage.vh
        keep = []
        for a in self.arrows:
            a["vy"] += grav * dt
            dx = a["vx"] * dt
            dy = a["vy"] * dt
            dist = math.hypot(dx, dy)
            # 箭一帧能走几十像素，比小尺寸的怪还宽，必须拆成小步判，不然会穿过去
            steps = max(1, int(dist / 6.0))
            hit = None
            for _ in range(steps):
                a["x"] += dx / steps
                a["y"] += dy / steps
                for tg in targets:
                    if getattr(tg, "team", "mob") == a.get("team", "guide"):
                        continue
                    # 有的目标只挨特定阵营的箭（兔子只挨向导的箭）
                    acc = getattr(tg, "accepts", None)
                    if acc is not None and not acc(a.get("team", "guide")):
                        continue
                    if tg.hit_test(a["x"], a["y"]):
                        hit = tg
                        break
                if hit is not None:
                    break
            a["age"] = a.get("age", 0.0) + dt
            a["trav"] += dist
            try:
                canvas.coords(a["item"], a["x"] - vl, a["y"] - vt)
            except Exception:
                continue
            if hit is not None:
                try:
                    canvas.delete(a["item"])
                except Exception:
                    pass
                hit.on_hit(a["x"], a["y"], a.get("dmg", og.ARROW_DMG))
                continue
            # 原版 Projectile.timeLeft：生成 1200 tick（20 秒）后消失；
# 桌宠再加一条舞台外裁剪，免得箭飞出屏幕后还白占一个画布图元
            if (a["age"] * 60.0 >= og.ARROW_LIFE_TICKS
                    or a["x"] < vl - 200 or a["x"] > vl + vw + 200
                    or a["y"] < vt - 200 or a["y"] > vt + vh + 200):
                try:
                    canvas.delete(a["item"])
                except Exception:
                    pass
                continue
            keep.append(a)
        self.arrows = keep
