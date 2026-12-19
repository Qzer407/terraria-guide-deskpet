# -*- coding: utf-8 -*-
"""原版表情菜单（背包右下角表情按钮 → UIEmotesMenu）。

对照原版 `Terraria.GameContent.UI.States.UIEmotesMenu` 与
`EmotesGroupListItem / EmoteButton`：

* 窗口宽 590（原版 `Width.Set(590f)`），面板底 + 底部「返回」按钮高 50；
* `UIList` 顶部 50、左右留 25 用来放 `UIScrollbar`，组间距 14；
* 每组标题高 30，下方原版分隔线，标题居中；
* 每行最多 14 个表情（原版 `EmotesGroupListItem` 里强制 `maxEmotesPerRow = 14`），
  格距 36；表情图标 32×26 来自官方完全解锁界面原始截图，保留气泡边框；
* 悬停金色边框 + `/EmoteName` 提示，点击后头顶弹出 360 tick 原版表情气泡。

151 个表情、7 个分组全部来自 Terraria Wiki 1.4.5.8 原版素材。
"""
from __future__ import annotations

import os
import tkinter as tk
from functools import lru_cache
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageFont

from deskpet import paths, timebase, visibility
from deskpet import fx
from deskpet.ui import emote_catalog as cat
from deskpet.ui import terraria_theme as theme
from deskpet.ui.terraria_dialogs import _clamp_center

WIN_W = 590
PANEL_H = 700
WIN_H = 760                  # 面板 700 + 返回按钮 50 + 间距 10
LIST_TOP = 50
LIST_X = 12
LIST_W = 565                 # 原版 Width(-25, 1)
LIST_H = 630
GROUP_GAP = 14
GROUP_HEAD = 30
CELL = 36
# 原版 EmoteButton 的 frame = Extra_48 单元格 34×28；悬停边框 36×30 画在 -2,-2
ICON_W, ICON_H = cat.EMOTE_CELL_W, cat.EMOTE_CELL_H
ICON_EXT_W, ICON_EXT_H = ICON_W + 4, ICON_H + 4
COLS = 14
CONTENT_TOP_PAD = 4
SB_X, SB_Y, SB_W, SB_H = 566, 50, 20, 630
BACK_X = (WIN_W - 285) // 2
BACK_Y = 704
BACK_W, BACK_H = 285, 50
# 原版 EmoteButton.UpdateFrame：20 tick 一循环，前 10 tick 第 0 帧、后 10 tick 第 1 帧
ANIM_PERIOD_TICKS = 20
ANIM_FRAME_TICKS = 10
HOVER_COLOR = (255, 231, 69)       # Main.OurFavoriteColor
NORMAL_BORDER_COLOR = (0, 0, 0)    # Color.Black


@lru_cache(maxsize=4)
def _atlas() -> Image.Image:
    """原版 Images/Extra_48.png：8 列 × 39 行，每格 34×28。"""
    path = os.path.join(paths.UI_DIR, "emotes", cat.EMOTE_ATLAS_FILENAME)
    return Image.open(path).convert("RGBA")


@lru_cache(maxsize=4)
def _border_tex() -> Image.Image:
    path = os.path.join(paths.UI_DIR, "emotes", cat.EMOTE_BORDER_FILENAME)
    return Image.open(path).convert("RGBA")


@lru_cache(maxsize=512)
def _cell(col: int, row: int) -> Image.Image:
    """取 Extra_48 第 row 行第 col 列的 34×28 单元格。"""
    cw, ch = cat.EMOTE_CELL_W, cat.EMOTE_CELL_H
    return _atlas().crop((col * cw, row * ch, (col + 1) * cw, (row + 1) * ch))


