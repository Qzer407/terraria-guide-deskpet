# -*- coding: utf-8 -*-
"""《泰拉瑞亚》原版主背包弹窗（右键菜单「背包」）。

逐项对照原版反编译源码与官方简体中文字符串：

* `Terraria/Main.cs` `DrawInventory()`：
  - 标题 `Lang.inter[4]`（物品栏）画在 `(40, 0)`，FontAssets.MouseText。
  - 主背包 10×5（50 格）：`inventoryScale = 0.85f`，左上角
    `int(20 + i*56*0.85)` / `int(20 + j*56*0.85)`。
  - 钱币/弹药栏：标题 `Lang.inter[26]`（钱币）/`Lang.inter[27]`（弹药）
    在 `x=496 / 532`，`y=84 + (val8.Y - val8.Y*ratio)/2`，缩放
    `0.75 * ratio`；4 个槽位 `inventoryScale=0.6f`，`x=497 / 534`，
    `y=int(85 + k*56*0.6 + 20)`。
  - 垃圾桶槽：`(448, 258)`，`inventoryScale=0.85f`，context 6。
  - 怪物图鉴/表情按钮：`(498/534, 278)`，30×30 区域，贴图按 2 帧取第 0 帧去 2px 边框居中。
* `Terraria.UI/ItemSlot.cs` `ItemSlot.Draw()`：
  - 首行（slot < 10）用 `Inventory_Back9`，其余行 `Inventory_Back`；
    钱币/弹药（context 1/2）用 `Inventory_Back`；垃圾桶（context 6）用
    `Inventory_Back7` + `Trash` 贴图（`Color(100,100,100,100)`）。
  - 首行左上角快捷栏编号 1..0：`ItemStack` 字体，0.85 缩放，
    `position + (6, 4) * inventoryScale`，颜色 `Main.inventoryBack`。
  - 物品画在槽位中心 `position + 52*scale/2`；`sizeLimit=32` 时按
    `32/最长边` 缩小；堆叠数字仅 `stack > 1` 时绘制，位置
    `position + (10, 26+LineSpacing) * scale`（左上角等价于
    `position + (10, 26) * scale`，字体 `ItemStack`，缩放 `scale`）。
  - 原版字体：`Item_Stack.xnb`（Andy Bold，14）、`Mouse_Text.xnb`
    （官方中文用 Droid Sans Fallback，16）。

所有底图和图标都直接读原版素材，不程序化绘制圆角/边框。
"""
from __future__ import annotations

import math
import time
import tkinter as tk
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageTk

from deskpet import paths, visibility
from deskpet import inventory as inv_mod
from deskpet.ui import terraria_theme as theme
from deskpet.ui.terraria_dialogs import _clamp_center

# 原版 Main.DrawInventory 参数
INVENTORY_SCALE = 0.85
COLS = 10
ROWS = 5
SLOT_SRC = 52.0
STEP_SRC = 56.0
ORIGIN = 20
SIZE_LIMIT = 32.0

# 装备 / 社交（时装）/ 染料 三列（Main.cs DrawInventory 59179-59324）。
# 屏幕右侧锚定，列间距 47；默认经典角色显示 8 行 = 3 护甲 + 5 饰品
# （恶魔之心/大师模式额外两行未解锁时不绘制，num19=8、num37=7）。
EQUIP_TOP = 174
EQUIP_RIGHT_MARGIN = 92       # 右列（实际装备）x = WIN_W - 92
EQUIP_MIDDLE_MARGIN = 139     # 中列（社交/时装）x = WIN_W - 139
EQUIP_DYE_MARGIN = 186        # 左列（染料）x = WIN_W - 186
EQUIP_STEP = 56.0 * INVENTORY_SCALE
EQUIP_ROWS = 8                # 3 护甲 + 5 配饰（原版默认经典槽数）
EQUIP_ACCESSORY_YOFF = 4      # slot > 2 时下移 4
EQUIP_TICK_X_MARGIN = 58      # 配饰可见勾选 x = WIN_W - 58
EQUIP_TICK_YOFF = -2
EQUIP_TICK_W, EQUIP_TICK_H = 16, 12
EQUIP_PLACEHOLDER_SCALE = 32.0
EQUIP_PLACEHOLDER_ALPHA = 0.35
# 原版 ItemSlot.LoadoutSlotColors[0] 乘 Main.inventoryBack(220,220,220,220)
# contexts 8/10 实际装备、9/11 社交、12 染料（ItemSlot.cs 365-371、3234-3295）。
EQUIP_TINT = (43, 91, 55, 220)
VANITY_TINT = (40, 91, 85, 220)
DYE_TINT = (39, 73, 91, 220)
# 防御盾牌：DrawDefenseCounter 中心 x = 染料列 x - 118 = WIN_W - 210，
# y = 最后一行槽位中心（实际装备列第 8 行，y 偏移 4）。
DEFENSE_CENTER_MARGIN = 210
DEFENSE_SRC_W, DEFENSE_SRC_H = 52, 48   # Extra_58.png 3×2 帧（156×96）

# 经典 HUD 红心 / 魔力星（Images/Heart.png、Images/Mana.png，原尺寸 22×22 / 22×24）
# 每颗红心 = 20 生命、每颗魔力星 = 20 魔力（原版 statLifeMax/statManaMax 计量单位）。
# 布局对齐 FancyClassic（NewWithText）：
#   红心行左上锚点 = (screenWidth - 300 + 4, 15 + 6)（有文字时 y += 6）；
#   生命文字居中在 (screenWidth - 170, 0)，FontAssets.MouseText 16pt scale=1；
#   魔力星左上锚点 = (screenWidth - 40, 22)，纵向每颗偏移 26；
#   魔力文字左对齐在 (screenWidth - max(50, width("魔力")+5), 6)。
HUD_LIFE_PER_HEART = 20
HUD_MANA_PER_STAR = 20
HUD_HEART_W, HUD_HEART_H = 22, 22
HUD_STAR_W, HUD_STAR_H = 22, 24
HUD_HEART_STEP = 26
HUD_STAR_STEP = 26
HUD_HEARTS_PER_ROW = 10
HUD_HEARTS_MAX = 10
HUD_STARS_MAX = 10
HUD_HEART_X_MARGIN = 296     # WIN_W - 300 + 4
HUD_HEART_Y = 27             # 原版锚点 15+6；Heart.png 顶部留白少于 FancyClassic，+6 对齐可见顶边
HUD_STAR_X_MARGIN = 40       # WIN_W - 40
HUD_STAR_Y = 26              # 原版锚点 22；Mana.png 顶部留白更少，+4 对齐可见顶边
HUD_LIFE_TEXT_CENTER_MARGIN = 170  # WIN_W - 170
HUD_MANA_TEXT_Y = 2          # 原版 y=6；PIL 顶锚点含 5px 字身上沿，-4 对齐墨迹顶边
HUD_MANA_TEXT_MIN_MARGIN = 50
HUD_FONT_PT = 16.0

# 钱币 / 弹药栏（原版 Main.cs 59549-59584）
COIN_SCALE = 0.6
COIN_X = 497
AMMO_X = 534
COIN_Y_BASE = 105          # int(85 + 0 + 20)
COIN_STEP = 56.0
COIN_COUNT = 4

# 垃圾桶 / 图鉴 / 表情按钮（原版 Main.cs 60320-60484）
TRASH_X = 448
TRASH_Y = 258
SMALL_BTN = 30
BESTIARY_X = 498
BESTIARY_Y = 278
EMOTE_X = 534
EMOTE_Y = 278
# 快速堆叠 / 整理背包按钮（原版 Main.cs 59637-59702）
QUICKSTACK_X = 498
SORT_X = 534
TOP_BTN_Y = 244
# 左侧快捷栏锁 / 方块替换图标（原版 DrawHotbarLockIcon / DrawBlockReplacementIcon）
LOCK_X = 0
LOCK_Y = 21
BLOCK_REPLACE_X = 0
BLOCK_REPLACE_Y = 44
SIDE_ICON_SCALE = 0.9

# 弹窗几何（逻辑像素，100% DPI）
# 宽 1000：左背包（原版 0..565）+ 右侧装备三列（WIN_W-186..WIN_W-92）+
# 右上角 HUD 按 FancyClassic 的 screenWidth 锚点舒展（红心 x=WIN_W-296，
# 魔力星 x=WIN_W-40，生命文字居中 WIN_W-170），与原版宽屏相对布局一致；
# 高 612：装备第 8 行底缘 555 + 底部状态条/关闭按钮区。
WIN_W = 1000
WIN_H = 612
FOOTER_Y = 574
BTN_W = 60
BTN_H = 28
BTN_RIGHT = 565
FOOTER_FONT_PX = 16.0       # 原版小号标签 16pt × 0.75 = 12pt → 16px

# 官方简体中文 Lang.inter 对应文本
TITLE_TEXT = "物品栏"
COINS_TEXT = "钱币"
AMMO_TEXT = "弹药"

# XNA SpriteFont 的 Size 以“点”为单位（96 DPI 下 1pt = 96/72 px）；
# PIL/Freetype 的字号参数是像素 em，需要乘 96/72 才能与原版字号一致。
PT_TO_PX = 96.0 / 72.0

# 原版 Main.inventoryBack 默认值 Color(220,220,220,220)：ItemSlot.Draw 用它
# 作为槽位底图的乘色（RGB 与 Alpha 同时乘以 220/255）。
INVENTORY_BACK_TINT = (220, 220, 220, 220)
# 原版 item tooltip 不透明底框：Color(23,25,81,255) * 0.925f，经 Utils.DrawInvBG
# 用 Inventory_Back13 做 10px 九宫格拉伸。
TOOLTIP_BOX_TINT = (21, 23, 74, 235)
MOUSE_TEXT_WHITE = 245
# 原版 CursorColor：cursorAlpha 0.6..1.0 往返，cursorScale = alpha*0.3+0.8。
CURSOR_ALPHA_MIN = 0.6
CURSOR_ALPHA_MAX = 1.0
CURSOR_PERIOD = 0.9  # 27 tick 上行 + 27 tick 下行 @60fps


@lru_cache(maxsize=64)
def _font(path, px):
    return ImageFont.truetype(path, max(1, int(round(px))))


def _line_h(font):
    ascent, descent = font.getmetrics()
    return ascent + descent


def _is_latin_glyph(ch):
    """ASCII 字母数字/符号走 Item_Stack 字体；中文与中文标点走 Mouse_Text 中文字体。"""
    if ch in "·":
        return False
    o = ord(ch)
    return 32 <= o < 0x2E80


def _split_runs(text, cjk_font, latin_font):
    runs = []
    cur = ""
    cur_latin = None
    for ch in str(text):
        lat = _is_latin_glyph(ch)
        if cur and lat != cur_latin:
            runs.append((cur, latin_font if cur_latin else cjk_font))
            cur = ""
        cur += ch
        cur_latin = lat
    if cur:
        runs.append((cur, latin_font if cur_latin else cjk_font))
    return runs


