# -*- coding: utf-8 -*-
"""墓碑：向导死后立一块原版墓碑，复活之后自己走过去把它挖掉。

这一场戏只做一件事 —— **把「死亡 → 墓碑 → 复活 → 挖墓碑 → 变掉落物」这条链走完**：

    _die()            藏起立绘，在倒下那一点立墓碑（自己的小窗口）
    _revive()         人在墓碑旁边几步远的地方回来
    GraveDig.tick()   走过去 → 三镐 → 墓碑碎成一蓬石屑 → 掉一块墓碑物品

规矩（都是照原版，改了就不像）：

1. **墓碑是原版已放置贴图**：`Tiles_85.png` 头一档（2x2 格 = 32x32 游戏像素），
   不是自己画的、也不是物品图标放大。
2. **裂纹是原版 TileCracks**：和砍树同一张表、同一档强度，每挨一镐换密一档。
   墓碑是 2x2 格，四格里各叠一张 16x16 的裂纹帧 —— 原版图格就是逐格叠的。
3. **挖完是当场消失 + 石屑**：原版敲掉方块没有「半块躺在地上」，是方块消失、
   崩一蓬 Dust。石屑取 Dust.png 里石头那一颗（灰），不是木屑。
4. **挖完才掉物品**：掉落物走既有的 `pet.drop_loot`，向导自己过去捡。
5. **墓碑在人后面**：窗口钉在 Z 序下面（和人同层时排人后面），不挡人。
"""
from __future__ import annotations

import random
import time
import tkinter as tk

from PIL import Image, ImageTk

import deskpet.art as pet_art
import deskpet.paths as paths
from deskpet import sfx
from deskpet.win32 import (KEY, ensure_shown, make_click_through, place_below,
                           virtual_screen)

# 墓碑是 2x2 格：32x32 游戏像素（原版素材尺寸）。
# 下面 HITS/SWING/HIT_AT/DIG_GAP/REVIVE_AWAY/BURST_N/GIVE_UP 为桌面观感节拍与
# 站位/兜底值：原版墓碑破坏走物块耐久，wiki 未公开固定敲击次数，未照搬原版，待评估。
STONE_GAME = 32
# 挖几下碎（和挖矿的三镐一致）
HITS = 3
# 一镐多长时间：4 帧挥手 21→24、8 fps，一轮正好 0.5 秒（和挖矿/砍树同拍）
SWING = 0.5
# 这一镐里「镐头啃到墓碑」的时刻（秒，不是占比）：第 4 帧（0.375~0.5s）镐头
# 才落到底，落在 0.30 会在镐子还横在胸前时就崩裂纹，看着像没打到就裂了
HIT_AT = 0.40
# 站到离墓碑多近就开挖（游戏像素，从人中心到墓碑中心）
DIG_GAP = 30.0
# 复活时离墓碑多远（游戏像素）：留出「走过去」这段路
REVIVE_AWAY = 120.0
# 敲碎那一下崩多少石屑
BURST_N = 26
# 这一趟挖碑最多磨多久：走不过去（人被拖到别的屏、碑落在屏幕外）就放弃，
# 别永远占着 GRAVE 这一级 —— 否则拾取 / 闲逛 / 犯困全被压住，看着就是
# 「人杵在那儿不动、地上的钱不捡」。
GIVE_UP = 60.0
# Dust.png 里的石头灰（行 0 第 2 颗 = Stone）
DUST_STONE = 1

_STONES: dict[tuple, Image.Image] = {}


def tombstone_image(k: float = 1.0, damage: int = 0) -> Image.Image:
    """原版墓碑，按游戏像素拼好、叠上裂纹，最后一次性放大到桌面像素。

    `damage` 0~3：0 是完好的墓碑，1/2/3 分别叠原版裂纹表里越来越密的那三档。
    裂纹按 2x2 格逐格叠 —— 原版图格就是这么叠的，不是整块盖一张大裂纹。
    """
    key = (int(damage), round(float(k), 3))
    got = _STONES.get(key)
    if got is not None:
        return got
    base = Image.open(paths.TOMBSTONE).convert("RGBA")
    if damage > 0:
        frame = pet_art._crack_frame(int(damage)).crop((1, 1, 17, 17))   # 去掉 1px 留边
        for gx in (0, 1):
            for gy in (0, 1):
                base.alpha_composite(frame, (gx * 16, gy * 16))
    if abs(k - 1.0) > 1e-6:
        size = (max(2, int(round(base.width * k))), max(2, int(round(base.height * k))))
        base = base.resize(size, Image.NEAREST)
    _STONES[key] = base
    return base


