# -*- coding: utf-8 -*-
"""原版「创建角色」外观面板（换发型 / 肤色 / 衣服颜色 / 衣服体型）。

布局与素材全部照《泰拉瑞亚》1.4.5.8 的 UICharacterCreation：
    * 外层 500x380+4，主面板 UIPanel 高 230、背景 (33,43,79)*0.8、黑边
      （PanelBackground/PanelBorder 九宫格，corner=12、bar=4）。
    * 面板内顶部 10 个 44x44 分类按钮（x=10+id*48、Top=4）：
      0 角色信息 / 1 衣服体型 / 2 发型 / 3 发色 / 4 眼睛 / 5 肤色 /
      6 上衣 / 7 内衬 / 8 裤子 / 9 鞋子。
    * 中间内容容器：Top=面板顶+50+6，高 = 面板高-70 = 160，PaddingTop=3。
    * 角色预览：80x80 居上，Top=面板顶-70，缩放 1.5，循环行走帧 6..19。
    * 发型页：10 列 x 44x44 按钮，步距 46/48，滚轮+右侧滚动条。
    * 颜色页：220x158 居中，内 220x104 面板装 3 条 HSL 渐变滑块
      （ScaledHslToRgb = hslToRgb(h, s, l*0.85+0.15)）；
      右下 100x32 HEX 显示，左下 Copy/Paste/Randomize 32x32 按钮。
    * 衣服页：10 个 44x80 体型按钮（i*46 + i<5?11:29）。
    * 底部两个 240x50 按钮（取消 / 保存）。
颜色/头发/体型数据在 deskpet.character；角色分层合成在 deskpet.player_rig。
"""
from __future__ import annotations

import os
import random
import tkinter as tk
from functools import lru_cache

from PIL import Image, ImageTk

import deskpet.character as character
import deskpet.paths as paths
import deskpet.player_rig as player_rig

FW, FH = 40, 56
LOGICAL_W = 500
TOP_OUTER = 28
LOGICAL_H = TOP_OUTER + 384
PANEL_Y = TOP_OUTER + 50
PANEL_H = 230
PANEL_W = 500
CONTENT_Y = PANEL_Y + 56          # 50 顶栏 + 6
CONTENT_H = 160
PREVIEW_SCALE = 1.5
PREVIEW_X = 250
PREVIEW_TOP = PANEL_Y - 70
BOTTOM_Y = TOP_OUTER + 289
BOTTOM_W = 240
BOTTOM_H = 50

CATEGORY_NAMES = [
    "角色信息", "衣服体型", "发型", "发色", "眼睛",
    "肤色", "上衣", "内衬", "裤子", "鞋子",
]

# CategoryId（和原版一致）
CAT_INFO, CAT_CLOTH, CAT_HAIR, CAT_HAIRCOLOR = 0, 1, 2, 3
CAT_EYE, CAT_SKIN, CAT_SHIRT, CAT_UNDERSHIRT, CAT_PANTS, CAT_SHOES = 4, 5, 6, 7, 8, 9
COLOR_CAT_KEY = {
    CAT_HAIRCOLOR: "hair_color",
    CAT_EYE: "eye_color",
    CAT_SKIN: "skin_color",
    CAT_SHIRT: "shirt_color",
    CAT_UNDERSHIRT: "under_shirt_color",
    CAT_PANTS: "pants_color",
    CAT_SHOES: "shoe_color",
}
CATEGORY_ICONS = {
    CAT_INFO: "charinfo.png",
    CAT_HAIR: "hairstyle_hair.png",
    CAT_HAIRCOLOR: "colorhair.png",
    CAT_EYE: "coloreye.png",
    CAT_SKIN: "colorskin.png",
    CAT_SHIRT: "colorshirt.png",
    CAT_UNDERSHIRT: "colorundershirt.png",
    CAT_PANTS: "colorpants.png",
    CAT_SHOES: "colorshoes.png",
}

_UI_DIR = getattr(paths, "PLAYER_UI_DIR", "")
_IMG_CACHE: dict = {}
_TINT_CACHE: dict = {}
_PANEL_CACHE: dict = {}


def _ui_dir() -> str:
    return _UI_DIR or getattr(paths, "PLAYER_UI_DIR", "")


def ui_tex(name: str) -> Image.Image:
    """读 creation_ui 下的原版贴图（统一转 RGBA，缺失时 1x1 透明）。"""
    got = _IMG_CACHE.get(name)
    if got is not None:
        return got
    p = os.path.join(_ui_dir(), name)
    try:
        im = Image.open(p).convert("RGBA")
    except Exception:
        im = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    _IMG_CACHE[name] = im
    return im