def _mixed_text_entries(text, x, y, cjk_font, latin_font, fill,
                        anchor="la", spread=0.0):
    """把中英混排文本拆成逐段 text_entries，保证中文走 Droid、数字走 ItemStack。"""
    runs = _split_runs(str(text), cjk_font, latin_font)
    if not runs:
        return []
    total_w = sum(font.getlength(run) for run, font in runs)
    h, v = anchor[0], anchor[1]
    if h == "m":
        cx = x - total_w / 2.0
    elif h == "r":
        cx = x - total_w
    else:
        cx = x
    ascent, descent = cjk_font.getmetrics()
    if v == "m":
        baseline = y + (ascent - descent) / 2.0
    elif v == "s":
        baseline = y
    else:
        baseline = y + ascent
    out = []
    pos = cx
    for run, font in runs:
        out.append((run, pos, baseline, font, fill, "ls", spread))
        pos += font.getlength(run)
    return out


def _draw_mixed_text(draw_shadow, draw_main, text, x, y, cjk_font, latin_font,
                     fill, anchor="la", spread=0.0, shadow_alpha=190):
    """混合字体绘制：中文用 Droid Sans Fallback，ASCII 数字/字母用 Andy Bold。

    支持 anchor 的 h: l/m/r 与 v: a/m；垂直按 CJK 字体的 ascender/descender 对齐。
    """
    text = str(text)
    if not text:
        return
    runs = _split_runs(text, cjk_font, latin_font)
    total_w = sum(font.getlength(run) for run, font in runs)
    h, v = anchor[0], anchor[1]
    if h == "m":
        cx = x - total_w / 2.0
    elif h == "r":
        cx = x - total_w
    else:
        cx = x
    ascent, descent = cjk_font.getmetrics()
    if v == "m":
        baseline = y + (ascent - descent) / 2.0
    elif v == "s":
        baseline = y
    else:  # 'a'：行顶与 ascender 对齐
        baseline = y + ascent
    pos = cx
    for run, font in runs:
        if spread and spread > 0:
            for dx, dy in ((-spread, 0), (spread, 0), (0, -spread), (0, spread)):
                draw_shadow.text((pos + dx, baseline + dy), run, font=font,
                                 fill=(0, 0, 0, shadow_alpha), anchor="ls")
        draw_main.text((pos, baseline), run, font=font, fill=fill, anchor="ls")
        pos += font.getlength(run)


def _slot_size(scale, ui):
    return max(1, int(round(SLOT_SRC * scale * max(1.0, float(ui or 1.0)))))


def slot_rects(ui=1.0):
    """原版主背包 10×5 槽位的物理像素矩形（按原版 int 截断后再乘 DPI）。"""
    dpi = max(1.0, float(ui or 1.0))
    size = _slot_size(INVENTORY_SCALE, dpi)
    rects = []
    for j in range(ROWS):
        for i in range(COLS):
            x = theme.sc(dpi, int(ORIGIN + i * STEP_SRC * INVENTORY_SCALE))
            y = theme.sc(dpi, int(ORIGIN + j * STEP_SRC * INVENTORY_SCALE))
            rects.append((x, y, size, size))
    return rects


def coin_slot_rects(ui=1.0):
    dpi = max(1.0, float(ui or 1.0))
    size = _slot_size(COIN_SCALE, dpi)
    out = []
    for k in range(COIN_COUNT):
        y = theme.sc(dpi, int(85 + k * COIN_STEP * COIN_SCALE + 20))
        out.append((theme.sc(dpi, COIN_X), y, size, size))
    return out


def ammo_slot_rects(ui=1.0):
    rects = coin_slot_rects(ui)
    return [(theme.sc(max(1.0, float(ui or 1.0)), AMMO_X), y, w, h)
            for _x, y, w, h in rects]


def trash_rect(ui=1.0):
    dpi = max(1.0, float(ui or 1.0))
    return (theme.sc(dpi, TRASH_X), theme.sc(dpi, TRASH_Y),
            _slot_size(INVENTORY_SCALE, dpi), _slot_size(INVENTORY_SCALE, dpi))


def small_button_rects(ui=1.0):
    dpi = max(1.0, float(ui or 1.0))
    size = theme.sc(dpi, SMALL_BTN)
    return {
        "quickstack": (theme.sc(dpi, QUICKSTACK_X), theme.sc(dpi, TOP_BTN_Y),
                       theme.sc(dpi, 32), theme.sc(dpi, 30)),
        "sort": (theme.sc(dpi, SORT_X), theme.sc(dpi, TOP_BTN_Y),
                 size, size),
        "bestiary": (theme.sc(dpi, BESTIARY_X), theme.sc(dpi, BESTIARY_Y),
                     size, size),
        "emotes": (theme.sc(dpi, EMOTE_X), theme.sc(dpi, EMOTE_Y),
                   size, size),
    }


# 三个装备列：本地 key、右侧边距、原版配装乘色、空槽占位图（Extra_54 3×7 图集列/行）、
# 是否绘制配饰可见勾选（只有实际装备列 context 10 的 slot>2 有勾选）。
_EQUIP_COLUMNS = (
    ("dye", EQUIP_DYE_MARGIN, DYE_TINT, ((1, 0),) * EQUIP_ROWS, False),
    ("vanity", EQUIP_MIDDLE_MARGIN, VANITY_TINT,
     ((0, 1), (0, 3), (0, 5)) + ((2, 0),) * (EQUIP_ROWS - 3), False),
    ("equip", EQUIP_RIGHT_MARGIN, EQUIP_TINT,
     ((0, 0), (0, 2), (0, 4)) + ((2, 3),) * (EQUIP_ROWS - 3), True),
)


def equip_tick_rects(ui=1.0):
    """实际装备列 5 个配饰槽右上角的可见性勾选区（原版 x=screenWidth-58）。"""
    dpi = max(1.0, float(ui or 1.0))
    x = theme.sc(dpi, WIN_W - EQUIP_TICK_X_MARGIN)
    tw, th = theme.sc(dpi, EQUIP_TICK_W), theme.sc(dpi, EQUIP_TICK_H)
    out = []
    for row in range(3, EQUIP_ROWS):
        y = theme.sc(dpi, int(EQUIP_TOP + EQUIP_TICK_YOFF
                              + row * EQUIP_STEP))
        y += theme.sc(dpi, EQUIP_ACCESSORY_YOFF)
        out.append((x, y, tw, th))
    return out


def equipment_slots(ui=1.0):
    """原版右侧装备 / 社交 / 染料三列的槽位清单（默认 8 行 = 3 护甲 + 5 配饰）。"""
    dpi = max(1.0, float(ui or 1.0))
    size = _slot_size(INVENTORY_SCALE, dpi)
    ticks = equip_tick_rects(dpi)
    tick_i = 0
    out = []
    for key, margin, tint, placeholders, has_tick in _EQUIP_COLUMNS:
        x = theme.sc(dpi, WIN_W - margin)
        for row in range(EQUIP_ROWS):
            y = theme.sc(dpi, int(EQUIP_TOP + row * EQUIP_STEP))
            if row > 2:
                y += theme.sc(dpi, EQUIP_ACCESSORY_YOFF)
            tick = None
            if has_tick and row > 2:
                tick = ticks[tick_i]
                tick_i += 1
            out.append({
                "column": key,
                "row": row,
                "rect": (x, y, size, size),
                "tint": tint,
                "placeholder": placeholders[row],
                "tick": tick,
            })
    return out


def equip_slot_rects(ui=1.0):
    """按列返回 8 行装备槽矩形：{'dye': [...], 'vanity': [...], 'equip': [...]}。"""
    cols = {"dye": [], "vanity": [], "equip": []}
    for spec in equipment_slots(ui):
        cols[spec["column"]].append(spec["rect"])
    return cols


def defense_rect(ui=1.0):
    """原版 DrawDefenseCounter 的中心点与盾牌绘制尺寸 (cx, cy, w, h)。"""
    dpi = max(1.0, float(ui or 1.0))
    equip = equip_slot_rects(dpi)["equip"]
    last = equip[-1]
    cx = theme.sc(dpi, WIN_W - DEFENSE_CENTER_MARGIN)
    cy = last[1] + last[3] / 2.0
    w = max(1, int(round(DEFENSE_SRC_W * INVENTORY_SCALE * dpi)))
    h = max(1, int(round(DEFENSE_SRC_H * INVENTORY_SCALE * dpi)))
    return (cx, cy, w, h)


