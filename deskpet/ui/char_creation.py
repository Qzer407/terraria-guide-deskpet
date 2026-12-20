# -*- coding: utf-8 -*-
"""原版「创建角色」外观面板（换发型 / 肤色 / 衣服颜色 / 衣服体型）。

布局、配色与素材严格照《泰拉瑞亚》1.4.5.8 的 UICharacterCreation：
    * 所有 UI 图形均来自 assets/characters/player/creation_ui 的原版贴图，
      不使用任何算法自绘的渐变条/滑块/滚动条/色卡/面板：
      - 主面板 UIPanel：PanelBackground/PanelBorder 九宫格，
        BackgroundColor=(33,43,79)*0.8f；默认 UIPanel=(63,82,151)*0.7f。
      - HSL 滑块：ColorBar + 167 个 ColorBlip 步进叠加 + ColorHighlight
        + ColorSlider，按 UIColoredSlider.DrawValueBar 坐标绘制。
      - 发型滚动条：Scrollbar / ScrollbarInner 的 DrawBar 九宫格。
      - 信息页：UICharacterNameButton + 4 个 UIDifficultyButton
        （PanelGrayscale 着色）+ CategoryPanelHighlight 描述区。
      - 底部按钮：UIPanel 九宫格（默认 (63,82,151)*0.8f / 悬停 (73,94,171)
        + OurFavoriteColor 边框）。
    * 布局（逻辑 500x421 = 顶部预览余量 37 + 原版 outer 高 384）：
      TOP_OUTER=37, PANEL_Y=87, PANEL_H=230；middle inner (0,146,500,157)；
      10 个 44x44 分类按钮 (10+id*48, 91)；发型 UIList (5,152,472,151)，
      按钮 (15+col*46, 157+row*48)；滚动条 (475,162,20,127)；
      HSL 面板 (140,156,220,104)，滑块条框 (162,169+30i,178,16)；
      HEX (260,272,100,32)，Copy/Paste/Randomize (140+i*40,272,32,32)；
      底部两个 240x50 按钮 (0/260, 326)；预览帧顶 0（= panel_top-87）。
    * 发型按钮头部图标：DrawPlayerHead 第 0 帧 40x56 原尺寸、不裁剪不缩放，
      帧左上 = 按钮中心 + (-21,-19)。
    * 类型页（衣服）：原版底部还包含 5 个套装预览按钮（Item 271/5660/91/
      239/237）、3 个模板按钮（Copy/Paste/Randomize）、语音切换/播放/音调
      滑块（TexturePackButtons 帧 + Voice 图标）、UIHorizontalSeparator；
      这些元素全部按 1.4.5.8 源码坐标与贴图绘制，并提供原版中文悬停提示。
    * 套装预览：按原版 UpdatePreviewItems / PlayerDrawLayers 合成 ArmorHead /
      ArmorBodyComposite / ArmorLeg 与 Player_HairAlt，主预览与体型缩略图同步
      套用；文字仍用系统 Tk 字体（未取得原版中文 DynamicSpriteFont），字号/
      描边按 MouseText(16) / DeathText*0.7(28) 近似。
颜色/头发/体型数据在 deskpet.character；角色分层合成在 deskpet.player_rig。
"""
from __future__ import annotations

import json
import os
import random
import threading
from collections import OrderedDict
import tkinter as tk
from functools import lru_cache

from PIL import Image, ImageChops, ImageTk

import deskpet.character as character
from deskpet import sfx, visibility
import deskpet.paths as paths
import deskpet.player_rig as player_rig
import deskpet.win32 as win32

FW, FH = 40, 56
LOGICAL_W = 500
# 原版 outerLayer 高 384（380+4），顶部预览帧顶在 outer 上方 37px（panel_top-87）。
# 窗口必须给预览留满 37px：TOP_OUTER=28 时窗口仅 412 高，会把预览顶部裁掉 9px，
# 视觉上就是“窗口高度小了一点”。TOP_OUTER=37 → 窗口 500x421，预览帧顶正好 y=0。
TOP_OUTER = 37
LOGICAL_H = TOP_OUTER + 384
PANEL_Y = TOP_OUTER + 50
PANEL_H = 230
PANEL_W = 500
CONTENT_Y = PANEL_Y + 56          # 50 顶栏 + 6
CONTENT_H = 160
MIDDLE_INNER_Y = CONTENT_Y + 3    # 中间容器 PaddingTop=3
MIDDLE_INNER_H = CONTENT_H - 3    # 157
PREVIEW_SCALE = 1.5
PREVIEW_X = 250
# 原版 UICharacterCreation.MakeCharPreview：UICharacter 80x80 Top=-70（相对 panel），
# UICharacter.DrawPlayer 未缩放帧顶 = widget_top+9，按脚底 (20,42) 放大 1.5 后
# 帧顶再上移 8 => 最终帧顶 = panel_top - 87。
PREVIEW_TOP = PANEL_Y - 87
BOTTOM_Y = TOP_OUTER + 289
BOTTOM_W = 240
BOTTOM_H = 50

# 原版颜色/贴图常量（XNA Color * f 会同时乘 RGB 与 A）
OUR_FAVORITE_RGB = (255, 231, 69)          # Main.OurFavoriteColor
MAIN_PANEL_RGB = (26, 34, 63)              # (33,43,79)*0.8f
MAIN_PANEL_ALPHA = 204
DEFAULT_PANEL_RGB = (44, 57, 105)           # (63,82,151)*0.7f（UIPanel 默认底色）
DEFAULT_PANEL_ALPHA = 178
BOTTOM_BG_RGB = (50, 65, 120)               # FadedMouseOut: (63,82,151)*0.8f
BOTTOM_BG_ALPHA = 204
BOTTOM_HOVER_RGB = (73, 94, 171)           # new Color(73,94,171)
LIGHT_GRAY = (211, 211, 211)               # Color.LightGray
INFO_DIFF_SPECS = [
    # (difficulty, 标题, 基础色, 描述, 纵向对齐 0..1)
    # 官方简体中文：Lang.menu[31/30/29] + UI.Creative / UI.CreativeDescriptionPlayer
    (0, "经典", (0, 255, 255), "经典人物死亡时会掉落金钱。", 1.0 / 3.0),
    (1, "中核", (255, 153, 0), "中核人物死亡时会掉落物品。", 2.0 / 3.0),
    (2, "硬核", (255, 38, 25), "硬核人物会永久性死亡。", 1.0),
    (3, "旅行", (255, 120, 188), "旅行人物一开始会配备额外装备。只能在旅行世界使用。", 0.0),
]

# 官方简体中文分类名（UI.PlayerCreateCategory*）
CATEGORY_NAMES = [
    "信息", "类型", "发型", "头发", "眼睛",
    "皮肤", "衬衫", "内衣", "裤装", "鞋子",
]

# 官方简体中文本地化字符串（UI.xxx）
NAME_TITLE = "名字："
NAME_EMPTY = "名称为空。"
# 原版 UIVirtualKeyboard：Lang.menu[45] / UI.Submit / UI.Cancel
NAME_INPUT_TITLE = "输入人物名称："
NAME_SUBMIT = "提交"
NAME_CANCEL = "取消"
TEXT_BACK = "返回"
TEXT_CREATE = "创建"
TOOLTIPS = {
    ("small", "copy"): "将颜色代码复制到剪贴板",
    ("small", "paste"): "从剪贴板粘贴颜色代码",
    ("small", "random"): "随机颜色",
    ("template", "copy"): "将玩家模板复制到剪贴板",
    ("template", "paste"): "从剪贴板粘贴玩家模板",
    ("template", "random"): "随机玩家",
    ("armor", 0): "查看你的套装",
    ("armor", 1): "预览银盔甲",
    ("armor", 2): "预览神圣盔甲",
    ("armor", 3): "预览正装",
    ("armor", 4): "预览泳装",
    ("pitch", None): "调整语音音调",
    ("voice", "prev"): "选择上一个语音类型",
    ("voice", "next"): "选择下一个语音类型",
    ("voice", "play"): "播放所选语音",
}
for _cid, _nm in enumerate(CATEGORY_NAMES):
    TOOLTIPS[("cat", _cid)] = _nm

# 语音类型：PlayerVoiceID.VariantOrder = [1,2,3]，颜色来自 PlayerVoiceID.Sets.Colors
VOICE_ORDER = (1, 2, 3)
VOICE_COLORS = {
    1: (100, 149, 237),   # Color.CornflowerBlue
    2: (255, 105, 180),   # Color.HotPink
    3: (50, 205, 50),     # Color.LimeGreen
}

# 底部套装预览图标：(贴图, 是否按发色着色, 原版 HAlign)
# 源码按 0=.0 / 1=.5 / 2=.25 / 3=.75 / 4=1 横向摆放，
# 因此实际从左到右是：271(无甲) / 91(银) / 5660(神圣) / 239(正装) / 237(泳装)。
ARMOR_ICON_SPECS = (
    ("item_271.png", True, 0.0),
    ("item_91.png", False, 0.25),
    ("item_5660.png", False, 0.5),
    ("item_239.png", False, 0.75),
    ("item_237.png", False, 1.0),
)

# 原版 UICharacterCreation 的护甲预览分配（索引与 ARMOR_ICON_SPECS 从左到右一致）：
# 0 无甲；1 银甲 item 91/82/78；2 神圣 item 5660/551/552；
# 3 正装 male 239/240/241、female 3478/3479/0；
# 4 泳装 male 237/3785/5649、female 237/5646/5647（Accessory1Item=208 原版
#   UpdatePreviewItems 未搬运，不参与预览）。
# 每项为 (男 (head, body, legs), 女 (head, body, legs)) 的头/身/腿护甲槽位号。
ARMOR_PREVIEW_SETS = (
    ((0, 0, 0), (0, 0, 0)),
    ((3, 3, 3), (3, 3, 3)),
    ((289, 24, 23), (289, 24, 23)),
    ((15, 10, 10), (190, 191, 0)),
    ((12, 199, 245), (12, 255, 243)),
)


def armor_preview_slots(index: int, male: bool):
    """按原版 UpdatePreviewItems 取当前性别对应的 (head, body, legs)。"""
    try:
        idx = int(index)
    except Exception:
        idx = 0
    if idx < 0 or idx >= len(ARMOR_PREVIEW_SETS):
        idx = 0
    return ARMOR_PREVIEW_SETS[idx][0 if male else 1]
SEPARATOR_RGB = (81, 83, 149)
SEPARATOR_ALPHA = 229
# 原版 _defaultHairstylesForClothStyle：未点过发型前，各体型使用默认发型
DEFAULT_CLOTH_HAIRS = {
    0: 0, 2: 1, 1: 12, 3: 2, 8: 28,
    9: 68, 7: 18, 5: 22, 6: 81, 4: 5,
}
# 原版 Click_RandomizePlayer 的 switch(player.hair + 1) 女性发型 case 列表
FEMALE_HAIR_STYLES = frozenset(x - 1 for x in (
    5, 6, 7, 10, 12, 19, 22, 23, 26, 27, 30, 33, 34, 35, 37, 38, 39, 40, 41,
    44, 45, 46, 47, 48, 49, 51, 56, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74,
    79, 80, 81, 82, 84, 85, 86, 87, 88, 90, 91, 92, 93, 95, 96, 98, 100,
    102, 104, 107, 108, 113, 124, 126, 133, 134, 135, 144, 146, 147, 163, 165,
))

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
_SPLICED_CACHE: dict = {}
_SEP_CACHE: dict = {}
_FONT_FAMILY_BY_ROOT: dict = {}
_MEASURE_FONT_BY_ROOT: dict = {}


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
    # 整图一次 C 层 multiply 同时乘 RGB 与 alpha；结果与原逐通道 floor 一致
    return ImageChops.multiply(im, Image.new("RGBA", im.size, rgb + (a,)))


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


