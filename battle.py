# -*- coding: utf-8 -*-
"""随机事件：泰拉瑞亚史莱姆上门找向导打架。

素材全部来自游戏原版：
    assets/source/blue_slime.png    蓝史莱姆身体（32x22）
    assets/source/wooden_arrow.png  木箭（14x32）

舞台是一层铺满整个虚拟屏幕的透明窗口，鼠标完全穿透，不挡任何操作，
平时 withdraw，只在开打时出现。
"""
from __future__ import annotations

import ctypes
import math
import os
import random
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

import original as og

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets", "source")
SLIME_PATH = os.path.join(ASSETS, "blue_slime.png")
ARROW_PATH = os.path.join(ASSETS, "wooden_arrow.png")

# 战斗层用纯品红做透明键：木箭的棕色和桌宠那层用的咖啡色键太接近，会互相吃掉
KEY = "#FF00FE"
KEY_RGB = (255, 0, 254)

SLIME_W, SLIME_H = 32, 22

# 弹跳节奏全部来自原版 AI_001_Slimes，见 original.py：
#   普通跳 -6 px/tick、水平 +2；大跳 -8、水平 +3；落地后站 2 秒（大跳后 3.33 秒），
#   起跳前 30 tick 抖动。这里只留一个「大跳间隔」和血量。
SLIME_BIG_EVERY = og.SLIME_BIG_EVERY
# 原版的「站 2 秒再跳」在游戏里有地形和其它怪垫着，桌面上就它一个，站两秒显得发呆。
# 这里只压等待时间（跳高、跳距、起跳速度全部保持原版），节奏按 0.35 倍走：站 0.7 秒。
# 再短就只剩抖了 —— 起跳前那下「攒劲」本身要 0.5 秒，压缩到 0.35 刚好 0.17 秒可见。
SLIME_PACE = 0.35
# 原版蓝史莱姆 14 HP、木弓 5 伤 ≈ 3 箭。桌面版射箭间隔 0.9 秒，4 箭打 3.6 秒，
# 正好赶上它跳两次、撞一次。
SLIME_HP = 4

ATTACK_RANGE = 165.0  # 进到这个距离向导开始射


# --------------------------------------------------------------------------- #
# 素材与贴图
# --------------------------------------------------------------------------- #
def _click_through(hwnd: int):
    try:
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_NOACTIVATE = 0x08000000
        WS_EX_TOOLWINDOW = 0x00000080
        u = ctypes.windll.user32
        style = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
        u.SetWindowLongW(
            hwnd, GWL_EXSTYLE,
            style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW,
        )
        u.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0027 | 0x0004)
    except Exception:
        pass


_SLIME_BASE: dict[float, Image.Image] = {}


def slime_base(flash: float = 0.0) -> Image.Image:
    """原版身体 + 原版的墨黑小眼睛；flash>0 时整体发白（受击）。"""
    key = round(flash, 2)
    got = _SLIME_BASE.get(key)
    if got is not None:
        return got
    base = Image.open(SLIME_PATH).convert("RGBA")
    d = ImageDraw.Draw(base)
    # 泰拉瑞亚史莱姆的五官：两只 2x3 的墨黑眼睛
    for ex in (11, 17):
        d.rectangle([ex, 9, ex + 1, 11], fill=(8, 10, 22, 255))
    if key > 0:
        alpha = base.split()[3]
        white = Image.new("RGBA", base.size, (255, 255, 255, 255))
        # 别闪成全白，留一点蓝色轮廓才看得出是史莱姆
        white.putalpha(alpha.point(lambda a: int(a * min(0.72, key))))
        base = Image.alpha_composite(base, white)
    _SLIME_BASE[key] = base
    return base


_FRAMES: dict[tuple, Image.Image] = {}


