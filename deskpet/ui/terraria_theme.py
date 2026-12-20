# -*- coding: utf-8 -*-
"""泰拉瑞亚原版 UI 素材主题层。

所有面板/按钮/勾选图标都来自原版贴图（`assets/characters/player/creation_ui`
与 `assets/ui/terraria`，后者逐文件取自原版 Images/UI 与 Images 根目录），
这里只做原版同款的九宫格拼接、按原版配色着色和文字描边，不程序化画圆角/边框。

用法：
    from deskpet.ui import terraria_theme as theme
    bg = theme.make_panel(w, h, s=scale)           # UIPanel 九宫格
    img = theme.make_spliced("inner_panel_background.png", w, h, 4, s=scale)
    items = theme.canvas_text(canvas, x, y, "...", font, fill="#f4f4f4")
"""
from __future__ import annotations

import os

from PIL import Image, ImageChops

from deskpet import paths

# ---- 原版 UIPanel / UI 配色（与 char_creation 保持一致） ----
PANEL_BG_RGB = (26, 34, 63)
PANEL_BG_ALPHA = 236
BTN_BG_RGB = (50, 65, 120)
BTN_BG_ALPHA = 214
BTN_HOVER_RGB = (73, 94, 171)
BTN_HOVER_ALPHA = 255
GOLD_RGB = (255, 231, 69)
TEXT_RGB = (244, 244, 244)
MUTED_RGB = (184, 192, 214)
# 原版 UIKeybindingToggleListItem / UIToggleImage 文字色：常态 Silver，悬停 White
SILVER_RGB = (192, 192, 192)
SILVER_HEX = "#c0c0c0"
WHITE_HEX = "#ffffff"
BORDER_RGB = (0, 0, 0)
SEPARATOR_RGB = (81, 83, 149)
SEPARATOR_ALPHA = 229

FONT_FAMILY = "Microsoft YaHei UI"
BG_KEY = "#010203"

_IMAGE_CACHE: dict = {}
_PANEL_CACHE: dict = {}
_SPLICED_CACHE: dict = {}
_TINT_CACHE: dict = {}
_SEPARATOR_CACHE: dict = {}
_TOGGLE_CACHE: dict = {}
_SETTINGS_ROW_CACHE: dict = {}


def sc(ui, v: float) -> int:
    """逻辑像素 → 物理像素：只乘系统 DPI（ui），不乘桌宠世界缩放 k。"""
    dpi = max(1.0, float(ui or 1.0))
    return max(1, int(round(float(v) * dpi)))


def font(ui, px: int, bold: bool = False):
    """与 char_creation 一致的像素号字体（负字号 = 像素高度）。"""
    fam = FONT_FAMILY
    size = -max(6, sc(ui, px))
    return (fam, size, "bold" if bold else "normal")


def texture(name: str) -> Image.Image:
    """读取原版 RGBA 贴图：先找 assets/ui/terraria，再找 creation_ui。"""
    got = _IMAGE_CACHE.get(name)
    if got is not None:
        return got
    path = None
    for folder in (getattr(paths, "UI_DIR", ""),
                   getattr(paths, "PLAYER_UI_DIR", ""),
                   getattr(paths, "PLAYER_SELECT_UI_DIR", "")):
        if not folder:
            continue
        cand = os.path.join(folder, name)
        if os.path.isfile(cand):
            path = cand
            break
    if path is None:
        # 缺素材不崩：退化为 1x1 透明，布局仍可跑；测试会单独查素材表
        img = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    else:
        with Image.open(path) as im:
            img = im.convert("RGBA")
    _IMAGE_CACHE[name] = img
    return img


def scaled_texture(name: str, ui) -> Image.Image:
    """把原版贴图按系统 DPI 做最近邻整数倍放大，保住像素颗粒。"""
    s = max(1.0, float(ui or 1.0))
    key = (name, round(s, 4))
    got = _IMAGE_CACHE.get(key)
    if got is not None:
        return got
    base = texture(name)
    if abs(s - 1.0) < 1e-6:
        out = base
    else:
        out = base.resize((max(1, int(round(base.width * s))),
                           max(1, int(round(base.height * s)))),
                          Image.NEAREST)
    _IMAGE_CACHE[key] = out
    return out