def tint_rgba(im: Image.Image, rgb=(255, 255, 255), alpha: int = 255) -> Image.Image:
    """XNA SpriteBatch 的 Color 乘法：RGB 和 alpha 都按 0~255 逐通道相乘。"""
    rgb = tuple(max(0, min(255, int(c))) for c in rgb[:3])
    a = max(0, min(255, int(alpha)))
    if rgb == (255, 255, 255) and a == 255:
        return im.copy()
    r, g, b, al = im.split()
    r = r.point(lambda v: v * rgb[0] // 255)
    g = g.point(lambda v: v * rgb[1] // 255)
    b = b.point(lambda v: v * rgb[2] // 255)
    if a != 255:
        al = al.point(lambda v: v * a // 255)
    return Image.merge("RGBA", (r, g, b, al))


def ui_tinted(name: str, rgb=(255, 255, 255), alpha: int = 255) -> Image.Image:
    rgb = tuple(int(c) for c in rgb[:3])
    key = (name, rgb, int(alpha))
    got = _TINT_CACHE.get(key)
    if got is not None:
        return got
    out = tint_rgba(ui_tex(name), rgb, alpha)
    if len(_TINT_CACHE) > 600:
        _TINT_CACHE.clear()
    _TINT_CACHE[key] = out
    return out


def _resize_piece(piece: Image.Image, w: int, h: int) -> Image.Image:
    if w <= 0 or h <= 0:
        return Image.new("RGBA", (max(0, w), max(0, h)), (0, 0, 0, 0))
    if piece.width == w and piece.height == h:
        return piece
    return piece.resize((max(1, int(w)), max(1, int(h))), Image.NEAREST)


def make_panel(w: int, h: int, bg_rgb=(33, 43, 79), bg_alpha: int = 204,
               border: bool = True, corner: int = 12, bar: int = 4) -> Image.Image:
    """UIPanel.DrawPanel 的原样九宫格（中心 stretch、四角 corner、边 bar）。"""
    key = (int(w), int(h), tuple(bg_rgb) if bg_rgb else None, int(bg_alpha),
           bool(border), int(corner), int(bar))
    got = _PANEL_CACHE.get(key)
    if got is not None:
        return got
    w, h = max(1, int(w)), max(1, int(h))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    c = max(1, min(corner, w // 2, h // 2))
    b = max(1, int(bar))

    def draw_tex(name, rgb, alpha):
        tex = ui_tex(name)
        tw, th = tex.size
        if tw < c + b + c or th < c + b + c:
            # 容错：贴图不够大时退化为整张缩放
            out.alpha_composite(tint_rgba(tex.resize((w, h), Image.NEAREST), rgb, alpha), (0, 0))
            return
        bx = c + b
        by = c + b
        pieces = [
            # ((sx, sy, sw, sh), (dx, dy, dw, dh))
            ((0, 0, c, c), (0, 0, c, c)),
            ((bx, 0, c, c), (w - c, 0, c, c)),
            ((0, by, c, c), (0, h - c, c, c)),
            ((bx, by, c, c), (w - c, h - c, c, c)),
            ((c, 0, b, c), (c, 0, w - 2 * c, c)),
            ((c, by, b, c), (c, h - c, w - 2 * c, c)),
            ((0, c, c, b), (0, c, c, h - 2 * c)),
            ((bx, c, c, b), (w - c, c, c, h - 2 * c)),
            ((c, c, b, b), (c, c, w - 2 * c, h - 2 * c)),
        ]
        for (sx, sy, sw, sh), (dx, dy, dw, dh) in pieces:
            if sw <= 0 or sh <= 0 or dw <= 0 or dh <= 0:
                continue
            piece = tex.crop((sx, sy, sx + sw, sy + sh))
            piece = _resize_piece(piece, dw, dh)
            piece = tint_rgba(piece, rgb, alpha)
            out.alpha_composite(piece, (dx, dy))

    if bg_rgb is not None:
        draw_tex("panelbackground.png", bg_rgb, bg_alpha)
    if border:
        draw_tex("panelborder.png", (0, 0, 0), 255)
    if len(_PANEL_CACHE) > 160:
        _PANEL_CACHE.clear()
    _PANEL_CACHE[key] = out
    return out


def make_spliced(name: str, w: int, h: int, border: int,
                 rgb=(255, 255, 255), alpha: int = 255) -> Image.Image:
    """Utils.DrawSplicedPanel：四边各切 border 像素，中间拉伸。"""
    tex = ui_tex(name)
    sw, sh = tex.size
    out = Image.new("RGBA", (max(1, int(w)), max(1, int(h))), (0, 0, 0, 0))
    w, h = out.size
    b = max(1, min(int(border), sw // 2, sh // 2, w // 2, h // 2))
    scw, sch = sw - 2 * b, sh - 2 * b
    dcw, dch = w - 2 * b, h - 2 * b
    pieces = [
        ((0, 0, b, b), (0, 0, b, b)),
        ((sw - b, 0, b, b), (w - b, 0, b, b)),
        ((0, sh - b, b, b), (0, h - b, b, b)),
        ((sw - b, sh - b, b, b), (w - b, h - b, b, b)),
        ((b, 0, scw, b), (b, 0, dcw, b)),
        ((b, sh - b, scw, b), (b, h - b, dcw, b)),
        ((0, b, b, sch), (0, b, b, dch)),
        ((sw - b, b, b, sch), (w - b, b, b, dch)),
        ((b, b, scw, sch), (b, b, dcw, dch)),
    ]
    for (sx, sy, sw2, sh2), (dx, dy, dw, dh) in pieces:
        if sw2 <= 0 or sh2 <= 0 or dw <= 0 or dh <= 0:
            continue
        piece = tex.crop((sx, sy, sx + sw2, sy + sh2))
        piece = _resize_piece(piece, dw, dh)
        piece = tint_rgba(piece, rgb, alpha)
        out.alpha_composite(piece, (dx, dy))
    return out


# --------------------------------------------------------------------------- #
# 纯逻辑（可单测）
# --------------------------------------------------------------------------- #
def parse_hex_original(text: str):
    """原版 GetHexColor：去 # 后最长 6 位十六进制，按 0xRRGGBB 解析。"""
    s = str(text or "").strip()
    if s.startswith("#"):
        s = s[1:]
    if not (1 <= len(s) <= 6):
        return None
    try:
        v = int(s, 16)
    except ValueError:
        return None
    if v < 0 or v > 0xFFFFFF:
        return None
    return ((v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF)


def get_slider_color_at(hsl, which: int, x: float):
    """对应 GetHSLSliderColorAt：which 0=Hue 1=Saturation 2=Luminance。"""
    h, s, l = hsl
    x = max(0.0, min(1.0, float(x)))
    if which == 0:
        return character.scaled_hsl_to_rgb(x, 1.0, 0.5)
    if which == 1:
        return character.scaled_hsl_to_rgb(h, x, l)
    return character.scaled_hsl_to_rgb(h, s, x)


def set_hsl_component(hsl, which: int, value: float):
    h, s, l = hsl
    value = max(0.0, min(1.0, float(value)))
    if which == 0:
        return [value, s, l]
    if which == 1:
        return [h, value, l]
    return [h, s, value]


# --------------------------------------------------------------------------- #
# 视图
# --------------------------------------------------------------------------- #
class CharacterCreatorPanel:
    def __init__(self, pet):
        self.pet = pet
        self.origin_root = pet.root
        self.scale = max(1.0, float(getattr(pet, "ui", 1.0)))
        base = getattr(pet, "character", None) or character.Character.default(
            getattr(pet, "form", "ash"))
        self.draft = base.copy().sanitize()
        self.draft.custom = True
        self.page = CAT_INFO
        self.hsl = [0.0, 0.0, 0.0]
        self.hsl_cat = CAT_HAIRCOLOR
        self.scroll_y = 0.0
        self.hover = None
        self.drag_slider = None
        self.drag_win = None
        self.anim_row = 6
        self.hair_styles = list(character.available_hair_styles())
        self._photos: dict = {}
        self._items = []
        self._closed = False
        self._after_ids = []
        self._anim_id = None

        sw = int(self.origin_root.winfo_screenwidth())
        sh = int(self.origin_root.winfo_screenheight())
        W = self.S(LOGICAL_W)
        H = self.S(LOGICAL_H)
        x = max(0, (sw - W) // 2)
        y = max(0, (sh - H) // 2 - self.S(24))
        self.win = tk.Toplevel(self.origin_root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        try:
            self.win.attributes("-topmost", True)
        except Exception:
            pass
        self.bg_key = "#010203"
        self.win.configure(bg=self.bg_key)
        try:
            self.win.attributes("-transparentcolor", self.bg_key)
        except Exception:
            pass
        self.win.geometry("%dx%d+%d+%d" % (W, H, x, y))
        self.canvas = tk.Canvas(
            self.win, width=W, height=H, bg=self.bg_key,
            highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.win.bind("<Escape>", lambda e: self.cancel())
        self.win.bind("<Return>", lambda e: self.save())
        self.win.protocol("WM_DELETE_WINDOW", self.cancel)
        self.win.deiconify()
        try:
            self.win.lift()
            self.win.focus_force()
        except Exception:
            pass
        self._select_page(CAT_INFO)
        self.redraw()
        self._schedule_anim()

    # ---------------- 缩放 / 图片缓存 ----------------
    def S(self, v: float) -> int:
        return int(round(float(v) * self.scale))

    def _photo(self, key, pil_img: Image.Image):
        ph = self._photos.get(key)
        if ph is not None:
            return ph
        im = pil_img
        if abs(self.scale - 1.0) > 1e-6:
            im = pil_img.resize(
                (max(1, self.S(pil_img.width)), max(1, self.S(pil_img.height))),
                Image.NEAREST)
        ph = ImageTk.PhotoImage(im, master=self.canvas)
        if len(self._photos) > 500:
            self._photos.clear()
        self._photos[key] = ph
        return ph

    def _blit(self, key, pil_img, x, y):
        ph = self._photo(key, pil_img)
        item = self.canvas.create_image(self.S(x), self.S(y), anchor="nw", image=ph)
        self._items.append(item)
        return item

    def _font(self, px: int, bold: bool = False):
        fam = "Microsoft YaHei UI"
        try:
            import tkinter.font as tkfont
            if fam not in tkfont.families(self.origin_root):
                fam = "Microsoft YaHei"
        except Exception:
            pass
        return (fam, -max(6, self.S(px)), "bold" if bold else "normal")

    def _text(self, x, y, s, px=14, fill="#f4f4f4", anchor="center",
              bold=False, shadow=True):
        if shadow:
            self._items.append(self.canvas.create_text(
                self.S(x) + max(1, self.S(1)), self.S(y) + max(1, self.S(1)),
                text=s, font=self._font(px, bold), fill="#101010", anchor=anchor))
        self._items.append(self.canvas.create_text(
            self.S(x), self.S(y), text=s, font=self._font(px, bold),
            fill=fill, anchor=anchor))

    # ---------------- 状态变化 ----------------
    def _select_page(self, page_id: int):
        self.page = page_id
        self.scroll_y = 0.0
        if page_id in COLOR_CAT_KEY:
            self.hsl_cat = page_id
            rgb = tuple(self.draft.colors.get(COLOR_CAT_KEY[page_id], (255, 255, 255)))
            h, s, l = character.rgb_to_scaled_hsl(rgb)
            self.hsl = [h, s, l]
        self.redraw()

    def _apply_hsl(self):
        rgb = character.scaled_hsl_to_rgb(*self.hsl)
        key = COLOR_CAT_KEY.get(self.page)
        if key:
            self.draft.colors[key] = tuple(rgb)
        self.redraw()

    def _drag_window(self, event):
        try:
            self.win.geometry("+%d+%d" % (event.x_root - self.drag_win[0],
                                         event.y_root - self.drag_win[1]))
        except Exception:
            pass

    def cancel(self):
        self.close()

    def save(self):
        if self._closed:
            return
        draft = self.draft.copy().sanitize()
        draft.custom = True
        try:
            self.pet.apply_character(draft)
        finally:
            self.close()

    def close(self):
        if self._closed:
            return
        self._closed = True
        for aid in self._after_ids:
            try:
                self.win.after_cancel(aid)
            except Exception:
                pass
        self._after_ids.clear()
        if self._anim_id is not None:
            try:
                self.win.after_cancel(self._anim_id)
            except Exception:
                pass
            self._anim_id = None
        try:
            self.win.destroy()
        except Exception:
            pass
        self._photos.clear()

    # ---------------- 几何 ----------------
    def hair_view(self):
        # 对应 MakeHairstylesMenu：容器 490x160，列表 472x154（x=5..477），padding 4
        # 可见内容区 = 列表内边距内 x=9..473、y=144..290
        return (9, 144, 464, 146)

    def hair_content_height(self) -> int:
        rows = (len(self.hair_styles) + 9) // 10
        return rows * 48

    def hair_button_rect(self, i: int):
        vx, vy, vw, vh = self.hair_view()
        x = 15 + (i % 10) * 46
        y = 145 + (i // 10) * 48
        return (x, y, 44, 44)

    def cloth_rect(self, i: int):
        x = i * 46 + (11 if i < 5 else 29)
        return (x, CONTENT_Y + 3, 44, 80)

    def category_rect(self, cid: int):
        return (10 + cid * 48, PANEL_Y + 4, 44, 44)

    def slider_rect(self, which: int):
        return (140, CONTENT_Y + 13 + 30 * which + 4, 210, 18)

    def hex_rect(self):
        return (260, CONTENT_Y + 13 + 158 - 32, 100, 32)

    def small_rect(self, i: int):
        return (140 + i * 40, CONTENT_Y + 13 + 158 - 32, 32, 32)

    def bottom_rect(self, i: int):
        return (i * 260, BOTTOM_Y, BOTTOM_W, BOTTOM_H)

    # ---------------- 点击命中 ----------------
    def _hit(self, mx: float, my: float):
        # 底部按钮
        for i, name in enumerate(("cancel", "save")):
            x, y, w, h = self.bottom_rect(i)
            if x <= mx < x + w and y <= my < y + h:
                return ("bottom", name)
        # 分类按钮
        for cid in range(10):
            x, y, w, h = self.category_rect(cid)
            if x <= mx < x + w and y <= my < y + h:
                return ("cat", cid)
        if self.page == CAT_CLOTH:
            for i in range(len(character.CLOTH_STYLES)):
                x, y, w, h = self.cloth_rect(i)
                if x <= mx < x + w and y <= my < y + h:
                    return ("cloth", i)
        elif self.page == CAT_HAIR:
            vx, vy, vw, vh = self.hair_view()
            if vx <= mx < vx + vw and vy <= my < vy + vh:
                for i in range(len(self.hair_styles)):
                    x, y, w, h = self.hair_button_rect(i)
                    y -= int(self.scroll_y)
                    if y + h <= vy or y >= vy + vh:
                        continue
                    if x <= mx < x + w and y <= my < y + h:
                        return ("hair", i)
                return ("hairpad", None)
        elif self.page in COLOR_CAT_KEY:
            for which in range(3):
                x, y, w, h = self.slider_rect(which)
                if x - 4 <= mx < x + w + 4 and y - 5 <= my < y + h + 5:
                    return ("slider", which)
            for i, name in enumerate(("copy", "paste", "random")):
                x, y, w, h = self.small_rect(i)
                if x <= mx < x + w and y <= my < y + h:
                    return ("small", name)
        return None

    # ---------------- 事件 ----------------
    def _mouse(self, event):
        return (event.x / self.scale, event.y / self.scale)

    def _on_motion(self, event):
        if self._closed:
            return
        mx, my = self._mouse(event)
        if self.drag_slider is not None:
            self._drag_slider_to(mx)
            return
        if self.drag_win is not None:
            self._drag_window(event)
            return
        hit = self._hit(mx, my)
        if hit != self.hover:
            self.hover = hit
            self.redraw()

    def _on_click(self, event):
        if self._closed:
            return
        mx, my = self._mouse(event)
        hit = self._hit(mx, my)
        if hit is None:
            # 没点到控件：允许拖动整个面板窗口
            self.drag_win = (event.x, event.y)
            self._drag_window(event)
            return
        kind, val = hit
        if kind == "cat":
            self._select_page(val)
        elif kind == "bottom":
            if val == "save":
                self.save()
            else:
                self.cancel()
        elif kind == "hair":
            self.draft.hair = int(self.hair_styles[val])
            self.redraw()
        elif kind == "cloth":
            self.draft.skin_variant = int(character.CLOTH_STYLES[val])
            self.redraw()
        elif kind == "slider":
            self.drag_slider = val
            self._drag_slider_to(mx)
        elif kind == "small":
            if val == "copy":
                try:
                    self.win.clipboard_clear()
                    self.win.clipboard_append(self._hex_text())
                except Exception:
                    pass
            elif val == "paste":
                try:
                    txt = self.win.clipboard_get()
                except Exception:
                    txt = ""
                rgb = parse_hex_original(txt)
                if rgb is not None:
                    self.hsl = list(character.rgb_to_scaled_hsl(rgb))
                    self._apply_hsl()
            elif val == "random":
                self.hsl = [random.random(), random.random(), random.random()]
                self._apply_hsl()
        elif kind == "hairpad":
            pass

    def _drag_slider_to(self, mx: float):
        which = self.drag_slider
        if which is None:
            return
        x, y, w, h = self.slider_rect(which)
        self.hsl = set_hsl_component(self.hsl, which, (mx - x) / float(w))
        self._apply_hsl()

    def _on_drag(self, event):
        if self._closed:
            return
        if self.drag_slider is not None:
            mx, _ = self._mouse(event)
            self._drag_slider_to(mx)
        elif self.drag_win is not None:
            self._drag_window(event)

    def _on_release(self, event):
        self.drag_slider = None
        self.drag_win = None

    def _on_wheel(self, event):
        if self._closed or self.page != CAT_HAIR:
            return
        delta = -1 if getattr(event, "delta", 0) > 0 else 1
        max_scroll = max(0, self.hair_content_height() - self.hair_view()[3])
        self.scroll_y = max(0.0, min(float(max_scroll), self.scroll_y + delta * 48))
        self.redraw()

    # ---------------- 预览动画 ----------------
    def _schedule_anim(self):
        if self._closed:
            return
        try:
            self._anim_id = self.win.after(90, self._tick_anim)
        except Exception:
            self._anim_id = None

    def _tick_anim(self):
        self._anim_id = None
        if self._closed:
            return
        self.anim_row = 6 + ((self.anim_row - 6 + 1) % 14)
        self._update_preview()
        self._schedule_anim()

    def _preview_image(self):
        # 原版 UICharacter 预览：UICharacter 按 6..19 循环行走帧，scale=1.5
        frame = player_rig.preview_row(self.draft, self.anim_row)
        if frame is None:
            return None
        w = int(round(FW * PREVIEW_SCALE))
        h = int(round(FH * PREVIEW_SCALE))
        return frame.resize((w, h), Image.NEAREST)

    def _preview_key(self):
        ap = self.draft
        return ("preview", self.anim_row, ap.hair, ap.skin_variant,
                tuple(ap.colors[k] for k in character.COLOR_KEYS))

    def _update_preview(self):
        if self._closed or not hasattr(self, "_preview_item"):
            return
        try:
            im = self._preview_image()
            if im is None:
                return
            ph = self._photo(self._preview_key(), im)
            self.canvas.itemconfigure(self._preview_item, image=ph)
        except Exception:
            pass

    # ---------------- 绘制 ----------------
    def _hex_text(self) -> str:
        key = COLOR_CAT_KEY.get(self.page, "hair_color")
        return character.rgb_hex(self.draft.colors.get(key, (255, 255, 255)))

    def _cat_color(self, cid: int):
        if cid == CAT_HAIR or cid == CAT_HAIRCOLOR:
            return tuple(self.draft.colors["hair_color"])
        key = COLOR_CAT_KEY.get(cid)
        if key:
            return tuple(self.draft.colors[key])
        return (255, 255, 255)

    def _category_icon(self, cid: int) -> Image.Image:
        if cid == CAT_CLOTH:
            # 原版：colorcharacter 7 帧叠色小图标（发/眼/肤/上衣/内衬/裤/鞋）
            im = ui_tex("colorcharacter.png")
            fw = im.width
            fh = im.height // 7
            out = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
            keys = ("hair_color", "eye_color", "skin_color", "shirt_color",
                    "under_shirt_color", "pants_color", "shoe_color")
            for i, k in enumerate(keys):
                frame = im.crop((0, i * fh, fw, (i + 1) * fh))
                out.alpha_composite(tint_rgba(frame, self.draft.colors[k]))
            return out
        name = CATEGORY_ICONS.get(cid)
        if not name:
            return Image.new("RGBA", (30, 30), (0, 0, 0, 0))
        base = tint_rgba(ui_tex(name), self._cat_color(cid))
        if cid == CAT_HAIR:
            mid = ui_tinted("hairstyle_arrow.png", (255, 255, 255), 255)
            out = Image.new("RGBA", base.size, (0, 0, 0, 0))
            out.alpha_composite(base, (0, 0))
            out.alpha_composite(mid, ((base.width - mid.width) // 2,
                                      (base.height - mid.height) // 2))
            return out
        if cid == CAT_EYE:
            mid = ui_tinted("coloreyeback.png", (255, 255, 255), 255)
            out = Image.new("RGBA", base.size, (0, 0, 0, 0))
            out.alpha_composite(mid, (0, 0))
            out.alpha_composite(base, (0, 0))
            return out
        return base

    def redraw(self):
        if self._closed:
            return
        self.canvas.delete("all")
        self._items = []
        # 1) 主面板（含九宫格底色 + 黑边）
        panel = make_panel(PANEL_W, PANEL_H)
        self._blit(("panel", PANEL_W, PANEL_H), panel, 0, PANEL_Y)

        # 2) 角色预览先画（原版预览在 uIPanel 里先 Append，位于顶栏/内容之下）
        pv = self._preview_image()
        if pv is not None:
            x = PREVIEW_X - pv.width // 2
            self._preview_item = self._blit(self._preview_key(), pv, x, PREVIEW_TOP)
        else:
            self._preview_item = self.canvas.create_rectangle(0, 0, 0, 0)

        # 3) 中间内容
        if self.page == CAT_INFO:
            self._draw_info_page()
        elif self.page == CAT_CLOTH:
            self._draw_cloth_page()
        elif self.page == CAT_HAIR:
            self._draw_hair_page()
        elif self.page in COLOR_CAT_KEY:
            self._draw_color_page()
        else:
            self._draw_info_page()

        # 4) 顶部 10 个分类按钮
        self._draw_categories()

        # 5) 底部 取消 / 保存
        self._draw_bottom_buttons()

        # 6) 底部提示
        self._text(250, TOP_OUTER + 374,
                   "Esc 取消  ·  Enter 保存  ·  发型页滚轮翻页",
                   px=12, fill="#b9c3dc")

    def _draw_categories(self):
        for cid in range(10):
            x, y, w, h = self.category_rect(cid)
            hovered = self.hover == ("cat", cid)
            selected = self.page == cid
            alpha = 255 if hovered else 102    # 原版 visibilityActive=1 / Inactive=0.4
            self._blit(("catbg", cid, alpha), ui_tinted("categorypanel.png", (255, 255, 255), alpha), x, y)
            if selected:
                hl = ui_tinted("categorypanelhighlight.png", (255, 255, 255), 255)
                self._blit(("cathl", cid), hl,
                           x + (w - hl.width) // 2, y + (h - hl.height) // 2)
            if hovered:
                bd = ui_tinted("categorypanelborder.png", (255, 255, 255), 255)
                self._blit(("catbd", cid), bd,
                           x + (w - bd.width) // 2, y + (h - bd.height) // 2)
            icon = self._category_icon(cid)
            ikey = ("caticon", cid, self._cat_color(cid), self.draft.hair,
                    self.draft.skin_variant,
                    tuple(self.draft.colors[k] for k in character.COLOR_KEYS))
            self._blit(ikey, icon,
                       x + (w - icon.width) // 2, y + (h - icon.height) // 2)

    def _draw_bottom_buttons(self):
        for i, (label, name) in enumerate((("取消", "cancel"), ("保存", "save"))):
            x, y, w, h = self.bottom_rect(i)
            hovered = self.hover == ("bottom", name)
            bg = (89, 116, 205) if hovered else (63, 82, 151)
            img = make_panel(w, h, bg_rgb=bg, bg_alpha=204, border=True,
                             corner=12, bar=4)
            self._blit(("bottom", i, hovered), img, x, y)
            self._text(x + w / 2.0, y + h / 2.0, label, px=21,
                       fill="#ffffff" if hovered else "#f0f0f0", bold=True)

    def _draw_info_page(self):
        x0, y0, w, h = 24, CONTENT_Y + 8, 452, 146
        img = make_panel(w, h, bg_rgb=(40, 52, 94), bg_alpha=220, border=True)
        self._blit(("info_panel",), img, x0, y0)
        ap = self.draft
        self._text(x0 + 16, y0 + 20, "角色外观", px=17, anchor="w", bold=True)
        hair_label = "光头（无发型）" if ap.hair <= 0 else "发型 #%d" % ap.hair
        try:
            variant_idx = list(character.CLOTH_STYLES).index(ap.skin_variant) + 1
        except ValueError:
            variant_idx = 1
        self._text(x0 + 16, y0 + 46,
                   "%s  ·  衣服体型第 %d 套（共 %d 套）" % (
                       hair_label, variant_idx, len(character.CLOTH_STYLES)),
                   px=13, anchor="w", fill="#d7def2")
        self._text(x0 + 16, y0 + 70, "点上方图标修改：体型 / 发型 / 七个部位颜色。",
                   px=12, anchor="w", fill="#aeb9d8")
        sw_x = x0 + 16
        for k in character.COLOR_KEYS:
            rgb = tuple(ap.colors[k])
            box = Image.new("RGBA", (34, 24), rgb + (255,))
            frame = make_panel(34, 24, bg_rgb=(255, 255, 255), bg_alpha=0,
                               border=True, corner=4, bar=1)
            out = Image.new("RGBA", (34, 24), (0, 0, 0, 0))
            out.alpha_composite(box, (0, 0))
            out.alpha_composite(tint_rgba(frame, (0, 0, 0), 160), (0, 0))
            self._blit(("info_sw", k, rgb), out, sw_x, y0 + 92)
            self._text(sw_x + 17, y0 + 130, character.COLOR_LABELS[k],
                       px=11, fill="#c9d1e8")
            sw_x += 60

    def _cloth_preview(self, variant: int) -> Image.Image | None:
        ch = self.draft.copy()
        ch.skin_variant = int(variant)
        ch.custom = True
        return player_rig.compose_custom_frame(ch, body_row=6)

    def _draw_cloth_page(self):
        for i, variant in enumerate(character.CLOTH_STYLES):
            x, y, w, h = self.cloth_rect(i)
            hovered = self.hover == ("cloth", i)
            selected = self.draft.skin_variant == variant
            base = make_spliced("categorypanel.png", w, h, 10, (255, 255, 255), 128)
            self._blit(("clothbg", i), base, x, y)
            if selected:
                hl = make_spliced("categorypanelhighlight.png", w - 6, h - 6, 10,
                                  (255, 255, 255), 255)
                self._blit(("clothhl", i), hl, x + 3, y + 3)
            if hovered:
                bd = make_spliced("categorypanelborder.png", w, h, 10,
                                  (255, 255, 255), 255)
                self._blit(("clothbd", i), bd, x, y)
            fr = self._cloth_preview(variant)
            if fr is not None:
                key = ("clothchar", variant, self.draft.hair,
                       self.draft.male,
                       tuple(self.draft.colors[k] for k in character.COLOR_KEYS))
                self._blit(key, fr, x + (w - FW) // 2, y + (h - FH) // 2)

    def _head_icon(self, style: int) -> Image.Image:
        """发型按钮里的头：原版 DrawPlayerHead 画该发型 + 当前脸/发色。

        用真实的玩家头部层 0/1/2（strip row6）叠加 Player_Hair_style 第 0 帧。
        """
        ap = self.draft
        row = 6
        out = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
        v = int(ap.skin_variant)
        c = ap.colors
        out.alpha_composite(player_rig._strip_t(0, row, tuple(c["skin_color"]), v))
        out.alpha_composite(player_rig._strip_t(1, row, (255, 255, 255), v))
        out.alpha_composite(player_rig._strip_t(2, row, tuple(c["eye_color"]), v))
        if style > 0:
            hf = player_rig._hair_frame(style, 0)
            if hf is not None:
                dx, dy = 0, 0
                if style == 163:
                    dy = -2
                elif style == 164:
                    dx = -2
                out.alpha_composite(tint_rgba(hf, tuple(c["hair_color"])), (dx, dy))
        return out

    def _render_hair_viewport(self) -> Image.Image:
        vx, vy, vw, vh = self.hair_view()
        layer = Image.new("RGBA", (vw, vh), (0, 0, 0, 0))
        scroll = int(round(self.scroll_y))
        for i, style in enumerate(self.hair_styles):
            bx, by, bw, bh = self.hair_button_rect(i)
            by -= scroll
            if by + bh <= vy or by >= vy + vh:
                continue
            button = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
            hovered = self.hover == ("hair", i)
            selected = int(self.draft.hair) == int(style)
            alpha = 255 if hovered else 102
            button.alpha_composite(ui_tinted("categorypanel.png", (255, 255, 255), alpha))
            if selected:
                hl = ui_tinted("categorypanelhighlight.png", (255, 255, 255), 255)
                button.alpha_composite(hl, ((bw - hl.width) // 2, (bh - hl.height) // 2))
            if hovered:
                bd = ui_tinted("categorypanelborder.png", (255, 255, 255), 255)
                button.alpha_composite(bd, ((bw - bd.width) // 2, (bh - bd.height) // 2))
            head = self._head_icon(style)
            # 原版 DrawPlayerHead 在按钮中心 + (-5,-5)；这里把头像素缩放贴合 40x38 区域
            hb = head.getbbox()
            if hb:
                crop = head.crop(hb)
                # 等比缩放至最多 38x38 居中
                k = min(38.0 / crop.width, 38.0 / crop.height, 1.25)
                tw = max(1, int(round(crop.width * k)))
                th = max(1, int(round(crop.height * k)))
                crop = crop.resize((tw, th), Image.NEAREST)
                button.alpha_composite(crop, ((bw - tw) // 2, (bh - th) // 2))
            layer.alpha_composite(button, (bx - vx, by - vy))
        return layer

    def _scrollbar_image(self) -> Image.Image:
        track_w = 14
        track_h = 130
        track = Image.new("RGBA", (track_w, track_h), (0, 0, 0, 0))
        track.alpha_composite(make_panel(track_w, track_h, bg_rgb=(25, 33, 66),
                                         bg_alpha=190, border=True, corner=5, bar=2))
        vh = self.hair_view()[3]
        total = self.hair_content_height()
        if total > vh:
            thumb_h = max(24, int(round(track_h * vh / float(total))))
            max_scroll = max(1, total - vh)
            ty = int(round((track_h - thumb_h) * (self.scroll_y / float(max_scroll))))
            thumb = make_panel(track_w - 4, thumb_h, bg_rgb=(120, 148, 220),
                               bg_alpha=235, border=True, corner=4, bar=2)
            track.alpha_composite(thumb, (2, ty))
        return track

    def _draw_hair_page(self):
        vx, vy, vw, vh = self.hair_view()
        layer = self._render_hair_viewport()
        key = ("hairview", self.draft.hair, self.draft.skin_variant,
               self.draft.male,
               tuple(self.draft.colors[k] for k in character.COLOR_KEYS),
               int(round(self.scroll_y)), self.hover)
        self._blit(key, layer, vx, vy)
        # 右侧滚动条：原版在容器 HAlign=1、Top=10、高=容器-30 → x≈476, y=150, h=130
        sb = self._scrollbar_image()
        self._blit(("hairscroll", int(round(self.scroll_y))), sb, 478, 150)

    def _slider_bar(self, which: int) -> Image.Image:
        x, y, w, h = self.slider_rect(which)
        rgb_list = [get_slider_color_at(self.hsl, which, i / float(w - 1))
                    for i in range(w)]
        bar = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        # 外框 1px 黑，内 1px 半透明白，渐变占中间 14px
        frame = make_panel(w, h, bg_rgb=(18, 22, 40), bg_alpha=235,
                           border=True, corner=3, bar=1)
        bar.alpha_composite(frame)
        inner = Image.new("RGBA", (w - 4, h - 4), (0, 0, 0, 0))
        px = inner.load()
        for i in range(w - 4):
            c = rgb_list[min(w - 1, i + 2)]
            for j in range(h - 4):
                px[i, j] = (c[0], c[1], c[2], 255)
        bar.alpha_composite(inner, (2, 2))
        # 滑块位置指示（原版 UIColoredSlider 的滑块）
        pos = self.hsl[which] if which < 3 else 0.0
        tx = int(round(max(0.0, min(1.0, pos)) * (w - 5)))
        knob = Image.new("RGBA", (5, h), (0, 0, 0, 0))
        kp = knob.load()
        for xx in range(5):
            for yy in range(h):
                edge = xx in (0, 4)
                kp[xx, yy] = (20, 20, 20, 255) if edge else (245, 245, 245, 255)
        bar.alpha_composite(knob, (tx, 0))
        return bar

    def _draw_color_page(self):
        # HSL 菜单：220x158 居中
        cx = 140
        cy = CONTENT_Y + 13
        panel = make_panel(220, 104, bg_rgb=(33, 43, 79), bg_alpha=204,
                           border=True)
        self._blit(("hsl_panel",), panel, cx, cy + 10)
        for which in range(3):
            x, y, w, h = self.slider_rect(which)
            bar = self._slider_bar(which)
            key = ("slider", which, tuple(round(v, 5) for v in self.hsl))
            self._blit(key, bar, x, y)
        # HEX 面板
        hx, hy, hw, hh = self.hex_rect()
        hexp = make_panel(hw, hh, bg_rgb=(63, 82, 151), bg_alpha=179,
                          border=True)
        self._blit(("hexpanel",), hexp, hx, hy)
        self._text(hx + hw / 2.0, hy + hh / 2.0, self._hex_text(),
                   px=15, fill="#ffffff", bold=True)
        # Copy / Paste / Randomize（32x32 小面板按钮，图标 20x20）
        labels = ("copy", "paste", "random")
        icon_files = {"copy": "copy.png", "paste": "paste.png",
                      "random": "randomize.png"}
        for i, name in enumerate(labels):
            x, y, w, h = self.small_rect(i)
            hovered = self.hover == ("small", name)
            alpha = 255 if hovered else 102
            self._blit(("smallbg", i, alpha),
                       ui_tinted("smallpanel.png", (255, 255, 255), alpha), x, y)
            if hovered:
                self._blit(("smallbd", i),
                           ui_tinted("smallpanelborder.png", (255, 255, 255), 255), x, y)
            icon = ui_tinted(icon_files[name], (255, 255, 255), 255)
            self._blit(("smallicon", name), icon,
                       x + (w - icon.width) // 2, y + (h - icon.height) // 2)


def open_panel(pet):
    """打开外观面板；已有面板先关掉再开。"""
    old = getattr(pet, "_char_creator_panel", None)
    if old is not None:
        try:
            old.close()
        except Exception:
            pass
    panel = CharacterCreatorPanel(pet)
    pet._char_creator_panel = panel
    return panel