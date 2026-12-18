# -*- coding: utf-8 -*-
"""掉落物与拾取：按《泰拉瑞亚》1.4.5.8 原版 `Player.GrabItems` 逐 tick 复刻。

原版规则（Terraria/Player.cs）：

* 玩家每个 60Hz tick 对所有掉落物**独立**执行 GrabItems，不串行、不抬手；
* `WorldItem` hitbox 固定 16×16 游戏 px；玩家 hitbox 20×42；
* 物品 hitbox 与玩家 hitbox 相交 → 立即 `PickupItem`（直接进背包/结算 + 音效）；
* 否则，玩家 hitbox 外扩 `defaultItemGrabRange = 42` 后相交 → `beingGrabbed=true`
  并 `PullItem_Common(item, 0.75f)`：
  * `itemGrabSpeed = 0.45`，`itemGrabSpeedMax = 4.0`，X 向额外制动 `0.45 * 0.75`；
  * 同一 tick 的 `WorldItem.Update` 里 `beingGrabbed` 为真 → 清标记、跳过重力/碰撞、
    直接 `position += velocity`；
* 多件物品可同时被吸，玩家可边走边吸；单人 `NewItemOwnership.None` 无 100 tick
  拾取延迟。原版没有「伸手/抬手拾取」人物动画，本文件也不再驱动任何 pickup 动作。

桌面适配（与原版的差异会在交付说明中列出）：

* 物品坐标/速度内部用「游戏像素 / tick」，落窗时乘当前缩放 k，随全局大小系数变化；
* 玩家由桌宠 AI 操控走位（`go()` 只负责挑最近目标走过去），靠近后完全交给原名抓取；
* 原版有完整瓦片碰撞/重力，桌面端只保留「原地面线 + 0.1/7 重力回落」的简化物理。
"""
from __future__ import annotations
from deskpet import timebase

import math
import tkinter as tk

from PIL import Image, ImageTk

import deskpet.art as pet_art
import deskpet.config as og
import deskpet.scaling as scaling
from deskpet import visibility as visibility_mod
from deskpet import sfx
from deskpet import win32
from deskpet.win32 import KEY, make_click_through, virtual_screen


# 掉落物清理：原版一般掉落物不按时间消失（退出世界才消），桌宠窗口空间有限，
# 仍用 LOOT_MAX=6 / LOOT_LIFE=120s 做桌面清理，属桌宠取舍，不是原版数值。
LOOT_MAX = 6
LOOT_LIFE = 120.0

# 原版 Player.GrabItems / PullItem_Common 数值（游戏像素 / tick）。
ITEM_GRAB_RANGE = float(og.ITEM_GRAB_RANGE)   # defaultItemGrabRange = 42
ITEM_GRAB_SPEED = 0.45                        # itemGrabSpeed = 0.45f
ITEM_GRAB_SPEED_MAX = 4.0                     # itemGrabSpeedMax = 4f
ITEM_PULL_SPEED_X = 0.75                      # PullItem_Common(item, 0.75f)
WORLD_ITEM_HITBOX = 16.0                      # WorldItem ctor: width = height = 16
ITEM_GRAVITY = 0.1                            # WorldItem.Update gravity = 0.1f
ITEM_MAX_FALL = 7.0                           # WorldItem.Update maxFallSpeed = 7f

# 每件掉落物的「原版长边」（游戏像素），从贴图本身量，不再手写一张表。
_ICON_EDGE: dict[str, float] = {}


def icon_edge(kind: str) -> float:
    """掉落物图标的长边（游戏像素）。第一次用时量一次，之后走缓存。"""
    got = _ICON_EDGE.get(kind)
    if got is not None:
        return got
    path = pet_art.LOOT_PATHS.get(kind)
    edge = 12.0
    if path:
        try:
            with Image.open(path) as im:
                edge = float(max(im.size))
        except Exception:
            edge = 12.0
    _ICON_EDGE[kind] = edge
    return edge


