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
import deskpet.inventory as inv_mod
import deskpet.scaling as scaling

ITEM_FRICTION_X = 0.95        # WorldItem.Update L1025 velocity.X *= 0.95f
ITEM_FRICTION_STOP = 0.1      # L1026 |vx| < 0.1 → vx = 0
# 撞到实心格：Collision.TileCollision 把被挡轴的 velocity 归零（L1235 → ApplyMovement）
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

    def __init__(self, root, kind, x, y, size, photo, visibility_api=None,
                 stack=1):
        self.kind = kind
        self.stack = max(1, int(stack))   # 这一堆物品件数（原版可堆叠掉落）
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
        self.implicit_floor = None  # 无真实平台时的整条地面线（普通地面/显式 floor_bottom）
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
        self._acc = 0.0             # 60Hz 物理 tick 累积器
        self._tick_t0 = None
        self._prev_cx = None
        # 测试/宿主可注入平台表面表：fn(cx, from_bottom) -> [(top, left, right), ...]
        self.surface_provider = None
        self._vis = visibility_mod.of(pet)
        scaling.of(pet).register(self)
        # 掉落物种类 → 到手后的结算。加新掉落物：这里加一行 + pet_art.loot_image 加图标。
        self.take = {
            "coin": self.take_coin,
            "coin_silver": self.take_silver,
            "coin_gold": self.take_gold,
            "apple": self.take_apple,
            "wood": self.take_wood,
            "acorn": self.take_acorn,
            "fish": self.take_fish,
            "crate": self.take_crate,
            "stone": self.take_stone,
            "copper_ore": self.take_ore,
        }
        # 11 种墓碑物品（WorldGen style 85：Item 321 / 1173~1177 / 3229~3233）
        for _k in pet_art.LOOT_PATHS:
            if _k == "tombstone" or _k.startswith("tombstone_"):
                self.take[_k] = self.take_tombstone

    # ---------------- 平台 / 窗口顶面 / 任务栏碰撞 ---------------- #
    def _detect_platform(self, sx, sy):
        """掉落点正好在某窗口顶面 / 任务栏顶面时，记录平台横向范围。

        返回 (left, right, top) 或 None；None 表示普通地面线（整条横线都接住）。
        """
        pet = self.pet
        perch = getattr(pet, "perch", None)
        if perch is not None:
            try:
                rect = win32.window_rect(perch["hwnd"])
            except Exception:
                rect = None
            if rect is not None and abs(rect[1] - sy) <= max(1.5, 1.0 * pet.k):
                return (float(rect[0]), float(rect[2]), float(rect[1]),
                        float(rect[3]))
        return None

    def _default_surfaces_below(self, cx, from_bottom):
        """真实桌面上位于物品脚下方的顶面：窗口顶边 + 任务栏/工作区底边。"""
        out = []
        try:
            wr = win32.work_area_at(cx, from_bottom)
        except Exception:
            return out
        task_top = float(wr[3])
        if task_top >= from_bottom - 0.5:
            out.append((task_top, float(wr[0]), float(wr[2]), float(wr[3])))
        y = from_bottom + 2.0
        for _ in range(8):
            if y >= task_top:
                break
            try:
                hwnd = win32.top_window_at(int(cx), int(y))
            except Exception:
                break
            if not hwnd:
                break
            try:
                rect = win32.window_rect(hwnd)
            except Exception:
                rect = None
            if rect is None:
                break
            cls = ""
            try:
                cls = win32.window_class(hwnd)
            except Exception:
                pass
            try:
                own = win32.owns_window(hwnd)
            except Exception:
                own = True
            if cls in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd") or own:
                y = max(y + 2.0, float(rect[3]) + 2.0)
                continue
            if rect[0] <= cx <= rect[2] and rect[1] >= from_bottom - 1.0:
                out.append((float(rect[1]), float(rect[0]), float(rect[2]),
                            float(rect[3])))
            y = max(y + 2.0, float(rect[3]) + 2.0)
        return out

    def _surfaces(self, cx, from_bottom):
        fn = self.surface_provider
        if callable(fn):
            try:
                raw = fn(cx, from_bottom)
            except Exception:
                raw = []
            out = []
            for s in raw or []:
                if isinstance(s, dict):
                    out.append((float(s["top"]), float(s["left"]),
                                float(s["right"]),
                                float(s.get("bottom", float("inf")))))
                elif isinstance(s, (list, tuple)) and len(s) >= 3:
                    bottom = float(s[3]) if len(s) >= 4 else float("inf")
                    out.append((float(s[0]), float(s[1]), float(s[2]),
                                bottom))
            return out
        return self._default_surfaces_below(cx, from_bottom)

    def _solid_rects_near(self, dot):
        """原版实心瓦片近似：返回掉落物周围带底边的窗口矩形 (top,left,right,bottom)。

        只有真实窗口（4 元组且 bottom 有限）才有侧壁；旧的 3 元组平台/整条地面线
        保持「只有顶面」语义，不影响滚出边缘掉落的既有行为。
        """
        cx = dot.x + dot.size / 2.0
        bottom = dot.y + dot.size
        out = []
        if callable(self.surface_provider):
            for s in self._surfaces(cx, bottom):
                if math.isfinite(s[3]) and s[3] > s[0] + 0.5 and s[2] > s[1] + 0.5:
                    out.append(s)
            return out
        # 真实桌面：在物品四周采样命中的顶层窗口；任务栏/桌面/自身窗口不算障碍
        pts = (
            (dot.x - 1.0, dot.y + dot.size * 0.5),
            (dot.x + dot.size + 1.0, dot.y + dot.size * 0.5),
            (cx, dot.y + dot.size - 1.0),
            (cx, dot.y + 1.0),
        )
        seen = set()
        for px, py in pts:
            try:
                hwnd = win32.top_window_at(int(px), int(py))
                if not hwnd:
                    continue
                cls = win32.window_class(hwnd)
                if cls in ("Progman", "WorkerW", "Shell_TrayWnd",
                           "Shell_SecondaryTrayWnd"):
                    continue
                if win32.owns_window(hwnd):
                    continue
                rect = win32.window_rect(hwnd)
            except Exception:
                continue
            if not rect:
                continue
            left, top, right, bot = (float(rect[0]), float(rect[1]),
                                     float(rect[2]), float(rect[3]))
            if right <= left or bot <= top:
                continue
            key = (left, top, right, bot)
            if key in seen:
                continue
            if not (left - 0.5 <= px <= right + 0.5 and top - 0.5 <= py <= bot + 0.5):
                continue
            seen.add(key)
            out.append((top, left, right, bot))
        return out

    def _surfaces_near(self, dot):
        """掉落物 hitbox 周围所有表面，归一化为 (top, left, right, bottom)。

        bottom 有限 => 实心盒（窗口，原版实心瓦片：顶/侧/底都碰撞）；
        bottom = inf => 只有顶面的平台（任务栏/地面线/3 元组平台）。
        原版 Collision.TileCollision 按 item hitbox 完整 AABB 检查，而不是只看中心点。
        """
        hb = WORLD_ITEM_HITBOX * float(self.pet.k)
        cx = dot.x + dot.size / 2.0
        bl = cx - hb / 2.0
        br = cx + hb / 2.0
        bottom = dot.y + dot.size
        probes = (bl + 0.5, cx, br - 0.5)
        out = []
        seen = set()

        def add(s):
            if isinstance(s, dict):
                top = float(s["top"])
                left = float(s["left"])
                right = float(s["right"])
                bot = float(s.get("bottom", math.inf))
            elif isinstance(s, (list, tuple)) and len(s) >= 3:
                top = float(s[0])
                left = float(s[1])
                right = float(s[2])
                bot = float(s[3]) if len(s) >= 4 else math.inf
            else:
                return
            if right <= left:
                return
            key = (round(top, 3), round(left, 3), round(right, 3),
                   None if not math.isfinite(bot) else round(bot, 3))
            if key in seen:
                return
            seen.add(key)
            out.append((top, left, right, bot))

        if callable(self.surface_provider):
            for xq in probes:
                try:
                    raw = self.surface_provider(xq, bottom) or []
                except Exception:
                    raw = []
                for s in raw:
                    add(s)
        else:
            # 真实桌面：脚下三个探针的工作区/窗口顶面 + 当前高度附近的实心窗口
            for xq in probes:
                for s in self._default_surfaces_below(xq, bottom):
                    add(s)
            for s in self._solid_rects_near(dot):
                add(s)
        imp = getattr(dot, "implicit_floor", None)
        if imp is not None:
            add((float(imp), -1e12, 1e12, math.inf))
        return out

    @staticmethod
    def _tile_collision(old_body, dx, dy, surfaces, k):
        """原版 Collision.TileCollision 的桌面矩形版（分轴 AABB）。

        返回 (res_dx, res_dy, land_top, ceil_bottom):
        * 目标 AABB（old + vel）与表面相交时，按移动前位置相对表面的方位选轴：
          脚在顶面之上 -> 落顶（Y 轴）；右侧贴左壁 -> 挡 X；左侧贴右壁 -> 挡 X；
          头在底面之下 -> 顶住（Y 轴）。这就是原版角落不卡死的分轴判定；
        * 每轴取最近障碍；平台（bottom=inf）只有顶面，不挡侧壁/底面；
        * 已重叠（旧位置就在盒内）不挤出，与原版一致。
        """
        left, top, right, bottom = old_body
        t_l, t_r = left + dx, right + dx
        t_t, t_b = top + dy, bottom + dy
        eps = 1e-6
        res_x, res_y = dx, dy
        land_tops = []
        ceil_bottoms = []
        x_hits = []
        for st, sl, sr, sb in surfaces:
            solid = math.isfinite(sb) and sb > st + 0.5
            horiz = (t_r > sl and t_l < sr)
            # 1) 从上方落到顶面（平台与实心盒都有）
            if horiz and bottom <= st + eps and t_b > st + eps:
                if not solid or t_t < sb:
                    land_tops.append(st)
                    continue
            if not solid:
                continue
            # 2) 实心盒完整 AABB 相交判定
            if not (t_r > sl + eps and t_l < sr - eps
                    and t_b > st + eps and t_t < sb - eps):
                continue
            if right <= sl + eps:
                # 向右撞左壁（overlap 保证 dx>0）
                x_hits.append(sl - right)
            elif left >= sr - eps:
                # 向左撞右壁
                x_hits.append(sr - left)
            elif top >= sb - eps:
                # 从下方顶到底面（原版 +0.01 px 防粘）
                ceil_bottoms.append(sb - top + 0.01 * k)
        land_top = None
        if land_tops:
            land_top = min(land_tops)
            res_y = land_top - bottom
        elif ceil_bottoms:
            res_y = max(ceil_bottoms)
        if x_hits:
            if dx > 0:
                res_x = min(x_hits)
            elif dx < 0:
                res_x = max(x_hits)
            else:
                res_x = 0.0
        return res_x, res_y, land_top, (max(ceil_bottoms) if ceil_bottoms else None)

    def _support_below(self, dot, surfaces):
        """当前 hitbox 水平覆盖范围内、脚下最近的可站立顶面。"""
        bl, _bt, br, bb = self._dot_hitbox(dot)
        cands = [s for s in surfaces
                 if s[1] < br - 1e-6 and s[2] > bl + 1e-6
                 and s[0] >= bb - 0.5]
        if not cands:
            return float(dot.floor_bottom), None
        top, left, right, _bot = min(cands, key=lambda s: s[0])
        imp = getattr(dot, "implicit_floor", None)
        if imp is not None and left <= -1e11:
            return top, None
        return top, (left, right, top)


    # ---------------- 掉在地上 ---------------- #
    def drop(self, sx, sy, kind="coin", *, vx=0.0, vy=0.0,
             platform_rect=None, floor_bottom=None, stack=1):
        """在 (sx, sy) 掉一件原版掉落物，等向导自己走过去捡。

        kind 就是 pet_art.LOOT_PATHS 里的键：coin / coin_silver / coin_gold。
        新种类要同时补 pet_art.LOOT_PATHS 的图标和 self.take 的结算。
        vx/vy 单位是游戏 px/tick；默认 0 表示原地落到 sy 这一层。
        platform_rect=(left,right,top) 可显式指定窗口/平台顶面（测试与场景用）。
        """
        pet = self.pet
        if kind not in pet_art.LOOT_PATHS:
            kind = "coin"
        # 图标长边 = 原版贴图长边 × k，1:1 不额外缩放；6px 仅防极端小窗口为 0。
        size = int(max(6.0, icon_edge(kind) * pet.k))
        photo = ImageTk.PhotoImage(pet_art.loot_image(kind, size))
        vl, vt, vr, vb = virtual_screen()
        x = max(vl + 6, min(sx - size / 2, vr - size - 6))
        # 掉落点 sy 是场景给的地面线（树根/怪脚/墓碑底）；没有显式平台时
        # 普通地面线保持整条线都接住，兼容原版掉落落点。
        if platform_rect is None and floor_bottom is None:
            platform_rect = self._detect_platform(sx, sy)
        if floor_bottom is None:
            if platform_rect is not None:
                floor = float(platform_rect[2])
            else:
                floor = float(sy)
            if self.surface_provider is not None:
                hb = WORLD_ITEM_HITBOX * float(pet.k)
                dcx = x + size / 2.0
                bl, br = dcx - hb / 2.0, dcx + hb / 2.0
                cands = []
                seen_s = set()
                for xq in (bl + 0.5, dcx, br - 0.5):
                    for s in self._surfaces(xq, sy):
                        if s in seen_s:
                            continue
                        seen_s.add(s)
                        if s[0] >= sy - 0.5 and s[1] < br and s[2] > bl:
                            cands.append(s)
                if cands:
                    ntop, nl, nr = min(cands, key=lambda s: s[0])[:3]
                    floor = ntop
                    platform_rect = (nl, nr, ntop)
        else:
            floor = float(floor_bottom)
        y_top = (sy if floor_bottom is None else floor) - size
        # 若显式给了高于当前点的下落起点，保持从 sy 落下
        if sy < floor:
            y_top = sy - size
        dot = LootDot(pet.root, kind, x, y_top, size, photo,
                      visibility_api=self._vis, stack=stack)
        dot.floor_bottom = floor
        dot.base_y = floor - size
        dot.platform_rect = platform_rect
        dot.implicit_floor = (float(floor)
                              if platform_rect is None else None)
        dot.vx = float(vx)
        dot.vy = float(vy)
        dot.in_flight = abs(dot.vx) > 1e-6 or abs(dot.vy) > 1e-6
        dot.move_to(x, y_top)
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

    def tick_pickups(self, t, steps=None):
        """主循环每帧调用：按固定 60Hz tick 跑 GrabItems + WorldItem.Update。

        steps 由统一 SimClock 给出时直接消费（不重复累积）；独立调用/测试不传
        steps 时退回自身累积器，保持兼容。
        """
        if steps is not None:
            self._tick_t0 = t
            self._acc = 0.0
            self.advance_steps(int(steps))
            return
        if self._tick_t0 is None:
            self._tick_t0 = t
            return
        dt = max(0.0, min(0.1, t - self._tick_t0))
        self._tick_t0 = t
        self._acc += dt
        self.advance_steps(int(self._acc / og.TICK))
        self._acc -= int(self._acc / og.TICK) * og.TICK
        if self._acc >= og.TICK:
            self._acc = 0.0

    def advance_steps(self, steps):
        """执行 n 个固定模拟 tick（上限 6，避免卡顿猛补）。"""
        for _ in range(max(0, min(6, int(steps)))):
            self._step_tick()

    def pause_resume(self):
        """老板键隐藏/恢复：清掉累积器，恢复首帧不补算。"""
        self._tick_t0 = None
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

        # ---- 2) WorldItem.Update：beingGrabbed → position += velocity；否则重力/摩擦/碰撞 ----
        vl, _vt, vr, _vb = virtual_screen()
        for dot in list(self.dots):
            pulled = dot.being_grabbed
            if pulled:
                # 原版 beingGrabbed：只 ApplyMovement(position += velocity)，不做碰撞
                dot.being_grabbed = False
                dot.x += dot.vx * k
                dot.y += dot.vy * k
                dot.bob = 0.0
                dot.move_to(dot.x, dot.y)
            else:
                # 原版 WorldItem.Update：重力/上限、X 摩擦 0.95、<0.1 归零
                dot.vy = min(ITEM_MAX_FALL, dot.vy + ITEM_GRAVITY)
                dot.vx *= ITEM_FRICTION_X
                if abs(dot.vx) < ITEM_FRICTION_STOP:
                    dot.vx = 0.0
                surfaces = self._surfaces_near(dot)
                old_body = self._dot_hitbox(dot)
                dx = dot.vx * k
                dy = dot.vy * k
                res_dx, res_dy, land_top, _ceil = self._tile_collision(
                    old_body, dx, dy, surfaces, k)
                hb = WORLD_ITEM_HITBOX * k
                new_left = old_body[0] + res_dx
                new_bottom = (land_top if land_top is not None
                              else old_body[3] + res_dy)
                dot.x = new_left - (dot.size - hb) / 2.0
                dot.y = new_bottom - dot.size
                # 原版 TileCollision 返回的是修正后的位移，直接成为新 velocity
                dot.vx = 0.0 if abs(res_dx) < 1e-9 else res_dx / k
                dot.vy = 0.0 if abs(res_dy) < 1e-9 else res_dy / k
                # 桌面屏幕边界（原版世界边界，不让掉落物滚出屏幕）
                min_x = vl + 2.0
                max_x = vr - dot.size - 2.0
                if dot.x < min_x:
                    dot.x = min_x
                    dot.vx = 0.0
                elif dot.x > max_x:
                    dot.x = max_x
                    dot.vx = 0.0
                floor, plat = self._support_below(dot, surfaces)
                dot.floor_bottom = floor
                dot.base_y = floor - dot.size
                if plat != getattr(dot, "platform_rect", None):
                    dot.platform_rect = plat
                dot.bob = 0.0
                dot.move_to(dot.x, dot.y)
            moving = (pulled
                      or abs(dot.vx) > 1e-6 or abs(dot.vy) > 1e-6
                      or abs(dot.y - dot.base_y) > 0.5)
            dot.in_flight = moving
        self.flying = [d for d in self.dots if d.in_flight]

    def _finish(self, dot):
        """PickupItem：背包收得下才消失并播原版拾取音；满包时留在原地。"""
        if not self.can_collect(dot.kind, getattr(dot, "stack", 1)):
            return False
        sfx.play("pickup")
        if dot in self.dots:
            self.dots.remove(dot)
        dot.destroy()
        if dot is self.target:
            self.target = None
        self.collect(dot)
        return True

    def finish(self, dot):
        """兼容旧接口名。"""
        return self._finish(dot)

    def can_collect(self, kind: str, n: int = 1) -> bool:
        """背包是否还有位置收下这件掉落物（满包不销毁、不吞物品）。"""
        entry = inv_mod.LOOT_ITEM.get(kind)
        if entry is None:
            return True
        inv = getattr(self.pet, "inventory", None)
        if inv is None:
            return True
        item_id, unit = entry
        return inv.can_add(item_id, unit * max(1, int(n)))

    def collect(self, dot):
        take = self.take.get(dot.kind)
        if take:
            take(dot)

    def _add_item(self, item_id: str, n: int = 1) -> bool:
        inv = getattr(self.pet, "inventory", None)
        if inv is None:
            return True
        return inv.add(item_id, n) > 0

    # ---------------- 结算 ---------------- #
    def take_coin(self, dot):
        pet = self.pet
        if self._add_item("copper_coin"):
            pet.mood = min(100.0, pet.mood + 0.8)

    def take_silver(self, dot):
        pet = self.pet
        # 原版 1 银 = 100 铜；进钱币第 1 槽，pet.coins 门面自动按 100 进制折算。
        if self._add_item("silver_coin"):
            pet.mood = min(100.0, pet.mood + 2.0)

    def take_gold(self, dot):
        pet = self.pet
        # 原版 1 金 = 100 银 = 10000 铜。
        if self._add_item("gold_coin"):
            pet.mood = min(100.0, pet.mood + 4.0)

    def take_apple(self, dot):
        """砍树掉下来的苹果：进主背包，喂它的时候吃一个。"""
        pet = self.pet
        if self._add_item("apple"):
            pet.mood = min(100.0, pet.mood + 1.2)
            pet.hunger = min(100.0, pet.hunger + 4.0)

    def take_wood(self, dot):
        """砍树掉的木材：按这一堆的件数进主背包（原版 ItemID 9）。"""
        self._add_item("wood", getattr(dot, "stack", 1))

    def take_acorn(self, dot):
        """砍倒树底部掉的原版橡实：进主背包（ItemID 27）。"""
        self._add_item("acorn", getattr(dot, "stack", 1))

    def take_fish(self, dot):
        """钓上来的鲈鱼：进主背包。"""
        pet = self.pet
        if self._add_item("bass"):
            pet.mood = min(100.0, pet.mood + 1.6)
            pet.hunger = min(100.0, pet.hunger + 3.0)

    def take_crate(self, dot):
        """木匣：进主背包；原版开匣杂货不展开，保留一点心情反馈。"""
        pet = self.pet
        if self._add_item("crate"):
            pet.mood = min(100.0, pet.mood + 3.0)

    def take_stone(self, dot):
        self._add_item("stone", getattr(dot, "stack", 1))

    def take_tombstone(self, dot):
        """挖掉的墓碑掉对应样式的墓碑物品（WorldGen 掉物表 style 0~10）。"""
        self._add_item("tombstone")

    def take_ore(self, dot):
        """铜矿：进主背包。"""
        pet = self.pet
        if self._add_item("copper_ore", getattr(dot, "stack", 1)):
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