def emote_cell(eid: int, frame: int = 0) -> Image.Image:
    """原版 EmoteButton.GetFrame / EmoteBubble.Draw 的表情帧（34×28）。"""
    eid = int(eid)
    f = 1 if int(frame) else 0
    return _cell((eid % 4) * 2 + f, 1 + eid // 4)


def bubble_cell(fade: bool = False) -> Image.Image:
    """原版 Extra_48 第一行气泡底框：col 0 为淡入/淡出小气泡，col 1 为正常气泡。"""
    return _cell(0 if fade else 1, 0)


@lru_cache(maxsize=8)
def _tinted_border(color) -> Image.Image:
    """原版 EmoteBubbleBorder 是白色描边，绘制时乘以 Color.Black / OurFavoriteColor。"""
    b = _border_tex()
    out = Image.new("RGBA", b.size, (int(color[0]), int(color[1]), int(color[2]), 0))
    out.putalpha(b.getchannel("A"))
    return out


@lru_cache(maxsize=1024)
def _menu_icon_cached(eid: int, frame: int, hovered: bool) -> Image.Image:
    """原版 EmoteButton.DrawSelf 的 38×32 合成图（单元格 34×28 + 外围 2px 边框）。

    绘制顺序与原版一致：气泡底框（Extra_48 row0 col1）→ 表情帧 → EmoteBubbleBorder
    （未悬停乘黑色，悬停乘 Main.OurFavoriteColor 金色）。
    """
    out = Image.new("RGBA", (ICON_EXT_W, ICON_EXT_H), (0, 0, 0, 0))
    out.alpha_composite(bubble_cell(False), (2, 2))
    out.alpha_composite(emote_cell(eid, frame), (2, 2))
    border = _tinted_border(HOVER_COLOR if hovered else NORMAL_BORDER_COLOR)
    out.alpha_composite(border, (0, 0))
    return out


@lru_cache(maxsize=1024)
def _menu_icon(eid: int, ui: float, frame: int, hovered: bool) -> Image.Image:
    im = _menu_icon_cached(int(eid), int(frame), bool(hovered))
    s = max(1.0, float(ui or 1.0))
    if abs(s - 1.0) > 1e-6:
        im = im.resize((max(1, int(round(im.width * s))),
                        max(1, int(round(im.height * s)))), Image.NEAREST)
    return im


def _icon(eid: int, ui: float, frame: int = 0) -> Image.Image:
    """菜单内容缓存用：正常描边的 38×32 原版合成图。"""
    return _menu_icon(int(eid), round(float(ui or 1.0), 3), int(frame), False)


@lru_cache(maxsize=64)
def _font(px: int):
    for p in (r"C:\Windows\Fonts\msyh.ttc", paths.FONT_MOUSE_TEXT):
        try:
            return ImageFont.truetype(p, max(1, int(round(px))))
        except Exception:
            continue
    return ImageFont.load_default()


def content_height() -> int:
    y = CONTENT_TOP_PAD
    for _key, _title, items in cat.GROUPS:
        rows = max(1, (len(items) + COLS - 1) // COLS)
        y += GROUP_HEAD + rows * CELL + GROUP_GAP
    return y


def layout(ui: float):
    """返回 (总内容高, 表情命中矩形列表)。矩形是窗口物理像素坐标。"""
    s = max(1.0, float(ui or 1.0))
    sc = lambda v: int(round(v * s))
    y = CONTENT_TOP_PAD
    hits = []
    for _key, _title, items in cat.GROUPS:
        rows = max(1, (len(items) + COLS - 1) // COLS)
        for i, (eid, _name) in enumerate(items):
            r, c = divmod(i, COLS)
            x = LIST_X + 16 + c * CELL
            top = LIST_TOP + y + 32 + r * CELL
            hits.append((sc(x), sc(top), sc(x + ICON_W), sc(top + ICON_H), eid))
        y += GROUP_HEAD + rows * CELL + GROUP_GAP
    return sc(y), hits


def _draw_bar(dst, tex, x, y, w, h):
    """原版 UIScrollbar.DrawBar：顶帽 6、中段拉伸、底帽 6。"""
    x, y, w, h = int(x), int(y), int(w), int(h)
    if w <= 0 or h <= 0:
        return
    top = tex.crop((0, 0, tex.width, min(6, tex.height)))
    mid = tex.crop((0, min(6, tex.height - 1), tex.width,
                    min(10, tex.height)))
    bot = tex.crop((0, max(0, tex.height - 6), tex.width, tex.height))
    for piece, dy in ((top, y - 6), (mid, y), (bot, y + h)):
        if piece.height <= 0:
            continue
        if piece.width != w or piece.height != (6 if piece is not mid else h):
            ph = piece.height
            piece = piece.resize((w, ph), Image.NEAREST)
        dst.alpha_composite(piece, (x, dy))


class EmotePanel:
    """原版表情窗口状态机；Toplevel 的绑定只往这里转发。"""

    def __init__(self, pet, on_pick=None):
        self.pet = pet
        self.on_pick = on_pick
        self.ui = max(1.0, float(getattr(pet, "ui", 1.0) or 1.0))
        self.sc = lambda v: theme.sc(self.ui, v)
        self.W, self.H = self.sc(WIN_W), self.sc(WIN_H)
        self.panel_h = self.sc(PANEL_H)
        self.scroll = 0.0
        self.max_scroll = max(0.0, float(content_height() - LIST_H))
        self.hover_id = None
        self.hover_back = False
        self.mouse = (0, 0)
        self.closed = False
        self._base_photo = None
        self._content_cache = {}
        self._header_cache_key = None
        self._header_img = None
        self._icon_positions = []
        self._static_cache = {}
        self._handle_cache = {}
        self._panel_photo = None
        self._panel_item = None
        self._content_item = None
        self._content_view_key = None
        self._content_view_photo = None
        self._content_view_photos = {}
        self._hover_item = None
        self._hover_key = None
        self._hover_photo = None
        self._hover_photos = {}
        self._handle_item = None
        self._handle_photo = None
        self._handle_pos = None
        self._back_item = None
        self._back_key = None
        self._back_photos = {}
        self._drag_sb = False
        self._img_item = None
        self._back_text_items = []
        self._tip_items = []
        self._tip_shown = False
        self._tip_text = None
        self._tip_pos = (0, 0)
        self._tkfonts = {}
        self.frame = 0
        self._anim_start = timebase.now()
        self._anim_job = None
        self._build_window()
        self.redraw()
        self._schedule_anim()

    def _schedule_anim(self):
        if self.closed:
            return
        try:
            self._anim_job = self.win.after(16, self._anim_tick)
        except Exception:
            self._anim_job = None

    def _frame_at(self, now=None) -> int:
        """按原版 EmoteButton.UpdateFrame 规则取当前帧（60 tick/秒）。"""
        now = timebase.now() if now is None else float(now)
        ticks = int(max(0.0, now - self._anim_start) * 60.0)
        return 1 if (ticks % ANIM_PERIOD_TICKS) >= ANIM_FRAME_TICKS else 0

    def _anim_tick(self):
        self._anim_job = None
        if self.closed:
            return
        idx = self._frame_at()
        if idx != self.frame:
            self.frame = idx
            self.redraw()
        self._schedule_anim()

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
        canvas.bind("<Button-1>", self._on_press)
        canvas.bind("<B1-Motion>", self._on_drag)
        canvas.bind("<ButtonRelease-1>", self._on_release)
        canvas.bind("<MouseWheel>", self._on_wheel)
        self.win = win
        self.canvas = canvas
        # 兼容测试与调试的字段
        win._emote_panel = self
        win._emote_state = self
        win._emote_texts = [t for _k, t, _items in cat.GROUPS] + ["返回"]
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

    # ---------------- geometry / hit ---------------- #
    def _scroll_offset_px(self):
        return int(round(self.scroll * self.ui))

    def _hit_emote(self, x, y):
        _h, hits = layout(self.ui)
        sy = self._scroll_offset_px()
        for x0, y0, x1, y1, eid in hits:
            if x0 <= x < x1 and y0 - sy <= y < y1 - sy:
                if self.sc(LIST_TOP) <= y < self.sc(LIST_TOP + LIST_H):
                    return eid
        return None

    def _back_rect(self):
        return (self.sc(BACK_X), self.sc(BACK_Y),
                self.sc(BACK_X + BACK_W), self.sc(BACK_Y + BACK_H))

    def _sb_rect(self):
        return (self.sc(SB_X), self.sc(SB_Y),
                self.sc(SB_X + SB_W), self.sc(SB_Y + SB_H))

    def _handle_rect(self):
        sx, sy, sw, sh = self._sb_rect()
        hh = max(self.sc(14), int(sh * 0.10))
        # 原版 UIScrollbar: 手柄高度固定 view 比例（100/1000）
        denom = max(1.0, self.max_scroll)
        hy = sy + int((sh - hh) * max(0.0, min(1.0, self.scroll / denom)))
        return (sx, hy, sx + sw, hy + hh)

    # ---------------- events ---------------- #
    def _on_motion(self, e):
        self.mouse = (e.x, e.y)
        eid = self._hit_emote(e.x, e.y)
        bx0, by0, bx1, by1 = self._back_rect()
        over_back = bx0 <= e.x < bx1 and by0 <= e.y < by1
        if eid != self.hover_id or over_back != self.hover_back:
            self.hover_id = eid
            self.hover_back = over_back
            self.redraw()
        else:
            # 悬停对象没变时只需移动提示文字，不重建整张面板图
            self._sync_tooltip()

    def _on_leave(self, _e):
        if self.hover_id is not None or self.hover_back:
            self.hover_id = None
            self.hover_back = False
            self.redraw()

    def _on_wheel(self, e):
        delta = -1 if getattr(e, "delta", 0) > 0 else 1
        self.scroll_by(delta * 42.0)
        return "break"

    def scroll_by(self, dy):
        old = self.scroll
        self.scroll = max(0.0, min(self.max_scroll, self.scroll + float(dy)))
        if self.scroll != old:
            self.redraw()

    def _set_scroll_from_y(self, y, drag_offset=None):
        _sx, sy, _sw, sh = self._sb_rect()
        hx0, hy0, _hx1, hy1 = self._handle_rect()
        hh = hy1 - hy0
        if drag_offset is None:
            drag_offset = hh / 2.0
        track = max(1.0, float(sh - hh))
        ratio = (float(y) - drag_offset - sy) / track
        self.scroll = max(0.0, min(self.max_scroll, ratio * self.max_scroll))
        self.redraw()

    def _on_press(self, e):
        bx0, by0, bx1, by1 = self._back_rect()
        if bx0 <= e.x < bx1 and by0 <= e.y < by1:
            self.close()
            return
        eid = self._hit_emote(e.x, e.y)
        if eid is not None:
            self.choose(eid)
            return
        sx0, sy0, sx1, sy1 = self._sb_rect()
        if sx0 <= e.x < sx1 and sy0 <= e.y < sy1:
            hx0, hy0, _hx1, hy1 = self._handle_rect()
            off = (e.y - hy0) if hy0 <= e.y < hy1 else None
            self._drag_sb = True
            self._sync_tooltip()
            self._set_scroll_from_y(e.y, off)

    def _on_click(self, e):
        """兼容测试/外部直接调用；与 <Button-1> 的 _on_press 等价。"""
        return self._on_press(e)

    def _on_drag(self, e):
        if self._drag_sb:
            self._set_scroll_from_y(e.y, (self._handle_rect()[3] -
                                          self._handle_rect()[1]) / 2.0)

    def _on_release(self, _e):
        self._drag_sb = False
        self._sync_tooltip()

    def choose(self, eid: int):
        """选中一个表情：调回调（默认在桌宠头顶弹气泡）并关闭窗口。"""
        eid = int(eid)
        if eid not in cat.EMOTE_BY_ID:
            return
        if self.on_pick is not None:
            try:
                self.on_pick(eid)
            except Exception:
                pass
        else:
            fx.emote_bubble(self.pet, eid)
        self.close()

    def close(self, _event=None):
        if self.closed:
            return
        self.closed = True
        if self._anim_job is not None:
            try:
                self.win.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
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

    # ---------------- redraw ---------------- #
    def _ensure_headers(self):
        """标题 + 分隔线 + 图标绘制坐标只和 ui/分组有关，两帧共用一张静态底。"""
        s = round(float(self.ui), 3)
        if self._header_cache_key == s and self._header_img is not None:
            return self._header_img, self._icon_positions
        sc = self.sc
        cw = sc(LIST_W)
        ch = sc(content_height() + 8)
        img = Image.new("RGBA", (max(1, cw), max(1, ch)), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        fnt = _font(sc(16))
        y = sc(CONTENT_TOP_PAD)
        pad = sc(2)   # 悬停/正常描边向单元格四周各外扩 2px（原版 -Vector2.One*2）
        positions = []
        for _key, title, items in cat.GROUPS:
            rows = max(1, (len(items) + COLS - 1) // COLS)
            # 标题居中 + 四向阴影（原版 UIText）
            tw = d.textlength(title, font=fnt)
            tx = (cw - tw) // 2
            ty = y + sc(4)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                d.text((tx + dx, ty + dy), title, font=fnt,
                       fill=(0, 0, 0, 230))
            d.text((tx, ty), title, font=fnt, fill=(244, 244, 244, 255))
            # 原版 UIHorizontalSeparator
            sep = theme.make_separator(max(1, cw - sc(20)), s=self.ui)
            img.alpha_composite(sep, (sc(10), y + sc(27)))
            for i, (eid, _name) in enumerate(items):
                r, c = divmod(i, COLS)
                x = sc(16 + c * CELL) - pad
                iy = y + sc(32 + r * CELL) - pad
                positions.append((eid, x, iy))
            y += sc(GROUP_HEAD + rows * CELL + GROUP_GAP)
        self._header_cache_key = s
        self._header_img = img
        self._icon_positions = positions
        return img, positions

    def _content(self):
        """缓存滚动内容图（物理像素，宽度 = LIST_W - 左右边距），按帧缓存。"""
        s = round(float(self.ui), 3)
        key = (int(self.frame), s)
        got = self._content_cache.get(key)
        if got is not None:
            return got
        hdr, positions = self._ensure_headers()
        img = hdr.copy()
        for eid, x, y in positions:
            img.alpha_composite(_icon(eid, self.ui, self.frame), (x, y))
        if len(self._content_cache) > 4:
            self._content_cache.clear()
        self._content_cache[key] = img
        return img

    def _static_base(self):
        """面板 + 滚动条轨道静态底：只在 ui 变化时重建。"""
        key = round(float(self.ui), 3)
        got = self._static_cache.get(key)
        if got is not None:
            return got
        s = self.ui
        sc = self.sc
        img = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        panel = theme.make_panel(self.W, self.panel_h,
                                 bg_rgb=(33, 43, 79), bg_alpha=204,
                                 border=True, border_rgb=theme.BORDER_RGB, s=s)
        img.alpha_composite(panel, (0, 0))
        _draw_bar(img, theme.scaled_texture("scrollbar.png", s),
                  sc(SB_X), sc(SB_Y), sc(SB_W), sc(SB_H))
        if len(self._static_cache) > 4:
            self._static_cache.clear()
        self._static_cache[key] = img
        return img

    def _handle_image(self):
        s = self.ui
        sc = self.sc
        key = round(float(s), 3)
        got = self._handle_cache.get(key)
        if got is not None:
            return got
        hx0, hy0, hx1, hy1 = self._handle_rect()
        w = max(1, hx1 - hx0)
        h = max(1, hy1 - hy0)
        img = Image.new("RGBA", (w, h + 12), (0, 0, 0, 0))
        # _draw_bar 会把上下帽画在 y-6 / y+h；平移到局部坐标 (0,6)
        _draw_bar(img, theme.scaled_texture("scrollbarinner.png", s),
                  0, 6, w, h)
        self._handle_cache[key] = img
        return img

    # ---------------- canvas 持久图元 ---------------- #
    _OUTLINE_OFFS = ((-1, 0), (1, 0), (0, -1), (0, 1),
                     (-1, -1), (1, -1), (-1, 1), (1, 1))

    def _create_outline(self, x, y, text, font, fill="#ffffff",
                        anchor="center", thickness=1, tag=None, visible=True):
        """创建 8 向黑描边 + 主体文字；同一组共享一个 canvas tag，方便整组 updating。"""
        c = self.canvas
        t = max(1, int(thickness))
        tags = (tag,) if tag else ()
        items = []
        for dx, dy in self._OUTLINE_OFFS:
            items.append(c.create_text(x + dx * t, y + dy * t, text=text,
                                       font=font, fill="#000000", anchor=anchor,
                                       tags=tags))
        items.append(c.create_text(x, y, text=text, font=font, fill=fill,
                                   anchor=anchor, tags=tags))
        if not visible:
            if tag:
                c.itemconfigure(tag, state="hidden")
            else:
                for i in items:
                    c.itemconfigure(i, state="hidden")
        return items

    def _ensure_canvas_items(self):
        if self._img_item is not None:
            return
        from PIL import ImageTk
        c = self.canvas
        sc = self.sc
        # 面板 + 轨道：静态一张，整窗只创建一次
        self._panel_rgb = theme.flatten_rgb(self._static_base())
        self._panel_photo = ImageTk.PhotoImage(self._panel_rgb,
                                               master=self.win)
        self._img_item = c.create_image(0, 0, anchor="nw",
                                        image=self._panel_photo)
        self._panel_item = self._img_item
        # 列表视口：滚动/换帧时只更新这一块（约 566×630，不再是 590×760 整窗）
        self._content_item = c.create_image(sc(LIST_X), sc(LIST_TOP),
                                            anchor="nw", state="hidden")
        self._hover_item = c.create_image(0, 0, anchor="nw", state="hidden")
        self._handle_photo = ImageTk.PhotoImage(self._handle_image(),
                                                master=self.win)
        self._handle_item = c.create_image(0, 0, anchor="nw",
                                           image=self._handle_photo)
        self._back_item = c.create_image(sc(BACK_X), sc(BACK_Y), anchor="nw")
        bfont = tkfont.Font(root=self.win, family=theme.FONT_FAMILY,
                            size=-sc(18), weight="normal")
        tf = tkfont.Font(root=self.win, family=theme.FONT_FAMILY,
                         size=-sc(15), weight="normal")
        self._back_text_items = self._create_outline(
            self.W // 2, sc(BACK_Y + BACK_H // 2), "返回", bfont,
            fill="#ffffff", anchor="center", thickness=max(1, sc(1)))
        self._tip_items = self._create_outline(
            0, 0, "", tf, fill="#ffffff", anchor="w",
            thickness=max(1, sc(1)), tag="emote_tip", visible=False)
        self._tip_shown = False
        self._tip_text = None
        self._tip_pos = (0, 0)

    def _sync_tooltip(self):
        if self._img_item is None:
            return
        c = self.canvas
        sc = self.sc
        want = self.hover_id is not None and not self._drag_sb
        if not want:
            if self._tip_shown:
                c.itemconfigure("emote_tip", state="hidden")
                self._tip_shown = False
                self._tip_text = None
            return
        label = "/" + cat.emote_label(self.hover_id)
        if label != self._tip_text:
            c.itemconfigure("emote_tip", text=label)
            self._tip_text = label
        if not self._tip_shown:
            c.itemconfigure("emote_tip", state="normal")
            self._tip_shown = True
        x = self.mouse[0] + sc(12)
        y = self.mouse[1] + sc(14)
        dx, dy = x - self._tip_pos[0], y - self._tip_pos[1]
        if dx or dy:
            c.move("emote_tip", dx, dy)
            self._tip_pos = (x, y)

    def redraw(self):
        if self.closed:
            return
        from PIL import ImageTk
        self._ensure_canvas_items()
        c = self.canvas
        sc = self.sc
        ui_key = round(float(self.ui), 3)
        off = self._scroll_offset_px()

        # 1) 列表视口（只有帧/滚动位置变化时才重建小图）
        #    先压平到面板底再转 RGB 送 Tk：RGBA(变化 alpha) 的 PhotoImage 约 220ms，
        #    RGB 约 5ms，且视觉与直接叠在面板上完全一致。
        ck = (self.frame, off, ui_key)
        if ck != self._content_view_key:
            ph = self._content_view_photos.get(ck)
            if ph is None:
                content = self._content()
                top_clip = max(0, off)
                crop = content.crop((0, top_clip, content.width,
                                     min(content.height, top_clip + sc(LIST_H))))
                if crop.height > 0:
                    lx, ly = sc(LIST_X), sc(LIST_TOP)
                    base_rgb = self._panel_rgb.crop(
                        (lx, ly, lx + crop.width, ly + crop.height))
                    rgb = theme.over_rgb(base_rgb, crop)
                    if len(self._content_view_photos) >= 16:
                        self._content_view_photos.clear()
                    ph = ImageTk.PhotoImage(rgb, master=self.win)
                    self._content_view_photos[ck] = ph
            if ph is not None:
                self._content_view_photo = ph
                c.itemconfigure(self._content_item, image=ph, state="normal")
                c.coords(self._content_item, sc(LIST_X), sc(LIST_TOP))
            else:
                self._content_view_photo = None
                c.itemconfigure(self._content_item, state="hidden")
            self._content_view_key = ck

        # 2) 悬停金色边框：只有 hover 项/帧/滚动变化才换小图
        hv_key = None
        hov_pos = None
        if self.hover_id is not None:
            _h, hits = layout(self.ui)
            for x0, y0, x1, y1, eid in hits:
                if eid == self.hover_id:
                    vy0, vy1 = y0 - off, y1 - off
                    if vy0 >= sc(LIST_TOP) and vy1 <= sc(LIST_TOP + LIST_H):
                        hv_key = (eid, self.frame, ui_key)
                        hov_pos = (x0 - sc(2), vy0 - sc(2))
                    break
        if hv_key is None:
            if self._hover_key is not None:
                c.itemconfigure(self._hover_item, state="hidden")
                self._hover_key = None
                self._hover_photo = None
        else:
            if hv_key != self._hover_key or self._hover_photo is None:
                ph = self._hover_photos.get(hv_key)
                if ph is None:
                    im = _menu_icon(hv_key[0], ui_key, hv_key[1], True)
                    ph = ImageTk.PhotoImage(im, master=self.win)
                    if len(self._hover_photos) >= 24:
                        self._hover_photos.clear()
                    self._hover_photos[hv_key] = ph
                self._hover_photo = ph
                self._hover_key = hv_key
                c.itemconfigure(self._hover_item, image=ph, state="normal")
            c.coords(self._hover_item, hov_pos[0], hov_pos[1])

        # 3) 滚动条手柄只挪位置（图不变）
        hx0, hy0, _hx1, _hy1 = self._handle_rect()
        hpos = (hx0, hy0 - 6)
        if hpos != self._handle_pos:
            c.coords(self._handle_item, hpos[0], hpos[1])
            self._handle_pos = hpos

        # 4) 返回按钮悬停态（小图缓存两张）
        bk = bool(self.hover_back)
        if bk != self._back_key:
            ph = self._back_photos.get(bk)
            if ph is None:
                bimg = theme.button_bg(sc(BACK_W), sc(BACK_H), bk, self.ui)
                ph = ImageTk.PhotoImage(bimg, master=self.win)
                self._back_photos[bk] = ph
            self._back_photo = ph
            c.itemconfigure(self._back_item, image=ph)
            self._back_key = bk

        self._base_photo = self._panel_photo
        self._sync_tooltip()


def show_emotes(pet, on_pick=None):
    """打开原版表情菜单；返回 EmotePanel（带 .win/.choose/.scroll_by/.close）。"""
    return EmotePanel(pet, on_pick=on_pick)