def vitals_layout(ui=1.0, hp=100, max_hp=100, mana=20, max_mana=20):
    """原版 FancyClassic HUD 红心行 + 魔力星列的位置。

    每颗红心 20 生命、每颗魔力星 20 魔力；红心自 (WIN_W-296, 21) 向右排列，
    魔力星自 (WIN_W-40, 22) 向下排列；生命文字居中于 (WIN_W-170, 0)，
    魔力文字左对齐于 (WIN_W-50, 6)（MouseText 16pt scale=1，均无阴影）。
    """
    dpi = max(1.0, float(ui or 1.0))
    hp = max(0, int(hp))
    max_hp = max(0, int(max_hp))
    mana = max(0, int(mana))
    max_mana = max(0, int(max_mana))
    n_hearts = min(HUD_HEARTS_MAX,
                   max(0, int(math.ceil(max_hp / float(HUD_LIFE_PER_HEART)))))
    n_stars = min(HUD_STARS_MAX,
                  max(0, int(math.ceil(max_mana / float(HUD_MANA_PER_STAR)))))
    hw, hh = theme.sc(dpi, HUD_HEART_W), theme.sc(dpi, HUD_HEART_H)
    sw, sh = theme.sc(dpi, HUD_STAR_W), theme.sc(dpi, HUD_STAR_H)
    hstep, sstep = theme.sc(dpi, HUD_HEART_STEP), theme.sc(dpi, HUD_STAR_STEP)

    hearts = []
    if n_hearts:
        start_x = WIN_W - HUD_HEART_X_MARGIN
        hy = theme.sc(dpi, HUD_HEART_Y)
        for i in range(n_hearts):
            hearts.append((theme.sc(dpi, start_x + i * HUD_HEART_STEP),
                           hy, hw, hh))
    life_label_x = theme.sc(dpi, WIN_W - HUD_LIFE_TEXT_CENTER_MARGIN)
    life_label_y = 0.0
    full_hearts = min(n_hearts, hp // HUD_LIFE_PER_HEART)
    heart_rem = hp - full_hearts * HUD_LIFE_PER_HEART
    heart_part = (heart_rem / float(HUD_LIFE_PER_HEART)
                  if full_hearts < n_hearts and heart_rem > 0 else 0.0)

    stars = []
    star_x = theme.sc(dpi, WIN_W - HUD_STAR_X_MARGIN)
    for i in range(n_stars):
        stars.append((star_x, theme.sc(dpi, HUD_STAR_Y) + i * sstep, sw, sh))
    mana_label_x = theme.sc(dpi, WIN_W - HUD_MANA_TEXT_MIN_MARGIN)
    full_stars = min(n_stars, mana // HUD_MANA_PER_STAR)
    star_rem = mana - full_stars * HUD_MANA_PER_STAR
    star_part = (star_rem / float(HUD_MANA_PER_STAR)
                 if full_stars < n_stars and star_rem > 0 else 0.0)

    return {
        "hearts": hearts,
        "stars": stars,
        "full_hearts": full_hearts,
        "heart_part": heart_part,
        "full_stars": full_stars,
        "star_part": star_part,
        "life_label_center_x": life_label_x,
        "life_label_y": life_label_y,
        "mana_label_left_x": mana_label_x,
        "mana_label_y": theme.sc(dpi, HUD_MANA_TEXT_Y),
        "hp": hp, "max_hp": max_hp,
        "mana": mana, "max_mana": max_mana,
        "n_hearts": n_hearts, "n_stars": n_stars,
    }


@lru_cache(maxsize=256)
def _load_item_icon(path, scale, ui):
    """读原版物品贴图；按 ItemSlot.DrawItemIcon 的 scale + 32px 上限缩放。"""
    try:
        with Image.open(path) as im:
            img = im.convert("RGBA")
    except Exception:
        return None
    factor = 1.0
    if img.width > SIZE_LIMIT or img.height > SIZE_LIMIT:
        factor = SIZE_LIMIT / float(max(img.width, img.height))
    total = max(1.0, float(ui or 1.0)) * float(scale) * factor
    w = max(1, int(round(img.width * total)))
    h = max(1, int(round(img.height * total)))
    if (w, h) != img.size:
        img = img.resize((w, h), Image.NEAREST)
    return img


def _tint_rgba(img, tint):
    """按 XNA SpriteBatch 的颜色乘色处理 RGBA：RGB 与 A 都乘 tint/255。"""
    r, g, b, a = tint
    rch, gch, bch, ach = img.convert("RGBA").split()
    rl = [min(255, v * r // 255) for v in range(256)]
    gl = [min(255, v * g // 255) for v in range(256)]
    bl = [min(255, v * b // 255) for v in range(256)]
    al = [min(255, v * a // 255) for v in range(256)]
    return Image.merge("RGBA", (rch.point(rl), gch.point(gl),
                                bch.point(bl), ach.point(al)))


@lru_cache(maxsize=64)
def _slot_texture(name, size, tint):
    """原版槽位贴图 → 目标物理尺寸 + 原版乘色（带缓存，不重复缩放）。"""
    tex = theme.texture(name)
    if tex.size != (size, size):
        tex = tex.resize((size, size), Image.NEAREST)
    return _tint_rgba(tex, tuple(tint)) if tint else tex


def _draw_inv_bg(dst, x, y, w, h, tint, dpi):
    """原版 Utils.DrawInvBG：Inventory_Back13 白色面板按 10px 九宫格拉伸着色。"""
    if w < 1 or h < 1:
        return
    tex = _tint_rgba(theme.texture("inventory_back13.png"), tuple(tint))
    if tex.width < 20 or tex.height < 20:
        tex = Image.new("RGBA", (52, 52), tuple(tint))
    c = max(1, int(round(10 * dpi)))
    if w < 2 * c:
        c = max(1, w // 2)
    if h < 2 * c:
        c = max(1, h // 2)
    tw, th = tex.size
    x0, y0 = int(x), int(y)
    # (目标起, 目标止, 源起, 源长度)：三列/三行均取 10px 源边条
    xs = [(0, c, 0, 10), (c, w - c, 10, 10), (w - c, w, tw - 10, 10)]
    ys = [(0, c, 0, 10), (c, h - c, 10, 10), (h - c, h, th - 10, 10)]
    for dx0, dx1, sx0, sw in xs:
        for dy0, dy1, sy0, sh in ys:
            dw, dh = dx1 - dx0, dy1 - dy0
            if dw <= 0 or dh <= 0:
                continue
            if dx1 - dx0 == sw and dy1 - dy0 == sh:
                part = tex.crop((sx0, sy0, sx0 + sw, sy0 + sh))
            else:
                part = tex.crop((sx0, sy0, sx0 + sw, sy0 + sh)).resize(
                    (dw, dh), Image.NEAREST)
            dst.alpha_composite(part, (x0 + dx0, y0 + dy0))


def _small_button_image(key, hover, ui):
    """原版快速堆叠/整理/图鉴/表情按钮贴图（常态帧/悬停帧），返回按钮区域大小。"""
    dpi = max(1.0, float(ui or 1.0))
    sc = lambda v: theme.sc(dpi, v)
    bx, by, bw, bh = small_button_rects(dpi)[key]
    img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    try:
        if key == "quickstack":
            tex = theme.texture("chest_stack_hover.png" if hover
                                else "chest_stack.png")
            if tex.size != (bw, bh):
                tex = tex.resize((bw, bh), Image.NEAREST)
            img.alpha_composite(tex, (0, 0))
        elif key == "sort":
            tex = theme.texture("sort_inventory_hover.png" if hover
                                else "sort_inventory.png")
            if tex.size != (bw, bh):
                tex = tex.resize((bw, bh), Image.NEAREST)
            img.alpha_composite(tex, (0, 0))
        elif key == "bestiary":
            # 64×30 两帧水平排列；Frame(2,1,flag?1:0) 后 Width-=2、Height-=2 → 30×28
            tex = theme.texture("bestiary_button.png")
            sx = SMALL_BTN if hover else 0
            frame = tex.crop((sx, 0, sx + SMALL_BTN, SMALL_BTN - 2))
            tw, th = sc(SMALL_BTN), sc(SMALL_BTN - 2)
            if frame.size != (tw, th):
                frame = frame.resize((tw, th), Image.NEAREST)
            img.alpha_composite(frame, ((bw - tw) // 2, (bh - th) // 2))
        elif key == "emotes":
            # 64×32 两帧；Frame(2,1,flag?1:0) 后 Width-=2、Height-=2 → 30×30
            tex = theme.texture("emotes_button.png")
            sx = SMALL_BTN if hover else 0
            frame = tex.crop((sx, 0, sx + SMALL_BTN, SMALL_BTN)).crop(
                (0, 0, SMALL_BTN - 2, SMALL_BTN - 2))
            tw, th = sc(SMALL_BTN - 2), sc(SMALL_BTN - 2)
            if frame.size != (tw, th):
                frame = frame.resize((tw, th), Image.NEAREST)
            img.alpha_composite(frame, ((bw - tw) // 2, (bh - th) // 2))
    except Exception:
        pass
    return img


@lru_cache(maxsize=32)
def _equipment_placeholder_image(cell, ui):
    """Extra_54 3×7 空槽占位图（Frame 34×34 后宽高各 -2 → 32×32，0.85 缩放，
    Color.White * 0.35 乘色；ItemSlot.Draw case 8..12）。"""
    dpi = max(1.0, float(ui or 1.0))
    try:
        tex = theme.texture("equipment_icons.png")
    except Exception:
        return None
    col, row = int(cell[0]), int(cell[1])
    frame = tex.crop((col * 34, row * 34, col * 34 + 32, row * 34 + 32))
    side = max(1, int(round(EQUIP_PLACEHOLDER_SCALE * INVENTORY_SCALE * dpi)))
    if frame.size != (side, side):
        frame = frame.resize((side, side), Image.NEAREST)
    return _tint_rgba(frame, (89, 89, 89, 89))


@lru_cache(maxsize=16)
def _equipment_tick_image(ui):
    """配饰可见性勾选 Inventory_Tick_On，Color.White * 0.7f（Alpha 178）。"""
    dpi = max(1.0, float(ui or 1.0))
    try:
        tex = theme.texture("inventory_tick_on.png")
    except Exception:
        return None
    size = (theme.sc(dpi, EQUIP_TICK_W), theme.sc(dpi, EQUIP_TICK_H))
    if tex.size != size:
        tex = tex.resize(size, Image.NEAREST)
    return _tint_rgba(tex, (255, 255, 255, 178))


@lru_cache(maxsize=16)
def _defense_image(ui):
    """DrawDefenseCounter 的 Extra_58 帧 (0,0) 52×48，按 inventoryScale 缩放。"""
    dpi = max(1.0, float(ui or 1.0))
    try:
        tex = theme.texture("inventory_defense.png")
    except Exception:
        return None
    frame = tex.crop((0, 0, DEFENSE_SRC_W, DEFENSE_SRC_H))
    _cx, _cy, w, h = defense_rect(dpi)
    if frame.size != (w, h):
        frame = frame.resize((w, h), Image.NEAREST)
    return frame


@lru_cache(maxsize=16)
def _hud_icon_image(name, w, h):
    try:
        tex = theme.texture(name)
    except Exception:
        return None
    if tex.size != (int(w), int(h)):
        tex = tex.resize((int(w), int(h)), Image.NEAREST)
    return tex.convert("RGBA")


def _paste_partial_icon(dst, icon, rect, fraction):
    """按比例从底部裁出一部分图标（残血红心 / 残缺魔力星）。"""
    x, y, w, h = rect
    fraction = max(0.0, min(1.0, float(fraction)))
    crop_h = max(1, int(round(h * fraction)))
    part = icon.crop((0, h - crop_h, w, h))
    _paste(dst, part, x, y + h - crop_h)


def _paste(dst, src, x, y):
    x, y = int(round(x)), int(round(y))
    if x >= dst.width or y >= dst.height:
        return
    dst.alpha_composite(src, (x, y))


@lru_cache(maxsize=1024)
def _text_sprite_cached(text, font_path, font_px, fill, anchor, spread,
                        shadow_alpha):
    """按原版 4 向阴影 + 主体渲染单条文字，返回 (RGBA 小图, 相对锚点偏移)。

    原版一行文本会被反复绘制（快捷栏 1..0、堆叠数字、生命/魔力、防御）：
    缓存按字形实际包围盒裁好的小图，交互时只需 alpha_composite，不再每帧
    重新光栅化字体或分配整窗透明层。
    """
    font = _font(font_path, font_px)
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    try:
        bb = probe.textbbox((0, 0), text, font=font, anchor=anchor)
    except Exception:
        return None
    pad = int(math.ceil(spread)) + 1 if spread and spread > 0 else 1
    x0 = int(math.floor(bb[0])) - pad
    y0 = int(math.floor(bb[1])) - pad
    x1 = int(math.ceil(bb[2])) + pad
    y1 = int(math.ceil(bb[3])) + pad
    if x1 <= x0 or y1 <= y0:
        return None
    size = (x1 - x0, y1 - y0)
    shadows = Image.new("RGBA", size, (0, 0, 0, 0))
    mains = Image.new("RGBA", size, (0, 0, 0, 0))
    if spread and spread > 0:
        sd = ImageDraw.Draw(shadows)
        sa = fill[3] if len(fill) > 3 else 255
        for dx, dy in ((-spread, 0), (spread, 0), (0, -spread), (0, spread)):
            sd.text((-x0 + dx, -y0 + dy), text, font=font,
                    fill=(0, 0, 0, sa), anchor=anchor)
    ImageDraw.Draw(mains).text((-x0, -y0), text, font=font,
                               fill=fill, anchor=anchor)
    shadows.alpha_composite(mains)
    return shadows, x0, y0


def _draw_texts(img, entries, shadow_alpha=190):
    """按原版 4 向阴影 + 主体绘制文字。

    entries: [(text, x, y, font, fill, anchor, shadow_spread), ...]
    每条文字先取缓存好的小图，再贴到目标位置（不再分配整窗阴影/主体层）。
    """
    if not entries:
        return
    for text, x, y, font, fill, anchor, spread in entries:
        text = str(text)
        if not text:
            continue
        if len(fill) == 3:
            fill = (fill[0], fill[1], fill[2], 255)
        font_path = getattr(font, "path", str(id(font)))
        font_px = int(round(float(getattr(font, "size", 0) or 0)))
        cached = _text_sprite_cached(text, str(font_path), font_px,
                                     tuple(fill), str(anchor),
                                     float(spread or 0.0), int(shadow_alpha))
        if cached is None:
            continue
        layer, ox, oy = cached
        # 与 PIL Draw.text 一致用「四舍五入到最近整数」（不是 Python banker's
        # round）：像堆叠数字 x=456.5 这种 .5 坐标必须进位，否则整条字会偏 1px。
        tx = int(math.floor(x + ox + 0.5))
        ty = int(math.floor(y + oy + 0.5))
        sx0 = max(0, -tx)
        sy0 = max(0, -ty)
        sx1 = min(layer.width, img.width - tx)
        sy1 = min(layer.height, img.height - ty)
        if sx1 <= sx0 or sy1 <= sy0:
            continue
        if sx0 or sy0 or sx1 != layer.width or sy1 != layer.height:
            part = layer.crop((sx0, sy0, sx1, sy1))
            img.alpha_composite(part, (tx + sx0, ty + sy0))
        else:
            img.alpha_composite(layer, (tx, ty))


def _draw_items_into(base, rects, entries, scale, ui, text_entries, drawn,
                     texts, slot_px):
    dpi = max(1.0, float(ui or 1.0))
    stack_px = 14.0 * PT_TO_PX * scale * dpi
    stack_font = _font(paths.FONT_ITEM_STACK, stack_px)
    # 原版堆叠数字：DrawColorCodedStringWithShadow(..., spread = inventoryScale)
    shadow = scale * dpi
    for idx, entry in enumerate(list(entries or [])[:len(rects)]):
        if not entry:
            continue
        path, count = entry[0], int(entry[1])
        if count <= 0:
            continue
        icon = _load_item_icon(path, scale, dpi)
        if icon is None:
            continue
        rx, ry, rw, rh = rects[idx]
        ix = int(round(rx + rw / 2.0 - icon.width / 2.0))
        iy = int(round(ry + rh / 2.0 - icon.height / 2.0))
        base.alpha_composite(icon, (ix, iy))
        info = {
            "index": idx,
            "rect": rects[idx],
            "path": path,
            "count": count,
            "icon_size": icon.size,
            "icon_pos": (ix, iy),
        }
        # 原版只在 stack > 1 时画堆叠数字（ItemSlot.cs 3139-3149）
        if count > 1:
            sx = rx + 10.0 * scale * dpi
            sy = ry + 26.0 * scale * dpi
            text_entries.append((str(count), sx, sy, stack_font,
                                 (255, 255, 255, 255), "la", shadow))
            texts.append(str(count))
        drawn.append(info)


@lru_cache(maxsize=4)
def _inventory_static_base(dpi):
    """背包静态底图（按 DPI 缓存）：槽位、装备列、按钮、图标与固定表头。

    这些内容与物品/选中格/血魔无关，只在首次打开时合成一次；每次交互只需
    copy 一份底图，再叠加动态的 HUD、快捷栏编号、物品和堆叠数字。
    返回的 Image 只读，调用方必须先 copy。
    """
    sc = lambda v: theme.sc(dpi, v)
    rects = slot_rects(dpi)
    coin_rects = coin_slot_rects(dpi)
    ammo_rects = ammo_slot_rects(dpi)
    trash = trash_rect(dpi)
    small_btns = small_button_rects(dpi)
    W, H = sc(WIN_W), sc(WIN_H)
    slot_px = rects[0][2]
    coin_px = coin_rects[0][2]

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    # ---- 槽位底图（全部来自原版 PNG，按 Main.inventoryBack 乘色，不做程序化绘制） ----
    main_back9 = _slot_texture("inventory_back9.png", slot_px,
                               INVENTORY_BACK_TINT)
    main_back = _slot_texture("inventory_back.png", slot_px,
                              INVENTORY_BACK_TINT)
    trash_back = _slot_texture("inventory_back7.png", slot_px,
                               INVENTORY_BACK_TINT)
    back_small = main_back if coin_px == slot_px else _slot_texture(
        "inventory_back.png", coin_px, INVENTORY_BACK_TINT)

    for idx, (x, y, _w, _h) in enumerate(rects):
        _paste(img, main_back9 if idx < COLS else main_back, x, y)
    for x, y, _w, _h in coin_rects:
        _paste(img, back_small, x, y)
    for x, y, _w, _h in ammo_rects:
        _paste(img, back_small, x, y)
    _paste(img, trash_back, trash[0], trash[1])

    # 快速堆叠 / 整理背包 / 图鉴 / 表情按钮（原版贴图，悬停帧在交互层叠加）
    for key in ("quickstack", "sort", "bestiary", "emotes"):
        sx, sy, _sw, _sh = small_btns[key]
        _paste(img, _small_button_image(key, False, dpi), sx, sy)

    # 左侧：快捷栏锁（Lock_1 两帧取第 0 帧）/ 方块替换（BlockReplace_0 三帧取第 0 帧）
    for name, frames, x, y in (("lock_1.png", 2, LOCK_X, LOCK_Y),
                               ("block_replace_0.png", 3, BLOCK_REPLACE_X,
                                BLOCK_REPLACE_Y)):
        try:
            tex = theme.texture(name)
            frame = tex.crop((0, 0, tex.width // frames, tex.height))
            tw = max(1, int(round(frame.width * SIDE_ICON_SCALE * dpi)))
            th = max(1, int(round(frame.height * SIDE_ICON_SCALE * dpi)))
            if frame.size != (tw, th):
                frame = frame.resize((tw, th), Image.NEAREST)
            _paste(img, frame, sc(x), sc(y))
        except Exception:
            pass

    # ---- 装备 / 社交（时装）/ 染料三列（原版 Inventory_Back13 + 配装乘色） ----
    equip_specs = equipment_slots(dpi)
    equip_bg_cache = {}
    tick_img = _equipment_tick_image(dpi)
    for spec in equip_specs:
        tint = tuple(spec["tint"])
        bg = equip_bg_cache.get(tint)
        if bg is None:
            bg = _slot_texture("inventory_back13.png", slot_px, tint)
            equip_bg_cache[tint] = bg
        rx, ry, rw, rh = spec["rect"]
        _paste(img, bg, rx, ry)
        ph = _equipment_placeholder_image(tuple(spec["placeholder"]), dpi)
        if ph is not None:
            _paste(img, ph, rx + rw / 2.0 - ph.width / 2.0,
                   ry + rh / 2.0 - ph.height / 2.0)
        if spec["tick"] is not None and tick_img is not None:
            _paste(img, tick_img, spec["tick"][0], spec["tick"][1])

    # ---- 防御盾图标（计数文字由动态层叠加） ----
    def_cx, def_cy, _def_w, _def_h = defense_rect(dpi)
    def_img = _defense_image(dpi)
    if def_img is not None:
        _paste(img, def_img, def_cx - def_img.width / 2.0,
               def_cy - def_img.height / 2.0)

    # ---- 固定表头：物品栏 / 钱币 / 弹药（原版 MouseText 16pt） ----
    mouse_px = HUD_FONT_PT * PT_TO_PX * dpi
    mouse_font = _font(paths.FONT_MOUSE_TEXT, mouse_px)
    ref_font = _font(paths.FONT_ITEM_STACK, mouse_px)
    txt_col = (MOUSE_TEXT_WHITE, MOUSE_TEXT_WHITE, MOUSE_TEXT_WHITE, 255)
    title_bearing = float(mouse_font.getbbox(TITLE_TEXT, anchor="la")[1])
    title_y = -title_bearing
    text_entries = [
        (TITLE_TEXT, sc(40), title_y, mouse_font, txt_col, "la", 0),
    ]
    coin_ratio = (ref_font.getlength("Coins")
                  / max(1.0, mouse_font.getlength(COINS_TEXT)))
    label_scale = 0.75 * coin_ratio
    label_font = _font(paths.FONT_MOUSE_TEXT,
                       max(1.0, mouse_px * label_scale))
    line_h = _line_h(ref_font)
    label_y = sc(84) + (line_h - line_h * coin_ratio) / 2.0
    for label, x in ((COINS_TEXT, 496), (AMMO_TEXT, 532)):
        text_entries.append((label, sc(x), label_y, label_font, txt_col, "la", 0))
    _draw_texts(img, text_entries)
    return img


def _hotbar_number_entries(dpi, selected):
    rects = slot_rects(dpi)
    hot_px = 14.0 * PT_TO_PX * INVENTORY_SCALE * dpi
    hot_font = _font(paths.FONT_ITEM_STACK, hot_px)
    hot_spread = INVENTORY_SCALE * dpi
    entries = []
    styles = []
    for idx in range(COLS):
        rx, ry, _rw, _rh = rects[idx]
        label = "0" if idx == 9 else str(idx + 1)
        is_sel = (idx == selected)
        if is_sel:
            fill = (255, 255, 255, 200)
            yoff = 4.0 - 2.0
        else:
            fill = (220, 220, 220, 220)
            yoff = 4.0
        hx = rx + 6.0 * INVENTORY_SCALE * dpi
        hy = ry + yoff * INVENTORY_SCALE * dpi
        entries.append((label, hx, hy, hot_font, fill, "la", hot_spread))
        styles.append({"index": idx, "label": label,
                       "selected": bool(is_sel), "fill": fill,
                       "pos": (hx, hy)})
    return entries, styles


@lru_cache(maxsize=64)
def _hud_dim_icon(name, w, h):
    icon = _hud_icon_image(name, w, h)
    if icon is None:
        return None
    return _tint_rgba(icon, (110, 110, 110, 130))


def compose_inventory(ui, items=None, coin_items=None, ammo_items=None,
                      trash_item=None, selected=-1, vitals=None):
    """按原版主背包合成底图（不含底部状态条/关闭按钮）。

    items: 主背包 10×5 的物品 `[(贴图路径, 数量), ...]`；数量 <= 0 的槽位留空，
    数量为 1 不显示堆叠数字（同原版 ItemSlot.Draw）。
    coin_items / ammo_items: 4 个钱币/弹药槽的 `[(贴图路径, 数量), ...]`。
    trash_item: 垃圾桶槽内的物品 `(贴图路径, 数量)` 或 None。
    selected: 当前快捷栏选中下标 0..9（-1 表示无）；原版主背包不画金框，
    只把该格左上角的快捷栏编号改为白色 Alpha200 并上移 2px。
    vitals: 可选 dict `{hp, max_hp, mana, max_mana, defense}`；用于右上方
    红心/魔力星与原版防御盾计数，缺省为满血 100/100、满魔 20/20、防御 3。
    """
    dpi = max(1.0, float(ui or 1.0))
    sc = lambda v: theme.sc(dpi, v)
    v = dict(vitals or {})
    max_hp = max(1, int(v.get("max_hp", 100) or 100))
    hp = max(0, min(max_hp, int(v.get("hp", max_hp) if v.get("hp") is not None
                                else max_hp)))
    max_mana = max(0, int(v.get("max_mana", 20) if v.get("max_mana") is not None
                          else 20))
    mana = max(0, min(max_mana, int(v.get("mana", max_mana)
                                     if v.get("mana") is not None else max_mana)))
    defense = max(0, int(v.get("defense", 3) if v.get("defense") is not None
                         else 3))

    rects = slot_rects(dpi)
    coin_rects = coin_slot_rects(dpi)
    ammo_rects = ammo_slot_rects(dpi)
    trash = trash_rect(dpi)
    small_btns = small_button_rects(dpi)
    W, H = sc(WIN_W), sc(WIN_H)
    slot_px = rects[0][2]
    coin_px = coin_rects[0][2]

    # 静态底图只读缓存 → 深拷贝一份叠加动态层
    img = _inventory_static_base(dpi).copy()

    # 垃圾桶图标：仅在垃圾桶槽为空时绘制（ItemSlot.Draw else if context==6），
    # Trash.png 0.85 缩放 + Color(100,100,100,100) 乘色（RGB/A 同时 ×100/255）。
    if not trash_item:
        try:
            tsize = max(1, int(round(32 * INVENTORY_SCALE * dpi)))
            trash_img = _tint_rgba(
                theme.texture("trash.png").resize((tsize, tsize), Image.NEAREST),
                (100, 100, 100, 100))
            tx = trash[0] + int(round(trash[2] / 2.0 - tsize / 2.0))
            ty = trash[1] + int(round(trash[3] / 2.0 - tsize / 2.0))
            _paste(img, trash_img, tx, ty)
        except Exception:
            pass

    # ---- 防御盾计数（DrawDefenseCounter，中心在染料列左侧） ----
    def_cx, def_cy, _def_w, _def_h = defense_rect(dpi)

    # ---- 原版 HUD 红心 / 魔力星 ----
    vit = vitals_layout(dpi, hp, max_hp, mana, max_mana)
    for i, rect in enumerate(vit["hearts"]):
        icon = _hud_icon_image("hud_heart.png", rect[2], rect[3])
        if icon is None:
            break
        if i < vit["full_hearts"]:
            _paste(img, icon, rect[0], rect[1])
        else:
            dim = _hud_dim_icon("hud_heart.png", rect[2], rect[3])
            if dim is not None:
                _paste(img, dim, rect[0], rect[1])
            if i == vit["full_hearts"] and vit["heart_part"] > 0:
                _paste_partial_icon(img, icon, rect, vit["heart_part"])
    for i, rect in enumerate(vit["stars"]):
        icon = _hud_icon_image("hud_mana.png", rect[2], rect[3])
        if icon is None:
            break
        if i < vit["full_stars"]:
            _paste(img, icon, rect[0], rect[1])
        else:
            dim = _hud_dim_icon("hud_mana.png", rect[2], rect[3])
            if dim is not None:
                _paste(img, dim, rect[0], rect[1])
            if i == vit["full_stars"] and vit["star_part"] > 0:
                _paste_partial_icon(img, icon, rect, vit["star_part"])

    texts = [TITLE_TEXT, COINS_TEXT, AMMO_TEXT]
    text_entries = []

    # ---- 快捷栏编号 1..0（ItemStack 0.85，位置 +(6,4)*0.85） ----
    hot_entries, hotbar_styles = _hotbar_number_entries(dpi, int(selected))
    text_entries.extend(hot_entries)
    for st in hotbar_styles:
        texts.append(st["label"])

    # ---- 防御数字 + 红心/魔力数值 ----
    mouse_px = HUD_FONT_PT * PT_TO_PX * dpi
    def_num = str(int(defense))
    def_font = _font(paths.FONT_ITEM_STACK,
                     16.0 * PT_TO_PX * INVENTORY_SCALE * dpi)
    text_entries.append((def_num, def_cx,
                         def_cy + 2.0 * INVENTORY_SCALE * dpi,
                         def_font, (255, 255, 255, 255), "mm", 2.0 * dpi))
    texts.append(def_num)
    # FancyClassic：生命文字 MouseText 16pt scale=1 居中在 (WIN_W-170, 0)；
    # 魔力文字 MouseText 16pt scale=1 左对齐在 (WIN_W-50, 6)；均无阴影。
    vital_cjk = _font(paths.FONT_MOUSE_TEXT, mouse_px)
    vital_latin = _font(paths.FONT_ITEM_STACK, mouse_px)
    life_text = "生命 %d/%d" % (vit["hp"], vit["max_hp"])
    mana_text = "魔力"
    vital_col = (MOUSE_TEXT_WHITE, MOUSE_TEXT_WHITE, MOUSE_TEXT_WHITE, 255)
    text_entries.extend(_mixed_text_entries(
        life_text, vit["life_label_center_x"], vit["life_label_y"],
        vital_cjk, vital_latin, vital_col, "ma", 0.0))
    text_entries.append((mana_text, vit["mana_label_left_x"],
                         vit["mana_label_y"], vital_cjk, vital_col, "la", 0))
    texts.extend([life_text, mana_text])

    # ---- 物品 + 堆叠数字 ----
    main_drawn = []
    _draw_items_into(img, rects, items, INVENTORY_SCALE, dpi,
                     text_entries, main_drawn, texts, slot_px)
    coin_drawn = []
    _draw_items_into(img, coin_rects, coin_items, COIN_SCALE, dpi,
                     text_entries, coin_drawn, texts, coin_px)
    ammo_drawn = []
    _draw_items_into(img, ammo_rects, ammo_items, COIN_SCALE, dpi,
                     text_entries, ammo_drawn, texts, coin_px)
    trash_drawn = []
    if trash_item:
        _draw_items_into(img, [trash], [trash_item], INVENTORY_SCALE, dpi,
                         text_entries, trash_drawn, texts, slot_px)

    _draw_texts(img, text_entries)

    # 静态几何信息仍按需返回（供测试与命中判定）
    equip_specs = equipment_slots(dpi)
    equip_rects = equip_slot_rects(dpi)
    equip_ticks = equip_tick_rects(dpi)
    return {
        "image": img,
        "rects": rects,
        "coin_rects": coin_rects,
        "ammo_rects": ammo_rects,
        "trash_rect": trash,
        "small_buttons": small_btns,
        "items": main_drawn,
        "coin_items": coin_drawn,
        "ammo_items": ammo_drawn,
        "trash_items": trash_drawn,
        "texts": texts,
        "hotbar_styles": hotbar_styles,
        "selected": selected,
        "equipment_slots": equip_specs,
        "equip_rects": equip_rects,
        "equip_ticks": equip_ticks,
        "defense": (def_cx, def_cy, _def_w, _def_h),
        "vitals": dict(vit, defense=int(defense)),
        "W": W,
        "H": H,
        "slot_px": slot_px,
        "coin_px": coin_px,
        "grid_right": rects[-1][0] + rects[-1][2],
        "grid_bottom": rects[-1][1] + rects[-1][3],
        "equip_bottom": max(r[1] + r[3] for cols in equip_rects.values()
                            for r in cols),
    }


def theme_path(name):
    import os
    return os.path.join(paths.UI_DIR, name)


def _draw_footer_rect(ui):
    dpi = max(1.0, float(ui or 1.0))
    sc = lambda v: theme.sc(dpi, v)
    W, H = sc(WIN_W), sc(WIN_H)
    btn_w, btn_h = sc(BTN_W), sc(BTN_H)
    return (W - sc(20) - btn_w, H - sc(10) - btn_h, btn_w, btn_h)


def _footer_strip_bounds(ui):
    """底部状态条实际覆盖的横带 (top, height)，页脚缓存只需这块而非整窗。"""
    dpi = max(1.0, float(ui or 1.0))
    sc = lambda v: theme.sc(dpi, v)
    H = sc(WIN_H)
    btn_y = H - sc(10) - sc(BTN_H)
    strip_top = max(0, int(round(btn_y - 4 * dpi)))
    strip_h = max(1, min(H - strip_top, int(round(sc(BTN_H) + 8 * dpi))))
    return strip_top, strip_h


def _draw_footer(img, ui, stats, footer, hover, notice=""):
    """在背包下方绘制状态摘要 + 统一 60×28 关闭按钮。"""
    dpi = max(1.0, float(ui or 1.0))
    sc = lambda v: theme.sc(dpi, v)
    W, H = img.size
    btn_w, btn_h = sc(BTN_W), sc(BTN_H)
    btn_x = W - sc(20) - btn_w
    btn_y = H - sc(10) - btn_h

    btn = theme.button_bg(btn_w, btn_h, hover, dpi)
    _paste(img, btn, btn_x, btn_y)

    info = "  ·  ".join([p for p in (str(stats or ""), str(footer or ""),
                                   str(notice or "")) if p])
    # Droid Sans Fallback 缺 U+00B7 中点（会变豆腐块），用同字体的「・」代替
    info = info.replace("·", "・")
    footer_px = FOOTER_FONT_PX * dpi
    cjk_font = _font(paths.FONT_MOUSE_TEXT, footer_px)
    latin_font = _font(paths.FONT_ITEM_STACK, footer_px)
    btn_cjk = cjk_font
    btn_latin = latin_font
    shadow = max(1.0, 1.0 * dpi)
    # 只分配页脚高度的一条横带（不再为两行文字新建两张整窗 732×445 透明层）
    strip_top = max(0, int(round(btn_y - 4 * dpi)))
    strip_h = max(1, min(H - strip_top, int(round(btn_h + 8 * dpi))))
    shadows = Image.new("RGBA", (W, strip_h), (0, 0, 0, 0))
    mains = Image.new("RGBA", (W, strip_h), (0, 0, 0, 0))
    sd, md = ImageDraw.Draw(shadows), ImageDraw.Draw(mains)
    cy = btn_y + btn_h // 2 - strip_top
    if info:
        _draw_mixed_text(sd, md, info, sc(20), cy, cjk_font, latin_font,
                         (238, 238, 238, 255), "lm", shadow)
    _draw_mixed_text(sd, md, "关闭", btn_x + btn_w // 2, cy, btn_cjk,
                     btn_latin, (244, 244, 244, 255), "mm", shadow)
    img.alpha_composite(shadows, (0, strip_top))
    img.alpha_composite(mains, (0, strip_top))
    return (btn_x, btn_y, btn_w, btn_h)


def _inventory_entries(inv):
    """背包模型 → compose_inventory 需要的贴图条目；空槽返回 None 占位。"""
    def entry(slot):
        if not slot:
            return None
        d = inv_mod.ITEMS.get(slot.get("id"))
        if d is None:
            return None
        return (d.texture, int(slot.get("count", 0)))

    main = [entry(s) for s in inv.main[:inv_mod.MAIN_SIZE]]
    main.extend([None] * (inv_mod.MAIN_SIZE - len(main)))
    coins = [entry(s) for s in inv.coins[:inv_mod.COIN_SIZE]]
    coins.extend([None] * (inv_mod.COIN_SIZE - len(coins)))
    ammo = [entry(s) for s in inv.ammo[:inv_mod.AMMO_SIZE]]
    ammo.extend([None] * (inv_mod.AMMO_SIZE - len(ammo)))
    return main, coins, ammo, entry(inv.trash)


def _flatten_rgb(img, bg=None):
    """RGBA → RGB，按窗口透明键色/底色压平。

    Windows 上 ImageTk.PhotoImage 转换 RGBA 整窗大图非常慢（实测 732×445
    约 150–190ms，RGB 只要 4ms），且 transparentcolor 窗口本来就只能把
    透明键色当镂空。因此显示用大图统一压平成 RGB 再交给 Tk。
    """
    if img.mode == "RGB":
        return img
    if bg is None:
        hx = str(theme.BG_KEY).lstrip("#")
        bg = tuple(int(hx[i:i + 2], 16) for i in (0, 2, 4))
    # RGB 底图 + alpha 蒙版 paste 与 RGBA alpha_composite 像素一致，但少一次
    # 整窗 RGBA 合成（1251×766 实测约 16ms → 9ms）。
    base = Image.new("RGB", img.size, (bg[0], bg[1], bg[2]))
    base.paste(img, (0, 0), img)
    return base


def _make_tooltip(text, ui, boxed=True):
    """原版悬停文字。

    boxed=True（槽位里有物品）：原版 Main.MouseText 物品悬停——不透明深蓝底框
    （Utils.DrawInvBG 用 Inventory_Back13 九宫格，Color(23,25,81)*0.925f），
    文字为 MouseText 字体的纯白字 + 4 向黑色阴影（spread=2）。
    boxed=False（按钮/空垃圾桶）：原版 MouseTextNoOverride 单行——没有底框，
    同款白字 + 4 向黑色阴影（spread=2）。
    中文（Droid Sans Fallback）与 ASCII 数字/括号（Andy Bold）按原版混合字体绘制。
    """
    dpi = max(1.0, float(ui or 1.0))
    text = str(text)
    # 原版 MouseText 16pt（96/72 → 21.33px）scale=1.0；Droid 缺 ASCII 字形，
    # 英文/数字用同字号 Andy Bold 代替，保持视觉大小一致。
    tip_px = HUD_FONT_PT * PT_TO_PX * dpi
    cjk_font = _font(paths.FONT_MOUSE_TEXT, tip_px)
    latin_font = _font(paths.FONT_ITEM_STACK, tip_px)
    runs = _split_runs(text, cjk_font, latin_font)
    tw = sum(f.getlength(run) for run, f in runs)
    th = _line_h(cjk_font)
    spread = 2.0 * dpi

    def _paint(size, ox, oy, fill):
        shadows = Image.new("RGBA", size, (0, 0, 0, 0))
        mains = Image.new("RGBA", size, (0, 0, 0, 0))
        _draw_mixed_text(ImageDraw.Draw(shadows), ImageDraw.Draw(mains), text,
                         ox, oy, cjk_font, latin_font, fill, "la", spread, 255)
        return shadows, mains

    if boxed:
        pad_l = theme.sc(dpi, 14)
        pad_t = theme.sc(dpi, 9)
        w = max(1, int(round(tw)) + theme.sc(dpi, 28))
        h = max(1, th + theme.sc(dpi, 13))
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        _draw_inv_bg(im, 0, 0, w, h, TOOLTIP_BOX_TINT, dpi)
        sh, mn = _paint((w, h), pad_l, pad_t, (255, 255, 255, 255))
        im.alpha_composite(sh)
        im.alpha_composite(mn)
        return im
    pad = max(1, int(math.ceil(spread)))
    w = max(1, int(math.ceil(tw)) + pad * 2 + 1)
    h = max(1, th + pad * 2 + 1)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sh, mn = _paint((w, h), pad, pad,
                    (MOUSE_TEXT_WHITE, MOUSE_TEXT_WHITE, MOUSE_TEXT_WHITE, 255))
    im.alpha_composite(sh)
    im.alpha_composite(mn)
    return im


def held_cursor_scale(now=None):
    """原版 CursorColor：cursorAlpha 0.6..1.0 三角波往返，cursorScale=alpha*0.3+0.8。"""
    t = time.monotonic() if now is None else float(now)
    phase = (t / CURSOR_PERIOD) % 1.0
    tri = 1.0 - abs(2.0 * phase - 1.0)
    alpha = CURSOR_ALPHA_MIN + (CURSOR_ALPHA_MAX - CURSOR_ALPHA_MIN) * tri
    # 量化到 0.02，缓存 7 档小图，避免每帧重采样
    return round(round((0.8 + 0.3 * alpha) / 0.02) * 0.02, 3)


@lru_cache(maxsize=128)
def _held_image_cached(path, count, cursor_scale, ui):
    """原版 DrawInterface_38_MouseCarriedObject：ItemSlot.Draw(context=21, 鼠标坐标)。

    context 21 不画槽底；图标以 cursorScale 缩放后居中在鼠标点 +26*cursorScale
    的虚拟槽中心；堆叠数字画在 +(10,26)*cursorScale，白字 + spread=cursorScale
    的 4 向黑阴影。返回以「鼠标点」为左上角、边长 52*cursorScale 的透明图。
    """
    dpi = max(1.0, float(ui or 1.0))
    scale = float(cursor_scale)
    icon = _load_item_icon(path, scale, dpi)
    if icon is None:
        return None
    side = max(1, int(round(52.0 * scale * dpi)))
    img = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    cx = side / 2.0
    _paste(img, icon, int(round(cx - icon.width / 2.0)),
           int(round(cx - icon.height / 2.0)))
    if int(count) > 1:
        font = _font(paths.FONT_ITEM_STACK,
                     14.0 * PT_TO_PX * scale * dpi)
        _draw_texts(img, [(
            str(int(count)),
            int(round(10.0 * scale * dpi)),
            int(round(26.0 * scale * dpi)),
            font, (255, 255, 255, 255), "la", scale * dpi,
        )])
    return img


def show_inventory(pet=None, items=None, coin_items=None, ammo_items=None,
                   stats="", footer="", *, vitals=None, root=None, inventory=None,
                   on_change=None):
    """打开可交互的原版主背包窗口；返回 Toplevel。

    inventory=None 时保持旧的只读展示模式（items/coin_items/ammo_items 直接画）。
    传入 Inventory 后：左键选中再点另一格交换；右键/Shift+左键进垃圾桶；
    整理/快速堆叠按钮直接改背包；关闭时清空垃圾桶并自动存档。
    """
    if root is None:
        root = getattr(pet, "root", None)
    if root is None:
        root = tk.Tk()
    ui = max(1.0, float(getattr(pet, "ui", 1.0) or 1.0)) if pet is not None else 1.0
    inv = inventory
    if inv is None and pet is not None and items is None:
        inv = getattr(pet, "inventory", None)

    W, H = theme.sc(ui, WIN_W), theme.sc(ui, WIN_H)
    x, y = _clamp_center(root, W, H, pet)

    win = tk.Toplevel(root)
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
    win.geometry("%dx%d+%d+%d" % (W, H, x, y))
    canvas = tk.Canvas(win, width=W, height=H, bg=theme.BG_KEY,
                       highlightthickness=0, bd=0)
    canvas.pack(fill="both", expand=True)

    state = {
        "hover": False, "closed": False, "photo": None,
        "registered": False, "normal": None, "hover_img": None,
        "selected": None, "hover_ref": None, "hover_btn": None,
        "notice": "", "mouse": (0, 0), "tip_photo": None,
        "held_photo": None,
        "base_item": None, "hover_rect_item": None,
        "tip_item": None, "held_item": None,
        "tip_cache": {}, "held_cache": {}, "btn_hover_cache": {},
        "btn_hover_photo": None, "held_scale": None,
        "base_rgb": None, "held_patch": None, "tip_patch": None,
        "btn_hover_patch": None,
        "tip_text": "", "tip_kind": "",
        "held_timer": None, "mouse_text_color": 245,
        "slot_rects": [], "btn_rect": (0, 0, 0, 0), "geom": None,
        "in_local": False, "listener": None, "gen": 0,
        "inside": False, "save_timer": None,
        "right_down": False, "right_timer": None,
        "left_down": False,
    }

    api = getattr(pet, "boss_api", None)
    footer_cache = {}
    # 原版 cursorScale 最大 1.10（alpha=1.0），固定补丁要容纳最大尺寸的图标。
    held_max_side = max(1, int(math.ceil(
        52.0 * (CURSOR_ALPHA_MAX * 0.3 + 0.8) * ui)))

    def _footer_overlay(hover):
        fkey = (ui, str(stats or ""), str(footer or ""),
                str(state["notice"] or ""), bool(hover))
        cached = footer_cache.get(fkey)
        if cached is None:
            overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            _draw_footer(overlay, ui, stats, footer, hover, state["notice"])
            # 只保留底部状态条横带；之后 alpha_composite 不必扫整窗透明像素。
            strip_top, strip_h = _footer_strip_bounds(ui)
            strip = overlay.crop((0, strip_top, W,
                                  min(H, strip_top + strip_h)))
            cached = (strip, strip_top)
            if len(footer_cache) > 12:
                footer_cache.clear()
            footer_cache[fkey] = cached
        return cached

    def rebuild():
        if inv is not None:
            m_items, c_items, a_items, t_item = _inventory_entries(inv)
        else:
            m_items, c_items, a_items, t_item = items, coin_items, ammo_items, None
        sel_idx = int(inv.selected) if inv is not None else -1
        # 内容/选中快捷栏格变化时重合成；仅悬停变化直接复用。
        sig = (ui, stats, footer, state["notice"],
               tuple(m_items), tuple(c_items), tuple(a_items), t_item, sel_idx,
               tuple(sorted((str(k), int(vv or 0))
                            for k, vv in (vitals or {}).items())))
        if state.get("rebuild_sig") == sig and state["normal"] is not None:
            return
        state["rebuild_sig"] = sig
        state["gen"] += 1
        geom = compose_inventory(ui, m_items, c_items, a_items,
                                 trash_item=t_item, selected=sel_idx,
                                 vitals=vitals)
        state["geom"] = geom
        base = geom["image"]
        normal = base.copy()
        strip, strip_top = _footer_overlay(False)
        normal.alpha_composite(strip, (0, strip_top))
        state["normal"] = normal
        # 只有鼠标真的移到「关闭」按钮上时才需要悬停底图，先不预先复制/合成。
        state["hover_img"] = None
        btn_rect = _draw_footer_rect(ui)
        state["btn_rect"] = btn_rect
        slots = []
        for i, (rx, ry, rw, rh) in enumerate(geom["rects"]):
            slots.append(((rx, ry, rx + rw, ry + rh), ("main", i)))
        for i, (rx, ry, rw, rh) in enumerate(geom["coin_rects"]):
            slots.append(((rx, ry, rx + rw, ry + rh), ("coin", i)))
        for i, (rx, ry, rw, rh) in enumerate(geom["ammo_rects"]):
            slots.append(((rx, ry, rx + rw, ry + rh), ("ammo", i)))
        tx, ty, tw_, th_ = geom["trash_rect"]
        slots.append(((tx, ty, tx + tw_, ty + th_), ("trash", 0)))
        state["slot_rects"] = slots
        win._inventory_texts = list(geom["texts"]) + [
            str(stats or ""), str(footer or ""), str(state["notice"] or ""),
            "关闭"]
        win._inventory_state = state

    def hit_slot(mx, my):
        for (x0, y0, x1, y1), ref in state["slot_rects"]:
            if x0 <= mx < x1 and y0 <= my < y1:
                return ref
        return None

    def hit_button(mx, my):
        bx, by, bw, bh = state["btn_rect"]
        if bx <= mx < bx + bw and by <= my < by + bh:
            return "close"
        geom = state["geom"]
        if geom is not None:
            for key in ("quickstack", "sort", "bestiary", "emotes"):
                rx, ry, rw, rh = geom["small_buttons"][key]
                if rx <= mx < rx + rw and ry <= my < ry + rh:
                    return key
        return None

    def _slot_rect(ref):
        for rect, r in state["slot_rects"]:
            if r == ref:
                return rect
        return None

    def _tip_spec(mx, my):
        """返回 (文字, 样式)：item=带原版深蓝底框的槽位物品悬停，plain=无框单行。"""
        # 原版 DrawInterface_33_MouseText：鼠标拿着物品（Main.mouseItem）时不显示槽位提示
        if inv is not None and inv.held and int(inv.held.get("count", 0)) > 0:
            return "", ""
        ref = hit_slot(mx, my)
        if ref is not None:
            slot = inv.get_slot(ref) if inv is not None else None
            if slot:
                d = inv_mod.ITEMS.get(slot.get("id"))
                if d:
                    stack = int(slot.get("count", 1))
                    # 原版 Item.GetHoverName：堆叠 > 1 时追加 " (数量)"
                    text = d.name if stack <= 1 else "%s (%d)" % (d.name, stack)
                    return text, "item"
            if ref[0] == "trash":
                # 空垃圾桶：原版 hoverItemName = Lang.inter[3]（无明显底框单行）
                return "垃圾桶", "plain"
            return "", ""
        btn = hit_button(mx, my)
        return {
            "close": "关闭",
            "quickstack": "快速堆叠到附近宝箱",
            "sort": "整理背包",
            "bestiary": "怪物图鉴",
            "emotes": "表情",
        }.get(btn, ""), ("plain" if btn else "")

    def _schedule_held_tick():
        if state["held_timer"] is None and not state["closed"]:
            try:
                state["held_timer"] = win.after(40, _held_tick)
            except Exception:
                state["held_timer"] = None

    def _held_tick():
        state["held_timer"] = None
        if state["closed"]:
            return
        held = inv.held if inv is not None else None
        if held and int(held.get("count", 0)) > 0:
            # 光标缩放每 ~64ms 才换一档；档位没变时不用重绘，避免无意义闪烁。
            if state.get("inside") and held_cursor_scale() != state.get("held_scale"):
                redraw()
            else:
                _schedule_held_tick()

    def _hide_patch(item_key, photo_key, patch_key):
        state[photo_key] = None
        if patch_key is not None:
            state[patch_key] = None
        item = state.get(item_key)
        if item is not None:
            try:
                canvas.delete(item)
            except Exception:
                pass
            state[item_key] = None

    def _compose_patch(overlay, px, py):
        """把透明 overlay 叠到 base 的局部 RGB 切块上，返回 (patch, x, y)。

        窗口开启了 -transparentcolor：若把 RGBA overlay 单独压平后作为 canvas
        image 叠在背包上，它的透明底色会变成窗口透明键，把底下的背包 UI 挖穿。
        因此叠加层必须先和底图对应区域合成，再作为一块不透明补丁显示。
        """
        base_rgb = state.get("base_rgb")
        if overlay is None or base_rgb is None:
            return None, 0, 0
        px, py = int(px), int(py)
        sw, sh = overlay.size
        x0, y0 = max(0, px), max(0, py)
        x1, y1 = min(W, px + sw), min(H, py + sh)
        if x1 <= x0 or y1 <= y0:
            return None, 0, 0
        if (x0, y0, x1 - x0, y1 - y0) != (px, py, sw, sh):
            overlay = overlay.crop((x0 - px, y0 - py, x1 - px, y1 - py))
        if overlay.mode != "RGBA":
            overlay = overlay.convert("RGBA")
        patch = base_rgb.crop((x0, y0, x1, y1))
        patch.paste(overlay, (0, 0), overlay)
        return patch, x0, y0

    def _draw_patch(item_key, photo_key, patch_key, overlay, px, py):
        """显示/原地更新一块叠加补丁；尺寸不变时复用同一张 PhotoImage。"""
        patch, x0, y0 = _compose_patch(overlay, px, py)
        if patch is None:
            _hide_patch(item_key, photo_key, patch_key)
            return False
        ph = state.get(photo_key)
        item = state.get(item_key)
        if (ph is None or ph.width() != patch.width
                or ph.height() != patch.height):
            try:
                ph = ImageTk.PhotoImage(patch, master=win)
            except Exception:
                return False
            state[photo_key] = ph
            if item is None:
                item = canvas.create_image(
                    x0, y0, anchor="nw", image=ph, tags=("overlay",))
                state[item_key] = item
                item = None
            else:
                canvas.itemconfig(item, image=ph)
        else:
            try:
                ph.paste(patch)
            except Exception:
                try:
                    ph = ImageTk.PhotoImage(patch, master=win)
                    state[photo_key] = ph
                    if item is None:
                        item = canvas.create_image(
                            x0, y0, anchor="nw", image=ph, tags=("overlay",))
                        state[item_key] = item
                        item = None
                    else:
                        canvas.itemconfig(item, image=ph)
                except Exception:
                    return False
            if item is None and state.get(item_key) is None:
                item = canvas.create_image(
                    x0, y0, anchor="nw", image=ph, tags=("overlay",))
                state[item_key] = item
                item = None
        if item is not None:
            canvas.coords(item, x0, y0)
            canvas.itemconfig(item, state="normal")
        if patch_key is not None:
            state[patch_key] = patch
        return True

    def _draw_held_patch(overlay, mx, my):
        """光标拿着的物品：固定尺寸补丁里按鼠标位置合成，PhotoImage 不重建。"""
        base_rgb = state.get("base_rgb")
        side = held_max_side
        if overlay is None or base_rgb is None or not side:
            _hide_patch("held_item", "held_photo", "held_patch")
            return False
        mx = max(0, min(int(mx), W - 1))
        my = max(0, min(int(my), H - 1))
        side = min(int(side), W, H)
        px = max(0, min(mx, W - side))
        py = max(0, min(my, H - side))
        patch = base_rgb.crop((px, py, px + side, py + side))
        ox, oy = mx - px, my - py
        ow, oh = overlay.size
        vw, vh = min(ow, side - ox), min(oh, side - oy)
        if vw <= 0 or vh <= 0:
            _hide_patch("held_item", "held_photo", "held_patch")
            return False
        ov = overlay if (vw == ow and vh == oh) else overlay.crop((0, 0, vw, vh))
        patch.paste(ov, (ox, oy), ov)
        ph = state.get("held_photo")
        item = state.get("held_item")
        if ph is None or ph.width() != patch.width or ph.height() != patch.height:
            try:
                ph = ImageTk.PhotoImage(patch, master=win)
            except Exception:
                return False
            state["held_photo"] = ph
            if item is None:
                item = canvas.create_image(
                    px, py, anchor="nw", image=ph, tags=("overlay",))
                state["held_item"] = item
                item = None
            else:
                canvas.itemconfig(item, image=ph)
        else:
            try:
                ph.paste(patch)
            except Exception:
                return False
            if item is None:
                item = canvas.create_image(
                    px, py, anchor="nw", image=ph, tags=("overlay",))
                state["held_item"] = item
                item = None
        if item is not None:
            canvas.coords(item, px, py)
            canvas.itemconfig(item, state="normal")
        state["held_patch"] = patch
        return True

    def redraw():
        if state["closed"] or state["normal"] is None:
            return
        if state["hover"]:
            if state["hover_img"] is None and state.get("geom") is not None:
                hover_img = state["geom"]["image"].copy()
                strip, strip_top = _footer_overlay(True)
                hover_img.alpha_composite(strip, (0, strip_top))
                state["hover_img"] = hover_img
            base = state["hover_img"] or state["normal"]
        else:
            base = state["normal"]
        key = (state["gen"], id(base), ui)
        if state.get("display_key") == key and state.get("display_img") is not None:
            img = state["display_img"]          # 鼠标移动只换提示/手持层，底图复用
        else:
            # 快捷栏选中样式（白色 Alpha200 编号 + 上移 2px）已由 compose_inventory
            # 按原版烘进底图；原版主背包没有金色描边矩形，不再画程序化矩形。
            img = base
            state["display_key"] = key
            state["display_img"] = img
        if (state.get("base_key") != key or state.get("photo") is None
                or state.get("base_rgb") is None):
            # 只在底图真的变了才重建大图 PhotoImage；鼠标移动复用同一张。
            try:
                flat = _flatten_rgb(img)
                ph = ImageTk.PhotoImage(flat, master=win)
            except Exception:
                return
            state["photo"] = ph
            state["base_rgb"] = flat
            state["base_key"] = key
            win._theme_photo = ph
            if state["base_item"] is None:
                state["base_item"] = canvas.create_image(
                    0, 0, anchor="nw", image=ph)
            else:
                canvas.itemconfig(state["base_item"], image=ph)
        try:
            # 悬停按钮：原版切换为悬停帧贴图（ChestStack_1 / Sort_1 / 图鉴第 2 帧 /
            # 表情第 2 帧），不画程序化矩形描边。
            hb = state["hover_btn"]
            geom = state["geom"]
            if hb in ("quickstack", "sort", "bestiary", "emotes") and geom is not None:
                bkey = (hb, ui)
                bcached = state["btn_hover_cache"].get(bkey)
                if bcached is None:
                    bcached = _small_button_image(hb, True, ui)
                    if len(state["btn_hover_cache"]) > 16:
                        state["btn_hover_cache"].clear()
                    state["btn_hover_cache"][bkey] = bcached
                rx, ry = geom["small_buttons"][hb][0], geom["small_buttons"][hb][1]
                _draw_patch("hover_rect_item", "btn_hover_photo",
                            "btn_hover_patch", bcached, rx, ry)
            else:
                _hide_patch("hover_rect_item", "btn_hover_photo",
                            "btn_hover_patch")

            # 悬停提示：槽位物品=原版深蓝底框 tooltip；按钮/空垃圾桶=无框单行。
            mx, my = state["mouse"]
            inside = bool(state.get("inside"))
            tip, tip_kind = _tip_spec(mx, my) if inside else ("", "")
            state["tip_text"] = tip
            state["tip_kind"] = tip_kind
            if tip:
                boxed = (tip_kind == "item")
                tkey = (tip, ui, boxed)
                cached = state["tip_cache"].get(tkey)
                if cached is None:
                    tip_img = _make_tooltip(tip, ui, boxed=boxed)
                    cached = (tip_img.width, tip_img.height, tip_img)
                    if len(state["tip_cache"]) > 48:
                        state["tip_cache"].clear()
                    state["tip_cache"][tkey] = cached
                tw, th, tip_img = cached
                if boxed:
                    # Main.MouseText: (mouseX+16, mouseY+16) → 不透明框 +8,+2 →
                    # 文本 (mouse+24,mouse+18)，底框 = 文本 -(14,9) = mouse +(10,9)
                    tx = mx + theme.sc(ui, 10)
                    ty = my + theme.sc(ui, 9)
                else:
                    # MouseTextNoOverride：文本起点 mouse+14，阴影外扩 2px
                    pad = max(1, int(math.ceil(2.0 * ui)))
                    tx = mx + theme.sc(ui, 14) - pad
                    ty = my + theme.sc(ui, 14) - pad
                if tx + tw > W:
                    tx = mx - tw - theme.sc(ui, 8)
                if ty + th > H:
                    ty = my - th - theme.sc(ui, 8)
                tx = max(0, min(tx, W - tw))
                ty = max(0, min(ty, H - th))
                _draw_patch("tip_item", "tip_photo", "tip_patch",
                            tip_img, tx, ty)
            else:
                _hide_patch("tip_item", "tip_photo", "tip_patch")

            # 鼠标上拿着的物品（原版 Main.mouseItem / DrawInterface_38）：
            # 不画槽底；图标按 cursorScale 缩放并居中在光标右下 26*scale 处，
            # cursorScale 按原版 0.98..1.10 呼吸（CursorColor）。
            held = inv.held if inv is not None else None
            if inside and held and int(held.get("count", 0)) > 0:
                hd = inv_mod.ITEMS.get(held.get("id"))
                hcnt = int(held.get("count", 1))
                hs = held_cursor_scale()
                state["held_scale"] = hs
                himg = (_held_image_cached(hd.texture, hcnt, hs, ui)
                        if hd is not None else None)
                if _draw_held_patch(himg, mx, my):
                    _schedule_held_tick()
                elif state["held_item"] is not None:
                    _hide_patch("held_item", "held_photo", "held_patch")
            else:
                state["held_scale"] = None
                _hide_patch("held_item", "held_photo", "held_patch")

            # 补丁从纯底图切出，若多个叠加层重叠，按 按钮 < 提示 < 手持 的顺序置顶。
            for item_key in ("hover_rect_item", "tip_item", "held_item"):
                item = state.get(item_key)
                if item is not None:
                    try:
                        canvas.tag_raise(item)
                    except Exception:
                        pass
        except Exception:
            return

    def _safe_save():
        if pet is None:
            return
        fn = getattr(pet, "save", None)
        if callable(fn):
            try:
                fn()
            except Exception:
                pass

    def _flush_save():
        state["save_timer"] = None
        _safe_save()

    def _schedule_save():
        """合并连续点击/右键连拿产生的存档：停止操作约 0.22s 后写一次。"""
        if pet is None:
            return
        if state.get("save_timer") is not None:
            try:
                win.after_cancel(state["save_timer"])
            except Exception:
                pass
            state["save_timer"] = None
        try:
            state["save_timer"] = win.after(220, _flush_save)
        except Exception:
            _safe_save()

    def _cancel_timer(key):
        timer = state.get(key)
        if timer is not None:
            state[key] = None
            try:
                win.after_cancel(timer)
            except Exception:
                pass

    def refresh():
        rebuild()
        redraw()
        if callable(on_change):
            try:
                on_change()
            except Exception:
                pass

    def _on_inv_change():
        if state["closed"] or state["in_local"]:
            return
        refresh()

    def close(_event=None):
        if state["closed"]:
            return
        state["closed"] = True
        _cancel_timer("held_timer")
        _cancel_timer("right_timer")
        _cancel_timer("save_timer")
        state["right_down"] = False
        if inv is not None:
            # 原版关闭背包：鼠标上拿着的物品放回背包（Main.mouseItem → 背包），
            # 然后销毁垃圾桶里的物品
            try:
                inv.return_held()
            except Exception:
                pass
            try:
                inv.remove_listener(_on_inv_change)
            except Exception:
                pass
            old = inv.clear_trash()
            if old is not None:
                _safe_save()
        _safe_save()
        if api is not None and state["registered"]:
            try:
                api.unregister_window(win)
            except Exception:
                pass
        try:
            win.grab_release()
        except Exception:
            pass
        try:
            win.destroy()
        except Exception:
            pass

    def on_motion(e):
        state["inside"] = True
        state["mouse"] = (e.x, e.y)
        bx, by, bw, bh = state["btn_rect"]
        over = bx <= e.x <= bx + bw and by <= e.y <= by + bh
        old = (state["hover"], state["hover_ref"], state["hover_btn"])
        new = over, hit_slot(e.x, e.y), hit_button(e.x, e.y)
        state["hover"], state["hover_ref"], state["hover_btn"] = new
        held_now = bool(inv is not None and inv.held
                        and int(inv.held.get("count", 0)) > 0)
        tip_now = bool(_tip_spec(e.x, e.y)[0])
        # 鼠标在空白区滑动：无提示、没拿东西、悬停态也不变时无需重绘。
        if old == new and not held_now and not tip_now \
                and not state["tip_item"] and not state["held_item"]:
            return
        redraw()

    def on_enter(_e):
        state["inside"] = True

    def on_leave(_e):
        state["inside"] = False
        state["left_down"] = False
        state["mouse"] = (-1, -1)
        state["hover"] = False
        state["hover_ref"] = None
        state["hover_btn"] = None
        state["tip_photo"] = None
        # 离开窗口时停止右键连拿，避免鼠标在窗外还继续从原槽位取物品。
        state["right_down"] = False
        _cancel_timer("right_timer")
        redraw()

    def _do_trash(ref):
        state["in_local"] = True
        try:
            ok = inv.move_to_trash(ref)
            state["notice"] = "已放入垃圾桶" if ok else ""
        finally:
            state["in_local"] = False
        if ok:
            refresh()
            _schedule_save()

    def on_click(e):
        mx, my = e.x, e.y
        state["mouse"] = (mx, my)
        state["inside"] = True
        btn = hit_button(mx, my)
        if btn is not None:
            if btn == "close":
                close()
                return
            if inv is None:
                return
            state["in_local"] = True
            try:
                if btn == "sort":
                    changed = inv.sort()
                    state["notice"] = "已整理" if changed else "已经是整理好的"
                elif btn == "quickstack":
                    n = inv.quick_stack()
                    state["notice"] = ("已存入附近箱子" if n
                                       else "附近没有可存放物品的箱子")
                elif btn == "bestiary":
                    # 原版点击背包图鉴按钮：关闭背包并打开 UIBestiaryTest
                    state["in_local"] = False
                    close()
                    try:
                        from deskpet.ui import terraria_bestiary
                        pet.root.after(10, lambda p=pet: terraria_bestiary.show_bestiary(p))
                    except Exception:
                        pass
                    return
                elif btn == "emotes":
                    # 原版点击背包表情按钮：关闭背包并打开 UIEmotesMenu
                    state["in_local"] = False
                    close()
                    try:
                        from deskpet.ui import terraria_emotes
                        pet.root.after(10, lambda p=pet: terraria_emotes.show_emotes(p))
                    except Exception:
                        pass
                    return
            finally:
                state["in_local"] = False
            refresh()
            _schedule_save()
            return
        ref = hit_slot(mx, my)
        if inv is None:
            return
        if ref is None:
            # 点空白不丢下手中物品；但若之前有提示，需要连页脚一起刷新清掉。
            if state["notice"]:
                state["notice"] = ""
                refresh()
            else:
                redraw()
            return
        # Shift+左键（空手）：原版快速移到垃圾桶；手里拿着东西时不触发
        if (getattr(e, "state", 0) & 0x0001) and inv.held is None:
            _do_trash(ref)
            return
        # 原版 ItemSlot.LeftClick：空手拿起整堆 / 放下 / 同类合并 / 异类交换
        state["in_local"] = True
        try:
            ok, notice = inv.left_click(ref)
            state["notice"] = notice
        finally:
            state["in_local"] = False
        state["hover_ref"] = ref
        refresh()
        if ok:
            _schedule_save()

    def on_double(e):
        """兼容旧入口：双击就是两次独立左键（原版没有双击专用逻辑）。"""
        if inv is None:
            return
        on_click(e)

    def _apply_right(mx, my):
        if inv is None:
            return False
        ref = hit_slot(mx, my)
        if ref is None:
            return False
        state["mouse"] = (mx, my)
        state["in_local"] = True
        try:
            ok, notice = inv.right_click(ref)
            state["notice"] = notice
        finally:
            state["in_local"] = False
        refresh()
        if ok:
            _schedule_save()
        return ok

    def on_right_click(e):
        """右键单击：原版 ItemSlot.RightClick，从槽位拿 1 个到鼠标上。"""
        state["inside"] = True
        _apply_right(e.x, e.y)

    def _right_repeat():
        state["right_timer"] = None
        if state["closed"] or not state["right_down"] or not state["inside"]:
            return
        _apply_right(*state["mouse"])
        if state["right_down"] and not state["closed"]:
            try:
                state["right_timer"] = win.after(100, _right_repeat)
            except Exception:
                state["right_timer"] = None

    def on_right_press(e):
        """右键按住：先拿 1 个，约 0.5s 后按原版节奏每 0.1s 再拿 1 个。"""
        state["inside"] = True
        state["mouse"] = (e.x, e.y)
        state["right_down"] = True
        _cancel_timer("right_timer")
        _apply_right(e.x, e.y)
        if not state["closed"]:
            try:
                state["right_timer"] = win.after(500, _right_repeat)
            except Exception:
                state["right_timer"] = None

    def on_right_release(_e=None):
        state["right_down"] = False
        _cancel_timer("right_timer")

    def on_focus_press(_e=None):
        state["inside"] = True
        state["left_down"] = True
        try:
            canvas.focus_set()
        except Exception:
            pass

    def on_left_release(e):
        # 只有在背包窗口内按下左键后的松开才算一次点击；防止在别的窗口
        # 按下鼠标、滑到背包上松开时误拿/误放物品。
        if not state.get("left_down"):
            return
        state["left_down"] = False
        on_click(e)

    def on_key(e):
        """背包打开时按 1..9/0 切换快捷栏（main[0..9]）。"""
        if inv is None or state["closed"]:
            return
        ch = getattr(e, "char", "") or ""
        ks = getattr(e, "keysym", "") or ""
        key = ch if (ch and ch in "1234567890") else ""
        if not key and ks.startswith("KP_") and ks[3:] in "1234567890":
            key = ks[3:]
        if not key or key not in "1234567890":
            return
        idx = 9 if key == "0" else int(key) - 1
        state["in_local"] = True
        try:
            inv.select_hotbar(idx)
        finally:
            state["in_local"] = False
        refresh()
        _schedule_save()

    def on_destroy(evt):
        if evt.widget is win and not state["closed"]:
            state["closed"] = True
            _cancel_timer("held_timer")
            _cancel_timer("right_timer")
            if state.get("save_timer") is not None:
                _cancel_timer("save_timer")
                _safe_save()
            if inv is not None:
                inv.remove_listener(_on_inv_change)

    canvas.bind("<Motion>", on_motion)
    canvas.bind("<Enter>", on_enter)
    canvas.bind("<Leave>", on_leave)
    # 原版背包在鼠标左键松开（mouseLeftRelease）时处理槽位点击；只绑定
    # ButtonRelease-1，连续快速点击每次都恰好触发一次，不需要 Double 专用绑定。
    canvas.bind("<ButtonPress-1>", on_focus_press)
    canvas.bind("<ButtonRelease-1>", on_left_release)
    # 右键按下立即拿 1 个，按住连拿，松开停止。
    canvas.bind("<ButtonPress-3>", on_right_press)
    canvas.bind("<ButtonRelease-3>", on_right_release)
    for widget in (win, canvas):
        # Canvas 的 bindtags 不包含父 Toplevel：两处都绑，焦点在谁身上都能响应。
        widget.bind("<KeyPress>", on_key)
        widget.bind("<Escape>", close)
        widget.bind("<Return>", close)
        widget.bind("<space>", close)
    win.bind("<Destroy>", on_destroy)

    win._inventory_api = {
        "click": on_click,
        "double_click": on_double,
        "right_click": on_right_click,
        "right_press": on_right_press,
        "right_release": on_right_release,
        "motion": on_motion,
        "leave": on_leave,
        "key": on_key,
        "close": close,
        "state": state,
    }

    if inv is not None:
        state["listener"] = _on_inv_change
        inv.add_listener(_on_inv_change)

    rebuild()

    redraw()
    win.update_idletasks()
    hidden = bool(getattr(api, "hidden", False))
    if not hidden:
        win.deiconify()
    if api is not None:
        try:
            api.register_window(win)
            state["registered"] = True
        except Exception:
            pass
    if not hidden:
        try:
            win.lift()
            win.focus_force()
            canvas.focus_set()
        except Exception:
            pass
    return win