def tint_rgba(img: Image.Image, rgb, alpha: int = 255) -> Image.Image:
    """RGB × Color/255、A × alpha/255（向下取整）。

    用整图一次 C 层 ImageChops.multiply 代替 split + point(lambda)；
    像素结果与原逐通道路径逐位一致，首次构建九宫格面板/按钮时快约 5~8 倍。
    """
    rgb = tuple(int(c) for c in rgb[:3])
    alpha = int(alpha)
    if rgb == (255, 255, 255) and alpha == 255:
        return img.copy() if img.mode == "RGBA" else img.convert("RGBA")
    rgba = img if img.mode == "RGBA" else img.convert("RGBA")
    return ImageChops.multiply(rgba, Image.new("RGBA", rgba.size, rgb + (alpha,)))


def tinted_texture(name: str, rgb=(255, 255, 255), alpha: int = 255,
                   ui=1.0) -> Image.Image:
    key = (name, tuple(rgb), int(alpha), round(max(1.0, float(ui or 1.0)), 4))
    got = _TINT_CACHE.get(key)
    if got is not None:
        return got
    out = tint_rgba(scaled_texture(name, ui), rgb, alpha)
    if len(_TINT_CACHE) > 600:
        _TINT_CACHE.clear()
    _TINT_CACHE[key] = out
    return out


def _resize(piece: Image.Image, w: int, h: int) -> Image.Image:
    if w <= 0 or h <= 0:
        return Image.new("RGBA", (max(0, int(w)), max(0, int(h))), (0, 0, 0, 0))
    if piece.width == w and piece.height == h:
        return piece
    return piece.resize((max(1, int(w)), max(1, int(h))), Image.NEAREST)


