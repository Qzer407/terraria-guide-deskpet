# -*- coding: utf-8 -*-
"""墓碑：向导死后按原版机制抛出墓碑、弹跳落地、复活后自己走过去挖掉。

原版机制与数值（出处：Terraria 1.4.5.8 反编译源
https://github.com/11NU0/Terraria-1.4.5.8-decomp-recomp）：
  * `Player.cs DropTombstone()`：死亡时在玩家中心
      (position.X + width/2, position.Y + height/2)，width=20 / height=42；
      水平初速 = num + rand(10,30)*0.1*hitDirection，
      其中 num 从 rand(-35,36)*0.1 起，若 |num|<2 就反复 += rand(-30,31)*0.1；
      竖直初速 = rand(-40,-20)*0.1（即 -4.0 ~ -2.1 px/tick）。
      选型：coinsOwned <= 100000（铜币数，即 ≤10 金）→ 普通 6 种随机
      （type 43 / 201~205 → style 0~5）；> 100000 → 金色 5 种随机
      （type 527~531 → style 6~10，无金色方尖碑）。
      miscText = deathText + "\\n" + DateTime.Now.ToString("D")。
  * `Projectile.cs` AI_017（aiStyle 17）：
      if (velocity.Y == 0f) velocity.X *= 0.98f;   // 贴地摩擦
      rotation += velocity.X * 0.1f;                // 滚动旋转
      velocity.Y += 0.2f;                           // 重力
      每 tick 检查 (centerX, bottom-4) 处 2×2 的 Tile 85 能否放置，
      能放就 Place + 写告示牌文字 + Kill。
  * `Projectile.cs` 碰撞反弹（aiStyle == 17）：
      撞 X：velocity.X = lastVelocity.X * -0.75f；
      撞 Y 且 lastVelocity.Y > 1.5：velocity.Y = lastVelocity.Y * -0.7f；
      否则 Y 速度归 0（贴地）。
  * `Projectile.cs SetDefaults()`：width=height=24，timer=3600 tick（60 秒）
      后自动 Kill（找不到合适位置 → 最终消失）。
  * 世界破坏掉物（WorldGen.cs type 85）：style 0→Item 321；1~5→1173~1177；
      6~10→3229~3233。

桌宠落地映射：
  * 平地 = 死亡时脚下的水平线（death_y）；屏幕左右边当墙（按 -0.75 反弹）。
  * 1 游戏像素 = pet.k 桌面像素；物理用固定 60Hz tick 累加器推进，逐 tick
    执行上面原版代码；碰撞用 24×24 射弹盒，落地后显示 Tiles_85 的 32×32
    2×2 图格，飞行中显示 Projectile_43/201~205/527~531 并按 rotation 旋转。
  * 2 格宽平地/不重叠：桌面没有 16px 网格，等价成「水平位置不压到已放下的
    墓碑 + 整块在屏幕内」。原版多块墓碑可共存。
  * 墓碑可作为告示牌阅读：光标悬停在已放下的墓碑上显示原版 miscText（死亡
    信息 + 日期，中文文本取自原版 zh-Hans 本地化）。

挖墓碑部分（原版墓碑可被任意镐挖掉并掉对应物品）：
  GraveDig.tick() 复活后走到墓碑前 → 三镐 → 碎成石屑 → 掉落对应样式物品。
  敲击次数/节拍/站位为桌面观感值（原版物块耐久无固定公开次数），其余照旧。
"""
from __future__ import annotations
from deskpet import timebase

import math
import os
import random
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageFont, ImageTk

import deskpet.art as pet_art
import deskpet.scaling as scaling
import deskpet.config as og
import deskpet.paths as paths
from deskpet import sfx
from deskpet import visibility
from deskpet import win32
from deskpet.win32 import (KEY, ensure_shown, make_click_through, place_below,
                           virtual_screen)

# 墓碑是 2x2 格：32x32 游戏像素（原版素材尺寸）。
# 下面 HITS/SWING/HIT_AT/DIG_GAP/REVIVE_AWAY/BURST_N/GIVE_UP 为桌面观感节拍与
# 站位/兜底值：原版墓碑破坏走物块耐久，wiki 未公开固定敲击次数，未照搬原版，待评估。
STONE_GAME = 32
HITS = 3
SWING = 0.5
HIT_AT = 0.40
DIG_GAP = 30.0
REVIVE_AWAY = 120.0
BURST_N = 26
GIVE_UP = 60.0
DUST_STONE = 1

