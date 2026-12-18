# -*- coding: utf-8 -*-
"""怪物图鉴原版风格面板（背包「图鉴」按钮 → 原版 UIBestiaryTest 布局）。

对照原版 `Terraria.GameContent.UI.States.UIBestiaryTest.BuildPage`：

* 外框宽 800（原版 1920 下 0.875 上限 900，桌宠窗口取 800 保持比例），
  顶部 24 排序/筛选栏 + 右侧 230 宽详情页；
* 主面板 `Color(33,43,79)*0.8` + 原版 panelborder；
* 条目格 72×72（`UIBestiaryEntryButton`），`UIBestiaryEntryGrid` 按
  `width/72 × height/72` 居中排布；
* 右侧详情页 `UIBestiaryEntryInfoPage`：背景 `Color(73,94,171)`、
  边框 `Color(89,116,213)`、宽 230；
* 底部解锁进度条：高 15，空槽 `Color(35,43,81)`、填充 `Color(51,137,255)`；
* 底部返回按钮 0.5*面板宽-10、高 50（原版 MakeExitButton）。

桌宠图鉴只有 5 种记录（`bestiary.LABELS`）：击杀 1/10/25/50 的原版四级
解锁阈值已由 `bestiary.Bestiary.unlock_state` 实现；原版 Slot_* 贴图
暂未取得，槽位用原版九宫格面板色近似，这一点会在交付说明中如实列出。
"""
from __future__ import annotations

import os
import tkinter as tk
from functools import lru_cache
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageFont

from deskpet import paths, visibility
from deskpet import bestiary as bestiary_mod
from deskpet.ui import terraria_theme as theme
from deskpet.ui.terraria_dialogs import _clamp_center

WIN_W, WIN_H = 800, 610
PANEL_H = 520
INNER_PAD = 9
TOP_STRIP = 24
GRID_GAP = 12
INFO_W = 230
GRID_X = INNER_PAD
GRID_Y = INNER_PAD + TOP_STRIP + 6
GRID_W = WIN_W - INNER_PAD * 2 - GRID_GAP - INFO_W   # 540
INFO_X = WIN_W - INNER_PAD - INFO_W                 # 561
INFO_Y = GRID_Y
GRID_BOTTOM = PANEL_H - INNER_PAD - 20 - 4
GRID_H = GRID_BOTTOM - GRID_Y                        # ~448
CELL = 72
BACK_X = (WIN_W - 285) // 2
BACK_Y = 535
BACK_W, BACK_H = 285, 50

INFO_BG = (73, 94, 171)
INFO_BORDER = (89, 116, 213)
SLOT_BG = (35, 43, 79)
SLOT_BORDER = (196, 161, 75)
BAR_EMPTY = (35, 43, 81)
BAR_FILL = (51, 137, 255)

# 原版图鉴条目排序（UIBestiaryEntryGrid 按 Bestiary 数据库顺序；桌宠按 ID 顺序）
KEYS = ("slime", "zombie", "bunny", "lost_girl", "nymph")


@lru_cache(maxsize=16)
def _font(px: int):
    # 图鉴正文含中文与数字：优先系统微软雅黑（与原版 DrawBorderString 用的
    # Microsoft YaHei UI 同字体），打包环境没有时退回 Droid fallback。
    for p in (r"C:\Windows\Fonts\msyh.ttc", paths.FONT_MOUSE_TEXT):
        try:
            return ImageFont.truetype(p, max(1, int(px)))
        except Exception:
            continue
    return ImageFont.load_default()


