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

import tkinter as tk
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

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
WIN_W = 585                # 原版弹药列右缘 565 + 右侧留白 20
WIN_H = 356                # 原版背包底缘 308 + 底部状态条/关闭按钮区
FOOTER_Y = 318
BTN_W = 60
BTN_H = 28
BTN_RIGHT = 565

# 官方简体中文 Lang.inter 对应文本
TITLE_TEXT = "物品栏"
COINS_TEXT = "钱币"
AMMO_TEXT = "弹药"

# XNA SpriteFont 的 Size 以“点”为单位（96 DPI 下 1pt = 96/72 px）；
# PIL/Freetype 的字号参数是像素 em，需要乘 96/72 才能与原版字号一致。
PT_TO_PX = 96.0 / 72.0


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


def _paste(dst, src, x, y):
    x, y = int(round(x)), int(round(y))
    if x >= dst.width or y >= dst.height:
        return
    dst.alpha_composite(src, (x, y))


def _draw_texts(img, entries, shadow_alpha=190):
    """按原版 4 向阴影 + 主体两遍绘制文字。

    entries: [(text, x, y, font, fill, anchor, shadow_spread), ...]
    """
    if not entries:
        return
    shadows = Image.new("RGBA", img.size, (0, 0, 0, 0))
    mains = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadows)
    md = ImageDraw.Draw(mains)
    for text, x, y, font, fill, anchor, spread in entries:
        if not text:
            continue
        if spread and spread > 0:
            for dx, dy in ((-spread, 0), (spread, 0), (0, -spread), (0, spread)):
                sd.text((x + dx, y + dy), str(text), font=font,
                        fill=(0, 0, 0, shadow_alpha), anchor=anchor)
        md.text((x, y), str(text), font=font, fill=fill, anchor=anchor)
    img.alpha_composite(shadows)
    img.alpha_composite(mains)


def _draw_items_into(base, rects, entries, scale, ui, text_entries, drawn,
                     texts, slot_px):
    dpi = max(1.0, float(ui or 1.0))
    stack_px = 14.0 * PT_TO_PX * scale * dpi
    stack_font = _font(paths.FONT_ITEM_STACK, stack_px)
    shadow = scale * PT_TO_PX * dpi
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
                                 (245, 245, 245, 255), "la", shadow))
            texts.append(str(count))
        drawn.append(info)