def comp_clip(dst: Image.Image, src: Image.Image, dx: int, dy: int):
    """把 src 叠加到 dst 的 (dx,dy)，超出边界的部分裁掉（不抛负坐标错误）。"""
    x0 = max(0, int(dx))
    y0 = max(0, int(dy))
    x1 = min(dst.width, int(dx) + src.width)
    y1 = min(dst.height, int(dy) + src.height)
    if x1 <= x0 or y1 <= y0:
        return
    piece = src.crop((x0 - int(dx), y0 - int(dy),
                      x1 - int(dx), y1 - int(dy)))
    dst.alpha_composite(piece, (x0, y0))


def mul_color(rgb, alpha: int, factor: float):
    """XNA Color * float：RGB 与 A 四个通道都乘 factor（截断取整）。"""
    return tuple(max(0, min(255, int(c * factor))) for c in (*rgb[:3], int(alpha)))


def make_panel(w: int, h: int, bg_rgb=DEFAULT_PANEL_RGB, bg_alpha: int = DEFAULT_PANEL_ALPHA,
               border: bool = True, corner: int = 12, bar: int = 4,
               border_rgb=(0, 0, 0), border_alpha: int = 255) -> Image.Image:
    """UIPanel.DrawPanel 的原样九宫格（中心 stretch、四角 corner、边 bar）。

    border_alpha 对应原版 BorderColor.A：例如 UICharacterListItem 常态
    BorderColor = new Color(89, 116, 213) * 0.7f → alpha 178，hover 时 255。
    """
    key = (int(w), int(h), tuple(bg_rgb) if bg_rgb else None, int(bg_alpha),
           bool(border), int(corner), int(bar), tuple(border_rgb),
           int(border_alpha))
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
        draw_tex("panelborder.png", border_rgb, border_alpha)
    if len(_PANEL_CACHE) > 160:
        _PANEL_CACHE.clear()
    _PANEL_CACHE[key] = out
    return out