class Tombstone:
    """立在桌面上的那一块墓碑（自己的透明小窗，鼠标穿透）。"""

    def __init__(self, pet):
        self.pet = pet
        self.win = None
        self.canvas = None
        self.item = None
        self.w = self.h = 0
        self.cx = 0.0          # 屏幕坐标：墓碑中心 x
        self.feet = 0.0        # 屏幕坐标：墓碑底边 y
        self.damage = 0
        self.dust = []
        self._top = None
        self._pos = None
        self._rise = 0.0       # >0 = 入场下落还没走完
        self._rise_t0 = 0.0
        self._restack_at = 0.0
        self._chip_t = 0.0     # 石屑上一帧时刻（真实 dt 积分，对齐 tree.py）

    # ---------------- 立起来 / 收掉 ---------------- #
    def place(self, cx: float, feet: float):
        """在 (cx, 脚底 y) 立一块完好的墓碑。"""
        self.close()
        k = self.pet.k
        # 立在「看得见的地方」：人贴着屏幕边、或者脚线正好压在任务栏那条线上时，
        # 碑会有一半（甚至整块）跑到工作区外面 —— 看着就是「人死了，碑没出现」。
        vl, vt, vr, vb = virtual_screen()
        img0 = tombstone_image(k, 0)
        w0, h0 = img0.size
        cx = max(vl + w0 / 2.0 + 2, min(float(cx), vr - w0 / 2.0 - 2))
        feet = max(vt + h0 + 4, min(float(feet), vb - 2))
        self.cx, self.feet = float(cx), float(feet)
        self.damage = 0
        self._rise = 1.0            # 入场：从上方 8 游戏像素落到位（原版放方块也有一下落）
        self._rise_t0 = time.perf_counter()
        self._restack_at = self._rise_t0
        img = img0
        self.w, self.h = img.size
        # 窗口留一圈给石屑飞
        pad = max(12, int(self.h * 0.4))
        self.win = tk.Toplevel(self.pet.root)
        self.win.overrideredirect(True)
        self.win.config(bg=KEY)
        try:
            self.win.wm_attributes("-transparentcolor", KEY)
        except Exception:
            pass
        self.canvas = tk.Canvas(self.win, width=self.w + 2 * pad, height=self.h + pad,
                                bg=KEY, highlightthickness=0, bd=0)
        self.canvas.pack()
        self._pad = pad
        photo = ImageTk.PhotoImage(self.pet._to_photo(img))
        self._photo = photo
        self.item = self.canvas.create_image(pad, self.h + pad // 3,
                                             image=photo, anchor="s")
        self._place_window()
        self._mask()
        self.restack()
        self.chips()        # 落地崩一蓬灰：原版放下方块也有这一下

    def _place_window(self):
        x = int(round(self.cx)) - self._pad - self.w // 2
        y = int(round(self.feet)) - self.h - self._pad // 3
        y -= int(round(self._rise * 8 * self.pet.k))   # 入场：整块从上方落到位
        if self._pos == (x, y):
            return
        self._pos = (x, y)
        try:
            self.win.geometry("%dx%d+%d+%d" % (self.w + 2 * self._pad,
                                               self.h + self._pad, x, y))
        except Exception:
            pass

    def _mask(self):
        try:
            make_click_through(self.win.winfo_id())
        except Exception:
            pass

    def restack(self):
        """墓碑永远在人后面：插在桌宠窗口的下一层。

        **不钉 HWND_BOTTOM**：人不置顶时（设置里「置顶」没勾）那个位置已经
        沉到桌面后面去了，墓碑会整块看不见。插在人下面既不会盖住人，
        也不会掉到壁纸后面 —— 实机上验过：不置顶时也能看见。
        """
        if self.win is None:
            return
        pet = self.pet
        top = bool(int(pet.root.attributes("-topmost") or 0))
        if top != self._top:
            self._top = top
            try:
                self.win.attributes("-topmost", top)
            except Exception:
                pass
        # 真置顶位丢了（别的程序抢走 / 按了 Win+D）就补回来：碑是独立小窗，
        # 不补的话会出现「人补回来了、碑还压在别人窗口下面」——看着就是碑没了。
        try:
            ensure_shown(self.win.winfo_id(), top)
        except Exception:
            pass
        place_below(self.win.winfo_id(), pet.root.winfo_id())

    def alive(self) -> bool:
        return self.win is not None

    # ---------------- 挨镐 ---------------- #
    def set_damage(self, damage: int):
        """换裂纹更密的那一档（1~3）。"""
        if self.canvas is None:
            return
        damage = max(1, min(HITS, int(damage)))
        if damage == self.damage:
            return
        self.damage = damage
        img = tombstone_image(self.pet.k, damage)
        photo = ImageTk.PhotoImage(self.pet._to_photo(img))
        self._photo = photo           # 留住引用，不然会被 GC 掉
        self.canvas.itemconfig(self.item, image=photo)

    def chips(self):
        """挨一镐：从镐口崩几颗石头屑。"""
        if self.canvas is None:
            return
        k = self.pet.k
        for _ in range(6):
            self._spawn_dust(0.5 + random.uniform(-0.25, 0.25) * self.w,
                             self.h * 0.55 + random.uniform(-0.2, 0.2) * self.h,
                             random.uniform(-120.0, 120.0) * k,
                             -random.uniform(60.0, 190.0) * k)

    def shatter(self):
        """敲碎：墓碑当场消失，整块各崩一蓬石屑，窗口随后收掉。"""
        if self.canvas is None:
            return
        k = self.pet.k
        for _ in range(BURST_N):
            self._spawn_dust(random.uniform(0.1, 0.9) * self.w,
                             random.uniform(0.05, 0.95) * self.h,
                             random.uniform(-1.0, 1.0) * random.uniform(90.0, 300.0) * k,
                             -random.uniform(40.0, 220.0) * k)
        try:
            self.canvas.delete(self.item)
        except Exception:
            pass
        self.item = None

    def _spawn_dust(self, x, y, vx, vy):
        if self.canvas is None:
            return
        k = self.pet.k
        scale = random.uniform(0.75, 1.0)
        img = pet_art.dust_sprite(DUST_STONE, k * scale)
        photo = ImageTk.PhotoImage(self.pet._to_photo(img))
        item = self.canvas.create_image(x + self._pad, y, image=photo, anchor="nw")
        self.dust.append({"item": item, "photo": photo, "x": x, "y": y,
                          "vx": vx, "vy": vy, "born": time.perf_counter(),
                          "life": random.uniform(0.28, 0.44), "g": 900.0 * k})

    def tick(self, t):
        """推进石屑：飘完就删。"""
        if self.win is not None and self._rise > 0.0:
            # 落碑：0.18 秒内从上方 8 游戏像素落到位
            k = max(0.0, 1.0 - (t - self._rise_t0) / 0.18)
            if k <= 0.0:
                k = 0.0
            self._rise = k
            self._place_window()
        if self.win is not None and t - self._restack_at > 1.0:
            # 每秒跟一次 Z 序：人自己「置顶」掉了又补回来时，碑也得跟着回来，
            # 否则会出现「人看得见、碑不见」—— 那正是被报上来的现象。
            self._restack_at = t
            self.restack()
        if not self.dust or self.canvas is None:
            return
        # 真实帧间隔积分（对齐 tree.py）：主循环偶尔挤帧，写死 0.016 会让碎屑
        # 寿命 / 位移随帧率飘；夹到 0.001~0.05 防首帧或卡顿放大。
        dt = t - getattr(self, "_chip_t", t)
        self._chip_t = t
        dt = min(0.05, max(0.001, dt))
        alive = []
        for d in self.dust:
            age = t - d["born"]
            if age >= d["life"]:
                try:
                    self.canvas.delete(d["item"])
                except Exception:
                    pass
                continue
            d["vy"] += d["g"] * dt
            d["x"] += d["vx"] * dt
            d["y"] += d["vy"] * dt
            try:
                self.canvas.coords(d["item"], d["x"] + self._pad, d["y"])
            except Exception:
                pass
            alive.append(d)
        self.dust = alive

    def close(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
        self.win = None
        self.canvas = None
        self.item = None
        self.dust = []
        self._photo = None
        self._pos = None
        self._top = None
        self._chip_t = 0.0


class GraveDig:
    """复活之后：走到墓碑前 → 三镐 → 挖掉 → 掉一块墓碑。

    `app._tick` 每帧调一次 `tick`。它只在「有墓碑」且「人活着、没在别的事里」
    的时候动手，其余情况一律让路 —— 不抢走位、不抢战斗。
    """

    def __init__(self, pet):
        self.pet = pet
        self.grave = None
        self.state = "idle"        # idle / walk / dig
        self.hits = 0
        self.t0 = 0.0
        self._pending = None       # 排队要挖的那块（复活那一刻挂上）
        self.deadline = 0.0        # 这一趟的放弃时刻（见 GIVE_UP）

    # ---------------- 指派 ----------------
    def assign(self, grave: Tombstone):
        self._pending = grave
        self.state = "idle"

    @property
    def active(self) -> bool:
        return self.state in ("walk", "dig")

    def clear(self):
        self.grave = None
        self._pending = None
        self.state = "idle"
        self.hits = 0
        self.deadline = 0.0

    # ---------------- 每帧 ----------------
    def tick(self, t):
        pet = self.pet
        if self._pending is not None and pet.alive:
            self.grave = self._pending
            self._pending = None
            self.state = "walk"
            self.deadline = t + GIVE_UP
        if self.state == "idle" or self.grave is None or not self.grave.alive():
            return
        if self.deadline and t > self.deadline:
            # 磨太久了（走不过去 / 一直有人抢）：这一趟放弃，墓碑留在原地
            self.clear()
            if pet.mode in ("walk", "mine"):
                pet.set_mode("idle")
            return
        if not pet.alive or pet.dragging or pet.takeover:
            self._abort_to_walk()
            return
        # 优先级：玩家动作 > 打怪 > 挖墓碑 > 拾取。上面有人干着活就整段让路，
        # 等它做完再接着走 —— 以前和状态机同帧抢 mode，来回拉锯永远挖不掉。
        gate = getattr(pet, "gate", None)
        if gate is not None and not gate.allows("grave"):
            # 上面有人干着活（玩家动作 / 打怪）：挖碑这一趟原地让开，
            # 别顺着旧 target_x 继续往碑那边溜，看着像「一边打怪一边挪」
            if pet.mode in ("walk", "mine"):
                pet.set_mode("idle")
            self.state = "walk"
            self.hits = 0
            return
        if gate is not None:
            gate.hold("grave", 0.6)

        g = self.grave
        w = pet._win_size()[0]
        cx = pet.x + w / 2.0
        gap = abs(cx - g.cx)

        if self.state == "walk":
            if pet.mode == "sleep":
                pet.wake("挖墓碑")
            reach = (g.w / 2.0 + DIG_GAP * pet.k)
            if gap <= reach:
                # 站定了：面朝墓碑，起镐
                pet.dir = 1 if g.cx > cx else -1
                self.hits = 0
                self.t0 = t
                self.state = "dig"
                pet.set_mode("mine")
                return
            side = 1.0 if cx < g.cx else -1.0
            tx = g.cx - side * (g.w / 2.0 + DIG_GAP * pet.k) - w / 2.0
            if not pet.walk_to(tx, min_gap=4.0) and pet.mode not in ("walk", "mine"):
                # 够不着（贴着屏幕边）也别僵着：直接挪过去
                pet.x = tx
                pet._place()
            return

        # ---- dig ----
        if pet.mode != "mine":
            # 被拖、被接管、被别的动作打断：墓碑不动，等人闲下来再从走路开始
            self.state = "walk"
            self.hits = 0
            return
        el = t - self.t0
        done = int(el // SWING)
        into = el - done * SWING
        # 命中跟着「镐头落地那一帧」走，不跟段边界走
        if into >= HIT_AT and self.hits <= done:
            self.hits = min(done + 1, HITS)
            g.set_damage(self.hits)
            g.chips()
            sfx.play("dig")
            pet_art_dust(pet)
        if self.hits >= HITS and el >= HITS * SWING:
            self._break()

    def _abort_to_walk(self):
        if self.state == "dig" and self.pet.mode == "mine":
            self.pet.set_mode("idle")
        self.state = "walk"
        self.hits = 0

    def _break(self):
        """挖掉：墓碑碎成石屑、掉一块墓碑物品，人回 idle。"""
        pet = self.pet
        g = self.grave
        g.shatter()
        pet.drop_loot(g.cx, g.feet, "tombstone")
        sfx.play("dig")
        self.grave = None
        self.state = "idle"
        self.hits = 0
        if pet.mode == "mine":
            pet.set_mode("idle")
        # 石屑还得飘一会儿，窗口等 dust 走完再收（由 app 每帧 check）
        g._closing = True


def pet_art_dust(pet):
    """镐口那一撮石屑画在人自己的画布上（和挖矿同一路数）。"""
    try:
        from deskpet import fx
        fx.stone(pet, 5)
    except Exception:
        pass


def close_when_idle(grave: Tombstone):
    """石屑飘完了就把墓碑窗口收掉。`app._tick` 每帧调。"""
    if grave is None or not grave.alive():
        return
    if getattr(grave, "_closing", False) and not grave.dust:
        grave.close()