def _nine_slice(tex: Image.Image, w: int, h: int, corner: int,
                rgb, alpha: int) -> Image.Image:
    """四角 corner×corner、四边与中心拉伸的九宫格（UIPanel 同款几何）。"""
    w, h = max(1, int(w)), max(1, int(h))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    tw, th = tex.size
    c = max(1, min(int(corner), tw // 2, th // 2, w // 2, h // 2))
    bx, by = tw - c, th - c
    pieces = [
        ((0, 0, c, c), (0, 0, c, c)),
        ((bx, 0, c, c), (w - c, 0, c, c)),
        ((0, by, c, c), (0, h - c, c, c)),
        ((bx, by, c, c), (w - c, h - c, c, c)),
        ((c, 0, bx - c, c), (c, 0, w - 2 * c, c)),
        ((c, by, bx - c, c), (c, h - c, w - 2 * c, c)),
        ((0, c, c, by - c), (0, c, c, h - 2 * c)),
        ((bx, c, c, by - c), (w - c, c, c, h - 2 * c)),
        ((c, c, bx - c, by - c), (c, c, w - 2 * c, h - 2 * c)),
    ]
    for (sx, sy, sw, sh), (dx, dy, dw, dh) in pieces:
        if sw <= 0 or sh <= 0 or dw <= 0 or dh <= 0:
            continue
        piece = _resize(tex.crop((sx, sy, sx + sw, sy + sh)), dw, dh)
        out.alpha_composite(tint_rgba(piece, rgb, alpha), (dx, dy))
    return out


def make_panel(w: int, h: int, bg_rgb=PANEL_BG_RGB, bg_alpha: int = PANEL_BG_ALPHA,
               border: bool = True, corner: int = 12,
               border_rgb=BORDER_RGB, s=1.0) -> Image.Image:
    """原版 UIPanel：panelbackground + panelborder 九宫格（按 DPI 整体缩放）。"""
    key = (int(w), int(h), tuple(bg_rgb) if bg_rgb else None, int(bg_alpha),
           bool(border), int(corner), tuple(border_rgb), round(float(s or 1.0), 4))
    got = _PANEL_CACHE.get(key)
    if got is not None:
        return got
    w, h = max(1, int(w)), max(1, int(h))
    s = max(1.0, float(s or 1.0))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    c = max(1, int(round(int(corner) * s)))
    if bg_rgb is not None:
        bg_tex = scaled_texture("panelbackground.png", s)
        clip_c = max(1, min(c, bg_tex.width // 2, bg_tex.height // 2))
        bg = _nine_slice(bg_tex, w, h, clip_c, bg_rgb, bg_alpha)
        out.alpha_composite(bg, (0, 0))
    if border:
        bd_tex = scaled_texture("panelborder.png", s)
        clip_c = max(1, min(c, bd_tex.width // 2, bd_tex.height // 2))
        bd = _nine_slice(bd_tex, w, h, clip_c, border_rgb, 255)
        out.alpha_composite(bd, (0, 0))
    if len(_PANEL_CACHE) > 600:
        _PANEL_CACHE.clear()
    _PANEL_CACHE[key] = out
    return out


def make_spliced(name: str, w: int, h: int, border: int,
                 rgb=(255, 255, 255), alpha: int = 255, s=1.0) -> Image.Image:
    """Utils.DrawSplicedPanel：按 border 四边切片，中间拉伸；贴图按 DPI 缩放。"""
    s = max(1.0, float(s or 1.0))
    key = (name, int(w), int(h), int(border), tuple(rgb), int(alpha), round(s, 4))
    got = _SPLICED_CACHE.get(key)
    if got is not None:
        return got
    tex = scaled_texture(name, s)
    sw, sh = tex.size
    b = max(1, min(int(round(int(border) * s)), sw // 2, sh // 2))
    w, h = max(int(w), 2 * b), max(int(h), 2 * b)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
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
    for (sx, sy, sww, shh), (dx, dy, dw, dh) in pieces:
        if sww <= 0 or shh <= 0 or dw <= 0 or dh <= 0:
            continue
        piece = _resize(tex.crop((sx, sy, sx + sww, sy + shh)), dw, dh)
        out.alpha_composite(tint_rgba(piece, rgb, alpha), (dx, dy))
    if len(_SPLICED_CACHE) > 600:
        _SPLICED_CACHE.clear()
    _SPLICED_CACHE[key] = out
    return out


def make_separator(width: int, rgb=SEPARATOR_RGB, alpha: int = SEPARATOR_ALPHA,
                   s: float = 1.0) -> Image.Image:
    """UIHorizontalSeparator：原版 separator1 贴图，左右 2px 边 + 中段拉伸。"""
    s = max(1.0, float(s or 1.0))
    key = (int(width), tuple(rgb), int(alpha), round(s, 4))
    got = _SEPARATOR_CACHE.get(key)
    if got is not None:
        return got
    tex = tint_rgba(scaled_texture("separator1.png", s), rgb, alpha)
    tw, th = tex.size
    edge = max(1, int(round(2 * s)))
    w = max(1, int(width))
    out = Image.new("RGBA", (w, th), (0, 0, 0, 0))
    if w <= edge * 2 or tw <= edge * 2:
        out.alpha_composite(tex.crop((0, 0, min(w, tw), th)), (0, 0))
    else:
        out.alpha_composite(tex.crop((0, 0, edge, th)), (0, 0))
        mid = _resize(tex.crop((edge, 0, tw - edge, th)), w - 2 * edge, th)
        out.alpha_composite(mid, (edge, 0))
        out.alpha_composite(tex.crop((tw - edge, 0, tw, th)), (w - edge, 0))
    if len(_SEPARATOR_CACHE) > 200:
        _SEPARATOR_CACHE.clear()
    _SEPARATOR_CACHE[key] = out
    return out


def toggle_image(on: bool, ui, hover: bool = True) -> Image.Image:
    """原版 Settings_Toggle.png：30×14，左帧(0,0)带中心圆点、右帧(16,0)实心白，各 14×14。

    菜单实机验收口径：已选 = 带中心圆点的左帧，未选 = 实心白右帧。
    原版 `UIKeybindingToggleListItem.DrawSelf` 里开关贴图始终用 Color.White
    绘制（悬停只影响行底色和文字颜色），所以两帧都固定纯白，不随悬停变色。
    `hover` 仅为兼容调用方保留，不再改变贴图颜色。
    """
    s = max(1.0, float(ui or 1.0))
    key = (bool(on), round(s, 4))
    got = _TOGGLE_CACHE.get(key)
    if got is not None:
        return got
    tex = texture("settings_toggle.png")
    crop = (0, 0, 14, 14) if on else (16, 0, 30, 14)
    frame = tex.crop(crop)
    size = (sc(s, 14), sc(s, 14))
    if frame.size != size:
        frame = frame.resize(size, Image.NEAREST)
    # 原版设置行贴图固定 Color.White；选中/未选只由两帧区分。
    frame = tint_rgba(frame, (255, 255, 255), 255)
    _TOGGLE_CACHE[key] = frame
    return frame


def radio_image(on: bool, ui, hover: bool = True) -> Image.Image:
    """单选同样用原版 Settings_Toggle 两帧：已选带中心圆点、未选实心白。"""
    return toggle_image(on, ui, hover=hover)


def settings_row(w: int, h: int, hover: bool = False, s: float = 1.0) -> Image.Image:
    """原版设置行底条 Utils.DrawSettingsPanel + Settings_Panel.png。

    UIKeybindingToggleListItem.DrawSelf：
      _color = 面板底色 (33,43,79)*0.8f = (26,34,63,204)；
      未悬停再 MultiplyRGBA(180,180,180)（RGB 与 A 都 *180/255）；
      悬停用完整 _color。
    Settings_Panel.png 8×30，九宫格 2px 边框、中间水平拉伸。
    """
    key = (int(w), int(h), bool(hover), round(float(s or 1.0), 4))
    got = _SETTINGS_ROW_CACHE.get(key)
    if got is not None:
        return got
    if hover:
        rgb = PANEL_BG_RGB
        alpha = 204
    else:
        rgb = tuple(int(c * 180 / 255) for c in PANEL_BG_RGB)
        alpha = int(204 * 180 / 255)
    out = make_spliced("settings_panel.png", w, h, 2, rgb, alpha, s=s)
    if len(_SETTINGS_ROW_CACHE) > 400:
        _SETTINGS_ROW_CACHE.clear()
    _SETTINGS_ROW_CACHE[key] = out
    return out


def button_bg(w: int, h: int, hover: bool = False, s: float = 1.0) -> Image.Image:
    """原版 UIPanel 按钮底：常态暗蓝黑边，悬停亮蓝金边。"""
    if hover:
        return make_panel(w, h, bg_rgb=BTN_HOVER_RGB, bg_alpha=BTN_HOVER_ALPHA,
                          border=True, border_rgb=GOLD_RGB, s=s)
    return make_panel(w, h, bg_rgb=BTN_BG_RGB, bg_alpha=BTN_BG_ALPHA,
                      border=True, border_rgb=BORDER_RGB, s=s)


def canvas_text(canvas, x, y, text, fnt, fill="#f4f4f4", anchor="w",
                outline="#000000", thickness: int = 1, **kw):
    """原版 DrawBorderString 风格：四周纯黑 1px 描边 + 白字。返回 item id 列表。"""
    items = []
    t = max(1, int(thickness))
    for dx, dy in ((-t, 0), (t, 0), (0, -t), (0, t),
                   (-t, -t), (t, -t), (-t, t), (t, t)):
        items.append(canvas.create_text(
            x + dx, y + dy, text=text, font=fnt, fill=outline,
            anchor=anchor, **kw))
    items.append(canvas.create_text(x, y, text=text, font=fnt, fill=fill,
                                    anchor=anchor, **kw))
    return items


def flatten_rgb(img: Image.Image, backdrop: Image.Image | None = None) -> Image.Image:
    """把 RGBA 图层压成不透明 RGB，垫在窗口透明键色（或给定底图）上。

    Pillow 把**带变化 alpha 的 RGBA** 送进 Tk PhotoImage 时很慢（700×790 约 220ms），
    而 RGB 只要约 5ms；先压平再显示可保持视觉一致并避开这条慢路径。
    """
    if img.mode == "RGB":
        return img
    r = int(BG_KEY[1:3], 16)
    g = int(BG_KEY[3:5], 16)
    b = int(BG_KEY[5:7], 16)
    base = Image.new("RGBA", img.size, (r, g, b, 255))
    if backdrop is not None:
        base.alpha_composite(backdrop)
    base.alpha_composite(img)
    return base.convert("RGB")


def over_rgb(backdrop_rgb: Image.Image, overlay: Image.Image) -> Image.Image:
    """把 RGBA 图层叠到已压平的 RGB 底图上，返回新的 RGB 图（走 paste+alpha 快路径）。"""
    out = backdrop_rgb.copy()
    if overlay.mode == "RGBA":
        out.paste(overlay, (0, 0), overlay)
    else:
        out.paste(overlay, (0, 0))
    return out


def photo(master, img: Image.Image):
    """生成 PhotoImage 并在 master 上保活：每个窗口只保留当前一张。"""
    from PIL import ImageTk
    ph = ImageTk.PhotoImage(img, master=master)
    try:
        master._theme_photo = ph
    except Exception:
        pass
    return ph