# ---------------- 原版 Projectile AI_017 数值（逐字对应反编译源） ----------
# Projectile.SetDefaults: width=24, height=24, timeLeft=3600
PROJ_SIZE = 24.0
PROJ_HALF = 12.0
TIME_LEFT_TICKS = 3600          # 60 秒 despawn 超时
DESPAWN_SECONDS = TIME_LEFT_TICKS / 60.0
GRAVITY_TICK = 0.2              # velocity.Y += 0.2f
GROUND_FRICTION = 0.98          # velocity.Y == 0 时 velocity.X *= 0.98f
ROT_PER_VX = 0.1                # rotation += velocity.X * 0.1f
BOUNCE_X = -0.75                # velocity.X = lastVelocity.X * -0.75f
BOUNCE_Y = -0.7                 # lastVelocity.Y > 1.5 时
BOUNCE_Y_MIN = 1.5
PLAYER_CENTER_H = 21.0          # Player.defaultHeight 42 / 2（出生点在玩家中心）
GOLD_COINS_THRESHOLD = 100000   # 原版 coinsOwned <= 100000 出普通墓碑（铜币数）

_STONES: dict[tuple, Image.Image] = {}
_FLIGHT_IMGS: dict[tuple, Image.Image] = {}


def pick_tombstone_style(coins_owned: int, rng=random) -> int:
    """原版 DropTombstone 选型：≤100000 铜币 → style 0~5；> → 6~10（金色）。"""
    if coins_owned <= GOLD_COINS_THRESHOLD:
        # rand.Next(6) → type 43(%) / 201~205 → style 0~5
        return rng.randrange(6)
    # rand.Next(5)+527 → style 6~10
    return 6 + rng.randrange(5)


def tombstone_image(k: float = 1.0, damage: int = 0, style: int = 0) -> Image.Image:
    """原版墓碑（按 style 取 Tiles_85 对应档），按游戏像素拼好、叠裂纹再放大。

    `damage` 0~3：0 是完好的墓碑，1/2/3 分别叠原版 TileCracks 越来越密的那三档。
    裂纹按 2x2 格逐格叠 —— 原版图格就是这么叠的，不是整块盖一张大裂纹。
    """
    style = max(0, min(10, int(style)))
    key = (style, int(damage), round(float(k), 3))
    got = _STONES.get(key)
    if got is not None:
        return got
    base = Image.open(paths.TOMBSTONE_TILES[style]).convert("RGBA")
    if damage > 0:
        frame = pet_art._crack_frame(int(damage)).crop((1, 1, 17, 17))
        for gx in (0, 1):
            for gy in (0, 1):
                base.alpha_composite(frame, (gx * 16, gy * 16))
    if abs(k - 1.0) > 1e-6:
        size = (max(2, int(round(base.width * k))), max(2, int(round(base.height * k))))
        base = base.resize(size, Image.NEAREST)
    _STONES[key] = base
    return base


def projectile_image(style: int, k: float, rotation: float = 0.0) -> Image.Image:
    """原版飞行中墓碑射弹贴图（Projectile_43 / 201~205 / 527~531），按 rotation 旋转。"""
    style = max(0, min(10, int(style)))
    key = (style, round(float(k), 3))
    base = _FLIGHT_IMGS.get(key)
    if base is None:
        base = Image.open(paths.TOMBSTONE_PROJECTILES[style]).convert("RGBA")
        if abs(k - 1.0) > 1e-6:
            base = base.resize((max(1, int(round(base.width * k))),
                                max(1, int(round(base.height * k)))), Image.NEAREST)
        _FLIGHT_IMGS[key] = base
    if abs(rotation) < 1e-6:
        return base
    # C# SpriteBatch 正角度是屏幕顺时针；PIL rotate 正角度是逆时针，取负号。
    return base.rotate(-math.degrees(rotation), resample=Image.NEAREST, expand=True)


def fling_velocity_x(hit_direction: int, rng=random) -> float:
    """原版 Player.DropTombstone 的水平初速（px/tick）：保证 |num| >= 2。"""
    num = rng.randrange(-35, 36) * 0.1
    while -2.0 < num < 2.0:
        num += rng.randrange(-30, 31) * 0.1
    return rng.randrange(10, 30) * 0.1 * hit_direction + num


def fling_velocity_y(rng=random) -> float:
    """原版 Player.DropTombstone 的竖直初速（px/tick）：rand(-40,-20)*0.1。"""
    return rng.randrange(-40, -20) * 0.1


def tombstone_loot_kind(style: int) -> str:
    """WorldGen style 85 掉物：style 0→tombstone；1~10→tombstone_1~10。"""
    style = max(0, min(10, int(style)))
    return "tombstone" if style == 0 else "tombstone_%d" % style


