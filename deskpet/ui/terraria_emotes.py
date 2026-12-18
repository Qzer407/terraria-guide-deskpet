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


def _tinted_border(color) -> Image.Image:
    """原版 EmoteBubbleBorder 是白色描边，绘制时乘以 Color.Black / OurFavoriteColor。"""
    b = _border_tex()
    out = Image.new("RGBA", b.size, (int(color[0]), int(color[1]), int(color[2]), 0))
    out.putalpha(b.getchannel("A"))
    return out


@lru_cache(maxsize=32)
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


@lru_cache(maxsize=256)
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
        self._content_cache = None
        self._content_frame = None
        self._drag_sb = False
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
    def _content(self):
        """缓存滚动内容图（物理像素，宽度 = LIST_W - 左右边距）。"""
        if self._content_cache is not None and self._content_frame == self.frame:
            return self._content_cache
        s = self.ui
        sc = self.sc
        cw = sc(LIST_W)
        ch = sc(content_height() + 8)
        img = Image.new("RGBA", (max(1, cw), max(1, ch)), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        fnt = _font(sc(16))
        y = sc(CONTENT_TOP_PAD)
        pad = sc(2)   # 悬停/正常描边向单元格四周各外扩 2px（原版 -Vector2.One*2）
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
            sep = theme.make_separator(max(1, cw - sc(20)), s=s)
            img.alpha_composite(sep, (sc(10), y + sc(27)))
            for i, (eid, _name) in enumerate(items):
                r, c = divmod(i, COLS)
                x = sc(16 + c * CELL)
                iy = y + sc(32 + r * CELL)
                # 原版 Extra_48 表情帧 + 气泡底 + EmoteBubbleBorder（38×32，外扩 2px）
                ic = _icon(eid, self.ui, self.frame)
                img.alpha_composite(ic, (x - pad, iy - pad))
            y += sc(GROUP_HEAD + rows * CELL + GROUP_GAP)
        self._content_cache = img
        self._content_frame = self.frame
        return img

    def redraw(self):
        if self.closed:
            return
        s = self.ui
        sc = self.sc
        ui_img = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        panel = theme.make_panel(self.W, self.panel_h,
                                 bg_rgb=(33, 43, 79), bg_alpha=204,
                                 border=True, border_rgb=theme.BORDER_RGB, s=s)
        ui_img.alpha_composite(panel, (0, 0))

        # 列表内容裁剪到 LIST 区域
        content = self._content()
        off = self._scroll_offset_px()
        view_h = sc(LIST_H)
        top_clip = max(0, off)
        crop = content.crop((0, top_clip, content.width,
                             min(content.height, top_clip + view_h)))
        if crop.height > 0:
            view = Image.new("RGBA", (sc(LIST_W), view_h), (0, 0, 0, 0))
            view.alpha_composite(crop, (0, 0))
            ui_img.alpha_composite(view, (sc(LIST_X), sc(LIST_TOP)))

        # 悬停金色边框：原版 EmoteButton 把 EmoteBubbleBorder 乘 Main.OurFavoriteColor
        # 盖在「气泡底 + 表情帧」之上，位置同样外扩 2px；不画额外矩形框。
        if self.hover_id is not None:
            _h, hits = layout(s)
            for x0, y0, x1, y1, eid in hits:
                if eid == self.hover_id:
                    vy0, vy1 = y0 - off, y1 - off
                    if vy0 >= sc(LIST_TOP) and vy1 <= sc(LIST_TOP + LIST_H):
                        hov = _menu_icon(eid, round(float(s), 3), self.frame, True)
                        ui_img.alpha_composite(hov, (x0 - sc(2), vy0 - sc(2)))
                    break

        # 滚动条
        _draw_bar(ui_img, theme.scaled_texture("scrollbar.png", s),
                  sc(SB_X), sc(SB_Y), sc(SB_W), sc(SB_H))
        hx0, hy0, hx1, hy1 = self._handle_rect()
        _draw_bar(ui_img, theme.scaled_texture("scrollbarinner.png", s),
                  hx0, hy0, hx1 - hx0, hy1 - hy0)

        # 返回按钮
        bimg = theme.button_bg(sc(BACK_W), sc(BACK_H), self.hover_back, s)
        ui_img.alpha_composite(bimg, (sc(BACK_X), sc(BACK_Y)))

        self._base_photo = theme.photo(self.win, ui_img)
        c = self.canvas
        try:
            c.delete("all")
            c.create_image(0, 0, anchor="nw", image=self._base_photo)
            bfont = tkfont.Font(root=self.win, family=theme.FONT_FAMILY,
                                size=-sc(18), weight="normal")
            theme.canvas_text(c, self.W // 2, sc(BACK_Y + BACK_H // 2),
                              "返回", bfont, fill="#ffffff", anchor="center",
                              thickness=max(1, sc(1)))
            if self.hover_id is not None and not self._drag_sb:
                label = "/" + cat.emote_label(self.hover_id)
                mx, my = self.mouse
                tf = tkfont.Font(root=self.win, family=theme.FONT_FAMILY,
                                 size=-sc(15), weight="normal")
                theme.canvas_text(c, mx + sc(12), my + sc(14), label, tf,
                                  fill="#ffffff", anchor="w",
                                  thickness=max(1, sc(1)))
        except Exception:
            pass


def show_emotes(pet, on_pick=None):
    """打开原版表情菜单；返回 EmotePanel（带 .win/.choose/.scroll_by/.close）。"""
    return EmotePanel(pet, on_pick=on_pick)