# -*- coding: utf-8 -*-
"""砍树：树出现在向导手边 → 三斧子 → 倒下 → 掉三个苹果。

为什么单独一个文件、而不是塞进 scenes/：`scenes/` 那边是「随机刷怪」的剧本，
怪由 mobs/registry 定义、行为在 abilities 里，一套是「敌人」的逻辑；
砍树是**菜单点的一次性动作**，树不是怪、也不会主动干人。两者混在一起，
以后加「钓鱼 / 挖矿」还得往 RULES 里塞假事件。

树画在自己的小窗口上（和掉落物一个路数：透明色键 + 鼠标穿透），
因为它 16 格高（76x256 游戏像素）、比桌宠窗口（64 宽）高出一大截，塞不进主画布。
主画布上只画砍树的动作（`sprite.CLIPS["chop"]`），树在窗口外面。

三条规矩（改了会难看，别乱动）：
1. **树干贴着手**：树心离人身 23 游戏像素，斧头正好落在树干上，不是隔空砍。
2. **倒树绕树根转**：旋转中心永远是 (树宽/2, 树高)，倒下去时树根钉在原地。
3. **苹果从树干落点掉**：三颗落在树根附近，走原有掉落物流程（自己走过去捡）。
4. **树在最底层**：树窗钉在 Z 序最下面（`HWND_BOTTOM`），人和斧子都在它前面。
"""
from __future__ import annotations

import math
import random
import time
import tkinter as tk

from PIL import Image, ImageTk

import deskpet.art as pet_art
from deskpet import sfx
from deskpet.win32 import (KEY, make_click_through, place_at_bottom,
                           place_below, virtual_screen)

# 一棵树砍几下倒
CHOPS = 3
# 一斧子多长时间（三帧 21→24→22，8fps = 0.375 秒）
SWING = 0.5
SWING_FPS = 8.0
# 一斧子里「斧头咬进树干」的时刻（第二帧 24 的中段）
HIT_AT = 0.28
# 倒树：转多少度、多久
FALL_ANGLE = 78.0
FALL_TIME = 0.52
FALL_FPS = 18.0
# 树心离人身多远（游戏像素）
TREE_GAP = 23.0

# 砍中那一下崩出来的木屑 / 掉下来的叶子：颜色直接从 tree.png 里采
CHIP_BARK = ("#97714b", "#785537", "#3b2a1e")
CHIP_LEAF = ("#197b3c", "#0c6123", "#22a851", "#0a4a1b")
CHIP_N = 9
# 树高（游戏像素）：原版森林树长成后 9~20 格，这里取 16 格 = 树的上限档
# （wiki：多数树 9-20 格、长成要 16 格净空）。原生贴图只有 8.9 格（76x142），
# 所以树干按原版那 8 行「纯树干」一节一节往上接，树冠大小不动 —— 原版高树就是这么长的。
TREE_GAME_H = 256
# 砍完掉几颗苹果
APPLES = 3