def slime_frame(w: int, squash: float, flash: float = 0.0) -> Image.Image:
    w = max(12, int(w))
    squash = round(max(0.55, min(1.35, squash)) * 25) / 25.0
    flash = round(max(0.0, min(1.0, flash)) * 5) / 5.0
    key = (w, squash, flash)
    got = _FRAMES.get(key)
    if got is not None:
        return got
    base = slime_base(flash)
    h = int(w * SLIME_H / SLIME_W)
    im = base.resize((w, h), Image.NEAREST)
    if squash != 1.0:
        # 压扁时横向摊开，保持体积感
        nw = int(w * (1.0 + (1.0 - squash) * 0.60))
        nh = int(h * squash)
        im = im.resize((max(8, nw), max(6, nh)), Image.NEAREST)
    _FRAMES[key] = im
    return im


_ARROWS: dict[tuple, Image.Image] = {}


def arrow_frame(length: int, right: bool) -> Image.Image:
    length = max(16, int(length))
    key = (length, right)
    got = _ARROWS.get(key)
    if got is not None:
        return got
    im = Image.open(ARROW_PATH).convert("RGBA")
    # 原图箭尖在底下（0 行是箭羽，31 行是尖），所以朝右要逆时针转 90°
    im = im.rotate(90 if right else -90, resample=Image.NEAREST, expand=True)
    k = length / max(1, im.width)
    im = im.resize((length, max(4, int(im.height * k))), Image.NEAREST)
    _ARROWS[key] = im
    return im


_ARROW_ANG: dict[tuple, Image.Image] = {}


def arrow_frame_aim(length: int, dx: float, dy: float) -> Image.Image:
    """朝屏幕方向 (dx, dy) 飞的箭。

    原图箭尖朝下（屏幕角度 +90°）。要指到 ang，得逆时针补 (ang - 90)，
    PIL 的 rotate 逆时针为正，所以取它的负数。
    """
    length = max(12, int(length))
    ang = math.degrees(math.atan2(dy, dx))
    pil = int(round((90.0 - ang) / 6.0)) * 6        # 量化到 6°，别把缓存撑爆
    key = (length, pil)
    got = _ARROW_ANG.get(key)
    if got is not None:
        return got
    im = Image.open(ARROW_PATH).convert("RGBA")
    k = length / float(im.height)
    im = im.resize((max(3, int(im.width * k)), length), Image.NEAREST)
    im = im.rotate(pil, resample=Image.NEAREST, expand=True)
    _ARROW_ANG[key] = im
    return im


_PHOTOS: dict = {}


def photo_of(img: Image.Image, tag):
    """按 tag 缓存 PhotoImage —— 每帧 new 一张会一直涨内存。"""
    got = _PHOTOS.get(tag)
    if got is not None:
        return got
    base = Image.new("RGB", img.size, KEY_RGB)
    base.paste(img, (0, 0), img)
    got = ImageTk.PhotoImage(base)
    _PHOTOS[tag] = got
    return got


