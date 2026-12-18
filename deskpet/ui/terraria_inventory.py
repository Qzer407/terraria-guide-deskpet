# -*- coding: utf-8 -*-
"""《泰拉瑞亚》原版主背包样式弹窗（右键菜单「状态」）。

布局和绘制参数逐项对照原版反编译源码：
* `Terraria/Main.cs` `DrawInventory()`：10 列 × 5 行（50 格），
  `inventoryScale = 0.85f`，槽位左上角 `int(20 + i*56*0.85)` /
  `int(20 + j*56*0.85)`，标题 `Lang.inter[4]` 画在 `(40, 0)`。
* `Terraria.UI/ItemSlot.cs` `ItemSlot.Draw()`：首行（slot < 10）用
  `Inventory_Back9`，其余行用 `Inventory_Back`；物品画在槽位中心
  `position + 52*scale/2`，`DrawItemIcon(..., scale=0.85, sizeLimit=32)`；
  `DrawItem_GetColorAndScale()` 只在贴图宽/高 > 32 时按 `32/最长边` 缩小；
  堆叠数字 `stack > 1` 时画在槽位左下 `position + (10, 26+LineSpacing)*scale`。

所有槽位贴图和物品图标都直接读取原版 PNG 素材，不程序化画圆角/边框。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

from PIL import Image

from deskpet import visibility, win32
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

# 弹窗附加的底部关闭按钮尺寸（与随机生成/自定义大小/老板键面板统一）
BTN_W = 60
BTN_H = 28


def slot_rects(ui=1.0):
    """按原版 DrawInventory 的位置/缩放返回 50 个槽位的物理像素矩形。"""
    dpi = max(1.0, float(ui or 1.0))
    slot_px = max(1, int(round(SLOT_SRC * INVENTORY_SCALE * dpi)))
    rects = []
    for j in range(ROWS):
        for i in range(COLS):
            x = theme.sc(dpi, int(ORIGIN + i * STEP_SRC * INVENTORY_SCALE))
            y = theme.sc(dpi, int(ORIGIN + j * STEP_SRC * INVENTORY_SCALE))
            rects.append((x, y, slot_px, slot_px))
    return rects


def _load_item_icon(path, ui):
    """读原版物品贴图，按 ItemSlot.DrawItemIcon 的 0.85 缩放 + 32px 上限缩放。"""
    try:
        with Image.open(path) as im:
            img = im.convert("RGBA")
    except Exception:
        return None
    dpi = max(1.0, float(ui or 1.0))
    src_w, src_h = img.size
    limit = 1.0
    if src_w > SIZE_LIMIT or src_h > SIZE_LIMIT:
        limit = SIZE_LIMIT / float(max(src_w, src_h))
    scale = INVENTORY_SCALE * limit * dpi
    w = max(1, int(round(src_w * scale)))
    h = max(1, int(round(src_h * scale)))
    if (w, h) != img.size:
        img = img.resize((w, h), Image.NEAREST)
    return img


def compose_inventory(ui, items):
    """合成槽位底图（不含文字）；返回布局/绘制所需的全部几何信息。"""
    dpi = max(1.0, float(ui or 1.0))
    rects = slot_rects(dpi)
    slot_px = rects[0][2]
    grid_right = max(x + w for x, _y, w, _h in rects)
    grid_bottom = max(y + h for _x, y, _w, h in rects)
    W = grid_right + theme.sc(dpi, 20)
    H = grid_bottom + theme.sc(dpi, 12) + theme.sc(dpi, BTN_H) + theme.sc(dpi, 10)

    bg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    back_hotbar = theme.texture("inventory_back9.png")
    back_main = theme.texture("inventory_back.png")
    if back_hotbar.size != (slot_px, slot_px):
        back_hotbar = back_hotbar.resize((slot_px, slot_px), Image.NEAREST)
    if back_main.size != (slot_px, slot_px):
        back_main = back_main.resize((slot_px, slot_px), Image.NEAREST)

    for idx, (x, y, w, h) in enumerate(rects):
        tex = back_hotbar if idx < COLS else back_main
        bg.alpha_composite(tex, (x, y))

    drawn = []
    for idx, entry in enumerate(list(items or [])[:len(rects)]):
        if not entry:
            continue
        path, count = entry[0], entry[1]
        icon = _load_item_icon(path, dpi)
        if icon is None:
            continue
        rx, ry, rw, rh = rects[idx]
        cx = rx + rw / 2.0
        cy = ry + rh / 2.0
        ix = int(round(cx - icon.width / 2.0))
        iy = int(round(cy - icon.height / 2.0))
        bg.alpha_composite(icon, (ix, iy))
        drawn.append({
            "index": idx,
            "rect": rects[idx],
            "path": path,
            "count": int(count),
            "icon_size": icon.size,
            "icon_pos": (ix, iy),
        })

    return {
        "image": bg,
        "rects": rects,
        "items": drawn,
        "W": W,
        "H": H,
        "grid_right": grid_right,
        "grid_bottom": grid_bottom,
        "slot_px": slot_px,
    }


def show_inventory(pet=None, items=None, title="物品栏", stats="", footer="",
                   *, root=None):
    """打开原版主背包样式窗口；返回 Toplevel。

    items: `[(物品贴图路径, 数量), ...]`，按原版 10×5 顺序从 0 号槽开始放。
    stats: 标题行右侧的状态摘要（饱食/心情/亲密）。
    footer: 网格下方、关闭按钮左侧的弱化信息（天气/时间）。
    """
    if root is None:
        root = getattr(pet, "root", None)
    if root is None:
        root = tk.Tk()
    ui = max(1.0, float(getattr(pet, "ui", 1.0) or 1.0)) if pet is not None else 1.0
    sc = lambda v: theme.sc(ui, v)

    geom = compose_inventory(ui, items or [])
    W, H = geom["W"], geom["H"]
    bg = geom["image"]

    title_font = tkfont.Font(root=root, family=theme.FONT_FAMILY,
                             size=-sc(14), weight="bold")
    stats_font = tkfont.Font(root=root, family=theme.FONT_FAMILY,
                             size=-sc(13), weight="normal")
    stack_font = tkfont.Font(root=root, family=theme.FONT_FAMILY,
                             size=-sc(14), weight="bold")
    btn_font = tkfont.Font(root=root, family=theme.FONT_FAMILY,
                           size=-sc(13), weight="normal")

    btn_w, btn_h = sc(BTN_W), sc(BTN_H)
    btn_x = W - sc(20) - btn_w
    btn_y = H - sc(10) - btn_h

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

    state = {"hover": False, "closed": False, "photo": None, "registered": False}
    api = getattr(pet, "boss_api", None)
    outline = max(1, sc(1))

    def redraw():
        if state["closed"]:
            return
        try:
            canvas.delete("all")
        except Exception:
            return
        img = bg.copy()
        btn = theme.button_bg(btn_w, btn_h, state["hover"], ui)
        _paste(img, btn, btn_x, btn_y)
        state["photo"] = theme.photo(win, img)
        canvas.create_image(0, 0, anchor="nw", image=state["photo"])

        if title:
            theme.canvas_text(canvas, sc(40), sc(1), str(title), title_font,
                              fill="#f4f4f4", anchor="nw", thickness=outline)
        if stats:
            theme.canvas_text(canvas, geom["grid_right"], sc(1), str(stats),
                              stats_font, fill="#f4f4f4", anchor="ne",
                              thickness=outline)
        for entry in geom["items"]:
            rx, ry, _rw, _rh = entry["rect"]
            sx = rx + sc(8.5)
            sy = ry + sc(22)
            theme.canvas_text(canvas, sx, sy, str(entry["count"]), stack_font,
                              fill="#f4f4f4", anchor="nw", thickness=outline)
        if footer:
            theme.canvas_text(canvas, sc(20), btn_y + btn_h // 2, str(footer),
                              stats_font, fill="#f4f4f4", anchor="w",
                              thickness=outline)
        theme.canvas_text(canvas, btn_x + btn_w // 2, btn_y + btn_h // 2,
                          "关闭", btn_font, fill="#f4f4f4", anchor="center",
                          thickness=outline)

    def close(_event=None):
        if state["closed"]:
            return
        state["closed"] = True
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
        over = btn_x <= e.x <= btn_x + btn_w and btn_y <= e.y <= btn_y + btn_h
        if over != state["hover"]:
            state["hover"] = over
            redraw()

    def on_click(e):
        if btn_x <= e.x <= btn_x + btn_w and btn_y <= e.y <= btn_y + btn_h:
            close()

    def on_leave(_e):
        if state["hover"]:
            state["hover"] = False
            redraw()

    canvas.bind("<Motion>", on_motion)
    canvas.bind("<Leave>", on_leave)
    canvas.bind("<Button-1>", on_click)
    win.bind("<Escape>", close)
    win.bind("<Return>", close)
    win.bind("<space>", close)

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


def _paste(dst, src, x, y):
    x, y = int(x), int(y)
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(dst.width, x + src.width), min(dst.height, y + src.height)
    if x1 <= x0 or y1 <= y0:
        return
    dst.alpha_composite(src.crop((x0 - x, y0 - y, x1 - x, y1 - y)), (x0, y0))