# ---------------- 悬停读墓碑（对齐原版 Main.cs 61154~61198 的气泡） ----------------
# 原版行为（1.4.5.8）：
#   * 光标落在墓碑上就显示；桌宠这里严格按墓碑实际显示的 UI 贴图区域命中，
#     光标在贴图矩形外或透明像素上都不显示，不再向外放宽容差。
#   * 气泡 = 文具盒式深蓝圆角框：底色 Color(23,25,81) 乘 0.925*0.85（约 #12143f，
#     半透明；桌面配色键窗口做不了逐像素半透明，取合成后的不透明深蓝），
#     文本用 MouseText 字体、白字黑描边、行高 30px、自动换行宽 460px、
#     左/右留 10px、上留 5px、框高 = 30*行数 + 7。
#   * 位置跟着鼠标：不透明框开启时文字原点 = 鼠标 + (24,18)，框左上 = 鼠标 + (14,13)，
#     贴边时往屏幕内收。
TIP_WRAP = 460.0
TIP_LINE_H = 30.0
TIP_PAD_X = 10.0
TIP_PAD_TOP = 5.0
TIP_PAD_BOTTOM = 2.0
TIP_BG = (24, 26, 74, 255)
TIP_BORDER = (10, 11, 34, 255)
TIP_FG = (240, 240, 240, 255)
TIP_STROKE = (6, 6, 10, 255)
_TIP_IMGS: dict[tuple, Image.Image] = {}
_TIP_FONT_CACHE: dict[int, ImageFont.FreeTypeFont] = {}


def _tip_font(px: int):
    px = max(8, int(px))
    got = _TIP_FONT_CACHE.get(px)
    if got is not None:
        return got
    windir = os.environ.get("WINDIR", r"C:\Windows")
    for name in ("msyhbd.ttc", "msyh.ttc", "simhei.ttf"):
        p = os.path.join(windir, "Fonts", name)
        if os.path.exists(p):
            try:
                f = ImageFont.truetype(p, px)
                _TIP_FONT_CACHE[px] = f
                return f
            except Exception:
                pass
    f = ImageFont.load_default()
    _TIP_FONT_CACHE[px] = f
    return f


def _wrap_tip(text: str, font, max_w: float) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        if not para:
            lines.append("")
            continue
        cur = ""
        for ch in para:
            if not cur or font.getlength(cur + ch) <= max_w:
                cur += ch
            else:
                lines.append(cur)
                cur = ch
        lines.append(cur)
    return lines or [""]


def tooltip_scale(pet) -> float:
    """悬停气泡的缩放：统一走全局缩放接口（档位×DPI），不再只跟 DPI。"""
    return max(0.75, float(scaling.of(pet).k))