# --------------------------------------------------------------------------- #
# 战斗
# --------------------------------------------------------------------------- #
class BattleScene:
    def __init__(self, pet):
        self.pet = pet
        self.win = None
        self.canvas = None
        self.item = None
        self.active = False
        self.slime = None
        self.arrows = []
        self.fx = []
        self.job = None
        self.finished_at = None
        self._t = 0.0
        self.fps = 0.0
        self._nframes = 0
        self._fps_t0 = 0.0

        self.vl = 0
        self.vt = 0
        self.vw = 1920
        self.vh = 1080

    # ---------------- 窗口 ---------------- #
    def _ensure(self):
        r = self.pet.root
        self.vl = r.winfo_vrootx()
        self.vt = r.winfo_vrooty()
        self.vw = max(400, r.winfo_vrootwidth())
        self.vh = max(400, r.winfo_vrootheight())
        if self.win is not None:
            return
        self.win = tk.Toplevel(self.pet.root)
        self.win.overrideredirect(True)
        self.win.config(bg=KEY)
        try:
            self.win.wm_attributes("-transparentcolor", KEY)
        except Exception:
            pass
        self.win.attributes("-topmost", True)
        self.win.geometry(f"{self.vw}x{self.vh}+{self.vl}+{self.vt}")
        self.canvas = tk.Canvas(self.win, width=self.vw, height=self.vh,
                                bg=KEY, highlightthickness=0, bd=0)
        self.canvas.pack()
        self.win.update_idletasks()
        try:
            hwnd = self.win.winfo_id()
            parent = ctypes.windll.user32.GetParent(hwnd)
            _click_through(parent or hwnd)
        except Exception:
            pass
        self.win.withdraw()

    # ---------------- 几何 ---------------- #
    def _metrics(self):
        body_h = 240.0 * self.pet.zoom * 0.875
        sw = max(10, int(body_h * SLIME_W / 56.0))
        return sw, max(7, int(sw * SLIME_H / SLIME_W))

    def _pet_center(self):
        w, h = self.pet._win_size()
        return self.pet.x + w / 2.0, self.pet.y + h

    # ---------------- 开始 / 收场 ---------------- #
    def start(self) -> bool:
        if self.active:
            return False
        pet = self.pet
        if pet.mode in ("drag", "fall"):
            return False
        self._ensure()

        sw, sh = self._metrics()
        self.sw, self.sh = sw, sh
        # 射程要容得下「走位半步」：贴脸时往一侧挪 0.85 个身位，人还得在射程里，
        # 否则一走位就脱离射程、停火不动，看着像卡住了（上一版就是这么废掉走位的）
        self.range = max(150.0, sw * 3.4)
        # 站桩挨打不像原版玩家：贴到半个射程就侧移半步，节奏是「打一箭、退一步」
        # 两箭之间的间隔：原版 useTime 0.5 秒是「玩家手速上限」，向导 NPC 本来不射箭，
        # 0.5 秒连发在桌面上就是打靶；0.9 秒刚好是「拉弓 0.52 + 收手 0.38」，看着是一瞄一射
        self.shoot_gap = 0.9
        # 原版史莱姆一跳只前进约 60 游戏像素（1 个身位），而且两次跳之间要站 2 秒，
        # 平均下来只有 29*zoom px/s；出现距离按这个节奏收短，不然得等七八秒才开打
        far = max(140.0, min(520.0, 520.0 * (sw / 120.0)))
        cx, ground = self._pet_center()

        side = random.choice((-1, 1))
        if side < 0:
            start_x = self.vl - sw * 0.6
        else:
            start_x = self.vl + self.vw + sw * 0.6
        # 太远的话史莱姆要走十几秒，从屏幕边上"跳出来"就够了
        if abs(start_x - cx) > far:
            start_x = cx + math.copysign(far, start_x - cx)
        dist = abs(start_x - cx)

        self.slime = {
            "x": float(start_x),
            "y": float(ground),
            "vmax": max(34.0, min(230.0, min(dist / 3.4, sw * 1.45))),
            "move": 0.0,
            # 一落地就起跳：出场那一下是从屏幕边「蹦」出来的，不用先站两秒
            "t": og.SLIME_REST,
            "air": False,
            "vy": 0.0,               # 原版给出的竖直速度（px/s）
            "vx": 0.0,               # 起跳瞬间定的水平速度，空中不再变
            "hops": 0,               # 这一轮已经跳了几次，够 4 次来一次大跳
            "last_big": False,
            "landed": 0.0,
            "hop": 0.0,
            "hp": SLIME_HP,
            "flash": 0.0,
            "cool": 0.0,
            "dead": False,
        }
        self.arrows = []
        self.fx = []
        self.finished_at = None
        self.next_shot = 0.0
        self.kite_cd = 0.0
        self.home_x = pet.x        # 走位围着出发位置来回，别一路退到屏幕边
        self.pending = None

        self.canvas.delete("all")
        self.item = self.canvas.create_image(-9999, -9999, anchor="s")
        self.win.deiconify()
        self.win.attributes("-topmost", True)

        pet.face_to(start_x)
        pet.set_mode("idle")
        self._t = time.perf_counter()
        self.active = True
        self.fps = 0.0
        self._nframes = 0
        self._fps_t0 = self._t
        self._loop()
        return True

    def stop(self):
        self.active = False
        if self.job is not None:
            try:
                self.pet.root.after_cancel(self.job)
            except Exception:
                pass
            self.job = None
        if self.canvas is not None:
            try:
                self.canvas.delete("all")
            except Exception:
                pass
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None
            self.canvas = None
        self.slime = None
        self.arrows = []
        self.fx = []
        self.item = None
        _FRAMES.clear()
        _PHOTOS.clear()

    # ---------------- 接管操控：射箭 ---------------- #
    def _reveal(self) -> bool:
        """确保全屏层存在并显示（没有史莱姆时也能单独放箭）。"""
        self._ensure()
        if self.win is None:
            return False
        try:
            if self.win.state() == "withdrawn":
                self.win.deiconify()
                self.win.attributes("-topmost", True)
        except Exception:
            return False
        return True

    def shoot_at(self, hx, hy, tx, ty):
        """从手部 (hx, hy) 朝鼠标 (tx, ty) 射一箭。

        方向就是出手那一刻的朝向：箭沿直线飞、不带重力，所以重点是
        「从哪儿指向哪儿」，而不是鼠标最终落在哪个点上。
        """
        if not self._reveal():
            return
        dx, dy = tx - hx, ty - hy
        d = math.hypot(dx, dy)
        if d < 1e-3:
            dx, dy, d = float(1 if self.pet.dir >= 0 else -1), 0.0, 1.0
        speed = og.v(og.ARROW_V_TOTAL, self.pet.zoom)
        length = max(12, int(og.dist(og.ARROW_DRAW, self.pet.zoom)))
        img = arrow_frame_aim(length, dx, dy)
        ang = int(round(math.degrees(math.atan2(dy, dx)) / 6.0)) * 6
        photo = photo_of(img, ("aim", length, ang))
        # 箭尾搭在弓心：箭整体沿飞行方向前推半个身位，否则箭的后半截会压在脸上
        ux, uy = dx / d, dy / d
        ax = hx + ux * length * 0.5
        ay = hy + uy * length * 0.5
        item = self.canvas.create_image(ax - self.vl, ay - self.vt,
                                        image=photo, anchor="center")
        self.arrows.append({"x": ax, "y": ay,
                            "vx": ux * speed, "vy": uy * speed,
                            "item": item, "trav": 0.0})
        if self.job is None:
            self._t = time.perf_counter()
            self._loop()

    # ---------------- 主循环 ---------------- #
    def _loop(self):
        # 没开战、也没有在飞的箭，循环就停下、把这层收起来
        if not self.active and not self.arrows and not self.fx:
            self.job = None
            if self.win is not None and self.slime is None:
                try:
                    self.win.withdraw()
                except Exception:
                    pass
            return
        now = time.perf_counter()
        try:
            self._step(now)
        except tk.TclError:
            self.active = False
            self.job = None
            return
        self.job = self.pet.root.after(30, self._loop)

    def _step(self, now):
        dt = min(0.06, max(0.001, now - self._t))
        self._t = now
        s = self.slime
        if s is None:
            # 没有史莱姆：只是接管操控射出去的箭还在飞
            self._step_arrows(dt, None)
            self._step_fx(dt)
            return
        pet = self.pet

        if pet.mode in ("drag", "fall"):
            self.stop()
            return

        cx, ground = self._pet_center()
        w, h = pet._win_size()

        # ---- 弹跳（原版 AI_001_Slimes 的抛物线）----
        # 原版史莱姆的移动方式不是「一直平移」，而是一跳一跳挪：
        # 落地后站着攒 2 秒（大跳后 3.33 秒），起跳前 30 tick 抖一下，
        # 起跳那一刻才拿到水平速度，整个空中速度不变，落地就被地面磨掉。
        dist = s["x"] - cx
        s["t"] += dt
        squash = 1.0
        zoom = pet.zoom

        if s["air"]:
            # 精确积分（y += v·dt + ½a·dt²）：主循环只有 30fps，
            # 用朴素的「先加再走」每帧都会少算一点，跳高会矮 10% 以上
            g = og.acc(og.GRAVITY, zoom)
            s["y"] += s["vy"] * dt + 0.5 * g * dt * dt
            s["vy"] += g * dt
            s["x"] += s["vx"] * dt
            if s["y"] >= ground:
                s["y"] = ground
                s["air"] = False
                s["vy"] = 0.0
                s["vx"] = 0.0
                s["t"] = 0.0
                s["hops"] += 1
                s["landed"] = 0.10          # 落地压一下，0.1 秒回弹
                squash = 0.78
        elif not s["dead"]:
            big = s["hops"] >= SLIME_BIG_EVERY
            rest = (og.SLIME_BIG_REST if s["last_big"] else og.SLIME_REST) * SLIME_PACE
            s["landed"] = max(0.0, s["landed"] - dt)
            if s["landed"] > 0:
                squash = 0.78 + 0.22 * (1.0 - s["landed"] / 0.10)
            t0 = max(0.0, rest - og.SLIME_WINDUP * SLIME_PACE)
            if s["t"] >= t0:                     # 起跳前抖动（原版 aiAction = 1）
                k = min(1.0, (s["t"] - t0) / og.SLIME_WINDUP)
                squash = 0.82 + 0.06 * math.sin(k * math.pi * 6.0)
            if s["t"] >= rest:
                jump_v = og.SLIME_BIG_V if big else og.SLIME_JUMP_V
                run_v = og.SLIME_BIG_VX if big else og.SLIME_JUMP_VX
                s["vy"] = -og.v(jump_v, zoom)
                s["vx"] = math.copysign(og.v(run_v, zoom),
                                        -dist if abs(dist) > 1.0 else 1.0)
                s["last_big"] = big
                if big:
                    s["hops"] = 0
                s["air"] = True
                s["t"] = 0.0
                squash = 1.08

        hop = ground - s["y"]

        # 扑到身上：两边都抖一下
        s["cool"] = max(0.0, s["cool"] - dt)
        if (s["air"] and not s["dead"] and s["cool"] <= 0
                and abs(dist) < (self.sw + w * 0.22) * 0.52):
            s["cool"] = 2.2
            s["x"] += math.copysign(self.sw * 0.5, dist)
            pet.hit_by_slime(dist)

        # ---- 贴图 ----
        s["flash"] = max(0.0, s["flash"] - dt * 3.4)
        flash = round(s["flash"], 2)
        base_squash = squash * (0.72 if s["dead"] else 1.0)
        img = slime_frame(self.sw, base_squash, 0.6 if s["dead"] else flash)
        photo = photo_of(img, ("slime", self.sw, round(base_squash, 2), 0.6 if s["dead"] else flash))
        self.canvas.itemconfig(self.item, image=photo)
        self.canvas.coords(self.item, s["x"] - self.vl, ground - hop - self.vt)

        # ---- 还手 ----
        # 这里不能再用 mode in ("idle", "attack") 当条件：一旦走位插进来，mode 变成 walk，
        # 开火节奏就被打断，实际会变成两秒多才射出一箭的抽风节奏（实测开火间隔 2.6s）。
        # 现在只排除「被拖拽 / 在坠落 / 接管操控」这三种情况，射箭走独立冷却。
        can_act = pet.mode not in ("drag", "fall") and not getattr(pet, "takeover", False)
        if not s["dead"] and can_act and abs(dist) < self.range and now >= self.next_shot:
            pet.face_to(s["x"])
            self.next_shot = now + self.shoot_gap
            pet.set_mode("attack", 0.52)
            self.pending = now + 0.17

        # ---- 走位：史莱姆快贴到身上才侧移半步 ----
        # 边走边射才是原版玩家打近战怪的样子。只挪 0.85 个身位，挪完还在射程里，
        # 所以下一箭不会断；挪太远（上一版 1.25 倍射程外撤）史莱姆永远追不上，整场就成打靶了。
        # 触发点到 0.3 个射程（约 45px）才走：走太早会变成「见着就躲」，一次都撞不到。
        if not s["dead"] and can_act and now >= self.kite_cd \
                and abs(dist) < self.range * 0.3:
            self._kite(s, cx, now)

        if self.pending and now >= self.pending:
            self.pending = None
            self._shoot(s)

        self._step_arrows(dt, s)
        self._step_fx(dt)

        # ---- 结束 ----
        if s["dead"]:
            if self.finished_at is None:
                self.finished_at = now
            elif now - self.finished_at > 1.05:
                pet.set_mode("idle")
                self.stop()
                return

        self._nframes += 1
        if now - self._fps_t0 >= 1.0:
            self.fps = self._nframes / (now - self._fps_t0)
            self._nframes = 0
            self._fps_t0 = now

    # ---------------- 细节 ---------------- #
    def _kite(self, s, cx, now):
        """史莱姆贴脸了，往空的一侧挪半步（散步速度，0.55 个身位）。

        距离按「身位」算，不按「射程的多少倍」：后者会直接撤出射程，
        史莱姆追不上，战斗变成打靶（上一版就是这个毛病）。
        0.55 身位是散步 0.6 秒能走完的量 —— 再远走不完就被撞断，看着像原地踏步。
        """
        pet = self.pet
        w = pet._win_size()[0]
        left = pet.x - self.vl
        right = (self.vl + self.vw) - (pet.x + w)
        away = -1.0 if s["x"] >= cx else 1.0
        # 那边贴着屏幕边就换一边
        if away < 0 and left < w * 0.6:
            away = 1.0
        elif away > 0 and right < w * 0.6:
            away = -1.0
        # 从出发点飘太远就往回走：这一趟的落点比现在还远就不走了
        drift = pet.x - self.home_x
        step = away * w * 0.55
        if abs(drift) > w * 1.1 and abs(drift + step) > abs(drift):
            away = -away
            step = away * w * 0.55
        if pet.flee_to(pet.x + step):
            self.kite_cd = now + 1.15
        else:
            self.kite_cd = now + 0.45

    def _shoot(self, s):
        hx, hy = self.pet.hand_pos()
        tx = s["x"]
        ty = s["y"] - self.sh * 0.75
        dx, dy = tx - hx, ty - hy
        d = math.hypot(dx, dy) or 1.0
        speed = og.v(og.ARROW_V_TOTAL, self.pet.zoom)
        vx, vy = dx / d * speed, dy / d * speed
        length = max(12, int(og.dist(og.ARROW_DRAW, self.pet.zoom)))
        right = dx >= 0
        img = arrow_frame(length, right)
        photo = photo_of(img, ("arrow", length, right))
        # 箭尾搭在弓心，箭整体前推半个身位（同 shoot_at，不然后半截压在脸上）
        ax = hx + dx / d * length * 0.5
        ay = hy + dy / d * length * 0.5
        item = self.canvas.create_image(ax - self.vl, ay - self.vt,
                                        image=photo, anchor="center")
        self.arrows.append({"x": ax, "y": ay, "vx": vx, "vy": vy,
                            "item": item, "trav": 0.0})

    def _step_arrows(self, dt, s):
        keep = []
        # 原版箭是带重力的（只是很弱，0.5 秒的飞行里下坠不到一个身位），
        # 所以箭出去之后 vy 会慢慢变大，飞远了会看出来是条弧线
        grav = og.acc(og.ARROW_G, self.pet.zoom)
        for a in self.arrows:
            a["vy"] += grav * dt
            dx = a["vx"] * dt
            dy = a["vy"] * dt
            dist = math.hypot(dx, dy)
            # 箭一帧能走几十像素，比小尺寸的史莱姆还宽，必须拆成小步判，不然会穿过去
            steps = max(1, int(dist / 6.0))
            hit = False
            for _ in range(steps):
                a["x"] += dx / steps
                a["y"] += dy / steps
                if s is not None and not s["dead"] and self._arrow_hits(a, s):
                    hit = True
                    break
            a["trav"] += dist
            cx = a["x"] - self.vl
            cy = a["y"] - self.vt
            self.canvas.coords(a["item"], cx, cy)
            if hit:
                self.canvas.delete(a["item"])
                self._damage(s, a["x"], a["y"])
                continue
            if (a["trav"] > 2600 or a["x"] < self.vl - 200 or a["x"] > self.vl + self.vw + 200
                    or a["y"] < self.vt - 200 or a["y"] > self.vt + self.vh + 200):
                self.canvas.delete(a["item"])
                continue
            keep.append(a)
        self.arrows = keep

    def _arrow_hits(self, a, s):
        if s is None:
            return False
        sx = s["x"] - self.vl
        sy = s["y"] - s.get("hop", 0.0) - self.sh * 0.55 - self.vt
        cx = a["x"] - self.vl
        cy = a["y"] - self.vt
        return (abs(cx - sx) < max(6.0, self.sw * 0.55)
                and abs(cy - sy) < max(5.0, self.sh * 0.95))

    def _damage(self, s, x, y):
        s["hp"] -= 1
        s["flash"] = 1.0
        away = 1.0 if s["x"] >= self._pet_center()[0] else -1.0
        s["x"] += away * self.sw * 0.55
        self._flash(x, y)
        self._burst(x, y, 0.6)
        if s["hp"] <= 0:
            s["dead"] = True
            self.canvas.itemconfig(self.item, state="hidden")
            self._burst(s["x"], s["y"] - self.sh * 0.55, 1.0)
            self._burst(s["x"], s["y"] - self.sh * 0.35, 1.0)
            self._burst(s["x"], s["y"] - self.sh * 0.75, 0.7)
            # 掉一件战利品在它倒下的地方，等向导自己走过去捡
            try:
                self.pet.drop_loot(s["x"], s["y"])
            except Exception:
                pass
            self.pet.cheer()

    def _burst(self, x, y, power):
        n = int(6 + 9 * power)
        for _ in range(n):
            ang = random.uniform(0, math.tau)
            sp = random.uniform(90, 340) * power
            size = random.uniform(3.0, 6.5) * max(0.6, self.pet.zoom)
            col = random.choice(("#3d7ae0", "#6ba8f5", "#1d3f86", "#dfe9ff"))
            item = self.canvas.create_rectangle(
                x - self.vl, y - self.vt, x - self.vl + size, y - self.vt + size,
                fill=col, outline="")
            self.fx.append({"item": item, "x": x, "y": y, "size": size,
                            "vx": math.cos(ang) * sp, "vy": math.sin(ang) * sp - 80,
                            "life": random.uniform(0.55, 0.95)})

    def _flash(self, x, y, r=None):
        r = r or max(4.0, self.sw * 0.24)
        item = self.canvas.create_oval(x - self.vl - r, y - self.vt - r,
                                       x - self.vl + r, y - self.vt + r,
                                       fill="#ffffff", outline="")
        self.fx.append({"item": item, "x": x, "y": y, "size": 0,
                        "vx": 0.0, "vy": 0.0, "life": 0.08, "flash": True})

    def _step_fx(self, dt):
        keep = []
        for p in self.fx:
            p["life"] -= dt
            if p["life"] <= 0:
                self.canvas.delete(p["item"])
                continue
            if p.get("flash"):
                keep.append(p)
                continue
            p["vy"] += 950 * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            x = p["x"] - self.vl
            y = p["y"] - self.vt
            sz = p["size"]
            self.canvas.coords(p["item"], x, y, x + sz, y + sz)
            keep.append(p)
        self.fx = keep