@lru_cache(maxsize=16)
def _portrait(key: str, size: int) -> Image.Image:
    """取怪物原版贴图的首帧并等比缩放进 size 像素框（NEAREST 保像素）。"""
    root = paths.CHARACTERS
    try:
        if key == "slime":
            im = Image.open(os.path.join(root, "blue_slime", "blue_slime.png")).convert("RGBA")
        elif key == "zombie":
            sh = Image.open(os.path.join(root, "zombie", "zombie_sheet.png")).convert("RGBA")
            im = sh.crop((0, 0, min(34, sh.width), min(23, sh.height)))
        elif key == "bunny":
            sh = Image.open(os.path.join(root, "bunny", "bunny_sheet.png")).convert("RGBA")
            im = sh.crop((0, 0, min(35, sh.width), sh.height))
        elif key == "lost_girl":
            sh = Image.open(os.path.join(root, "lost_girl", "lost_girl_sheet.png")).convert("RGBA")
            im = sh.crop((0, 0, sh.width, min(23, sh.height)))
        elif key == "nymph":
            sh = Image.open(os.path.join(root, "nymph", "nymph_sheet.png")).convert("RGBA")
            im = sh.crop((0, 0, sh.width, min(56, sh.height)))
        else:
            raise FileNotFoundError(key)
    except Exception:
        im = Image.new("RGBA", (16, 16), (120, 120, 120, 255))
    w, h = im.size
    scale = max(1, size // max(1, max(w, h)))
    # 允许非整数最近邻缩放以贴合 52 像素
    scale = min(float(size) / max(1, w), float(size) / max(1, h))
    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    if (nw, nh) != (w, h):
        im = im.resize((nw, nh), Image.NEAREST)
    return im


def _silhouette(im: Image.Image) -> Image.Image:
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    px = im.load()
    op = out.load()
    for y in range(im.height):
        for x in range(im.width):
            r, g, b, a = px[x, y]
            if a > 16:
                op[x, y] = (10, 14, 30, min(255, a))
    return out


@lru_cache(maxsize=16)
def _slot(size: int, selected: bool = False, ui: float = 1.0) -> Image.Image:
    """72×72 槽位：深蓝底 + 原版金边（Slot_Back/Front 未取得时的原版配色近似）。"""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = max(1, int(round(2 * ui)))
    d.rectangle((0, 0, size - 1, size - 1), fill=(33, 43, 79, 235))
    col = (255, 231, 69, 255) if selected else SLOT_BORDER + (255,)
    d.rectangle((0, 0, size - 1, size - 1), outline=col, width=m + (1 if selected else 0))
    d.rectangle((m + 1, m + 1, size - m - 2, size - m - 2),
                outline=(89, 116, 213, 255) if not selected else (255, 255, 255, 160), width=1)
    return img


class BestiaryPanel:
    def __init__(self, pet):
        self.pet = pet
        self.ui = max(1.0, float(getattr(pet, "ui", 1.0) or 1.0))
        self.sc = lambda v: theme.sc(self.ui, v)
        self.W, self.H = self.sc(WIN_W), self.sc(WIN_H)
        self.panel_h = self.sc(PANEL_H)
        self.book = getattr(pet, "bestiary", None) or bestiary_mod.Bestiary()
        self.selected = KEYS[0]
        self.hover_key = None
        self.hover_back = False
        self.mouse = (0, 0)
        self.closed = False
        self._base_photo = None
        self._build_window()
        self.redraw()

    # ---------------- window ---------------- #
    def _build_window(self):
        pet = self.pet
        x, y = _clamp_center(pet.root, self.W, self.H, pet)
        win = tk.Toplevel(pet.root)
        win.withdraw()
        win.overrideredirect(True)
        try:
            win.attributes("-topmost", visibility.of(pet).topmost)
        except Exception:
            pass
        win.configure(bg=theme.BG_KEY)
        try:
            win.attributes("-transparentcolor", theme.BG_KEY)
        except Exception:
            pass
        win.geometry("%dx%d+%d+%d" % (self.W, self.H, x, y))
        canvas = tk.Canvas(win, width=self.W, height=self.H, bg=theme.BG_KEY,
                           highlightthickness=0, bd=0)
        canvas.pack(fill="both", expand=True)
        win.bind("<Escape>", lambda _e: self.close())
        canvas.bind("<Motion>", self._on_motion)
        canvas.bind("<Leave>", self._on_leave)
        canvas.bind("<Button-1>", self._on_click)
        self.win = win
        self.canvas = canvas
        win._bestiary_panel = self
        win._bestiary_state = self
        win._bestiary_texts = list(KEYS) + [bestiary_mod.LABELS[k] for k in KEYS]
        api = getattr(pet, "boss_api", None)
        try:
            if api is not None:
                api.register_window(win)
        except Exception:
            pass
        if not getattr(api, "hidden", False):
            win.deiconify()
            try:
                win.lift()
                win.focus_force()
            except Exception:
                pass

    # ---------------- geometry ---------------- #
    def _grid_cols(self):
        return max(1, self.sc(GRID_W) // self.sc(CELL))

    def _entry_rects(self):
        cols = self._grid_cols()
        cell = self.sc(CELL)
        gx, gy = self.sc(GRID_X), self.sc(GRID_Y)
        rects = []
        for i, key in enumerate(KEYS):
            r, c = divmod(i, cols)
            x = gx + c * cell
            y = gy + r * cell
            rects.append((key, (x, y, x + cell, y + cell)))
        return rects

    def _back_rect(self):
        return (self.sc(BACK_X), self.sc(BACK_Y),
                self.sc(BACK_X + BACK_W), self.sc(BACK_Y + BACK_H))

    def _hit_entry(self, x, y):
        for key, (x0, y0, x1, y1) in self._entry_rects():
            if x0 <= x < x1 and y0 <= y < y1:
                return key
        return None

    # ---------------- events ---------------- #
    def _on_motion(self, e):
        self.mouse = (e.x, e.y)
        hk = self._hit_entry(e.x, e.y)
        bx0, by0, bx1, by1 = self._back_rect()
        hb = bx0 <= e.x < bx1 and by0 <= e.y < by1
        if hk != self.hover_key or hb != self.hover_back:
            self.hover_key = hk
            self.hover_back = hb
            self.redraw()

    def _on_leave(self, _e):
        if self.hover_key is not None or self.hover_back:
            self.hover_key = None
            self.hover_back = False
            self.redraw()

    def _on_click(self, e):
        bx0, by0, bx1, by1 = self._back_rect()
        if bx0 <= e.x < bx1 and by0 <= e.y < by1:
            self.close()
            return
        key = self._hit_entry(e.x, e.y)
        if key is not None and key != self.selected:
            self.selected = key
            self.redraw()

    def select(self, key):
        if key in KEYS:
            self.selected = key
            self.redraw()

    def close(self, _event=None):
        if self.closed:
            return
        self.closed = True
        api = getattr(self.pet, "boss_api", None)
        try:
            if api is not None:
                api.unregister_window(self.win)
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass

    # ---------------- drawing ---------------- #
    def _draw_entry(self, img: Image.Image, key: str, rect, selected: bool, hovered: bool, sc):
        x0, y0, x1, y1 = rect
        size = x1 - x0
        slot = _slot(size, selected or hovered, self.ui)
        img.alpha_composite(slot, (x0, y0))
        n = self.book.count(key)
        st = self.book.unlock_state(key)
        inner = size - sc(12)
        por = _portrait(key, inner)
        if st <= 0:
            por = _silhouette(por)
        px = x0 + (size - por.width) // 2
        py = y0 + (size - por.height) // 2
        img.alpha_composite(por, (px, py))
        if st <= 0:
            try:
                lock = theme.scaled_texture("lock_1.png", self.ui)
                lw, lh = lock.size
                lock = lock.resize((max(1, int(lw * 0.9)), max(1, int(lh * 0.9))), Image.NEAREST)
                img.alpha_composite(lock, (x0 + (size - lock.width) // 2,
                                           y0 + (size - lock.height) // 2))
            except Exception:
                pass

    def _draw_info(self, img: Image.Image, sc):
        x, y = sc(INFO_X), sc(INFO_Y)
        w, h = sc(INFO_W), sc(GRID_H)
        d = ImageDraw.Draw(img)
        d.rectangle((x, y, x + w - 1, y + h - 1), fill=INFO_BG + (245,),
                    outline=INFO_BORDER + (255,), width=max(1, sc(2)))
        key = self.selected
        label = bestiary_mod.LABELS.get(key, key)
        f_title = _font(sc(18))
        f_body = _font(sc(14))
        cx = x + w // 2
        # 标题（原版 UIText，居中 + 黑色阴影）
        tw = d.textlength(label, font=f_title)
        d.text((cx - tw / 2 + 1, y + sc(12) + 1), label, font=f_title, fill=(0, 0, 0, 230))
        d.text((cx - tw / 2, y + sc(12)), label, font=f_title, fill=(255, 255, 255, 255))
        # 肖像槽 72×72 居中
        slot_size = sc(72)
        sx = cx - slot_size // 2
        sy = y + sc(44)
        img.alpha_composite(_slot(slot_size, False, self.ui), (sx, sy))
        inner = slot_size - sc(12)
        por = _portrait(key, inner)
        st = self.book.unlock_state(key)
        if st <= 0:
            por = _silhouette(por)
        img.alpha_composite(por, (sx + (slot_size - por.width) // 2,
                                  sy + (slot_size - por.height) // 2))
        n = self.book.count(key)
        lines = []
        if st <= 0:
            lines = ["尚未发现", "击败后解锁信息"]
        else:
            lines = ["击杀次数：%d" % n,
                     "解锁阶段：%s" % bestiary_mod.UNLOCK_NAMES[st],
                     "下一阶段：%d 次击杀" % _next_threshold(st)]
        ty = sy + slot_size + sc(14)
        for line in lines:
            lw = d.textlength(line, font=f_body)
            d.text((cx - lw / 2 + 1, ty + 1), line, font=f_body, fill=(0, 0, 0, 230))
            d.text((cx - lw / 2, ty), line, font=f_body, fill=(240, 244, 255, 255))
            ty += sc(23)

    def redraw(self):
        if self.closed:
            return
        s = self.ui
        sc = self.sc
        img = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        panel = theme.make_panel(self.W, self.panel_h,
                                 bg_rgb=(33, 43, 79), bg_alpha=204,
                                 border=True, border_rgb=theme.BORDER_RGB, s=s)
        img.alpha_composite(panel, (0, 0))
        d = ImageDraw.Draw(img)

        # 顶部条：排序/筛选按钮 + 右侧搜索框（原版 AddSortAndFilterButtons / SearchBar）
        strip_y = sc(INNER_PAD)
        f_small = _font(sc(13))
        tx = sc(INNER_PAD + 8)
        for word in ("排序", "筛选"):
            d.text((tx + 1, strip_y + 3 + 1), word, font=f_small, fill=(0, 0, 0, 220))
            d.text((tx, strip_y + 3), word, font=f_small, fill=(235, 238, 255, 255))
            tx += sc(46)
        sx0 = sc(INFO_X)
        sx1 = sx0 + sc(INFO_W)
        sy0 = strip_y
        sy1 = strip_y + sc(TOP_STRIP)
        d.rectangle((sx0, sy0, sx1, sy1), fill=(24, 31, 58, 235),
                    outline=(89, 116, 213, 255), width=max(1, sc(1)))
        d.text((sx0 + sc(8), sy0 + sc(5)), "搜索…", font=f_small, fill=(170, 180, 215, 255))

        # 条目格
        for key, rect in self._entry_rects():
            self._draw_entry(img, key, rect,
                             key == self.selected,
                             key == self.hover_key, sc)

        # 右侧详情页
        self._draw_info(img, sc)

        # 底部进度条（原版 FillProgressBottomBar）
        total = max(1, len(KEYS))
        disc = sum(1 for k in KEYS if self.book.count(k) > 0)
        frac = float(disc) / total
        bx0 = sc(INNER_PAD)
        bx1 = self.W - sc(INNER_PAD)
        by1 = self.panel_h - sc(INNER_PAD)
        by0 = by1 - sc(15)
        d.rectangle((bx0, by0, bx1, by1), fill=BAR_EMPTY + (255,),
                    outline=(0, 0, 0, 255), width=max(1, sc(1)))
        fw = int((bx1 - bx0 - sc(2)) * frac)
        if fw > 0:
            d.rectangle((bx0 + sc(1), by0 + sc(1), bx0 + sc(1) + fw, by1 - sc(1)),
                        fill=BAR_FILL + (255,))
        pct = "%d%%" % int(round(frac * 100))
        d.text((bx0 + sc(4), by0 - sc(20)), pct, font=f_small, fill=(255, 255, 255, 255))

        # 返回按钮
        bimg = theme.button_bg(sc(BACK_W), sc(BACK_H), self.hover_back, s)
        img.alpha_composite(bimg, (sc(BACK_X), sc(BACK_Y)))

        self._base_photo = theme.photo(self.win, img)
        c = self.canvas
        try:
            c.delete("all")
            c.create_image(0, 0, anchor="nw", image=self._base_photo)
            bfont = tkfont.Font(root=self.win, family=theme.FONT_FAMILY,
                                size=-sc(18), weight="normal")
            theme.canvas_text(c, self.W // 2, sc(BACK_Y + BACK_H // 2),
                              "返回", bfont, fill="#ffffff", anchor="center",
                              thickness=max(1, sc(1)))
            if self.hover_key is not None and not self.hover_back:
                label = bestiary_mod.LABELS.get(self.hover_key, self.hover_key)
                st = self.book.unlock_state(self.hover_key)
                tip = label if st > 0 else "？？？"
                mx, my = self.mouse
                tf = tkfont.Font(root=self.win, family=theme.FONT_FAMILY,
                                 size=-sc(15), weight="normal")
                theme.canvas_text(c, mx + sc(12), my + sc(14), tip, tf,
                                  fill="#ffffff", anchor="w",
                                  thickness=max(1, sc(1)))
        except Exception:
            pass


def _next_threshold(state: int) -> int:
    full = bestiary_mod.FULL_KILLS
    return {0: 1, 1: full // 5, 2: full // 2, 3: full, 4: full}.get(state, full)


def show_bestiary(pet):
    """打开原版风格怪物图鉴面板；返回 BestiaryPanel。"""
    return BestiaryPanel(pet)