class LootDot:
    """桌面上一件掉落物。窗口只有图标那么大，用透明色键抠掉底色。

    物理坐标 `x/y` 是图标左上角（屏幕像素）；`base_y` 是原地面的静止 y，
    `vx/vy` 用原版单位「游戏像素 / tick」。`bob` 只是地面静止时的视觉上下浮动，
    不影响碰撞/拾取判定。
    """

    def __init__(self, root, kind, x, y, size, photo, visibility_api=None):
        self.kind = kind
        self.size = size
        self.photo = photo          # 必须留引用，不然 PhotoImage 会被回收
        self.x = float(x)
        self.y = float(y)
        self.base_y = float(y)
        self.floor_bottom = float(y) + float(size)
        self.vx = 0.0               # 游戏像素 / tick
        self.vy = 0.0
        self.being_grabbed = False  # 本 tick 被 GrabItems 标记
        self.in_flight = False      # 正被牵引 / 回落中：位置由 tick_pickups 管
        self.bob = 0.0
        self.born = timebase.now()
        self._vis = visibility_api
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes(
            "-topmost",
            bool(self._vis.topmost) if self._vis is not None else True)
        self.win.config(bg=KEY)
        try:
            self.win.wm_attributes("-transparentcolor", KEY)
        except Exception:
            pass
        cv = tk.Canvas(self.win, width=size, height=size, bg=KEY,
                       highlightthickness=0, bd=0)
        cv.pack()
        self.canvas = cv
        self.item = cv.create_image(size / 2, size / 2, image=photo)
        self.win.geometry(f"{size}x{size}+{int(self.x)}+{int(self.y)}")
        self.win.update_idletasks()
        try:
            make_click_through(self.win.winfo_id())
        except Exception:
            pass
        if self._vis is not None:
            self._vis.register_window(self.win)

    def _apply_geometry(self):
        vy = self.y - self.bob
        self.win.geometry(
            f"{self.size}x{self.size}+{int(round(self.x))}+{int(round(vy))}")

    def resize(self, size, photo, x=None, y=None, base_y=None):
        """换档后按新世界系数重烘图标，保留画面中心与地面线。"""
        self.size = int(size)
        self.photo = photo
        if x is not None:
            self.x = float(x)
        if y is not None:
            self.y = float(y)
        if base_y is not None:
            self.base_y = float(base_y)
        self.floor_bottom = self.base_y + self.size
        try:
            self.canvas.config(width=self.size, height=self.size)
            if self.item is not None:
                self.canvas.itemconfig(self.item, image=photo)
                self.canvas.coords(self.item, self.size / 2.0, self.size / 2.0)
            else:
                self.item = self.canvas.create_image(
                    self.size / 2.0, self.size / 2.0, image=photo)
        except Exception:
            pass
        self._apply_geometry()

    def move_to(self, x, y):
        """改物理位置并落窗（清除浮动偏移）。"""
        self.x, self.y = float(x), float(y)
        self.bob = 0.0
        self._apply_geometry()

    def set_bob(self, bob):
        """只改桌面显示高度，不改物理/碰撞坐标。"""
        self.bob = max(0.0, float(bob))
        self._apply_geometry()

    def destroy(self):
        if self._vis is not None:
            self._vis.unregister_window(self.win)
        try:
            self.win.destroy()
        except Exception:
            pass


def _rects_intersect(a, b) -> bool:
    """System.Drawing.Rectangle.Intersects：严格小于/大于（贴边不算）。"""
    return (a[0] < b[2] and a[2] > b[0]
            and a[1] < b[3] and a[3] > b[1])