def make_spliced(name: str, w: int, h: int, border: int,
                 rgb=(255, 255, 255), alpha: int = 255) -> Image.Image:
    """Utils.DrawSplicedPanel：四边各切 border 像素，中间拉伸。

    原版开头会先扩张尺寸：
        if (w < leftEnd + rightEnd) w = leftEnd + rightEnd;
        if (h < topEnd + bottomEnd) h = topEnd + bottomEnd;
    所以选中难度条传入的 178x16 实际画成 178x20（10px 圆角），
    不能按目标尺寸把圆角压成 8px。
    """
    rgb = tuple(max(0, min(255, int(c))) for c in rgb[:3])
    alpha = max(0, min(255, int(alpha)))
    key = (str(name), int(w), int(h), int(border), rgb, alpha)
    got = _SPLICED_CACHE.get(key)
    if got is not None:
        return got
    tex = ui_tex(name)
    sw, sh = tex.size
    b = max(1, min(int(border), sw // 2, sh // 2))
    w = max(int(w), 2 * b)
    h = max(int(h), 2 * b)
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
    for (sx, sy, sw2, sh2), (dx, dy, dw, dh) in pieces:
        if sw2 <= 0 or sh2 <= 0 or dw <= 0 or dh <= 0:
            continue
        piece = tex.crop((sx, sy, sx + sw2, sy + sh2))
        piece = _resize_piece(piece, dw, dh)
        piece = tint_rgba(piece, rgb, alpha)
        out.alpha_composite(piece, (dx, dy))
    if len(_SPLICED_CACHE) > 400:
        _SPLICED_CACHE.clear()
    _SPLICED_CACHE[key] = out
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


def make_separator(width: int, rgb=SEPARATOR_RGB, alpha: int = SEPARATOR_ALPHA,
                   height: int = 4) -> Image.Image:
    """UIHorizontalSeparator：Utils.DrawPanel(Separator1, EdgeWidth=2, edgeShove=0)。

    原版左 2px + 中段 (源 x=2 起 2px) 拉伸到 width-4 + 右 2px，高 4px。
    """
    key = (int(width), tuple(rgb[:3]), int(alpha), int(height))
    got = _SEP_CACHE.get(key)
    if got is not None:
        return got
    tex = tint_rgba(ui_tex("separator1.png"), rgb, alpha)
    tw, th = tex.size
    out = Image.new("RGBA", (max(1, int(width)), int(height)), (0, 0, 0, 0))
    w = out.width
    edge = 2
    if w <= edge * 2:
        out.alpha_composite(tex.crop((0, 0, min(w, tw), min(th, height))), (0, 0))
        _SEP_CACHE[key] = out
        return out
    out.alpha_composite(tex.crop((0, 0, edge, th)), (0, 0))
    mid = _resize_piece(tex.crop((edge, 0, min(tw - edge, edge + 2), th)),
                        w - edge * 2, th)
    out.alpha_composite(mid, (edge, 0))
    out.alpha_composite(tex.crop((tw - edge, 0, tw, th)), (w - edge, 0))
    _SEP_CACHE[key] = out
    return out


def get_voice_pitch_color_at(x: float):
    """原版 GetVoicePitchColorAt：4 段起伏的蓝灰→白渐变（num^5 锐化）。"""
    f = (float(x) * 4.0 + 0.5) % 1.0
    a = (f - 0.0) / 0.5 * 1.0 + 0.0
    b = (f - 0.5) / 0.5 * (0.0 - 1.0) + 1.0
    num = a * b
    num2 = num ** 5
    c0 = (90.0, 90.0, 120.0)
    return tuple(max(0, min(255, int(c0[i] + (255.0 - c0[i]) * num2)))
                 for i in range(3))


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
    def __init__(self, pet, create_new: bool = False, on_cancel=None,
                 return_to_select: bool = False):
        self.pet = pet
        self.origin_root = pet.root
        self.scale = max(1.0, float(getattr(pet, "ui", 1.0)))
        self.create_new = bool(create_new)
        self.return_to_select = bool(return_to_select) and self.create_new
        self.on_cancel = on_cancel if callable(on_cancel) else None
        if self.create_new:
            # 原版 New：UICharacterCreation(new Player()) —— 全新默认角色
            base = character.Character.default("ash", custom=True)
        else:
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
        self.drag_scroll = False
        self.drag_scroll_off = 0.0
        self.drag_pitch = False
        self.drag_win = None
        self.info_difficulty = 0
        self.anim_row = 6
        # 原版：男性默认语音类型 1（CornflowerBlue），女性默认 2（HotPink）
        self.voice_variant = int(getattr(base, "voice_variant", 1) or 1)
        self.pitch_pos = 0.5 + float(getattr(base, "voice_pitch", 0.0)) / 2.0
        self.armor_preview = 0        # 套装预览选择（仅记录状态）
        self.voice_play_count = 0
        self.mouse_xy = (0.0, 0.0)
        # 原版新角色 _lastSelectedHairstyle=null；编辑已保存的自定义角色则视为已选
        self.hair_chosen = bool(getattr(base, "custom", False)) and not self.create_new
        self._old_male_for_voice_auto_switch = bool(self.draft.male)
        # 原版 Click_Naming → UIVirtualKeyboard（allowEmpty=True, maxLength=20）
        self.player_name = str(getattr(base, "name", "") or "")
        self.naming = False
        self.name_text = ""
        self.naming_allow_empty = True
        self.naming_mode = "name"
        self._name_tick = 0
        self.hair_styles = list(character.available_hair_styles())
        self._photos: OrderedDict = OrderedDict()
        self._items = []
        self._closed = False
        self._after_ids = []
        self._anim_id = None
        # 性能：面板内缓存（随面板关闭一起释放）
        self._cat_icon_cache: dict = {}
        self._cloth_preview_cache: dict = {}
        self._head_icon_cache: dict = {}
        self._fonts: dict = {}
        self._sb_cache: dict = {}
        self._prewarm_key = None
        self._prewarm_token = 0
        self._tip_items = []
        self._tip_key = None
        self._tip_pos = None
        self._scene_id = 0

        W = self.S(LOGICAL_W)
        H = self.S(LOGICAL_H)
        try:
            # 以桌宠所在显示器的工作区居中（副屏 / 负坐标屏也能开在正确位置）
            cx = self.pet.x + self.pet._win_size()[0] / 2.0
            cy = self.pet.y + self.pet._win_size()[1] / 2.0
            _mr, wr, _hmon = win32.monitor_info_at(cx, cy)
            left, top, right, bottom = wr
        except Exception:
            left, top = 0, 0
            right = int(self.origin_root.winfo_screenwidth())
            bottom = int(self.origin_root.winfo_screenheight())
        x = left + max(0, (right - left - W) // 2)
        y = top + max(0, (bottom - top - H) // 2 - self.S(24))
        self.win = tk.Toplevel(self.origin_root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        try:
            self.win.attributes("-topmost", visibility.of(self.pet).topmost)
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
        self.win.bind("<Escape>", self._on_escape)
        self.win.bind("<Return>", self._on_return)
        self.win.bind("<Key>", self._on_key)
        self.win.protocol("WM_DELETE_WINDOW", self.cancel)
        self.win.deiconify()
        visibility.of(self.pet).register_window(self.win)
        try:
            self.win.lift()
            self.win.focus_force()
        except Exception:
            pass
        self._select_page(CAT_INFO)
        self.redraw()
        self._schedule_anim()
        # 打开面板即后台预热发型头图，等用户切到发型页时基本已就绪
        self._start_hair_prewarm()

    # ---------------- 缩放 / 图片缓存 ----------------
    def S(self, v: float) -> int:
        return int(round(float(v) * self.scale))

    def _photo(self, key, pil_img: Image.Image):
        ph = self._photos.get(key)
        if ph is not None:
            # LRU：本次重绘/当前界面正在用的静态层永远排到最新，不会被后续新图挤掉
            self._photos.move_to_end(key)
            return ph
        im = pil_img
        if abs(self.scale - 1.0) > 1e-6:
            im = pil_img.resize(
                (max(1, self.S(pil_img.width)), max(1, self.S(pil_img.height))),
                Image.NEAREST)
        if im.mode == "RGBA":
            # 不能把 RGBA 压成 RGB 铺透明色底：Canvas 是逐图元叠加的，
            # 透明像素一旦变成不透明 #010203，会盖住下方图元并在彩色键窗口里
            # 变成透明洞（既出现破洞，也会让点击穿透、表现为标签点不动）。
            # 透明图元必须保留 alpha 交给 Tk 合成；只有真正全不透明的图才转 RGB。
            if im.getchannel("A").getextrema()[0] == 255:
                im = im.convert("RGB")
        elif im.mode != "RGB":
            im = im.convert("RGB")
        ph = ImageTk.PhotoImage(im, master=self.canvas)
        if len(self._photos) > 600:
            # 按 LRU 淘汰最久未用的一小批（随机/粘贴产生的旧帧），
            # 不再一次性清掉前 400 个把面板底图、按钮等本帧还要用的静态层也带走
            while len(self._photos) > 520:
                self._photos.popitem(last=False)
        self._photos[key] = ph
        return ph

    def _blit(self, key, pil_img, x, y):
        ph = self._photo(key, pil_img)
        item = self.canvas.create_image(self.S(x), self.S(y), anchor="nw", image=ph)
        self._items.append(item)
        return item

    def _font(self, px: int, bold: bool = False):
        rid = id(self.origin_root)
        fam = _FONT_FAMILY_BY_ROOT.get(rid)
        if fam is None:
            fam = "Microsoft YaHei UI"
            try:
                import tkinter.font as tkfont
                if fam not in tkfont.families(self.origin_root):
                    fam = "Microsoft YaHei"
            except Exception:
                pass
            _FONT_FAMILY_BY_ROOT[rid] = fam
        return (fam, -max(6, self.S(px)), "bold" if bold else "normal")

    def _measure_font(self, px: int, bold: bool = False):
        key = (id(self.origin_root), int(px), bool(bold))
        got = self._fonts.get(key)
        if got is None:
            import tkinter.font as tkfont
            fam, size, weight = self._font(px, bold)
            got = tkfont.Font(root=self.origin_root, family=fam,
                              size=size, weight=weight)
            self._fonts[key] = got
        return got

    def _text(self, x, y, s, px=14, fill="#f4f4f4", anchor="center",
              bold=False, shadow=True, width=None):
        wrap = {"width": self.S(width)} if width else {}
        font = self._font(px, bold)
        made = []
        sx, sy = self.S(x), self.S(y)
        if shadow:
            # 原版 DrawBorderString / DrawBorderStringBig：字形周围纯黑描边
            r = max(1, self.S(1))
            for dx, dy in ((-r, 0), (r, 0), (0, -r), (0, r),
                           (-r, -r), (r, -r), (-r, r), (r, r)):
                made.append(self.canvas.create_text(
                    sx + dx, sy + dy, text=s, font=font, fill="#000000",
                    anchor=anchor, **wrap))
        made.append(self.canvas.create_text(
            sx, sy, text=s, font=font,
            fill=fill, anchor=anchor, **wrap))
        self._items.extend(made)
        return made

    # ---------------- 状态变化 ----------------
    def _select_page(self, page_id: int):
        # 切页先作废旧页面的后台预热线程，避免它继续占 GIL 拖慢新页面重绘
        self._cancel_hair_prewarm()
        self.page = page_id
        self.scroll_y = 0.0
        if page_id in COLOR_CAT_KEY:
            self.hsl_cat = page_id
            rgb = tuple(self.draft.colors.get(COLOR_CAT_KEY[page_id], (255, 255, 255)))
            h, s, l = character.rgb_to_scaled_hsl(rgb)
            self.hsl = [h, s, l]
        self.redraw()
        if page_id == CAT_HAIR:
            self._start_hair_prewarm()

    def _cancel_hair_prewarm(self):
        """作废正在跑的发型头图预热线程（只把当前 key 清空并递增 token）。"""
        self._prewarm_key = None
        self._prewarm_token = int(getattr(self, "_prewarm_token", 0)) + 1

    def _start_hair_prewarm(self):
        """后台预热发型网格头图（原版 213 张 40x784 竖排贴图，首次读盘解码最贵）。"""
        ap = self.draft
        v = int(ap.skin_variant)
        c = ap.colors
        key = (v, tuple(c["skin_color"]), tuple(c["eye_color"]),
               tuple(c["hair_color"]))
        if getattr(self, "_prewarm_key", None) == key:
            return
        self._prewarm_token = int(getattr(self, "_prewarm_token", 0)) + 1
        token = self._prewarm_token
        self._prewarm_key = key
        styles = list(self.hair_styles)
        # 先把当前可视区（scroll_y 附近）排前面，再预热其余
        try:
            row0 = max(0, int(round(self.scroll_y)) // 48)
            first = row0 * 10
            order = styles[first:first + 40] + styles[:first] + styles[first + 40:]
        except Exception:
            order = styles
        skin, eye, hair = key[1], key[2], key[3]
        cache = self._head_icon_cache
        panel = self

        def run():
            for style in order:
                if (panel._closed or panel._prewarm_token != token
                        or panel._prewarm_key != key):
                    return
                hkey = (int(style), v, skin, eye, hair)
                if hkey in cache:
                    continue
                try:
                    out = panel._build_head_icon(int(style), v, skin, eye, hair)
                except Exception:
                    continue
                if (not panel._closed and panel._prewarm_token == token
                        and panel._prewarm_key == key):
                    cache[hkey] = out

        try:
            self._prewarm_thread = threading.Thread(
                target=run, daemon=True, name="char-hair-prewarm")
            self._prewarm_thread.start()
        except Exception:
            pass

    def _apply_hsl(self):
        rgb = character.scaled_hsl_to_rgb(*self.hsl)
        key = COLOR_CAT_KEY.get(self.page)
        if key:
            self.draft.colors[key] = tuple(rgb)
        self._cancel_hair_prewarm()
        self.redraw()

    def _drag_window(self, event):
        try:
            self.win.geometry("+%d+%d" % (event.x_root - self.drag_win[0],
                                         event.y_root - self.drag_win[1]))
        except Exception:
            pass

    def cancel(self):
        if self._closed:
            return
        cb = self.on_cancel
        self.close()
        if cb is not None:
            try:
                cb()
            except Exception:
                pass

    def save(self):
        if self._closed:
            return
        draft = self.draft.copy().sanitize()
        draft.custom = True
        draft.name = str(getattr(self, "player_name", "") or "").strip()[:20]
        draft.voice_variant = int(self.voice_variant)
        draft.voice_pitch = round((self.pitch_pos - 0.5) * 2.0, 4)
        try:
            if self.create_new and hasattr(self.pet, "create_appearance"):
                if self.return_to_select:
                    try:
                        self.pet.create_appearance(draft, return_to_select=True)
                    except TypeError:
                        self.pet.create_appearance(draft)
                else:
                    self.pet.create_appearance(draft)
            else:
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
            visibility.of(self.pet).unregister_window(self.win)
            self.win.destroy()
        except Exception:
            pass
        self._photos.clear()

    # ---------------- 几何 ----------------
    def hair_view(self):
        # MakeHairstylesMenu：middle inner；发型容器 Top=6；UIList 外尺寸即裁剪区。
        return (5, MIDDLE_INNER_Y + 6, 472, 151)

    def hair_list_inner_height(self) -> int:
        # UIList.SetPadding(4) 后的内高：151 - 8 = 143
        return 143

    def hair_content_height(self) -> int:
        rows = (len(self.hair_styles) + 9) // 10
        return rows * 48

    def hair_button_rect(self, i: int):
        # innerList 内 item 容器；按钮 Left=6+col*46, Top=1+row*48
        x = 15 + (i % 10) * 46
        y = MIDDLE_INNER_Y + 11 + (i // 10) * 48
        return (x, y, 44, 44)

    def hair_scrollbar_rect(self):
        # 发型容器内 HAlign=1, Top=10, Width=20, Height=-30+100% = 127
        return (475, MIDDLE_INNER_Y + 16, 20, 127)

    def hair_scrollbar_inner_rect(self):
        # PaddingTop=5, PaddingBottom=5
        return (475, MIDDLE_INNER_Y + 21, 20, 117)

    def hair_handle_rect(self):
        x, y, w, h = self.hair_scrollbar_inner_rect()
        total = max(1, self.hair_content_height())
        view = self.hair_list_inner_height()
        hy = int(y + h * (self.scroll_y / float(total))) - 3
        hh = int(h * (view / float(total))) + 7
        return (x, hy, w, hh)

    def cloth_rect(self, i: int):
        x = i * 46 + (11 if i < 5 else 29)
        return (x, MIDDLE_INNER_Y, 44, 80)

    # ---- 类型页底部控件（UICharacterCreation.MakeClothStylesMenu） ----
    def cloth_armor_container_rect(self):
        return (276, MIDDLE_INNER_Y + 85, 170, 50)

    def cloth_armor_rect(self, i: int):
        """5 个 32x32 小面板：Left=26+0.5*500=276，宽 170，HAlign 0/.25/.5/.75/1。"""
        x = int(276 + (170 - 32) * (i / 4.0))
        return (x, MIDDLE_INNER_Y + 94, 32, 32)

    def cloth_template_container_rect(self):
        return (310, MIDDLE_INNER_Y + 121, 100, 50)

    def cloth_template_rect(self, i: int):
        """3 个模板按钮 32x32：Left=60+0.5*500=310，宽 100，HAlign 0/.5/1。"""
        return (310 + int((100 - 32) * (i / 2.0)),
                MIDDLE_INNER_Y + 130, 32, 32)

    def cloth_voice_prev_rect(self):
        # uIElement4=(100, inner+92, 90, 50)，32x32 VAlign=.5 → inner+101
        return (100, MIDDLE_INNER_Y + 101, 32, 32)

    def cloth_voice_next_rect(self):
        return (158, MIDDLE_INNER_Y + 101, 32, 32)

    def cloth_voice_play_rect(self):
        # 52x52，HAlign/VAlign=.5 于 (100,+92,90,50) → y=inner+91
        return (119, MIDDLE_INNER_Y + 91, 52, 52)

    def cloth_voice_icon_rect(self):
        # UIImage Voice 26x32，居中于 52x52 播放按钮
        px, py, pw, ph = self.cloth_voice_play_rect()
        return (px + (pw - 26) // 2, py + (ph - 32) // 2, 26, 32)

    def cloth_pitch_bar_rect(self):
        # UIColoredSlider 在 uIElement4 内 VAlign=1/Top=-10 → 元素 y=inner+132；
        # DrawValueBar 条框 y=元素 y+10=inner+142，x=inner 内 105（106.5+187-10-178 截断）
        return (105, MIDDLE_INNER_Y + 142, 178, 16)

    def cloth_pitch_hit_rect(self):
        # 条框内缩：(bar_x+3, bar_y+4, 174, 8)
        return (108, MIDDLE_INNER_Y + 146, 174, 8)

    def category_rect(self, cid: int):
        return (10 + cid * 48, PANEL_Y + 4, 44, 44)

    def top_separator_rect(self):
        # 顶栏 inner；VAlign=1,Top=6,宽=-25+100%=475,HAlign=.5,Left=-2.5
        return (10, PANEL_Y + 52, 475, 4)

    def cloth_separator_rect(self):
        # 类型容器：Top=-67,VAlign=1,宽=-38+100%=462,Left=-3
        return (16, MIDDLE_INNER_Y + 86, 462, 4)

    def slider_rect(self, which: int):
        # UIColoredSlider 元素，返回包含滑块手柄的绘制包围盒
        return (140, MIDDLE_INNER_Y + 13 + 30 * which, 210, 34)

    def slider_bar_rect(self, which: int):
        # DrawValueBar 的 ColorBar 条框 (slider_x+22, slider_y+10, 178, 16)
        return (162, MIDDLE_INNER_Y + 23 + 30 * which, 178, 16)

    def slider_hit_rect(self, which: int):
        # val2 = (bar_x+3, bar_y+4, 174, 8)
        return (165, MIDDLE_INNER_Y + 27 + 30 * which, 174, 8)

    def hex_rect(self):
        # UIElement x=260, y=middleInner+126, 100x32
        return (260, MIDDLE_INNER_Y + 126, 100, 32)

    def small_rect(self, i: int):
        return (140 + i * 40, MIDDLE_INNER_Y + 126, 32, 32)

    def info_name_rect(self):
        # middle inner PaddingLeft/Right=10 → (10,inner,480,...)
        # UICharacterNameButton Height=40
        return (10, MIDDLE_INNER_Y, 480, 40)

    def info_difficulty_container_rect(self):
        # Width=0.4*480-4=188, Height=157-50=107, HAlign=0, VAlign=1
        return (10, MIDDLE_INNER_Y + 50, 188, 107)

    def info_difficulty_rect(self, diff: int):
        x, cy, w, ch = self.info_difficulty_container_rect()
        valign = 0.0
        for d, _, _, _, va in INFO_DIFF_SPECS:
            if d == diff:
                valign = va
                break
        bh = ch / 4.0
        y = int(cy + (ch - bh) * valign)
        return (x, y, w, int(bh))

    def info_desc_rect(self):
        # CategoryPanelHighlight HAlign=1, Left=-4, Width=0.6*480-8=280, Height=107
        return (206, MIDDLE_INNER_Y + 50, 280, 107)

    def bottom_rect(self, i: int):
        return (i * 260, BOTTOM_Y, BOTTOM_W, BOTTOM_H)

    # ---- 原版 UIVirtualKeyboard（桌面键鼠模式：outerLayer2 大提交/取消） ----
    def naming_label_rect(self):
        return (12, 98, 476, 37)

    def naming_textbox_rect(self):
        return (12, 129, 476, 37)

    def naming_submit_rect(self):
        return (150, 189, 200, 60)

    def naming_cancel_rect(self):
        return (150, 253, 200, 60)

    # ---------------- 原版提示 / 玩家模板 ----------------
    def _tooltip_text(self):
        if self.drag_slider is not None or self.drag_pitch or self.drag_scroll:
            return None
        if self.hover is None:
            return None
        return TOOLTIPS.get(self.hover)

    def _tooltip_xy(self, tip: str):
        # 原版 Draw：位置 mouse+(16,16)；Y > screenHeight-30 时钳到该值；
        # X > screenWidth-文字宽 时改放 screenWidth-460。
        # 桌宠面板独立窗口只有 500 逻辑像素宽，按窗口边界做同等钳制，
        # 否则最右侧分类按钮的 tooltip 会被窗口裁掉。
        mx, my = getattr(self, "mouse_xy", (0.0, 0.0))
        tx = float(mx) + 16.0
        ty = float(my) + 16.0
        try:
            tw = self._text_width(tip, 16)
        except Exception:
            tw = len(tip) * 16.0
        if ty > LOGICAL_H - 30:
            ty = float(LOGICAL_H - 30)
        if tx > LOGICAL_W - tw:
            tx = float(LOGICAL_W - 460)
        return (tx, ty)

    def _clipboard_get(self) -> str:
        """读剪贴板文本：优先 Win32（带重试），失败回退 Tk；全失败返回空串。"""
        try:
            txt = win32.clipboard_get_text()
            if txt is not None:
                return txt
        except Exception:
            pass
        try:
            return self.win.clipboard_get()
        except Exception:
            return ""

    def _clipboard_set(self, text: str) -> bool:
        """写剪贴板文本：优先 Win32（系统接管内存），失败回退 Tk。"""
        try:
            if win32.clipboard_set_text(text):
                return True
        except Exception:
            pass
        try:
            self.win.clipboard_clear()
            self.win.clipboard_append(text)
            self.win.update_idletasks()
            return True
        except Exception:
            return False

    def _armor_slots(self, variant: int):
        male = character.is_male_variant(int(variant))
        return armor_preview_slots(getattr(self, "armor_preview", 0), male)

    def _player_template(self) -> str:
        """GetPlayerTemplateValues：version=1 的 JSON 模板（颜色带 #）。"""
        ap = self.draft
        d = {
            "version": 1,
            "hairStyle": int(ap.hair),
            "clothingStyle": int(ap.skin_variant),
            "voiceStyle": int(self.voice_variant),
            "voicePitch": round((self.pitch_pos - 0.5) * 2.0, 4),
        }
        keymap = {
            "hairColor": "hair_color", "eyeColor": "eye_color",
            "skinColor": "skin_color", "shirtColor": "shirt_color",
            "underShirtColor": "under_shirt_color",
            "pantsColor": "pants_color", "shoeColor": "shoe_color",
        }
        for k, ck in keymap.items():
            d[k] = "#" + character.rgb_hex(ap.colors.get(ck, (255, 255, 255)))
        return json.dumps(d, ensure_ascii=False, indent=2)

    def _paste_player_template(self, text: str) -> bool:
        # 原版 Click_PastePlayerTemplate：从剪贴板取第一个 { 到最后一个 }，
        # 键名全部小写后大小写不敏感匹配；version 字段只读取不校验值；
        # 发型/体型/语音先按原版有效集合过滤，非法值忽略保留旧值；
        # 处理完调用 Click_CharClothStyle(null,null) → UpdateSelectedGender 试听。
        try:
            s = str(text)
            i = s.find("{")
            j = s.rfind("}")
            if i == -1 or j == -1 or j < i:
                return False
            d = json.loads(s[i:j + 1])
            if not isinstance(d, dict):
                return False
            low = {str(k).lower(): v for k, v in d.items()}
            ap = self.draft
            if "version" in low:
                int(low["version"])
            if "hairstyle" in low:
                v = int(low["hairstyle"])
                if v in character.available_hair_styles():
                    ap.hair = v
                    self.hair_chosen = True
            if "clothingstyle" in low:
                v = int(low["clothingstyle"])
                if v in character.CLOTH_STYLES:
                    ap.skin_variant = v
                    # Player.Male 由 skinVariant 派生
                    ap.male = character.is_male_variant(v)
            if "voicestyle" in low:
                v = int(low["voicestyle"])
                if v in VOICE_ORDER:
                    self.voice_variant = v
            if "voicepitch" in low:
                off = float(low["voicepitch"])
                self.pitch_pos = round((off + 1.0) * 0.5 * 20.0) / 20.0
            keymap = {
                "haircolor": "hair_color", "eyecolor": "eye_color",
                "skincolor": "skin_color", "shirtcolor": "shirt_color",
                "undershirtcolor": "under_shirt_color",
                "pantscolor": "pants_color", "shoecolor": "shoe_color",
            }
            for k, ck in keymap.items():
                if k in low:
                    rgb = parse_hex_original(str(low[k]))
                    if rgb is not None:
                        ap.colors[ck] = rgb
        except Exception:
            return False
        # 原版 Click_PastePlayerTemplate 末尾调用 Click_CharClothStyle(null, null)：
        # 盔甲预览中会先 EquipArmorNone；这里同样卸掉套装预览。
        self.armor_preview = 0
        self._cancel_hair_prewarm()
        self._update_selected_gender()
        if self.page in COLOR_CAT_KEY:
            rgb = tuple(ap.colors.get(COLOR_CAT_KEY[self.page], (255, 255, 255)))
            self.hsl = list(character.rgb_to_scaled_hsl(rgb))
        return True

    def _update_selected_gender(self):
        """原版 UpdateSelectedGender：性别变化时男1/女2自动互换并试听。"""
        old_male = getattr(self, "_old_male_for_voice_auto_switch",
                           bool(self.draft.male))
        if old_male == self.draft.male:
            self._play_voice_preview()
            return
        if self.voice_variant == 1 and old_male:
            self.voice_variant = 2
        elif self.voice_variant == 2 and not old_male:
            self.voice_variant = 1
        self._old_male_for_voice_auto_switch = bool(self.draft.male)
        self._play_voice_preview()

    def _play_voice_preview(self):
        self.voice_play_count = getattr(self, "voice_play_count", 0) + 1
        pos = float(getattr(self, "pitch_pos", 0.5))
        sfx.play_voice_hurt(int(getattr(self, "voice_variant", 1)),
                            round((pos - 0.5) * 2.0, 4),
                            bypass_throttle=True)

    def _randomize_player(self):
        """Click_RandomizePlayer：按原版规则随机发型/五官/肤色/衣服/语音。"""
        ap = self.draft
        old_male = bool(ap.male)
        styles = list(character.available_hair_styles())
        ap.hair = random.choice(styles) if styles else 0
        # 原版随机玩家后 _lastSelectedHairstyle = player.hair
        self.hair_chosen = True

        def rand_scaled_hsl():
            return tuple(character.scaled_hsl_to_rgb(
                random.random(), random.random(), random.random()))

        def rand_color():
            return tuple(max(0, min(255, int(v))) for v in rand_scaled_hsl())

        eye = rand_color()
        while sum(eye) > 300:
            eye = rand_color()
        ap.colors["eye_color"] = eye
        # 肤色：ScaledHsl 之外的专门肤色生成（0.6~1.2 明暗系数，>1 夹到 1）
        num = random.randrange(60, 120) / 100.0
        if num > 1.0:
            num = 1.0
        ap.colors["skin_color"] = (
            int(random.randrange(240, 255) * num),
            int(random.randrange(110, 140) * num),
            int(random.randrange(75, 110) * num),
        )
        for ck in ("hair_color", "shirt_color", "under_shirt_color",
                   "pants_color", "shoe_color"):
            ap.colors[ck] = rand_color()
        ap.skin_variant = random.choice(list(character.CLOTH_STYLES))
        # 语音：按随机前的性别给男1/女2，另有 50% 概率 3；音调保持当前值
        self.voice_variant = 3 if random.randrange(2) == 0 else (
            1 if old_male else 2)
        # 原版按随机发型决定性别；Player.Male setter 通过 AltGenderReference
        # 翻转 skinVariant 来保持性别与发型一致，随后 Click_CharClothStyle +
        # 结尾各调一次 UpdateSelectedGender
        want_male = ap.hair not in FEMALE_HAIR_STYLES
        if character.is_male_variant(ap.skin_variant) != want_male:
            ap.skin_variant = character.alt_gender(ap.skin_variant)
        ap.male = want_male
        self.armor_preview = 0
        ap.sanitize()
        self._cancel_hair_prewarm()
        self._update_selected_gender()
        self._update_selected_gender()
        if self.page in COLOR_CAT_KEY:
            rgb = tuple(ap.colors.get(COLOR_CAT_KEY[self.page], (255, 255, 255)))
            self.hsl = list(character.rgb_to_scaled_hsl(rgb))

    # ---------------- 点击命中 ----------------
    def _hit(self, mx: float, my: float):
        if getattr(self, "naming", False):
            x, y, w, h = self.naming_submit_rect()
            if x <= mx < x + w and y <= my < y + h:
                return ("name_submit", None)
            x, y, w, h = self.naming_cancel_rect()
            if x <= mx < x + w and y <= my < y + h:
                return ("name_cancel", None)
            return None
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
        if self.page == CAT_INFO:
            x, y, w, h = self.info_name_rect()
            if x <= mx < x + w and y <= my < y + h:
                return ("info_name", None)
            for diff, _, _, _, _ in INFO_DIFF_SPECS:
                x, y, w, h = self.info_difficulty_rect(diff)
                if x <= mx < x + w and y <= my < y + h:
                    return ("info_diff", diff)
        elif self.page == CAT_CLOTH:
            # 原版子元素后 Append 者优先命中：play 覆盖 prev/next 的左边
            vx, vy, vw, vh = self.cloth_voice_play_rect()
            if vx <= mx < vx + vw and vy <= my < vy + vh:
                return ("voice", "play")
            vx, vy, vw, vh = self.cloth_voice_prev_rect()
            if vx <= mx < vx + vw and vy <= my < vy + vh:
                return ("voice", "prev")
            vx, vy, vw, vh = self.cloth_voice_next_rect()
            if vx <= mx < vx + vw and vy <= my < vy + vh:
                return ("voice", "next")
            x, y, w, h = self.cloth_pitch_hit_rect()
            if x <= mx < x + w and y <= my < y + h:
                return ("pitch", None)
            for i, name in enumerate(("copy", "paste", "random")):
                x, y, w, h = self.cloth_template_rect(i)
                if x <= mx < x + w and y <= my < y + h:
                    return ("template", name)
            for i in range(len(ARMOR_ICON_SPECS)):
                x, y, w, h = self.cloth_armor_rect(i)
                if x <= mx < x + w and y <= my < y + h:
                    return ("armor", i)
            for i in range(len(character.CLOTH_STYLES)):
                x, y, w, h = self.cloth_rect(i)
                if x <= mx < x + w and y <= my < y + h:
                    return ("cloth", i)
        elif self.page == CAT_HAIR:
            sx, sy, sw, sh = self.hair_scrollbar_rect()
            if sx <= mx < sx + sw and sy <= my < sy + sh:
                hx, hy, hw, hh = self.hair_handle_rect()
                if hx <= mx < hx + hw and hy <= my < hy + hh:
                    return ("scroll_handle", None)
                return ("scroll_track", None)
            vx, vy, vw, vh = self.hair_view()
            if vx <= mx < vx + vw and vy <= my < vy + vh:
                for i in range(len(self.hair_styles)):
                    x, y, w, h = self.hair_button_rect(i)
                    y -= int(round(self.scroll_y))
                    if y + h <= vy or y >= vy + vh:
                        continue
                    if x <= mx < x + w and y <= my < y + h:
                        return ("hair", i)
                return ("hairpad", None)
        elif self.page in COLOR_CAT_KEY:
            for which in range(3):
                x, y, w, h = self.slider_hit_rect(which)
                if x <= mx < x + w and y <= my < y + h:
                    return ("slider", which)
            for i, name in enumerate(("copy", "paste", "random")):
                x, y, w, h = self.small_rect(i)
                if x <= mx < x + w and y <= my < y + h:
                    return ("small", name)
        return None

    # ---------------- 事件 ----------------
    def _open_naming(self, for_create: bool = False):
        # Click_Naming：先清空 _player.name 再开 UIVirtualKeyboard(allowEmpty=true)
        # Click_NamingAndCreating：空名字时打开同一键盘，但 allowEmpty=false
        self.player_name = ""
        self.name_text = ""
        self.naming = True
        self.naming_mode = "create" if for_create else "name"
        self.naming_allow_empty = not for_create
        self._name_tick = 0
        self.hover = None
        self.redraw()

    def _can_submit_name(self) -> bool:
        # UIVirtualKeyboard.TextIsValidForSubmit
        return self.naming_allow_empty or bool(self.name_text.strip())

    def _submit_name(self):
        # OnFinishedNaming / OnFinishedNamingAndCreating：name.Trim()
        if not self._can_submit_name():
            return
        self.player_name = self.name_text.strip()
        mode = self.naming_mode
        self.naming = False
        self._name_tick = 0
        self.hover = None
        if mode == "create":
            self.save()
        else:
            self.redraw()

    def _cancel_naming(self):
        # OnCanceledNaming 只返回上一 UI；Click_Naming 已把名字清空
        self.naming = False
        self.name_text = ""
        self._name_tick = 0
        self.hover = None
        self.redraw()

    def _on_escape(self, event):
        if self._closed:
            return
        if self.naming:
            self._cancel_naming()
        else:
            self.cancel()

    def _on_return(self, event):
        if self._closed:
            return
        if self.naming:
            self._submit_name()
        else:
            self.save()

    def _on_key(self, event):
        if self._closed or not self.naming:
            return
        ks = getattr(event, "keysym", "")
        if ks in ("Return", "KP_Enter", "Escape"):
            return
        if ks == "BackSpace":
            self.name_text = self.name_text[:-1]
            self._name_tick = 0
            self.redraw()
            return
        if (getattr(event, "state", 0) & 0x4) and ks.lower() == "v":
            txt = self._clipboard_get()
            txt = "".join(c for c in str(txt) if c.isprintable())
            self.name_text = (self.name_text + txt)[:20]
            self._name_tick = 0
            self.redraw()
            return
        ch = getattr(event, "char", "")
        if ch and ch.isprintable() and ch not in "\r\n\t" and len(self.name_text) < 20:
            self.name_text += ch
            self._name_tick = 0
            self.redraw()

    def _mouse(self, event):
        return (event.x / self.scale, event.y / self.scale)

    def _on_motion(self, event):
        if self._closed:
            return
        mx, my = self._mouse(event)
        self.mouse_xy = (mx, my)
        if self.drag_slider is not None:
            self._drag_slider_to(mx)
            return
        if self.drag_pitch:
            self._drag_pitch_to(mx)
            return
        if self.drag_scroll:
            self._drag_scroll_to(my)
            return
        if self.drag_win is not None:
            self._drag_window(event)
            return
        hit = self._hit(mx, my)
        if hit != self.hover:
            self.hover = hit
            self.redraw()
        else:
            tip = self._tooltip_text()
            if tip:
                # 原版提示跟随鼠标（mouseX/mouseY + 16）；只移动现有提示 item，
                # 不整窗重绘（避免鼠标一移动就重建全部 Canvas 图元）
                if self._tip_items and self._tip_key == tip:
                    tx, ty = self._tooltip_xy(tip)
                    self._move_tooltip(tx, ty)
                else:
                    self.redraw()

    def _on_click(self, event):
        if self._closed:
            return
        mx, my = self._mouse(event)
        hit = self._hit(mx, my)
        if getattr(self, "naming", False):
            if hit is not None:
                if hit[0] == "name_submit":
                    self._submit_name()
                elif hit[0] == "name_cancel":
                    self._cancel_naming()
            return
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
                # Click_NamingAndCreating：名字为空先走命名键盘（不允许空）
                if not self.player_name:
                    self._open_naming(for_create=True)
                else:
                    self.save()
            else:
                self.cancel()
        elif kind == "info_diff":
            self.info_difficulty = int(val)
            self.redraw()
        elif kind == "hair":
            self.draft.hair = int(self.hair_styles[val])
            self.hair_chosen = True
            self.redraw()
        elif kind == "cloth":
            # 原版 Click_CharClothStyle：盔甲预览中首次点击只卸甲不换体型
            if getattr(self, "armor_preview", 0):
                self.armor_preview = 0
                self.redraw()
                return
            style_id = int(character.CLOTH_STYLES[val])
            self.draft.skin_variant = style_id
            # 原版 Player.Male 是 skinVariant 的派生值（左5男右5女）
            self.draft.male = character.is_male_variant(style_id)
            # 原版 TryAutoAssigningHair：没点过发型前按体型套默认发型
            if not getattr(self, "hair_chosen", False):
                self.draft.hair = DEFAULT_CLOTH_HAIRS.get(
                    style_id, self.draft.hair)
            # 原版 Click_CharClothStyle 结尾 UpdateSelectedGender → 试听
            self._update_selected_gender()
            self.redraw()
        elif kind == "slider":
            self.drag_slider = val
            self._drag_slider_to(mx)
        elif kind == "scroll_handle":
            hx, hy, hw, hh = self.hair_handle_rect()
            self.drag_scroll = True
            self.drag_scroll_off = my - hy
        elif kind == "scroll_track":
            ix, iy, iw, ih = self.hair_scrollbar_inner_rect()
            _, _, _, hh = self.hair_handle_rect()
            total = float(max(1, self.hair_content_height()))
            max_scroll = max(0.0, total - self.hair_list_inner_height())
            num = my - iy - (hh >> 1)
            self.scroll_y = max(0.0, min(max_scroll, num / ih * total))
            self.drag_scroll = True
            self.drag_scroll_off = (hh >> 1)
            self.redraw()
        elif kind == "small":
            if val == "copy":
                self._clipboard_set(self._hex_text())
            elif val == "paste":
                txt = self._clipboard_get()
                rgb = parse_hex_original(txt)
                if rgb is not None:
                    self.hsl = list(character.rgb_to_scaled_hsl(rgb))
                    self._apply_hsl()
            elif val == "random":
                self.hsl = [random.random(), random.random(), random.random()]
                self._apply_hsl()
        elif kind == "armor":
            self.armor_preview = int(val)
            self.redraw()
        elif kind == "template":
            if val == "copy":
                self._clipboard_set(self._player_template())
            elif val == "paste":
                txt = self._clipboard_get()
                if self._paste_player_template(txt):
                    self.redraw()
            elif val == "random":
                self._randomize_player()
                self.redraw()
        elif kind == "voice":
            if val == "prev":
                idx = VOICE_ORDER.index(self.voice_variant)
                self.voice_variant = VOICE_ORDER[(idx - 1) % len(VOICE_ORDER)]
                # 原版 Click_VoiceCycleBack/Forward 切换后都会 PlayVoicePreview
                self._play_voice_preview()
                self.redraw()
            elif val == "next":
                idx = VOICE_ORDER.index(self.voice_variant)
                self.voice_variant = VOICE_ORDER[(idx + 1) % len(VOICE_ORDER)]
                self._play_voice_preview()
                self.redraw()
            elif val == "play":
                # 原版播放 PlayerVoiceID 受伤音效
                self._play_voice_preview()
        elif kind == "pitch":
            self.drag_pitch = True
            self._drag_pitch_to(mx)
        elif kind == "info_name":
            self._open_naming()
        elif kind == "hairpad":
            pass

    def _drag_pitch_to(self, mx: float):
        x, y, w, h = self.cloth_pitch_hit_rect()
        raw = max(0.0, min(1.0, (mx - x) / float(w)))
        # 原版 RemapPitchSliderKnob 四舍五入到 1/20 步长
        self.pitch_pos = round(raw * 20.0) / 20.0
        self.redraw()

    def _drag_slider_to(self, mx: float):
        which = self.drag_slider
        if which is None:
            return
        x, y, w, h = self.slider_hit_rect(which)
        self.hsl = set_hsl_component(self.hsl, which, (mx - x) / float(w))
        self._apply_hsl()

    def _drag_scroll_to(self, my: float):
        ix, iy, iw, ih = self.hair_scrollbar_inner_rect()
        total = float(max(1, self.hair_content_height()))
        max_scroll = max(0.0, total - self.hair_list_inner_height())
        num = my - iy - self.drag_scroll_off
        self.scroll_y = max(0.0, min(max_scroll, num / ih * total))
        self.redraw()

    def _on_drag(self, event):
        if self._closed:
            return
        if self.drag_slider is not None:
            mx, _ = self._mouse(event)
            self._drag_slider_to(mx)
        elif self.drag_scroll:
            _, my = self._mouse(event)
            self._drag_scroll_to(my)
        elif self.drag_win is not None:
            self._drag_window(event)

    def _on_release(self, event):
        self.drag_slider = None
        self.drag_win = None
        had_pitch = self.drag_pitch
        self.drag_pitch = False
        if self.drag_scroll:
            self.drag_scroll = False
            self.redraw()
        elif had_pitch:
            self.redraw()

    def _on_wheel(self, event):
        if self._closed or self.naming or self.page != CAT_HAIR:
            return
        delta = -1 if getattr(event, "delta", 0) > 0 else 1
        max_scroll = max(0, self.hair_content_height() - self.hair_list_inner_height())
        self.scroll_y = max(0.0, min(float(max_scroll), self.scroll_y + delta * 48))
        self.redraw()

    # ---------------- 预览动画 ----------------
    def _schedule_anim(self):
        if self._closed:
            return
        try:
            self._anim_id = self.win.after(70, self._tick_anim)
        except Exception:
            self._anim_id = None

    def _tick_anim(self):
        self._anim_id = None
        if self._closed:
            return
        if getattr(self, "naming", False):
            # UITextBox 光标：40 帧周期亮 21 帧；70ms tick 下每 5 tick 翻转一次
            self._name_tick += 1
            if self._name_tick % 5 == 0:
                self.redraw()
            self._schedule_anim()
            return
        self.anim_row = 6 + ((self.anim_row - 6 + 1) % 14)
        self._update_preview()
        if (self.page == CAT_CLOTH and self.hover and
                self.hover[0] == "cloth"):
            # 原版 UIClothStyleButton.MouseOver 会 SetAnimated(true)
            self.redraw()
        self._schedule_anim()

    def _preview_image(self):
        # 原版 UICharacter 预览：UICharacter 按 6..19 循环行走帧，scale=1.5；
        # PreparePreview_Main 每次绘制前 UpdatePreviewItems 把当前性别护甲套上
        armor = self._armor_slots(self.draft.skin_variant)
        frame = player_rig.preview_row(self.draft, self.anim_row, armor=armor)
        if frame is None:
            return None
        w = int(round(FW * PREVIEW_SCALE))
        h = int(round(FH * PREVIEW_SCALE))
        return frame.resize((w, h), Image.NEAREST)

    def _preview_key(self):
        ap = self.draft
        return ("preview", self.anim_row, ap.hair, ap.skin_variant,
                tuple(ap.colors[k] for k in character.COLOR_KEYS),
                self._armor_slots(ap.skin_variant))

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
        return "#" + character.rgb_hex(self.draft.colors.get(key, (255, 255, 255)))

    def _cat_color(self, cid: int):
        if cid == CAT_HAIR or cid == CAT_HAIRCOLOR:
            return tuple(self.draft.colors["hair_color"])
        key = COLOR_CAT_KEY.get(cid)
        if key:
            return tuple(self.draft.colors[key])
        return (255, 255, 255)

    def _category_icon(self, cid: int) -> Image.Image:
        cache = getattr(self, "_cat_icon_cache", None)
        if cache is None:
            cache = {}
            self._cat_icon_cache = cache
        colors = self.draft.colors
        if cid == CAT_CLOTH:
            dep = tuple(colors[k] for k in character.COLOR_KEYS)
        elif cid in (CAT_HAIR, CAT_HAIRCOLOR):
            dep = tuple(colors["hair_color"])
        else:
            key_name = COLOR_CAT_KEY.get(cid)
            dep = tuple(colors.get(key_name, (255, 255, 255))) if key_name else ()
        ckey = (cid, dep)
        got = cache.get(ckey)
        if got is not None:
            return got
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
            cache[ckey] = out
            return out
        name = CATEGORY_ICONS.get(cid)
        if not name:
            out = Image.new("RGBA", (30, 30), (0, 0, 0, 0))
            cache[ckey] = out
            return out
        base = tint_rgba(ui_tex(name), self._cat_color(cid))
        if cid == CAT_HAIR:
            mid = ui_tinted("hairstyle_arrow.png", (255, 255, 255), 255)
            out = Image.new("RGBA", base.size, (0, 0, 0, 0))
            # 原版 UIColoredImageButton：底图→…→middle(箭头)→texture(染发)
            out.alpha_composite(mid, ((base.width - mid.width) // 2,
                                      (base.height - mid.height) // 2))
            out.alpha_composite(base, (0, 0))
            cache[ckey] = out
            return out
        if cid == CAT_EYE:
            mid = ui_tinted("coloreyeback.png", (255, 255, 255), 255)
            out = Image.new("RGBA", base.size, (0, 0, 0, 0))
            out.alpha_composite(mid, (0, 0))
            out.alpha_composite(base, (0, 0))
            cache[ckey] = out
            return out
        cache[ckey] = base
        return base

    def _text_width(self, s, px=14, bold=False) -> int:
        try:
            f = self._measure_font(px, bold)
            return int(f.measure(s) / max(self.scale, 1e-6))
        except Exception:
            return int(len(str(s)) * px)

    def _draw_naming(self):
        """桌面键鼠模式 UIVirtualKeyboard：标题 / 透明居中文本框 / 提交 / 取消。"""
        W, H = LOGICAL_W, LOGICAL_H
        backdrop = Image.new("RGBA", (W, H), (8, 12, 28, 196))
        self._blit(("naming_bg",), backdrop, 0, 0)
        lx, ly, lw, lh = self.naming_label_rect()
        self._text(W / 2.0, ly + lh / 2.0, NAME_INPUT_TITLE, px=28,
                   fill="#ffffff")
        tx, ty, tw, th = self.naming_textbox_rect()
        # UITextBox(0.78f, large): 文本颜色 Color.Lerp(White, tileColor, .2)
        tc = "#f2f2f2"
        self._text(W / 2.0, ty + th / 2.0, self.name_text, px=29, fill=tc)
        if (self._name_tick // 5) % 2 == 0:
            # 光标画在文本右侧（不参与居中，避免输入时文字左右跳动）
            cx = W / 2.0 + self._text_width(self.name_text, 29) / 2.0
            self._text(cx, ty + th / 2.0 + 2, "|", px=29, fill=tc,
                       anchor="w")
        for rect, label, hit in (
                (self.naming_submit_rect(), NAME_SUBMIT, ("name_submit", None)),
                (self.naming_cancel_rect(), NAME_CANCEL, ("name_cancel", None))):
            sx, sy, sw, sh = rect
            hovered = self.hover == hit
            self._text(sx + sw / 2.0, sy + sh / 2.0, label,
                       px=32 if hovered else 27,
                       fill="#ffffff" if hovered else "#c0c0c0")

    def _move_tooltip(self, tx: float, ty: float):
        items = getattr(self, "_tip_items", None)
        if not items:
            return
        sx, sy = self.S(tx), self.S(ty)
        r = max(1, self.S(1))
        offs = [(-r, 0), (r, 0), (0, -r), (0, r),
                (-r, -r), (r, -r), (-r, r), (r, r)]
        try:
            if len(items) == 9:
                for i, (dx, dy) in enumerate(offs):
                    self.canvas.coords(items[i], sx + dx, sy + dy)
                self.canvas.coords(items[8], sx, sy)
            else:
                self.canvas.coords(items[-1], sx, sy)
            self._tip_pos = (tx, ty)
        except Exception:
            pass

    def _pitch_bar_image(self, hovered: bool) -> Image.Image:
        cache = getattr(self, "_pitch_bar_cache", None)
        if cache is None:
            cache = {}
            self._pitch_bar_cache = cache
        key = (round(self.pitch_pos, 4), bool(hovered))
        got = cache.get(key)
        if got is None:
            got = self._value_bar_image(
                190, 5, 10, self.pitch_pos, get_voice_pitch_color_at, hovered)
            if len(cache) > 64:
                cache.clear()
            cache[key] = got
        return got

    def _prepare_frame(self):
        """先把本帧所有耗时的 PIL 贴图算好，再清空 Canvas 重绘。

        这样窗口在合成期间一直保留上一帧完整画面，不会出现 Canvas 已清空、
        主线程还在算贴图时的黑块；同时让后续 _draw_* 全部走缓存命中。
        """
        if getattr(self, "naming", False):
            return
        try:
            self._preview_image()
        except Exception:
            pass
        if self.page == CAT_CLOTH:
            for i, variant in enumerate(character.CLOTH_STYLES):
                row = self.anim_row if self.hover == ("cloth", i) else 0
                try:
                    self._cloth_preview(variant, row)
                except Exception:
                    pass
            hovered_pitch = (self.hover == ("pitch", None) or
                             getattr(self, "drag_pitch", False))
            try:
                self._pitch_bar_image(hovered_pitch)
            except Exception:
                pass
        elif self.page in COLOR_CAT_KEY:
            for w in range(3):
                try:
                    self._slider_image(w)
                except Exception:
                    pass
        for cid in range(10):
            try:
                self._category_icon(cid)
            except Exception:
                pass

    def redraw(self):
        if self._closed:
            return
        # 先算贴图再清屏，避免清屏后卡在合成阶段露出黑块
        self._prepare_frame()
        self.canvas.delete("all")
        self._items = []
        self._scene_id = getattr(self, "_scene_id", 0) + 1
        self._tip_items = []
        self._tip_key = None
        self._tip_pos = None
        if getattr(self, "naming", False):
            self._draw_naming()
            return
        # 1) 主面板（UIPanel：原版 PanelBackground/PanelBorder 九宫格，
        #    BackgroundColor = (33,43,79)*0.8f）
        panel = make_panel(PANEL_W, PANEL_H, bg_rgb=MAIN_PANEL_RGB,
                           bg_alpha=MAIN_PANEL_ALPHA, border=True)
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

        # 4.5) 顶栏底部分隔线 UIHorizontalSeparator (10,130,475,4)
        sx, sy, sw, sh = self.top_separator_rect()
        self._blit(("topsep",), make_separator(sw), sx, sy)

        # 5) 底部 返回 / 创建
        self._draw_bottom_buttons()

        # 6) 原版鼠标悬停提示（在所有控件之上，位置 mouse+(16,16)）
        tip = self._tooltip_text()
        if tip:
            tx, ty = self._tooltip_xy(tip)
            self._tip_items = self._text(tx, ty, tip, px=16, anchor="nw",
                                         fill="#ffffff")
            self._tip_key = tip
            self._tip_pos = (tx, ty)

    def _draw_categories(self):
        for cid in range(10):
            x, y, w, h = self.category_rect(cid)
            hovered = self.hover == ("cat", cid)
            selected = self.page == cid
            # UIColoredImageButton：Color.White * (hover ? 1 : 0.4)
            tint = mul_color((255, 255, 255), 255, 1.0 if hovered else 0.4)
            self._blit(("catbg", cid, tint),
                       ui_tinted("categorypanel.png", tint[:3], tint[3]), x, y)
            # 原版顺序：底图 → hover 边框 → selected 高亮 → 图标
            if hovered:
                bd = ui_tinted("categorypanelborder.png", (255, 255, 255), 255)
                self._blit(("catbd", cid), bd,
                           x + (w - bd.width) // 2, y + (h - bd.height) // 2)
            if selected:
                hl = ui_tinted("categorypanelhighlight.png", (255, 255, 255), 255)
                self._blit(("cathl", cid), hl,
                           x + (w - hl.width) // 2, y + (h - hl.height) // 2)
            icon = self._category_icon(cid)
            if cid == CAT_CLOTH:
                dep = tuple(self.draft.colors[k] for k in character.COLOR_KEYS)
            elif cid in (CAT_HAIR, CAT_HAIRCOLOR):
                dep = tuple(self.draft.colors["hair_color"])
            else:
                _k = COLOR_CAT_KEY.get(cid)
                dep = tuple(self.draft.colors.get(_k, (255, 255, 255))) if _k else ()
            ikey = ("caticon", cid, dep)
            self._blit(ikey, icon,
                       x + (w - icon.width) // 2, y + (h - icon.height) // 2)

    def _draw_bottom_buttons(self):
        for i, (label, name) in enumerate(((TEXT_BACK, "cancel"), (TEXT_CREATE, "save"))):
            x, y, w, h = self.bottom_rect(i)
            hovered = self.hover == ("bottom", name)
            if hovered:
                # FadedMouseOver：背景 (73,94,171)、边框 OurFavoriteColor
                img = make_panel(w, h, bg_rgb=BOTTOM_HOVER_RGB, bg_alpha=255,
                                 border=True, border_rgb=OUR_FAVORITE_RGB)
            else:
                # FadedMouseOut：背景 (63,82,151)*0.8f、边框黑
                img = make_panel(w, h, bg_rgb=BOTTOM_BG_RGB, bg_alpha=BOTTOM_BG_ALPHA,
                                 border=True, border_rgb=(0, 0, 0))
            self._blit(("bottom", i, hovered), img, x, y)
            self._text(x + w / 2.0, y + h / 2.0, label, px=27,
                       fill="#ffffff", bold=True)

    def _draw_info_page(self):
        # 信息容器 inner (10,137,480,157)
        # 1) 角色名字按钮 (10,137,480,40)
        nx, ny, nw, nh = self.info_name_rect()
        hovered_name = self.hover == ("info_name", None)
        base = make_spliced("categorypanel.png", nw, nh, 10, (127, 127, 127), 127)
        self._blit(("info_name_bg",), base, nx, ny)
        if hovered_name:
            bd = make_spliced("categorypanelborder.png", nw, nh, 10,
                              (255, 255, 255), 255)
            self._blit(("info_name_bd",), bd, nx, ny)
        title = NAME_TITLE
        value = self.player_name if getattr(self, "player_name", "") else NAME_EMPTY
        value_fill = "#ffffff" if getattr(self, "player_name", "") else "#808080"
        ty = ny + nh / 2.0 - 2
        self._text(nx + 10, ty, title, px=16, anchor="w",
                   fill="#ffffff")
        tw = self._text_width(title, 16)
        # UICharacterNameButton：空名字灰色 Color.Gray (128,128,128)
        self._text(nx + 10 + tw + 20, ty, value, px=16, anchor="w",
                   fill=value_fill)

        # 2) 四个难度按钮（原版 PanelGrayscale 九宫格 + 颜色乘法）
        for diff, label, color, _, _ in INFO_DIFF_SPECS:
            x, y, w, h = self.info_difficulty_rect(diff)
            hovered = self.hover == ("info_diff", diff)
            selected = self.info_difficulty == diff
            # Color.Lerp(Black, color, 0.8f) * 0.5f：Lerp 保留 A=255，*0.5 后 A=127
            lerp_black = tuple(int(c * 0.8) for c in color)
            bg = (tuple(int(c * 0.5) for c in lerp_black) + (int(255 * 0.5),))
            base = make_spliced("panelgrayscale.png", w, h, 10,
                                bg[:3], bg[3])
            self._blit(("diff_bg", diff), base, x, y)
            if selected:
                num = 5 if h < 30 else 7
                lerp = tuple(int(c + (255 - c) * 0.7) for c in color)
                sel = tuple(int(c * 0.5) for c in lerp) + (int(255 * 0.5),)
                # DrawSplicedPanel 把 178x16 自动扩成 178x20，仍画在 (x+5, y+3)
                hi = make_spliced("panelgrayscale.png", w - num * 2,
                                  h - num * 2, 10, sel[:3], sel[3])
                self._blit(("diff_sel", diff), hi, x + num, y + num - 2)
            if hovered:
                bd = make_spliced("categorypanelborder.png", w, h, 10,
                                  (255, 255, 255), 255)
                self._blit(("diff_bd", diff), bd, x, y)
            self._text(x + w / 2.0, y + 5, label, px=14, anchor="n",
                       fill="#ffffff")

        # 3) 描述面板：CategoryPanelHighlight，LightGray * 0.7f，内文 Padding 20
        dx, dy, dw, dh = self.info_desc_rect()
        desc_bg = make_spliced("categorypanelhighlight.png", dw, dh, 10,
                               (147, 147, 147), 178)
        self._blit(("info_desc_bg",), desc_bg, dx, dy)
        desc = ""
        for diff, _, _, d, _ in INFO_DIFF_SPECS:
            if diff == self.info_difficulty:
                desc = d
                break
        # UIText：Height=100%、VAlign=.5 但 TextOriginY=0（顶对齐），
        # Top=15px 且 DrawSelf 非 large 偏移 -2 → 文本顶边在描述面板 dy+13；
        # 水平方向 TextOriginX=.5 在左右 Padding 20 的 inner 内居中成块
        self._text(dx + dw / 2.0, dy + 13, desc, px=15, anchor="n",
                   fill="#ffffff", width=dw - 40)

    def _cloth_effective_hair(self, variant: int) -> int:
        if getattr(self, "hair_chosen", False):
            return int(self.draft.hair)
        return int(DEFAULT_CLOTH_HAIRS.get(int(variant), self.draft.hair))

    def _cloth_preview(self, variant: int, body_row: int = 0) -> Image.Image | None:
        cache = getattr(self, "_cloth_preview_cache", None)
        if cache is None:
            cache = {}
            self._cloth_preview_cache = cache
        eff_hair = self._cloth_effective_hair(variant)
        male = character.is_male_variant(int(variant))
        armor = armor_preview_slots(getattr(self, "armor_preview", 0), bool(male))
        colors = tuple(self.draft.colors[k] for k in character.COLOR_KEYS)
        ckey = (int(variant), int(body_row), int(eff_hair), male, colors, armor)
        if ckey in cache:
            return cache[ckey]
        ch = self.draft.copy()
        ch.skin_variant = int(variant)
        ch.male = male
        ch.hair = eff_hair
        ch.custom = True
        # PreparePreview_ClothStyle 同样先 UpdatePreviewItems：缩略图也套当前护甲
        fr = player_rig.compose_custom_frame(ch, body_row=body_row, armor=armor)
        # PreparePreview_ClothStyle：direction = (player.Male ? 1 : -1)
        # 女体型缩略图朝左，水平镜像整帧（帧中心就是按钮中心）
        if fr is not None and not ch.male:
            fr = fr.transpose(Image.FLIP_LEFT_RIGHT)
        if len(cache) > 800:
            cache.clear()
        cache[ckey] = fr
        return fr

    def _draw_cloth_page(self):
        for i, variant in enumerate(character.CLOTH_STYLES):
            x, y, w, h = self.cloth_rect(i)
            hovered = self.hover == ("cloth", i)
            selected = self.draft.skin_variant == variant
            # UIClothStyleButton：CategoryPanel Color.White * 0.5f
            tint = mul_color((255, 255, 255), 255, 0.5)
            base = make_spliced("categorypanel.png", w, h, 10,
                                tint[:3], tint[3])
            self._blit(("clothbg", i), base, x, y)
            if selected:
                hl = make_spliced("categorypanelhighlight.png", w - 6, h - 6, 10,
                                  (255, 255, 255), 255)
                self._blit(("clothhl", i), hl, x + 3, y + 3)
            if hovered:
                bd = make_spliced("categorypanelborder.png", w, h, 10,
                                  (255, 255, 255), 255)
                self._blit(("clothbd", i), bd, x, y)
            row = self.anim_row if hovered else 0
            fr = self._cloth_preview(variant, row)
            if fr is not None:
                key = ("clothchar", variant, self._cloth_effective_hair(variant),
                       row, character.is_male_variant(variant),
                       tuple(self.draft.colors[k] for k in character.COLOR_KEYS),
                       armor_preview_slots(getattr(self, "armor_preview", 0),
                                           character.is_male_variant(variant)))
                # UICharacter 默认 59x58 居中于 44x80 按钮：帧左上 = 按钮左上 + (2,9)
                self._blit(key, fr, x + 2, y + 9)
        self._draw_cloth_bottom()

    @staticmethod
    def _build_head_icon(style: int, v: int, skin, eye, hair) -> Image.Image:
        out = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
        out.alpha_composite(player_rig._strip_t(0, 0, tuple(skin), v))
        out.alpha_composite(player_rig._strip_t(1, 0, (255, 255, 255), v))
        out.alpha_composite(player_rig._strip_t(2, 0, tuple(eye), v))
        if style > 0:
            hf = player_rig._hair_frame(style, 0)
            if hf is not None:
                hf = hf.crop((0, 0, min(FW, hf.width), min(FH - 1, hf.height)))
                dx, dy = 0, 0
                if style == 163:
                    dy = -2
                elif style == 164:
                    dx = -2
                hair_img = tint_rgba(hf, tuple(hair))
                # row0 高 55（bodyFrame.Height-1），负偏移用裁切叠加
                comp_clip(out, hair_img, dx, dy)
        return out

    def _head_icon(self, style: int) -> Image.Image:
        """UIHairStyleButton 里的头：DrawPlayerHead 原尺寸 40x56 第 0 帧。

        原版不裁剪 bbox、不缩放：按钮中心 + (-5,-5) 传位置，
        最终头部帧 top-left = 按钮中心 + (-21,-19)，头发 row0 高 55，
        style 163 偏移 (0,-2)、164 偏移 (-2,0)。
        """
        ap = self.draft
        v = int(ap.skin_variant)
        c = ap.colors
        cache = getattr(self, "_head_icon_cache", None)
        if cache is None:
            cache = {}
            self._head_icon_cache = cache
        skin, eye, hair = (tuple(c["skin_color"]), tuple(c["eye_color"]),
                           tuple(c["hair_color"]))
        hkey = (int(style), v, skin, eye, hair)
        got = cache.get(hkey)
        if got is not None:
            return got
        out = self._build_head_icon(int(style), v, skin, eye, hair)
        if len(cache) > 1200:
            cache.clear()
        cache[hkey] = out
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
            hovered = self.hover == ("hair", i)
            selected = int(self.draft.hair) == int(style)
            # UIImageButton：Color.White * (hover ? 1 : 0.4)
            tint = mul_color((255, 255, 255), 255, 1.0 if hovered else 0.4)
            button = ui_tinted("categorypanel.png", tint[:3], tint[3])
            ox, oy = bx - vx, by - vy
            comp_clip(layer, button, ox, oy)
            # UIHairStyleButton 顺序：底图 → selected 高亮 → hover 边框 → 头部
            if selected:
                hl = ui_tinted("categorypanelhighlight.png", (255, 255, 255), 255)
                comp_clip(layer, hl,
                          bx + (bw - hl.width) // 2 - vx,
                          by + (bh - hl.height) // 2 - vy)
            if hovered:
                bd = ui_tinted("categorypanelborder.png", (255, 255, 255), 255)
                comp_clip(layer, bd,
                          bx + (bw - bd.width) // 2 - vx,
                          by + (bh - bd.height) // 2 - vy)
            head = self._head_icon(style)
            # DrawPlayerHead 最终 top-left = 按钮中心 + (-21,-19) = 按钮左上 + (1,3)
            comp_clip(layer, head, ox + 1, oy + 3)
        return layer

    @staticmethod
    def _draw_bar(canvas: Image.Image, tex: Image.Image, rect, tint=(255, 255, 255), alpha=255):
        """UIScrollbar.DrawBar：上 6px、中段 stretch、下 6px 九宫格。"""
        x, y, w, h = [int(v) for v in rect]
        tw, th = tex.size
        # 上 6px、中段整段拉伸、下 6px（来源 Scrollbar.png 20x16）
        for (sx, sy, sw, sh), (dx, dy, dw, dh) in [
            ((0, 0, tw, 6), (x, y - 6, w, 6)),
            ((0, 6, tw, th - 12), (x, y, w, h)),
            ((0, th - 6, tw, 6), (x, y + h, w, 6)),
        ]:
            if dw <= 0 or dh <= 0:
                continue
            piece = tex.crop((sx, sy, sx + sw, sy + sh))
            piece = _resize_piece(piece, dw, dh)
            piece = tint_rgba(piece, tint, alpha)
            comp_clip(canvas, piece, dx, dy)

    def _scrollbar_image(self) -> Image.Image:
        cache = getattr(self, "_sb_cache", None)
        if cache is None:
            cache = {}
            self._sb_cache = cache
        hx, hy, hw, hh = self.hair_handle_rect()
        active = self.drag_scroll or self.hover == ("scroll_handle", None)
        skey = (int(round(self.scroll_y)), bool(active))
        got = cache.get(skey)
        if got is not None:
            return got
        # 滚动条元素 (475,153,20,127)；DrawBar 上下各向外画 6px，所以画布从 y=145 起
        el_x, el_y, el_w, el_h = self.hair_scrollbar_rect()
        top = el_y - 8  # 145，足够容纳轨道/手柄的 6px 外沿
        bottom = el_y + el_h + 8
        canvas = Image.new("RGBA", (el_w, bottom - top), (0, 0, 0, 0))
        # 轨道：Scrollbar.png 画在元素尺寸 (20,127)，本地 y = el_y - top
        self._draw_bar(canvas, ui_tex("scrollbar.png"),
                       (0, el_y - top, el_w, el_h), (255, 255, 255), 255)
        # 手柄：ScrollbarInner.png，Color.White * (拖动/悬停 ? 1 : 0.85)
        tint = mul_color((255, 255, 255), 255, 1.0 if active else 0.85)
        self._draw_bar(canvas, ui_tex("scrollbarinner.png"),
                       (hx - el_x, hy - top, hw, hh), tint[:3], tint[3])
        if len(cache) > 96:
            cache.clear()
        cache[skey] = (canvas, el_x, top)
        return cache[skey]

    def _draw_hair_page(self):
        vx, vy, vw, vh = self.hair_view()
        layer = self._render_hair_viewport()
        key = ("hairview", self.draft.hair, self.draft.skin_variant,
               self.draft.male,
               tuple(self.draft.colors[k] for k in character.COLOR_KEYS),
               int(round(self.scroll_y)), self.hover)
        self._blit(key, layer, vx, vy)
        sb, sbx, sby = self._scrollbar_image()
        sbkey = ("hairscroll", int(round(self.scroll_y)), self.drag_scroll,
                 self.hover == ("scroll_handle", None))
        self._blit(sbkey, sb, sbx, sby)

    def _value_bar_image(self, canvas_w: int, bx: int, by: int, pos: float,
                         color_fn, hovered: bool) -> Image.Image:
        """UIColoredSlider.DrawValueBar 通用绘制（ColorBar 178x16 + 167 blip + knob）。"""
        out = Image.new("RGBA", (canvas_w, 34), (0, 0, 0, 0))
        out.alpha_composite(ui_tex("colorbar.png"), (bx, by))
        # ColorBlip 是全不透明 2x8 白色像素，乘色后等价于纯色 2x8 色块：
        # 一次性生成整条渐变条，避免 167 次 tint_rgba + alpha_composite
        row = []
        for i in range(167):
            c = color_fn(i / 167.0)
            px = (int(c[0]), int(c[1]), int(c[2]), 255)
            row.append(px)
            row.append(px)
        strip = Image.new("RGBA", (334, 1))
        strip.putdata(row)
        strip = strip.resize((334, 8), Image.NEAREST)
        out.alpha_composite(strip, (bx + 5, by + 4))
        if hovered:
            hl = ui_tinted("slider_highlight.png", OUR_FAVORITE_RGB, 255)
            out.alpha_composite(hl, (bx, by))
        pos = max(0.0, min(1.0, float(pos)))
        knob = ui_tex("colorslider.png")
        cx = bx + 5 + 167 * pos
        cy = by + 4 + 4
        kx = int(round(cx - knob.width / 2.0))
        ky = int(round(cy - knob.height / 2.0))
        comp_clip(out, knob, kx, ky)
        return out

    def _slider_image(self, which: int) -> Image.Image:
        # UIColoredSlider.DrawSelf：滑块元素 (140,150+30w,210)
        # DrawValueBar：ColorBar 178x16 画在 (slider_x+22, slider_y+10)
        hovered = self.hover == ("slider", which) or self.drag_slider == which
        key = ("slider", int(which), tuple(round(v, 5) for v in self.hsl), bool(hovered))
        cache = getattr(self, "_slider_img_cache", None)
        if cache is None:
            cache = {}
            self._slider_img_cache = cache
        got = cache.get(key)
        if got is None:
            got = self._value_bar_image(
                210, 22, 10, self.hsl[which],
                lambda t, w=which: get_slider_color_at(self.hsl, w, t), hovered)
            if len(cache) > 96:
                cache.clear()
            cache[key] = got
        return got

    def _draw_cloth_small_button(self, key, x, y, icon_name, hovered,
                                 icon_tint=(255, 255, 255)):
        w = h = 32
        tint = mul_color((255, 255, 255), 255, 1.0 if hovered else 0.4)
        self._blit(("smallbg", key, tint),
                   ui_tinted("smallpanel.png", tint[:3], tint[3]), x, y)
        if hovered:
            self._blit(("smallbd", key),
                       ui_tinted("smallpanelborder.png", (255, 255, 255), 255), x, y)
        icon = ui_tinted(icon_name, icon_tint, 255)
        self._blit(("smallicon", key, icon_tint), icon,
                   x + (w - icon.width) // 2, y + (h - icon.height) // 2)

    def _draw_cloth_bottom(self):
        # 5 个套装预览小按钮（Item 271 按发色 SetColor(hairColor)）
        hair_rgb = tuple(self.draft.colors.get("hair_color", (255, 255, 255)))
        for i, (fname, use_hair, _halign) in enumerate(ARMOR_ICON_SPECS):
            x, y, _, _ = self.cloth_armor_rect(i)
            hovered = self.hover == ("armor", i)
            self._draw_cloth_small_button(
                ("armor", i), x, y, fname, hovered,
                hair_rgb if use_hair else (255, 255, 255))
        # 3 个模板按钮 Copy / Paste / Randomize
        tpl_icons = ("copy.png", "paste.png", "randomize.png")
        tpl_names = ("copy", "paste", "random")
        for i, (fname, name) in enumerate(zip(tpl_icons, tpl_names)):
            x, y, _, _ = self.cloth_template_rect(i)
            self._draw_cloth_small_button(
                ("template", name), x, y, fname,
                self.hover == ("template", name))
        # 语音上一个 / 下一个：TexturePackButtons 右下帧，hover 叠 outline
        base = ui_tex("texturepackbuttons.png")
        outline = ui_tex("texturepackbuttonsoutline.png")
        for name, rect, col in (
                ("prev", self.cloth_voice_prev_rect(), 0),
                ("next", self.cloth_voice_next_rect(), 1)):
            x, y, _, _ = rect
            hovered = self.hover == ("voice", name)
            frame = base.crop((col * 32, 32, col * 32 + 32, 64))
            self._blit(("voicebtn", name, hovered), frame, x, y)
            if hovered:
                ov = tint_rgba(outline.crop((col * 32, 32, col * 32 + 32, 64)),
                               OUR_FAVORITE_RGB, 255)
                self._blit(("voicebtnout", name), ov, x, y)
        # 播放按钮：52x52 内含 44x44 CategoryPanel + Voice 图标 + 数字
        px, py, pw, ph = self.cloth_voice_play_rect()
        hovered_play = self.hover == ("voice", "play")
        bgx, bgy = px + (pw - 44) // 2, py + (ph - 44) // 2
        tint = mul_color((255, 255, 255), 255, 1.0 if hovered_play else 0.4)
        self._blit(("voiceplaybg", tint),
                   ui_tinted("categorypanel.png", tint[:3], tint[3]), bgx, bgy)
        if hovered_play:
            self._blit(("voiceplaybd",),
                       ui_tinted("categorypanelborder.png", (255, 255, 255), 255),
                       bgx, bgy)
        vx, vy, vw, vh = self.cloth_voice_icon_rect()
        vcol = VOICE_COLORS.get(self.voice_variant, VOICE_COLORS[1])
        voice_icon = ui_tinted("voice.png", vcol, 255)
        self._blit(("voiceicon", vcol), voice_icon, vx, vy)
        num = str(self.voice_variant)
        self._text(px + pw - 12, py + ph - 6, num, px=14, anchor="se",
                   fill="#ffffff", shadow=True)
        # 音调滑块：条框 y=inner+142；绘制画布 bar 偏移 +10 → 画布 y=inner+132
        hovered_pitch = (self.hover == ("pitch", None) or
                         getattr(self, "drag_pitch", False))
        pkey = (round(self.pitch_pos, 4), bool(hovered_pitch))
        img = self._pitch_bar_image(hovered_pitch)
        self._blit(("pitchslider", pkey[0], hovered_pitch),
                   img, 100, MIDDLE_INNER_Y + 132)
        # 分隔线最后画（原版最后 Append，盖在底部控件之上）
        sx, sy, sw, sh = self.cloth_separator_rect()
        self._blit(("clothsep",), make_separator(sw), sx, sy)

    def _draw_color_page(self):
        # HSL 菜单：外层 220x158 居中；内 UIPanel Top=10 → 局部 (140, MIDDLE_INNER_Y+10)
        panel = make_panel(220, 104, border=True)
        self._blit(("hsl_panel",), panel, 140, MIDDLE_INNER_Y + 10)
        for which in range(3):
            x, y, w, h = self.slider_rect(which)
            img = self._slider_image(which)
            hovered = self.hover == ("slider", which) or self.drag_slider == which
            key = ("slider", which, tuple(round(v, 5) for v in self.hsl),
                   hovered)
            self._blit(key, img, x, y)
        # HEX 面板 (260,263,100,32)，默认 UIPanel 底色
        hx, hy, hw, hh = self.hex_rect()
        hexp = make_panel(hw, hh, border=True)
        self._blit(("hexpanel",), hexp, hx, hy)
        self._text(hx + hw / 2.0, hy + hh / 2.0, self._hex_text(),
                   px=16, fill="#ffffff")
        # Copy / Paste / Randomize（32x32 小面板，原版 UIColoredImageButton）
        labels = ("copy", "paste", "random")
        icon_files = {"copy": "copy.png", "paste": "paste.png",
                      "random": "randomize.png"}
        for i, name in enumerate(labels):
            x, y, w, h = self.small_rect(i)
            hovered = self.hover == ("small", name)
            tint = mul_color((255, 255, 255), 255, 1.0 if hovered else 0.4)
            self._blit(("smallbg", i, tint),
                       ui_tinted("smallpanel.png", tint[:3], tint[3]), x, y)
            if hovered:
                self._blit(("smallbd", i),
                           ui_tinted("smallpanelborder.png", (255, 255, 255), 255), x, y)
            icon = ui_tinted(icon_files[name], (255, 255, 255), 255)
            self._blit(("smallicon", name), icon,
                       x + (w - icon.width) // 2, y + (h - icon.height) // 2)


def open_panel(pet, create_new: bool = False, on_cancel=None,
               return_to_select: bool = False):
    """打开外观面板；已有面板先关掉再开。"""
    old = getattr(pet, "_char_creator_panel", None)
    if old is not None:
        try:
            old.close()
        except Exception:
            pass
    panel = CharacterCreatorPanel(pet, create_new=create_new,
                                  on_cancel=on_cancel,
                                  return_to_select=return_to_select)
    pet._char_creator_panel = panel
    return panel