def tooltip_image(text: str, scale: float = 1.0) -> Image.Image:
    """按原版墓碑气泡规格烘一张 RGBA 图（2x 画再缩，圆角和字都干净）。"""
    scale = max(0.75, float(scale))
    key = (text, round(scale, 3))
    got = _TIP_IMGS.get(key)
    if got is not None:
        return got
    S = 2
    font = _tip_font(int(round(16 * scale * S)))
    lines = _wrap_tip(text, font, TIP_WRAP * scale * S)
    line_h = TIP_LINE_H * scale * S
    pad_x = TIP_PAD_X * scale * S
    pad_top = TIP_PAD_TOP * scale * S
    pad_bot = TIP_PAD_BOTTOM * scale * S
    widths = [font.getlength(ln) for ln in lines]
    text_w = max(widths) if widths else 0.0
    w = int(math.ceil(text_w + pad_x * 2))
    h = int(math.ceil(line_h * len(lines) + pad_top + pad_bot))
    img = Image.new("RGBA", (max(4, w), max(4, h)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    radius = max(3, int(round(5 * scale * S)))
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius,
                        fill=TIP_BG, outline=TIP_BORDER,
                        width=max(1, int(round(1.5 * scale * S))))
    stroke_w = max(1, int(round(1.0 * scale * S)))
    for i, ln in enumerate(lines):
        d.text((pad_x, pad_top + i * line_h), ln, font=font, fill=TIP_FG,
               stroke_width=stroke_w, stroke_fill=TIP_STROKE, anchor="la")
    if S != 1:
        img = img.resize((max(4, int(round(img.width / S))),
                          max(4, int(round(img.height / S)))), Image.LANCZOS)
        # Tk 的 -transparentcolor 只认「纯色键」：半透明边缘混到键色上会留一圈
        # 脏边。圆角轮廓做二值 alpha：要么完全不透明、要么完全透明。
        px = img.load()
        for yy in range(img.height):
            for xx in range(img.width):
                r, g, b, a = px[xx, yy]
                px[xx, yy] = (r, g, b, 255) if a >= 128 else (0, 0, 0, 0)
    _TIP_IMGS[key] = img
    return img


class Tombstone:
    """一块墓碑（自己的透明小窗，鼠标穿透；悬停显示死亡信息+日期）。

    生命周期：fly（原版抛出+弹跳+旋转）→ placed（找到 2 格宽平地放下）→
    被挖掉/despawn。放下后一直留着，绝不自发消失。
    """

    def __init__(self, pet, owner=None, style: int = 0, misc_text: str = ""):
        self.pet = pet
        self.owner = owner if owner is not None else getattr(pet, "graveyard", None)
        self.style = max(0, min(10, int(style)))
        self.misc_text = misc_text
        self.win = None
        self.canvas = None
        self.item = None
        self.w = self.h = 0
        self.cx = 0.0          # 屏幕坐标：墓碑/射弹中心 x
        self.feet = 0.0        # 屏幕坐标：墓碑底边 y（飞行时 = 射弹中心 + 16k）
        self.damage = 0
        self.dust = []
        self._top = None
        self._pos = None
        self.state = "idle"    # idle / fly / placed
        self.placed = False
        self._closing = False
        self._despawned = False
        self._restack_at = 0.0
        self._chip_t = 0.0
        # 原版抛射体物理（游戏像素坐标，原点 = 虚拟屏左上）
        self._k = 1.0
        self._ox = self._oy = 0.0
        self._gx = self._gy = 0.0
        self._lo = self._hi = 0.0
        self._surface_g = 0.0   # 平地线（游戏 y）
        self._vx = self._vy = 0.0   # 游戏 px/tick
        self._rotation = 0.0
        self._time_left = TIME_LEFT_TICKS
        self._acc = 0.0
        self._fly_t = 0.0
        self._pad = 12
        # 悬停读墓碑文字
        self._tip = None
        self._tip_label = None
        self._tip_photo = None
        self._tip_size = (0, 0)
        self._tip_text = None
        self._tip_shown = False
        self._hover_at = 0.0
        self._tip_mx = self._tip_my = 0

    # ---------------- 原版死亡：抛出墓碑 ---------------- #
    def place(self, cx: float, feet: float, hit_direction: int = 0):
        """死亡：从死亡点（玩家中心）抛出墓碑，之后按原版 AI_017 物理落地。"""
        self.close()
        self._closing = False
        self._despawned = False
        pet = self.pet
        k = pet.k
        self._k = k
        img0 = tombstone_image(k, 0, self.style)
        w0, h0 = img0.size
        self.w, self.h = w0, h0
        vl, vt, vr, vb = virtual_screen()
        self._ox, self._oy = float(vl), float(vt)
        # 屏幕边界（按 32 宽墓碑整块可见约束）换算成游戏像素
        lo_screen = vl + w0 / 2.0 + 2.0
        hi_screen = vr - w0 / 2.0 - 2.0
        if hi_screen < lo_screen:
            lo_screen = hi_screen = (vl + vr) / 2.0
        self._lo = (lo_screen - self._ox) / k
        self._hi = (hi_screen - self._ox) / k
        surface_screen = max(vt + h0 + 4, min(float(feet), vb - 2))
        self._surface_g = (surface_screen - self._oy) / k
        # 出生点：Player.position + (width/2, height/2) = 脚底往上 21 px
        self._gx = (max(vl, min(float(cx), vr)) - self._ox) / k
        self._gx = max(self._lo, min(self._gx, self._hi))
        self._gy = (surface_screen - self._oy) / k - PLAYER_CENTER_H
        # 初速：原版 DropTombstone 公式
        self._vx = fling_velocity_x(hit_direction)     # px/tick
        self._vy = fling_velocity_y()
        self._rotation = 0.0
        self._time_left = TIME_LEFT_TICKS
        self._acc = 0.0
        now = timebase.now()
        self._fly_t = now
        self._restack_at = now
        self._hover_at = 0.0
        self.damage = 0
        self.placed = False
        self.state = "fly"

        pad = max(12, int(self.h * 0.4))
        self._pad = pad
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
        self._slot_cx = pad + self.w / 2.0
        self._slot_cy = self.h / 2.0 + pad // 3
        # 飞行中：原版射弹贴图居中、按 rotation 旋转
        self.item = self.canvas.create_image(self._slot_cx, self._slot_cy,
                                             anchor="center")
        self._set_flight_photo()
        self._sync_screen_pos()
        self._place_window()
        self._mask()
        visibility.of(self.pet).register_window(self.win)
        self.restack()

    def rescale(self):
        """大小档位变化：墓碑按新世界系数重烘，保持屏幕中心/脚线。"""
        if self.win is None or self._despawned:
            return
        # 已敲碎只剩碎屑滚动的阶段：别把墓碑贴图又画回来
        if self.state == "placed" and (not self.placed or self.item is None):
            return
        pet = self.pet
        new_k = float(pet.k)
        old_k = float(self._k)
        if abs(new_k - old_k) < 1e-9 and self.w and self.h:
            return
        old_cx, old_feet = self.cx, self.feet
        old_surface_screen = self._oy + self._surface_g * old_k
        vl, vt, vr, vb = virtual_screen()
        self._ox, self._oy = float(vl), float(vt)
        self._k = new_k
        img0 = tombstone_image(new_k, 0, self.style)
        self.w, self.h = img0.size
        pad = max(12, int(self.h * 0.4))
        self._pad = pad
        lo_screen = vl + self.w / 2.0 + 2.0
        hi_screen = vr - self.w / 2.0 - 2.0
        if hi_screen < lo_screen:
            lo_screen = hi_screen = (vl + vr) / 2.0
        self._lo = (lo_screen - self._ox) / new_k
        self._hi = (hi_screen - self._ox) / new_k
        surface_screen = max(vt + self.h + 4, min(old_surface_screen, vb - 2))
        self._surface_g = (surface_screen - self._oy) / new_k
        if self.state == "fly":
            self._gx = (old_cx - self._ox) / new_k
            self._gy = (old_feet - self._oy) / new_k - STONE_GAME / 2.0
            self._gx = max(self._lo, min(self._gx, self._hi))
            self._sync_screen_pos()
        else:
            self.cx, self.feet = old_cx, old_feet
            self._gx = (old_cx - self._ox) / new_k
            self._gy = (old_feet - self._oy) / new_k - STONE_GAME / 2.0
        if self.canvas is not None:
            try:
                self.canvas.config(width=self.w + 2 * pad, height=self.h + pad)
            except Exception:
                pass
        if self.state == "fly":
            self._slot_cx = pad + self.w / 2.0
            self._slot_cy = self.h / 2.0 + pad // 3
            if self.canvas is not None and self.item is not None:
                try:
                    self.canvas.coords(self.item, self._slot_cx, self._slot_cy)
                except Exception:
                    pass
            self._set_flight_photo()
        else:
            self._set_placed_photo()
        self._pos = None
        self._place_window()

    def _sync_screen_pos(self):
        # 窗口按「32×32 图格中心 = 射弹中心」对齐：feet = 图格中心 y + 16 游戏 px
        self.cx = self._ox + self._gx * self._k
        self.feet = self._oy + (self._gy + STONE_GAME / 2.0) * self._k

    def _place_window(self):
        x = int(round(self.cx)) - self._pad - self.w // 2
        y = int(round(self.feet)) - self.h - self._pad // 3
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
        """墓碑永远在人后面：插在桌宠窗口的下一层（不钉 HWND_BOTTOM）。"""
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
        try:
            ensure_shown(self.win.winfo_id(), top)
        except Exception:
            pass
        place_below(self.win.winfo_id(), pet.root.winfo_id())

    def alive(self) -> bool:
        return self.win is not None and not self._despawned

    # ---------------- 原版：2×2 放置条件 / 每 tick 检查 ---------------- #
    def _others(self):
        if self.owner is None:
            return ()
        return self.owner.others(self)

    def _can_place_at(self, gx: float) -> bool:
        """原版 TileObject.CanPlace(85)：2 格宽空地，且不能与已放墓碑重叠。"""
        for other in self._others():
            if other is self or not other.placed:
                continue
            if abs(gx - other._gx_center()) < STONE_GAME:
                return False
        return True

    def _gx_center(self):
        return self._gx

    def _set_flight_photo(self):
        img = projectile_image(self.style, self._k, self._rotation)
        photo = ImageTk.PhotoImage(self.pet._to_photo(img))
        self._photo = photo
        if self.item is not None and self.canvas is not None:
            try:
                self.canvas.itemconfig(self.item, image=photo)
            except Exception:
                pass

    def _set_placed_photo(self):
        img = tombstone_image(self.pet.k, self.damage, self.style)
        photo = ImageTk.PhotoImage(self.pet._to_photo(img))
        self._photo = photo
        if self.canvas is not None:
            try:
                self.canvas.delete(self.item)
            except Exception:
                pass
            self.item = self.canvas.create_image(
                self._pad + self.w / 2.0, self.h + self._pad // 3,
                image=photo, anchor="s")

    def _plant(self):
        """落到合适平地：变成 2×2 的 Tile 85（Place + 声音 + 写告示牌文字）。"""
        self.placed = True
        self.state = "placed"
        self._vx = self._vy = 0.0
        self._rotation = 0.0
        self.cx = self._ox + self._gx * self._k
        self.feet = self._oy + self._surface_g * self._k
        self._set_placed_photo()
        self._place_window()
        sfx.play("dig")             # 原版 SoundEngine.PlaySound(0, tileX*16, tileY*16)
        self.chips()

    def _despawn(self):
        """原版：timeLeft 3600 tick 到点 / 找不到位置 → 消失（不掉物品）。"""
        self._despawned = True
        self.state = "idle"
        self.placed = False
        self.close()

    # ---------------- 原版 AI_017：每 tick 物理 ---------------- #
    def _physics_step(self):
        self._time_left -= 1
        if self._time_left <= 0:
            self._despawn()
            return
        # 原版 Projectile.Update 顺序：先存 lastVelocity → 跑 AI（含 CanPlace）→
        # 再移动 + 碰撞，最后按 lastVelocity 套 AI_017 的反弹系数。
        last_vx = self._vx
        last_vy = self._vy
        # AI_017
        if self._vy == 0.0:
            self._vx *= GROUND_FRICTION
        self._rotation += self._vx * ROT_PER_VX
        self._vy += GRAVITY_TICK
        # 原版每 tick 在移动之前检查 (centerX, bottom-4) 所在 2 格宽位置能否放墓碑
        if self._gy + PROJ_HALF >= self._surface_g - 12.0:
            if self._can_place_at(self._gx):
                self._plant()
                return
        # move
        self._gx += self._vx
        self._gy += self._vy
        # 左右屏边当墙：撞 X → velocity.X = lastVelocity.X * -0.75f
        if self._gx < self._lo:
            self._gx = self._lo
            self._vx = last_vx * BOUNCE_X
        elif self._gx > self._hi:
            self._gx = self._hi
            self._vx = last_vx * BOUNCE_X
        # 落地：24×24 射弹盒底边贴平地线
        floor_y = self._surface_g - PROJ_HALF
        if self._gy >= floor_y and self._vy > 0:
            self._gy = floor_y
            if last_vy > BOUNCE_Y_MIN:
                self._vy = last_vy * BOUNCE_Y
            else:
                self._vy = 0.0

    def _tick_fly(self, t: float):
        if self._fly_t <= 0:
            self._fly_t = t
        elapsed = t - self._fly_t
        self._fly_t = t
        self._acc += max(0.0, elapsed)
        steps = 0
        while self._acc >= og.TICK and steps < 8 and self.state == "fly":
            self._acc -= og.TICK
            steps += 1
            self._physics_step()
            if self.win is None or self.state != "fly":
                break
        if self.state == "fly":
            self._sync_screen_pos()
            self._place_window()
            if steps:
                self._set_flight_photo()

    def tick(self, t, hover=None):
        if self.win is None:
            return
        if self.state == "fly":
            self._tick_fly(t)
            if self.win is None:
                return
        if t - self._restack_at > 1.0:
            self._restack_at = t
            self.restack()
        self._tick_dust(t)
        self._tick_hover(t, hover=hover)

    # ---------------- 悬停读墓碑（原版 Sign.ReadSign 文本 + 原版气泡） ---------------- #
    def ui_rect(self):
        """墓碑实际显示的贴图矩形（屏幕坐标 left, top, right, bottom）。"""
        if self.state != "placed" or not self.alive() or self._pos is None:
            return None
        left = self._pos[0] + self._pad
        top = self._pos[1] + self._pad // 3
        return (left, top, left + self.w, top + self.h)

    def hit_test(self, mx, my) -> bool:
        """光标是否落在墓碑实际显示的 UI 上（贴图内且该像素不透明）。"""
        rect = self.ui_rect()
        if rect is None:
            return False
        left, top, right, bottom = rect
        if not (left <= mx < right and top <= my < bottom):
            return False
        img = tombstone_image(self._k, 0, self.style)
        px = int((mx - left) * img.width / max(1, self.w))
        py = int((my - top) * img.height / max(1, self.h))
        if not (0 <= px < img.width and 0 <= py < img.height):
            return False
        return img.getpixel((px, py))[3] > 0

    def _ensure_tip(self):
        if self._tip is not None:
            return True
        try:
            tip = tk.Toplevel(self.pet.root)
            tip.overrideredirect(True)
            tip.config(bg=KEY)
            try:
                tip.wm_attributes("-transparentcolor", KEY)
            except Exception:
                pass
            try:
                tip.attributes(
                    "-topmost",
                    bool(int(self.pet.root.attributes("-topmost") or 0)))
            except Exception:
                pass
            label = tk.Label(tip, bg=KEY, bd=0, highlightthickness=0)
            label.pack()
            self._tip = tip
            self._tip_label = label
            self._tip_shown = False
            self._tip_size = (0, 0)
            self._tip_text = None
            make_click_through(tip.winfo_id())
            visibility.of(self.pet).register_window(tip)
            return True
        except Exception:
            self._tip = None
            self._tip_label = None
            return False

    def _sync_tip_image(self):
        """文字/档位变了才重新烘气泡图（死亡文字+日期）。"""
        scale = tooltip_scale(self.pet)
        key = (self.misc_text, round(scale, 3))
        if self._tip_text == key and self._tip_photo is not None:
            return
        img = tooltip_image(self.misc_text, scale)
        photo = ImageTk.PhotoImage(self.pet._to_photo(img))
        self._tip_photo = photo
        self._tip_size = img.size
        self._tip_text = key
        try:
            self._tip_label.config(image=photo)
        except Exception:
            pass

    def _tick_hover(self, t, hover=None):
        if t - self._hover_at < 0.016:
            return
        self._hover_at = t
        if visibility.of(self.pet).hidden:
            if self._tip_shown and self._tip is not None:
                self._tip_shown = False
                try:
                    self._tip.withdraw()
                except Exception:
                    pass
            return
        try:
            mx, my = win32.cursor_pos()
        except Exception:
            mx, my = 0, 0
        sc = scaling.of(self.pet)
        if hover is None:
            hover = self.hit_test(mx, my)
        want = bool(hover and self.alive() and self.misc_text and self.state == "placed")
        if want:
            if not self._ensure_tip():
                return
            self._sync_tip_image()
            first_show = not self._tip_shown
            self._tip_shown = True
            self._tip_mx, self._tip_my = mx, my
            try:
                if first_show:
                    self._tip.update_idletasks()
                tw, th = self._tip_size
                vl, vt, vr, vb = virtual_screen()
                # 原版 1x：文字原点 = 鼠标 + (24,18)，框左上 = 鼠标 + (14,13)。
                # 气泡本体随 k 放大后，偏移和贴边余量也按 k 同步换桌面像素。
                edge = max(4, sc.px(4))
                x = int(round(mx + sc.pxf(14)))
                y = int(round(my + sc.pxf(13)))
                x = max(vl + edge, min(x, vr - tw - edge))
                y = max(vt + edge, min(y, vb - th - edge))
                geom = "%dx%d+%d+%d" % (tw, th, x, y)
                if geom != getattr(self, "_tip_geom", None):
                    self._tip.geometry(geom)
                    self._tip_geom = geom
                top = bool(int(self.pet.root.attributes("-topmost") or 0))
                # 只在首次显示 / topmost 变化时改 Z 序；悬停移动时仅挪位置，
                # 避免每帧 lift 造成闪烁和同屏窗口层级抖动。
                if first_show or self._tip.state() == "withdrawn":
                    self._tip.deiconify()
                if first_show or getattr(self, "_tip_top", None) != top:
                    self._tip.attributes("-topmost", top)
                    self._tip.lift()
                    self._tip_top = top
            except Exception:
                pass
        elif self._tip_shown and self._tip is not None:
            self._tip_shown = False
            self._tip_top = None
            self._tip_geom = None
            try:
                self._tip.withdraw()
            except Exception:
                pass

    def _hide_tip(self):
        if self._tip is not None:
            visibility.of(self.pet).unregister_window(self._tip)
            try:
                self._tip.destroy()
            except Exception:
                pass
        self._tip = None
        self._tip_label = None
        self._tip_photo = None
        self._tip_size = (0, 0)
        self._tip_text = None
        self._tip_shown = False

    def _tick_dust(self, t):
        if not self.dust or self.canvas is None:
            return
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

    # ---------------- 挨镐 ---------------- #
    def set_damage(self, damage: int):
        if self.canvas is None:
            return
        damage = max(1, min(HITS, int(damage)))
        if damage == self.damage:
            return
        self.damage = damage
        img = tombstone_image(self.pet.k, damage, self.style)
        photo = ImageTk.PhotoImage(self.pet._to_photo(img))
        self._photo = photo
        self.canvas.itemconfig(self.item, image=photo)

    def chips(self):
        if self.canvas is None:
            return
        k = self.pet.k
        for _ in range(6):
            self._spawn_dust(0.5 + random.uniform(-0.25, 0.25) * self.w,
                             self.h * 0.55 + random.uniform(-0.2, 0.2) * self.h,
                             random.uniform(-120.0, 120.0) * k,
                             -random.uniform(60.0, 190.0) * k)

    def shatter(self):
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
        self.placed = False
        self._hide_tip()

    def _spawn_dust(self, x, y, vx, vy):
        if self.canvas is None:
            return
        k = self.pet.k
        scale = random.uniform(0.75, 1.0)
        img = pet_art.dust_sprite(DUST_STONE, k * scale)
        photo = ImageTk.PhotoImage(self.pet._to_photo(img))
        item = self.canvas.create_image(x + self._pad, y, image=photo, anchor="nw")
        self.dust.append({"item": item, "photo": photo, "x": x, "y": y,
                          "vx": vx, "vy": vy, "born": timebase.now(),
                          "life": random.uniform(0.28, 0.44), "g": 900.0 * k})

    def close(self):
        self._hide_tip()
        if self.win is not None:
            visibility.of(self.pet).unregister_window(self.win)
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
        self._closing = False
        self.placed = False
        self._fly_t = 0.0
        self._acc = 0.0
        if self.state != "idle":
            self.state = "idle"


class Graveyard:
    """场上所有墓碑（原版可同时立着多块，互不重叠）。"""

    def __init__(self, pet):
        self.pet = pet
        self.stones: list[Tombstone] = []
        scaling.of(pet).register(self)

    def on_scale(self, scale):
        for g in list(self.stones):
            if g.alive():
                g.rescale()

    def spawn(self, cx: float, feet: float, misc_text: str = "",
              style: int | None = None, hit_direction: int = 0,
              coins_owned: int | None = None) -> Tombstone:
        """死亡时抛出一块新墓碑；旧墓碑保留。样式按原版金币阈值选择。"""
        if style is None:
            if coins_owned is None:
                # 桌宠 coins 采用铜:银:金 = 1:10:100 的简化口径（1 金 = 100），
                # ×100 折算成原版铜币数：10 金 = 1000 coins = 100000 铜币。
                coins_owned = int(getattr(self.pet, "coins", 0)) * 100
            style = pick_tombstone_style(coins_owned)
        g = Tombstone(self.pet, self, style=style, misc_text=misc_text)
        g.place(cx, feet, hit_direction=hit_direction)
        self.stones.append(g)
        return g

    def others(self, stone: Tombstone):
        return [s for s in self.stones if s is not stone and s.alive()]

    def latest_placed(self):
        for g in reversed(self.stones):
            if g.alive() and g.placed:
                return g
        return None

    def alive_count(self) -> int:
        return sum(1 for g in self.stones if g.alive())

    def tick(self, t):
        # 原版同时只有一个 signHover（Main.signHover 单值）：光标同时压到多块
        # 墓碑的热区时，取离光标最近的那块，只弹一个气泡。
        try:
            mx, my = win32.cursor_pos()
        except Exception:
            mx = my = None
        chosen = None
        if mx is not None:
            best = None
            for g in self.stones:
                if g.alive() and g.hit_test(mx, my):
                    d = (mx - g.cx) ** 2 + (my - (g.feet - g.h / 2.0)) ** 2
                    if best is None or d < best:
                        best = d
                        chosen = g
        for g in list(self.stones):
            g.tick(t, hover=(g is chosen))
            close_when_idle(g)
        self.stones = [g for g in self.stones if g.alive() or g.dust]

    def clear(self):
        for g in list(self.stones):
            g.close()
        self.stones = []


class GraveDig:
    """复活之后：走到墓碑前 → 三镐 → 挖掉 → 掉一块墓碑。"""

    def __init__(self, pet):
        self.pet = pet
        self.grave = None
        self.state = "idle"        # idle / walk / dig
        self.hits = 0
        self.t0 = 0.0
        self._pending = None
        self.deadline = 0.0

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
            self.clear()
            if pet.mode in ("walk", "mine"):
                pet.set_mode("idle")
            return
        if not pet.alive or pet.dragging or pet.takeover:
            self._abort_to_walk()
            return
        # 复活后还没落地（从屏幕中间 / 床高度掉落中）先别抢走位，免得半空瞬移到碑前
        if pet.mode in ("fall", "land"):
            return
        gate = getattr(pet, "gate", None)
        if gate is not None and not gate.allows("grave"):
            if pet.mode in ("walk", "mine"):
                pet.set_mode("idle")
            self.state = "walk"
            self.hits = 0
            return
        if gate is not None:
            gate.hold("grave", 0.6)

        g = self.grave
        # 原版墓碑要先「抛出 → 弹跳 → 落地」变成 2×2 图格；还没放下就等它落稳
        if not g.placed:
            if pet.mode in ("walk", "mine"):
                pet.set_mode("idle")
            self.state = "walk"
            self.hits = 0
            return
        w = pet._win_size()[0]
        cx = pet.x + w / 2.0
        gap = abs(cx - g.cx)

        if self.state == "walk":
            if pet.mode == "sleep":
                pet.wake("挖墓碑")
            reach = (g.w / 2.0 + DIG_GAP * pet.k)
            if gap <= reach:
                pet.dir = 1 if g.cx > cx else -1
                self.hits = 0
                self.t0 = t
                self.state = "dig"
                pet.set_mode("mine")
                return
            side = 1.0 if cx < g.cx else -1.0
            tx = g.cx - side * (g.w / 2.0 + DIG_GAP * pet.k) - w / 2.0
            if not pet.walk_to(tx, min_gap=4.0) and pet.mode not in ("walk", "mine"):
                pet.x = tx
                pet._place()
            return

        if pet.mode != "mine":
            self.state = "walk"
            self.hits = 0
            return
        el = t - self.t0
        done = int(el // SWING)
        into = el - done * SWING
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
        pet = self.pet
        g = self.grave
        g.shatter()
        pet.drop_loot(g.cx, g.feet, tombstone_loot_kind(g.style))
        sfx.play("dig")
        self.grave = None
        self.state = "idle"
        self.hits = 0
        if pet.mode == "mine":
            pet.set_mode("idle")
        g._closing = True


def pet_art_dust(pet):
    try:
        from deskpet import fx
        fx.stone(pet, 5)
    except Exception:
        pass


def close_when_idle(grave: Tombstone):
    if grave is None or not grave.alive():
        return
    if getattr(grave, "_closing", False) and not grave.dust:
        grave.close()