class LootSystem:
    """挂在 DeskPet 上的掉落物账本 + 原版 GrabItems 逐 tick 拾取。"""

    def __init__(self, pet):
        self.pet = pet
        self.dots = []
        self.flying = []            # 诊断用：当前处于牵引/回落中的 dot
        self.target = None          # 正走过去要捡的那件（桌宠 AI 寻路）
        self.next_at = 0.0          # 下次允许「出发去捡」的时间
        self.tick_t = 0.0
        self.hand_item = None       # 原版拾取不经手；保留门面恒为 None
        self.hand_photo = None
        self._acc = 0.0             # 60Hz 物理 tick 累积器
        self._tick_t0 = None
        self._prev_cx = None
        self._vis = visibility_mod.of(pet)
        scaling.of(pet).register(self)
        # 掉落物种类 → 到手后的结算。加新掉落物：这里加一行 + pet_art.loot_image 加图标。
        self.take = {
            "coin": self.take_coin,
            "coin_silver": self.take_silver,
            "coin_gold": self.take_gold,
            "apple": self.take_apple,
            "fish": self.take_fish,
            "crate": self.take_crate,
            "stone": self.take_stone,
            "copper_ore": self.take_ore,
        }
        # 11 种墓碑物品（WorldGen style 85：Item 321 / 1173~1177 / 3229~3233）
        for _k in pet_art.LOOT_PATHS:
            if _k == "tombstone" or _k.startswith("tombstone_"):
                self.take[_k] = self.take_tombstone

    # ---------------- 掉在地上 ---------------- #
    def drop(self, sx, sy, kind="coin"):
        """在 (sx, sy) 掉一件原版掉落物，等向导自己走过去捡。

        kind 就是 pet_art.LOOT_PATHS 里的键：coin / coin_silver / coin_gold。
        新种类要同时补 pet_art.LOOT_PATHS 的图标和 self.take 的结算。
        """
        pet = self.pet
        if kind not in pet_art.LOOT_PATHS:
            kind = "coin"
        # 图标长边 = 原版贴图长边 × k，1:1 不额外缩放；6px 仅防极端小窗口为 0。
        size = int(max(6.0, icon_edge(kind) * pet.k))
        photo = ImageTk.PhotoImage(pet_art.loot_image(kind, size))
        vl, vt, vr, vb = virtual_screen()
        x = max(vl + 6, min(sx - size / 2, vr - size - 6))
        # 掉在「怪脚下那条线」上：人在窗口 / 任务栏上打怪时，钱别掉回屏幕底部
        y = (sy if sy else pet.stand_feet()) - size
        dot = LootDot(pet.root, kind, x, y, size, photo,
                      visibility_api=self._vis)
        self.dots.append(dot)
        # 掉太多就收走最早那件，别把桌面铺满（桌宠清理，非原版）
        while len(self.dots) > LOOT_MAX:
            old = self.dots.pop(0)
            old.destroy()
        self.next_at = min(self.next_at, timebase.now() + 0.8)
        return dot

    def on_scale(self, scale):
        """大小档位变化：地上的掉落物按新 k 重烘图标，保持位置/地面线。"""
        pet = self.pet
        if not self.dots:
            return
        vl, _vt, vr, _vb = virtual_screen()
        for dot in list(self.dots):
            if not hasattr(dot, "size"):
                continue
            new_size = int(max(6.0, icon_edge(dot.kind) * pet.k))
            if new_size == dot.size:
                continue
            old_size = dot.size
            cx = dot.x + old_size / 2.0
            old_bottom = dot.y + old_size
            floor_bottom = dot.base_y + old_size
            new_x = max(vl + 6, min(cx - new_size / 2.0, vr - new_size - 6))
            new_base = floor_bottom - new_size
            # 静止在地面：按地面线底对齐；被牵引/回落中：保留当前视觉底边
            if abs(old_bottom - floor_bottom) <= 0.5 and not dot.in_flight:
                new_y = new_base
            else:
                new_y = old_bottom - new_size
            photo = ImageTk.PhotoImage(pet_art.loot_image(dot.kind, new_size))
            dot.resize(new_size, photo, x=new_x, y=new_y, base_y=new_base)

    def tick_bob(self, t):
        """掉落物的呼吸式上下浮动（纯显示，不动物理坐标），超时没捡就消失。"""
        if self.target is not None and self.target not in self.dots:
            self.target = None
        if not self.dots:
            return
        if t - self.tick_t < 0.1:
            return
        self.tick_t = t
        alive = []
        for dot in self.dots:
            if getattr(dot, "in_flight", False) or getattr(dot, "being_grabbed", False):
                alive.append(dot)
                continue
            if timebase.now() - dot.born > LOOT_LIFE:
                dot.destroy()
                if dot is self.target:
                    self.target = None
                continue
            bob = abs(math.sin(t * 2.6 + dot.x * 0.02)) * scaling.of(self.pet).pxf(3.0)
            if hasattr(dot, "set_bob"):
                dot.set_bob(bob)
            else:
                # 兼容只实现 move_to 的轻量测试桩
                dot.move_to(dot.x, dot.base_y - bob)
            alive.append(dot)
        self.dots = alive

    # ---------------- 原版 GrabItems ---------------- #
    def _dot_hitbox(self, dot):
        """WorldItem Hitbox：固定 16×16 游戏 px，水平居中、底边贴图标底边。"""
        k = float(self.pet.k)
        hb = WORLD_ITEM_HITBOX * k
        cx = dot.x + dot.size / 2.0
        bottom = dot.y + dot.size
        left = cx - hb / 2.0
        return (left, bottom - hb, left + hb, bottom)

    def _player_geom(self):
        """玩家 hitbox 与中心（帧内 hitbox x10..30 / y10..52；脚线=帧 y54）。

        原版 Player.position 是 hitbox 左上角，绘制帧左上角 = position - (10,10)。
        桌宠帧 y54 映射到 stand_feet()，因此 hitbox 屏幕框为
        [cx-10k, cx+10k] × [feet-44k, feet-2k]，中心 = (cx, feet-23k)。
        """
        pet = self.pet
        k = max(1e-6, float(pet.k))
        w, _h = pet._win_size()
        cx = pet.x + w / 2.0
        feet = pet.stand_feet()
        pw = og.PLAYER_HITBOX_W * k
        ph = og.PLAYER_HITBOX_H * k
        bottom = feet - 2.0 * k
        top = bottom - ph
        rect = (cx - pw / 2.0, top, cx + pw / 2.0, bottom)
        cy = (top + bottom) / 2.0
        return k, cx, cy, rect

    def _pull_common(self, dot, pcx, pcy, player_vx):
        """原版 Player.PullItem_Common(item, 0.75f)，速度单位为游戏 px/tick。"""
        item_cx = dot.x + dot.size / 2.0
        item_cy = dot.y + dot.size - WORLD_ITEM_HITBOX * float(self.pet.k) / 2.0
        if pcx > item_cx:
            if dot.vx < ITEM_GRAB_SPEED_MAX + player_vx:
                dot.vx += ITEM_GRAB_SPEED
            if dot.vx < 0.0:
                dot.vx += ITEM_GRAB_SPEED * ITEM_PULL_SPEED_X
        else:
            if dot.vx > -ITEM_GRAB_SPEED_MAX + player_vx:
                dot.vx -= ITEM_GRAB_SPEED
            if dot.vx > 0.0:
                dot.vx -= ITEM_GRAB_SPEED * ITEM_PULL_SPEED_X
        if pcy > item_cy:
            if dot.vy < ITEM_GRAB_SPEED_MAX:
                dot.vy += ITEM_GRAB_SPEED
            if dot.vy < 0.0:
                dot.vy += ITEM_GRAB_SPEED * ITEM_PULL_SPEED_X
        else:
            if dot.vy > -ITEM_GRAB_SPEED_MAX:
                dot.vy -= ITEM_GRAB_SPEED
            if dot.vy > 0.0:
                dot.vy -= ITEM_GRAB_SPEED * ITEM_PULL_SPEED_X

    def tick_pickups(self, t):
        """主循环每帧调用：按 60Hz 固定步长跑原版 GrabItems + WorldItem.Update。"""
        if self._tick_t0 is None:
            self._tick_t0 = t
            return
        dt = max(0.0, min(0.1, t - self._tick_t0))
        self._tick_t0 = t
        self._acc += dt
        steps = 0
        while self._acc >= og.TICK and steps < 6:
            self._acc -= og.TICK
            self._step_tick()
            steps += 1
        if self._acc >= og.TICK:
            self._acc = 0.0

    def _step_tick(self):
        """一个 60Hz 原版 tick：先 Player.GrabItems，再 WorldItem.Update。"""
        if not self.dots:
            # 仍更新玩家速度基准，物品出现时首 tick 速度才对
            k, cx, _cy, _rect = self._player_geom()
            self._prev_cx = cx
            self.flying = []
            return
        pet = self.pet
        k, pcx, pcy, prect = self._player_geom()
        if self._prev_cx is None:
            player_vx = 0.0
        else:
            player_vx = (pcx - self._prev_cx) / k
        self._prev_cx = pcx
        grab_r = ITEM_GRAB_RANGE * k
        expanded = (prect[0] - grab_r, prect[1] - grab_r,
                    prect[2] + grab_r, prect[3] + grab_r)

        # ---- 1) Player.GrabItems：所有物品独立判定，多件可同时被拉 ----
        direct = []
        for dot in list(self.dots):
            hb = self._dot_hitbox(dot)
            if _rects_intersect(prect, hb):
                direct.append(dot)
                continue
            if _rects_intersect(expanded, hb):
                dot.being_grabbed = True
                self._pull_common(dot, pcx, pcy, player_vx)
        # PickupItem：与玩家 hitbox 相交立即结算（同 tick）
        for dot in direct:
            self._finish(dot)
        if not self.dots:
            self.flying = []
            return

        # ---- 2) WorldItem.Update：beingGrabbed → position += velocity；否则重力/落地 ----
        for dot in list(self.dots):
            pulled = dot.being_grabbed
            if pulled:
                dot.being_grabbed = False
                dot.x += dot.vx * k
                dot.y += dot.vy * k
                dot.bob = 0.0
                dot.move_to(dot.x, dot.y)
            else:
                floor_bottom = dot.floor_bottom
                bottom = dot.y + dot.size
                at_floor = bottom >= floor_bottom - 1e-6 and dot.vy >= 0.0
                if not at_floor:
                    dot.vy = min(ITEM_MAX_FALL, dot.vy + ITEM_GRAVITY)
                    dot.x += dot.vx * k
                    dot.y += dot.vy * k
                    new_bottom = dot.y + dot.size
                    if new_bottom >= floor_bottom:
                        dot.y = floor_bottom - dot.size
                        dot.vy = 0.0
                        dot.vx = 0.0
                    dot.bob = 0.0
                    dot.move_to(dot.x, dot.y)
                else:
                    # 已落地静止：原版由瓦片碰撞吸收速度；桌宠在此清零
                    dot.vx = 0.0
                    dot.vy = 0.0
                    if abs(dot.y - dot.base_y) > 1e-6:
                        dot.y = dot.base_y
                        dot.move_to(dot.x, dot.y)
            moving = (pulled
                      or abs(dot.vx) > 1e-6 or abs(dot.vy) > 1e-6
                      or abs(dot.y - dot.base_y) > 0.5)
            dot.in_flight = moving
        self.flying = [d for d in self.dots if d.in_flight]

    def _finish(self, dot):
        """PickupItem：收掉图标，按种类结算并播放原版拾取音。"""
        sfx.play("pickup")
        if dot in self.dots:
            self.dots.remove(dot)
        dot.destroy()
        if dot is self.target:
            self.target = None
        self.collect(dot)

    def finish(self, dot):
        """兼容旧接口名。"""
        self._finish(dot)

    def collect(self, dot):
        take = self.take.get(dot.kind)
        if take:
            take(dot)

    def drop_hand_item(self):
        """原版拾取不经手：兼容旧接口，清掉遗留画布图层（若有）。"""
        if self.hand_item is not None:
            try:
                self.pet.canvas.delete(self.hand_item)
            except Exception:
                pass
            self.hand_item = None
        self.hand_photo = None

    def abort(self):
        """原版没有独立拾取动作可打断：只收遗留手部画布图层，不动地上物品。"""
        self.drop_hand_item()

    # ---------------- 结算 ---------------- #
    def take_coin(self, dot):
        pet = self.pet
        # 原版铜币是最小货币单位；桌宠把三种钱币折成单一整数 coins 记账。
        pet.coins += 1
        pet.mood = min(100.0, pet.mood + 0.8)

    def take_silver(self, dot):
        pet = self.pet
        # 原版 1 银 = 100 铜（自动进位兑换，堆叠上限 100）；桌宠简化按 1:10 折成 coins，
        # 非原版兑换比率，待分级钱币闭环拍板后再改。
        pet.coins += 10
        pet.mood = min(100.0, pet.mood + 2.0)

    def take_gold(self, dot):
        pet = self.pet
        # 原版 1 金 = 100 银 = 10000 铜；桌宠简化按 1:100 折成 coins，待拍板。
        pet.coins += 100
        pet.mood = min(100.0, pet.mood + 4.0)

    def take_apple(self, dot):
        """砍树掉下来的苹果：进苹果仓，喂它的时候吃一个。"""
        pet = self.pet
        pet.apples += 1
        pet.mood = min(100.0, pet.mood + 1.2)
        pet.hunger = min(100.0, pet.hunger + 4.0)

    def take_fish(self, dot):
        """钓上来的鲈鱼：进鱼仓（和苹果一样是个存货计数，不做菜谱）。"""
        pet = self.pet
        pet.fish += 1
        pet.mood = min(100.0, pet.mood + 1.6)
        pet.hunger = min(100.0, pet.hunger + 3.0)

    def take_crate(self, dot):
        """木匣：原版是开出来一堆杂货，桌面上简化成「一枚银币 + 一点心情」。"""
        pet = self.pet
        pet.crates += 1
        pet.coins += 10
        pet.mood = min(100.0, pet.mood + 3.0)

    def take_stone(self, dot):
        pet = self.pet
        pet.stones += 1

    def take_tombstone(self, dot):
        """挖掉的墓碑掉对应样式的墓碑物品（WorldGen 掉物表 style 0~10）。"""
        pet = self.pet
        pet.tombstones = int(getattr(pet, "tombstones", 0)) + 1

    def take_ore(self, dot):
        """铜矿：原版是拿去熔成铜锭的原料，这里先记账。"""
        pet = self.pet
        pet.ores += 1
        pet.mood = min(100.0, pet.mood + 0.6)

    # ---------------- 去哪捡（桌宠 AI 寻路） ---------------- #
    def in_grab_box(self, dot) -> bool:
        """原版 Player.GrabItems 判定：玩家 hitbox 外扩 42 游戏 px 与物品 hitbox 相交。"""
        k, _cx, _cy, prect = self._player_geom()
        r = ITEM_GRAB_RANGE * k
        expanded = (prect[0] - r, prect[1] - r,
                    prect[2] + r, prect[3] + r)
        return _rects_intersect(expanded, self._dot_hitbox(dot))

    def same_level(self, dot, tol=None) -> bool:
        """这件掉落物是不是掉在「我脚下这条线」上（决定要不要走过去捡）。

        同一层才能过去；能不能被原版 GrabItems 吸到由 `in_grab_box` 判断。
        """
        limit = 40.0 if tol is None else float(tol)
        return abs((dot.base_y + dot.size) - self.pet.stand_feet()) <= limit * self.pet.k

    def nearest(self):
        pet = self.pet
        w, _h = pet._win_size()
        cx = pet.x + w / 2
        best, bestd = None, 1e9
        for dot in self.dots:
            if getattr(dot, "in_flight", False) or not self.same_level(dot):
                continue
            d = abs(dot.x + dot.size / 2 - cx)
            if d < bestd:
                best, bestd = dot, d
        return best, bestd

    def in_reach(self) -> bool:
        """脚边是不是已有落进原版抓取框的物品（优先级阶梯用）。"""
        return any(self.in_grab_box(d) for d in self.dots)

    def check_pickup(self):
        """兼容旧接口：拾取已在 tick_pickups 中每 tick 自动执行。"""
        return self.in_reach()

    def go(self):
        """桌宠 AI 寻路：挑最近的一件同层掉落物走过去；抓取交给原版 tick。"""
        pet = self.pet
        if timebase.now() < self.next_at:
            return
        dot, _dist = self.nearest()
        if dot is None:
            return
        w, _h = pet._win_size()
        vl, vt, vr, vb = virtual_screen()
        tx = max(vl + 6, min(dot.x + dot.size / 2 - w / 2, vr - w - 6))
        # 站在窗口 / 任务栏上时只在平台范围内挪：为了一枚硬币走出边缘会直接掉下去
        if pet.perch is not None:
            rect = win32.window_rect(pet.perch["hwnd"])
            if rect is not None:
                tx = max(rect[0] + 2, min(tx, rect[2] - w - 2))
        if abs(tx - pet.x) < 4:
            return
        self.target = dot
        pet.target_x = tx
        pet.dir = 1 if tx > pet.x else -1
        pet.set_mode("run" if abs(tx - pet.x) > og.dist(220.0, pet.zoom) else "walk")
        self.next_at = timebase.now() + 3.0