def compose_inventory(ui, items=None, coin_items=None, ammo_items=None,
                      trash_item=None):
    """按原版主背包合成底图（不含底部状态条/关闭按钮）。

    items: 主背包 10×5 的物品 `[(贴图路径, 数量), ...]`；数量 <= 0 的槽位留空，
    数量为 1 不显示堆叠数字（同原版 ItemSlot.Draw）。
    coin_items / ammo_items: 4 个钱币/弹药槽的 `[(贴图路径, 数量), ...]`。
    trash_item: 垃圾桶槽内的物品 `(贴图路径, 数量)` 或 None。
    """
    dpi = max(1.0, float(ui or 1.0))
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

    # ---- 槽位底图（全部来自原版 PNG，不做程序化绘制） ----
    back9 = theme.texture("inventory_back9.png")
    back = theme.texture("inventory_back.png")
    back7 = theme.texture("inventory_back7.png")
    if back9.size != (slot_px, slot_px):
        back9 = back9.resize((slot_px, slot_px), Image.NEAREST)
    if back.size != (slot_px, slot_px):
        back = back.resize((slot_px, slot_px), Image.NEAREST)
    if back7.size != (slot_px, slot_px):
        back7 = back7.resize((slot_px, slot_px), Image.NEAREST)
    back_small = back if coin_px == slot_px else back.resize((coin_px, coin_px),
                                                             Image.NEAREST)

    for idx, (x, y, _w, _h) in enumerate(rects):
        _paste(img, back9 if idx < COLS else back, x, y)
    for x, y, _w, _h in coin_rects:
        _paste(img, back_small, x, y)
    for x, y, _w, _h in ammo_rects:
        _paste(img, back_small, x, y)
    _paste(img, back7, trash[0], trash[1])

    # 垃圾桶图标：Trash.png，0.85 缩放，Color(100,100,100,100) 的 100/255 透明度
    try:
        with Image.open(theme_path("trash.png")) as tim:
            trash_img = tim.convert("RGBA")
        tsize = max(1, int(round(32 * INVENTORY_SCALE * dpi)))
        if trash_img.size != (tsize, tsize):
            trash_img = trash_img.resize((tsize, tsize), Image.NEAREST)
        alpha = trash_img.getchannel("A").point(lambda a: a * 100 // 255)
        trash_img.putalpha(alpha)
        tx = trash[0] + int(round(trash[2] / 2.0 - tsize / 2.0))
        ty = trash[1] + int(round(trash[3] / 2.0 - tsize / 2.0))
        _paste(img, trash_img, tx, ty)
    except Exception:
        pass

    # 快速堆叠 / 整理背包按钮（ChestStack_0 / Sort_0）
    for key, name in (("quickstack", "chest_stack.png"),
                      ("sort", "sort_inventory.png")):
        sx, sy, sw, sh = small_btns[key]
        try:
            btn_img = theme.texture(name)
            if btn_img.size != (sw, sh):
                btn_img = btn_img.resize((sw, sh), Image.NEAREST)
            _paste(img, btn_img, sx, sy)
        except Exception:
            pass

    # 图鉴 / 表情按钮（原版 2 帧贴图取第 0 帧，去 2px 边框居中）
    for key, name, crop_h in (("bestiary", "bestiary_button.png", 28),
                              ("emotes", "emotes_button.png", 30)):
        bx, by, bw, bh = small_btns[key]
        try:
            tex = theme.texture(name)
            frame = tex.crop((0, 0, SMALL_BTN, crop_h))
            tw, th = sc(SMALL_BTN), sc(crop_h)
            if frame.size != (tw, th):
                frame = frame.resize((tw, th), Image.NEAREST)
            _paste(img, frame, bx, by + (bh - th) // 2)
        except Exception:
            pass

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

    texts = [TITLE_TEXT, COINS_TEXT, AMMO_TEXT]
    text_entries = []

    # ---- 标题、钱币/弹药表头：FontAssets.MouseText（官方中文 Droid Sans Fallback） ----
    # 原版标题画在 (40,0)，首行槽位从 y=20 开始，标题墨迹必须收在 y<20 内。
    # 中文全角字墨迹几乎填满 em：按 16pt×96/72=21.3px 画会到 y=25，压住槽顶 5px；
    # 按 16px 字号画墨迹为 y=4..19（与原版英文标题约 15px 字高一致），留 1px 间隔。
    mouse_px = 16.0 * dpi
    mouse_font = _font(paths.FONT_MOUSE_TEXT, mouse_px)
    ref_font = _font(paths.FONT_ITEM_STACK, 17.0 * PT_TO_PX * dpi)
    title_shadow = max(1.0, 1.0 * dpi)
    text_entries.append((TITLE_TEXT, sc(40), 0, mouse_font,
                         (245, 245, 245, 255), "la", title_shadow))

    for label, ref, x in ((COINS_TEXT, "Coins", 496),
                          (AMMO_TEXT, "Ammo", 532)):
        ref_w = ref_font.getlength(ref)
        label_w = max(1.0, mouse_font.getlength(label))
        ratio = ref_w / label_w
        # 原版 0.75 * ratio；中文全角字形墨迹几乎填满 advance，略收至 0.68
        # 以保留原版截图里「钱币 / 弹药」两列之间的视觉间隔。
        scale = 0.68 * ratio
        hfont = _font(paths.FONT_MOUSE_TEXT, max(1.0, mouse_px * scale))
        line_h = _line_h(ref_font)
        hy = sc(84) + (line_h - line_h * ratio) / 2.0
        text_entries.append((label, sc(x), hy, hfont,
                             (245, 245, 245, 255), "la",
                             max(1.0, 1.0 * dpi)))

    # ---- 快捷栏编号 1..0（ItemStack 0.85，位置 +(6,4)*0.85） ----
    hot_px = 14.0 * PT_TO_PX * INVENTORY_SCALE * dpi
    hot_font = _font(paths.FONT_ITEM_STACK, hot_px)
    hot_color = (220, 220, 230, 215)
    for idx in range(COLS):
        rx, ry, _rw, _rh = rects[idx]
        label = "0" if idx == 9 else str(idx + 1)
        hx = rx + 6.0 * INVENTORY_SCALE * dpi
        hy = ry + 4.0 * INVENTORY_SCALE * dpi
        text_entries.append((label, hx, hy, hot_font, hot_color, "la",
                             INVENTORY_SCALE * PT_TO_PX * dpi))
        texts.append(label)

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
        "W": W,
        "H": H,
        "slot_px": slot_px,
        "coin_px": coin_px,
        "grid_right": rects[-1][0] + rects[-1][2],
        "grid_bottom": rects[-1][1] + rects[-1][3],
    }


def theme_path(name):
    import os
    return os.path.join(paths.UI_DIR, name)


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
    cjk_font = _font(paths.FONT_MOUSE_TEXT, 14.0 * PT_TO_PX * dpi)
    latin_font = _font(paths.FONT_ITEM_STACK, 14.0 * PT_TO_PX * dpi)
    btn_font_px = 13.0 * PT_TO_PX * dpi
    btn_cjk = _font(paths.FONT_MOUSE_TEXT, btn_font_px)
    btn_latin = _font(paths.FONT_ITEM_STACK, btn_font_px)
    shadow = max(1.0, 1.0 * dpi)
    shadows = Image.new("RGBA", img.size, (0, 0, 0, 0))
    mains = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd, md = ImageDraw.Draw(shadows), ImageDraw.Draw(mains)
    cy = btn_y + btn_h // 2
    if info:
        _draw_mixed_text(sd, md, info, sc(20), cy, cjk_font, latin_font,
                         (238, 238, 238, 255), "lm", shadow)
    _draw_mixed_text(sd, md, "关闭", btn_x + btn_w // 2, cy, btn_cjk,
                     btn_latin, (244, 244, 244, 255), "mm", shadow)
    img.alpha_composite(shadows)
    img.alpha_composite(mains)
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


def _make_tooltip(text, ui):
    """原版鼠标悬停物品名样式：深蓝底 + MouseText 白字 + 黑描边。"""
    dpi = max(1.0, float(ui or 1.0))
    font = _font(paths.FONT_MOUSE_TEXT, 13.0 * PT_TO_PX * dpi)
    tw = int(round(font.getlength(str(text))))
    th = _line_h(font)
    pad_x, pad_y = max(6, int(round(8 * dpi))), max(3, int(round(4 * dpi)))
    w, h = tw + pad_x * 2, th + pad_y * 2
    im = Image.new("RGBA", (w, h), (25, 27, 77, 245))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w - 1, h - 1), outline=(36, 42, 110, 255))
    spread = max(1.0, dpi)
    for dx, dy in ((-spread, 0), (spread, 0), (0, -spread), (0, spread)):
        d.text((pad_x + dx, pad_y + dy), str(text), font=font,
               fill=(0, 0, 0, 220))
    d.text((pad_x, pad_y), str(text), font=font, fill=(245, 245, 245, 255))
    return im