class ChopTree:
    """砍树这一场戏的全部状态。`app.DeskPet` 挂一个实例，主循环每帧 tick。"""

    def __init__(self, pet):
        self.pet = pet
        self.active = False
        self.win = None
        self.canvas = None
        self.photo = None
        self.item = None
        self.img = None             # 立着的树（PIL，用来做倒树每一帧）
        self.w = self.h = 0
        self.base_screen = (0, 0)   # 树根在屏幕上的位置
        self.t0 = 0.0
        self.phase = "idle"         # chop / fall
        self.hits = 0
        self.shake_until = 0.0
        self.shake_dir = 1.0
        self.cw = self.ch = 0
        self._sig = None
        self.chips = []             # 崩出来的木屑 / 叶子
        self.dmg = 0                # 已经咬进去几斧（0~3），决定树上裂口多深
        self._last_step = 0.0
        self._top = None            # 树窗上一次的置顶状态（跟人走，别每帧重设）
        self._stack_at = 0.0        # 下一次重排 Z 序的时刻
        self._pos = None            # 树窗上一次的整数坐标（没变就不发 geometry）
        self._jx = 0                # 立绘当前被抖开的横移量

    # ---------------- 开场 / 收场 ---------------- #
    def start(self):
        pet = self.pet
        if self.active or pet.mode in ("drag", "sleep", "fall", "jump", "pinch"):
            return False
        k = pet.k
        self.img = pet_art.tree_art(TREE_GAME_H, k, 0)
        self.w, self.h = self.img.size
        self.dmg = 0

        wpet = pet._win_size()[0]
        feet = pet.stand_feet()
        cx = pet.x + wpet * 0.5 + TREE_GAP * k
        self.base_screen = (int(round(cx)), int(round(feet)))

        # 树站在人右边：先朝向它，再进砍树动作
        pet.dir = 1
        self._top = None
        self._stack_at = 0.0
        self._open_window()
        self.active = True
        self.phase = "chop"
        self._pos = None
        self._jx = 0
        self._sig = None
        self.hits = 0
        self.t0 = time.perf_counter()
        pet.set_mode("chop")
        return True

    def stop(self, drop_apples=True):
        pet = self.pet
        if drop_apples and self.active and self.hits >= CHOPS:
            self._drop_apples()
        self._close_window()
        if self.active and pet.mode == "chop":
            pet.set_mode("idle")
        self.active = False
        self.phase = "idle"
        self.img = None
        self.chips = []

    def _drop_apples(self):
        pet = self.pet
        bx, by = self.base_screen
        k = pet.k
        for i in range(APPLES):
            off = (i - (APPLES - 1) / 2.0) * 9.0 * k
            pet.drop_loot(bx + off, by, "apple")

    # ---------------- 窗口 ---------------- #
    def _open_window(self):
        pet = self.pet
        pad = self.h + 12          # 倒树时树冠要转出去，画布留够
        self.cw = self.w + 2 * pad
        self.ch = self.h + 12
        self.win = tk.Toplevel(pet.root)
        self.win.overrideredirect(True)
        self.win.config(bg=KEY)
        try:
            self.win.wm_attributes("-transparentcolor", KEY)
        except Exception:
            pass
        self.canvas = tk.Canvas(self.win, width=self.cw, height=self.ch, bg=KEY,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self._paint(self.img, 0.0)
        self._mask()
        # 树在人后面：光 lift() 抢不过「后建的窗口」，直接排 Z 序
        self.restack()

    def restack(self):
        """树永远在人下面：人和斧子压着树，树压在别的东西后面。

        以前是把人硬抬成置顶（顺手改了用户「总在最前」的设置）再压在树上面，
        窗口一改尺寸、系统重排 Z 序，树又翻上去把人盖住。现在两头分开管：
        · 人开了「总在最前」→ 树也跟着置顶，但插在人**后面一层**（同一层里排 Z 序）；
        · 人没开 → 树直接钉到 `HWND_BOTTOM`，最底下那一层，谁都压得住它。
        换句话说，树的置顶状态永远跟着人走，既不偷偷改人的设置，也不会自己冒头。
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
        if top:
            place_below(self.win.winfo_id(), pet.root.winfo_id())
        else:
            place_at_bottom(self.win.winfo_id())

    def _mask(self):
        try:
            make_click_through(self.win.winfo_id())
        except Exception:
            pass

    # ---------------- 木屑 ---------------- #
    def _chips(self, big=False):
        """挨斧子那一下：树干崩木屑，树冠掉几片叶子（原版砍树的尘土感）。"""
        sfx.play("chop")
        if self.canvas is None:
            return
        k = self.pet.k
        pad = (self.cw - self.w) // 2
        # 落点就是斧头咬的那个口子：树干左缘、离树根 45 游戏像素高的地方
        cx = pad + self.w // 2 - 4.0 * k
        cy = self.h - pet_art.TREE_HIT_UP * k
        n = CHIP_N * (2 if big else 1)
        for i in range(n):
            leaf = random.random() < (0.35 if not big else 0.6)
            r = max(1, int(round(random.uniform(0.8, 1.6) * k if leaf else
                                 random.uniform(0.7, 1.3) * k)))
            side = 1 if random.random() < 0.55 else -1       # 多数往外面崩
            x = cx + random.uniform(-1.5, 2.5) * k
            y = cy + random.uniform(-6, 6) * k
            col = random.choice(CHIP_LEAF if leaf else CHIP_BARK)
            item = self.canvas.create_rectangle(x - r, y - r, x + r, y + r,
                                                fill=col, width=0)
            self.chips.append({
                "item": item, "x": x, "y": y,
                "vx": side * random.uniform(30.0, 95.0) * k,
                "vy": -random.uniform(40.0, 120.0) * k,
                "life": random.uniform(0.35, 0.75) if not leaf else random.uniform(0.7, 1.4),
                "leaf": leaf,
            })

    def _step_chips(self, t):
        if not self.chips:
            return
        if self.canvas is None:
            self.chips = []
            return
        g = 900.0 * self.pet.k
        # 真实帧间隔：主循环偶尔挤帧，写死 0.033 会让碎屑一秒就没了
        dt = t - getattr(self, "_chip_t", t)
        self._chip_t = t
        dt = min(0.05, max(0.001, dt))
        alive = []
        for c in self.chips:
            c["life"] -= dt
            if c["life"] <= 0:
                try:
                    self.canvas.delete(c["item"])
                except Exception:
                    pass
                continue
            # 叶子下落慢、左右摆；木屑直往下掉
            c["vy"] += (g * (0.22 if c["leaf"] else 1.0)) * dt
            if c["leaf"]:
                c["vx"] *= 0.97
            dx = c["vx"] * dt
            dy = c["vy"] * dt
            c["x"] += dx
            c["y"] += dy
            try:
                # 矩形四个角，用 move 挪，别用 coords（坐标数不对会抛 TclError）
                self.canvas.move(c["item"], dx, dy)
            except Exception:
                continue
            alive.append(c)
        self.chips = alive

    def _close_window(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
        self.win = None
        self.canvas = None
        self.photo = None
        self.item = None

    # ---------------- 画一帧 ---------------- #
    def _paint(self, im: Image.Image, angle: float):
        """把树贴到窗口上：树根钉在 base_screen，按 angle 绕树根转。

        签名 = 角度 + 已经挨了几斧：挨斧子抖那 1 格改成在画布里横移（`_set_jitter`），
        抖动不进签名，不然一斧子要多合成两张整图，白花 30 ms。
        """
        if self.canvas is None:
            return
        # 树没动就别重画：站着不动的时候每帧都合成一张大图太费
        sig = (round(angle, 1), int(getattr(self, "dmg", 0)))
        if sig == self._sig:
            return
        self._sig = sig

        pad = (self.cw - self.w) // 2
        base_local = (pad + self.w // 2, self.h)
        canvas = Image.new("RGBA", (self.cw, self.ch), (0, 0, 0, 0))
        canvas.alpha_composite(im, (pad, 0))
        if abs(angle) > 0.3:
            # rotate 的正方向是逆时针：往右倒就是负角
            canvas = canvas.rotate(-angle, resample=Image.NEAREST,
                                   center=base_local)
        left = self.base_screen[0] - base_local[0]
        top = self.base_screen[1] - base_local[1]
        pos = (int(left), int(top))
        # 倒树时这个坐标其实一直没变，以前每帧都发一次 geometry
        if pos != self._pos:
            self._pos = pos
            self.win.geometry("%dx%d+%d+%d" % (self.cw, self.ch, pos[0], pos[1]))
        self.photo = ImageTk.PhotoImage(self.pet._to_photo(canvas))
        if self.item is None:
            self.item = self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        else:
            self.canvas.itemconfig(self.item, image=self.photo)
        # 换图后把 item 摆回 (0,0)：换图本身不会复位横移，
        # 不归零的话抖动会一次一次累积，树会一路往右漂
        self.canvas.coords(self.item, 0, 0)
        self._jx = 0
        self._set_jitter(self._jitter_px())

    def _jitter_px(self) -> int:
        """挨斧子那一下要横着抖多少桌面像素（不抖就是 0）。"""
        if time.perf_counter() < self.shake_until:
            return int(round(self.shake_dir * max(1.0, self.pet.k)))
        return 0

    def _set_jitter(self, px: int):
        """抖动只在画布里横移，不搬窗口：搬窗口每帧都要重发一遍 WM 消息。"""
        if self.canvas is None or self.item is None:
            return
        dx = int(px) - self._jx
        if dx:
            self.canvas.move(self.item, dx, 0)
            self._jx = int(px)

    # ---------------- 每帧 ---------------- #
    def tick(self, t):
        if not self.active:
            return
        pet = self.pet
        # 优先级：接管一动手 / 被拖 / 动作被别人顶掉 → 立刻收摊
        # （接管按方向键或左键时 states._cancel_action 会把 mode 从 chop 换掉，
        #   这里只需要认 mode 变没变，不重复判一遍输入）
        if pet.dragging or pet.mode != "chop":
            self.stop(drop_apples=False)
            return

        el = t - self.t0
        if self.phase == "chop":
            total = CHOPS * SWING
            if el >= total:
                self.phase = "fall"
                self.t0 = t
                pet.set_mode("chop")          # 收势继续定格，人别在倒树时走开
                return
            # 每一斧子的命中时刻
            done = int(el // SWING)
            into = el - done * SWING
            if into >= HIT_AT and self.hits <= done:
                self.hits = done + 1
                self.dmg = self.hits
                # 树上真的开一个口子：每砍一斧都换一张「受伤」的树
                self.img = pet_art.tree_art(TREE_GAME_H, pet.k, self.dmg)
                self.shake_until = t + 0.09
                self.shake_dir = -self.shake_dir
                self._chips(self.hits >= CHOPS)
            falloff = 0.0
        else:
            falloff = min(1.0, (t - self.t0) / FALL_TIME)
            if falloff >= 1.0:
                self.stop(drop_apples=True)
                return
        self._paint(self.img, FALL_ANGLE * falloff)
        self._set_jitter(self._jitter_px())
        self._step_chips(t)
        # 系统随时可能重排 Z 序（改窗口尺寸、别的窗口冒出来），每 0.35 秒补一次，
        # 不然砍到一半树又翻到人上面去了
        if t >= self._stack_at:
            self._stack_at = t + 0.35
            self.restack()