def show_inventory(pet=None, items=None, coin_items=None, ammo_items=None,
                   stats="", footer="", *, root=None, inventory=None,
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
        "slot_rects": [], "btn_rect": (0, 0, 0, 0), "geom": None,
        "in_local": False, "listener": None,
    }

    api = getattr(pet, "boss_api", None)

    def rebuild():
        if inv is not None:
            m_items, c_items, a_items, t_item = _inventory_entries(inv)
        else:
            m_items, c_items, a_items, t_item = items, coin_items, ammo_items, None
        geom = compose_inventory(ui, m_items, c_items, a_items,
                                 trash_item=t_item)
        state["geom"] = geom
        base = geom["image"]
        normal = base.copy()
        btn_rect = _draw_footer(normal, ui, stats, footer, False,
                                state["notice"])
        hover_img = base.copy()
        _draw_footer(hover_img, ui, stats, footer, True, state["notice"])
        state["normal"] = normal
        state["hover_img"] = hover_img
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

    def _tip_text(mx, my):
        ref = hit_slot(mx, my)
        if ref is not None:
            slot = inv.get_slot(ref) if inv is not None else None
            if slot:
                d = inv_mod.ITEMS.get(slot.get("id"))
                if d:
                    # 桌宠没有原版「手持栏」，召唤武器改为双击槽位使用
                    if slot.get("id") == "finch_staff":
                        return d.name + "（双击使用）"
                    return d.name
            if ref[0] == "trash":
                return "垃圾桶"
            return ""
        btn = hit_button(mx, my)
        return {
            "close": "关闭",
            "quickstack": "快速堆叠",
            "sort": "整理",
            "bestiary": "怪物图鉴",
            "emotes": "表情",
        }.get(btn, "")

    def redraw():
        if state["closed"] or state["normal"] is None:
            return
        img = state["hover_img"] if state["hover"] else state["normal"]
        state["photo"] = theme.photo(win, img)
        try:
            canvas.delete("all")
            canvas.create_image(0, 0, anchor="nw", image=state["photo"])
            # 选中槽位：原版亮色描边
            sel = state["selected"]
            if sel is not None and inv is not None:
                rect = _slot_rect(sel)
                if rect:
                    x0, y0, x1, y1 = rect
                    canvas.create_rectangle(
                        x0 + 1, y0 + 1, x1 - 1, y1 - 1,
                        outline="#ffffff", width=max(2, int(round(2 * ui))))
            # 悬停按钮描边（关闭按钮仍走原版 hover 底图）
            hb = state["hover_btn"]
            if hb and hb != "close" and state["geom"] is not None:
                rect = state["geom"]["small_buttons"].get(hb)
                if rect:
                    rx, ry, rw, rh = rect
                    canvas.create_rectangle(
                        rx, ry, rx + rw - 1, ry + rh - 1,
                        outline="#ffffff", width=max(1, int(round(1 * ui))))
            # 悬停提示：物品名 / 按钮名
            mx, my = state["mouse"]
            tip = _tip_text(mx, my)
            if tip:
                tip_img = _make_tooltip(tip, ui)
                state["tip_photo"] = theme.photo(win, tip_img)
                tx = mx + int(round(14 * ui))
                ty = my + int(round(16 * ui))
                if tx + tip_img.width > W:
                    tx = mx - tip_img.width - int(round(8 * ui))
                if ty + tip_img.height > H:
                    ty = my - tip_img.height - int(round(8 * ui))
                tx = max(0, min(tx, W - tip_img.width))
                ty = max(0, min(ty, H - tip_img.height))
                canvas.create_image(tx, ty, anchor="nw",
                                    image=state["tip_photo"])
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
        if inv is not None:
            try:
                inv.remove_listener(_on_inv_change)
            except Exception:
                pass
            # 原版关闭背包会销毁垃圾桶里的物品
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
        state["mouse"] = (e.x, e.y)
        bx, by, bw, bh = state["btn_rect"]
        over = bx <= e.x <= bx + bw and by <= e.y <= by + bh
        state["hover"] = over
        state["hover_ref"] = hit_slot(e.x, e.y)
        state["hover_btn"] = hit_button(e.x, e.y)
        redraw()

    def on_leave(_e):
        state["hover"] = False
        state["hover_ref"] = None
        state["hover_btn"] = None
        state["tip_photo"] = None
        redraw()

    def _do_trash(ref):
        state["in_local"] = True
        try:
            ok = inv.move_to_trash(ref)
            state["notice"] = "已放入垃圾桶" if ok else ""
        finally:
            state["in_local"] = False
        if ok:
            state["selected"] = None
            refresh()
            _safe_save()

    def on_click(e):
        mx, my = e.x, e.y
        state["mouse"] = (mx, my)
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
            _safe_save()
            return
        ref = hit_slot(mx, my)
        if ref is None or inv is None:
            return
        # Shift+左键：原版快速移到垃圾桶
        if getattr(e, "state", 0) & 0x0001:
            _do_trash(ref)
            return
        sel = state["selected"]
        if sel is None:
            if inv.get_slot(ref) is not None:
                state["selected"] = ref
                state["notice"] = ""
                refresh()
            return
        if sel == ref:
            state["selected"] = None
            state["notice"] = ""
            refresh()
            return
        state["in_local"] = True
        try:
            ok = inv.swap(sel, ref)
            if ok:
                state["selected"] = None
                state["notice"] = ""
            else:
                state["notice"] = "这个槽位不能放该物品"
        finally:
            state["in_local"] = False
        refresh()
        if ok:
            _safe_save()

    def on_double(e):
        """双击背包槽位 = 使用该物品（目前：雀杖召唤雀宝宝）。"""
        if inv is None:
            return
        ref = hit_slot(e.x, e.y)
        if ref is None or ref[0] != "main":
            return
        slot = inv.get_slot(ref)
        if not slot:
            return
        use = getattr(pet, "use_inventory_item", None)
        if not callable(use):
            return
        state["in_local"] = True
        try:
            ok = bool(use(slot.get("id")))
        finally:
            state["in_local"] = False
        if slot.get("id") == "finch_staff":
            state["notice"] = ("已召唤雀宝宝" if ok else "雀杖还在挥舞中")
            refresh()

    def on_right_click(e):
        if inv is None:
            return
        ref = hit_slot(e.x, e.y)
        if ref is not None and ref[0] != "trash":
            state["mouse"] = (e.x, e.y)
            _do_trash(ref)

    def on_destroy(evt):
        if evt.widget is win and not state["closed"]:
            state["closed"] = True
            if inv is not None:
                inv.remove_listener(_on_inv_change)

    canvas.bind("<Motion>", on_motion)
    canvas.bind("<Leave>", on_leave)
    canvas.bind("<Button-1>", on_click)
    canvas.bind("<Double-Button-1>", on_double)
    canvas.bind("<Button-3>", on_right_click)
    win.bind("<Escape>", close)
    win.bind("<Return>", close)
    win.bind("<space>", close)
    win.bind("<Destroy>", on_destroy)

    win._inventory_api = {
        "click": on_click,
        "double_click": on_double,
        "right_click": on_right_click,
        "motion": on_motion,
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
        except Exception:
            pass
    return win