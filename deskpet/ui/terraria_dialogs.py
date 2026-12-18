# -*- coding: utf-8 -*-
"""泰拉瑞亚原版风格说明/提示弹窗（替代系统 messagebox）。

面板底/边框/按钮全部用原版 UIPanel 贴图九宫格；左上角放原版 Chat 气泡贴图，
正文白字黑描边。不抢桌宠主循环：默认非模态，点「关闭」/Esc/Enter 关闭；
启动失败这类没有主循环的场景可传 modal=True 阻塞等待关闭。
"""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image

from deskpet import visibility, win32
from deskpet.ui import terraria_theme as theme


_NO_LINE_START = set("，。；：、！？）》】”’….,;:!?)")


def _wrap_lines(text: str, fnt: tkfont.Font, max_w: int):
    """按像素宽度折行：中文逐字、英文/路径按词，保留显式空行。"""
    lines = []
    for para in str(text).split("\n"):
        if not para:
            lines.append("")
            continue
        tokens = re.findall(r"[A-Za-z0-9_./\\:%~+\-]+|\s+|.", para)
        cur = ""
        for tok in tokens:
            if not cur and tok.isspace():
                continue
            if fnt.measure(cur + tok) <= max_w or not cur:
                if fnt.measure(tok) > max_w and len(tok) > 1:
                    # 超长路径：逐字折断
                    for ch in tok:
                        if cur and fnt.measure(cur + ch) > max_w:
                            lines.append(cur)
                            cur = ch
                        else:
                            cur += ch
                else:
                    cur += tok
            elif tok in _NO_LINE_START:
                cur += tok          # 标点不落单到下一行开头
            else:
                lines.append(cur.rstrip())
                cur = tok.lstrip()
        lines.append(cur.rstrip())
    while lines and lines[-1] == "":
        lines.pop()
    return lines or [""]


def _clamp_center(root, W, H, pet=None):
    try:
        if pet is not None and hasattr(pet, "x"):
            cx = float(pet.x) + pet._win_size()[0] / 2.0
            cy = float(pet.y) + pet._win_size()[1] / 2.0
            _mr, wr, _hm = win32.monitor_info_at(cx, cy)
            left, top, right, bottom = wr
        else:
            left, top = 0, 0
            right = int(root.winfo_screenwidth())
            bottom = int(root.winfo_screenheight())
    except Exception:
        left, top = 0, 0
        right = int(root.winfo_screenwidth())
        bottom = int(root.winfo_screenheight())
    x = left + max(0, (right - left - W) // 2)
    y = top + max(0, (bottom - top - H) // 2)
    return int(x), int(y)


def _icon_image(obj, ui):
    """把贴图名或 PIL 图片统一成当前 DPI 下的 RGBA 图标。"""
    if obj is None:
        return None
    if isinstance(obj, str):
        return theme.scaled_texture(obj, ui)
    img = obj.convert("RGBA") if hasattr(obj, "convert") else obj
    s = max(1.0, float(ui or 1.0))
    if abs(s - 1.0) > 1e-6 and img.width > 0 and img.height > 0:
        img = img.resize((max(1, int(round(img.width * s))),
                          max(1, int(round(img.height * s)))), Image.NEAREST)
    return img


def show_dialog(pet=None, title: str = "", text: str = "", *,
                warn: bool = False, modal: bool = False, root=None,
                icon_name: str = "chat.png", items=None, footer: str = "",
                chips=None):
    """打开泰拉瑞亚原版风格信息弹窗；返回 Toplevel。

    items: 可选的原版素材图标行 `[{"icons": [贴图名或 PIL 图], "text": "..."}]`，
    图标与文字并排，正文自动按剩余宽度折行；footer 为底部弱化文字。
    chips: 可选的图标+短文本流式行 `[[(图标, "12"), ...], ...]`，用于状态面板的
    物品图标计数（图标代替物品名称文字）。
    """
    if root is None:
        root = getattr(pet, "root", None)
    if root is None:
        root = tk.Tk()
    ui = max(1.0, float(getattr(pet, "ui", 1.0) or 1.0)) if pet is not None else 1.0
    sc = lambda v: theme.sc(ui, v)

    pad = sc(14)
    title_px = sc(16)
    body_px = sc(14)
    title_font = tkfont.Font(root=root, family=theme.FONT_FAMILY,
                             size=-title_px, weight="bold")
    body_font = tkfont.Font(root=root, family=theme.FONT_FAMILY,
                            size=-body_px, weight="normal")
    btn_font = tkfont.Font(root=root, family=theme.FONT_FAMILY,
                           size=-sc(13), weight="normal")
    max_text_w = sc(382)
    lines = _wrap_lines(text, body_font, max_text_w) if text else []

    header_h = sc(42)
    line_h = sc(22)
    btn_w, btn_h = sc(88), sc(30)
    item_gap = sc(10)

    # ---- 图标行预处理：图标总宽决定左侧图标列宽 ----
    raw_rows = []
    icon_w = 0
    for it in (items or []):
        if isinstance(it, dict):
            icons, body = it.get("icons") or [], it.get("text", "")
        else:
            icons, body = list(it[0]), it[1]
        icons = [x for x in (_icon_image(i, ui) for i in icons) if x]
        if not icons:
            continue
        total_w = (sum(i.width for i in icons)
                   + sc(3) * (len(icons) - 1))
        icon_w = max(icon_w, total_w)
        raw_rows.append([icons, body])
    gap_x = sc(10) if icon_w else 0
    item_rows = []
    for icons, body in raw_rows:
        text_w = max(sc(120), max_text_w - icon_w - gap_x)
        row_lines = _wrap_lines(body, body_font, text_w)
        icon_h = max(i.height for i in icons)
        item_rows.append({
            "icons": icons,
            "lines": row_lines,
            "icon_h": icon_h,
            "text_w": max([body_font.measure(ln) for ln in row_lines] + [0]),
            "h": max(icon_h, len(row_lines) * line_h),
        })
    footer_lines = _wrap_lines(footer, body_font, max_text_w) if footer else []

    # ---- 图标+数字流式行（状态面板物品计数） ----
    chip_gap = sc(14)
    chip_icon_text_gap = sc(4)
    chip_row_gap = sc(6)
    chip_rows = []
    for row in (chips or []):
        built = []
        for pair in row:
            if not pair or len(pair) < 2:
                continue
            ic = _icon_image(pair[0], ui)
            if ic is None:
                continue
            label = str(pair[1])
            built.append((ic, label, body_font.measure(label)))
        if built:
            chip_rows.append(built)
    chip_row_widths = [
        sum(ic.width + chip_icon_text_gap + tw for ic, _t, tw in row)
        + chip_gap * (len(row) - 1)
        for row in chip_rows]
    chip_row_heights = [
        max([line_h] + [ic.height for ic, _t, _w in row])
        for row in chip_rows]

    body_w = max([body_font.measure(ln) for ln in lines]
                 + [icon_w + gap_x + r["text_w"] for r in item_rows]
                 + chip_row_widths
                 + [body_font.measure(ln) for ln in footer_lines]
                 + [sc(180)])
    W = max(sc(270), pad * 2 + body_w + sc(8))
    plain_h = len(lines) * line_h
    chips_h = (sum(chip_row_heights)
               + chip_row_gap * max(0, len(chip_rows) - 1))
    items_h = sum(r["h"] for r in item_rows) + item_gap * max(0, len(item_rows) - 1)
    gap_after_plain = sc(10) if lines and (item_rows or chip_rows) else 0
    gap_chips_items = sc(10) if chip_rows and item_rows else 0
    footer_h = (sc(12) + len(footer_lines) * line_h) if footer_lines else 0
    H = (header_h + sc(12) + plain_h + gap_after_plain + chips_h
         + gap_chips_items + items_h + footer_h
         + sc(14) + btn_h + sc(12))
    x, y = _clamp_center(root, W, H, pet)

    body_top = header_h + sc(12)
    ty = body_top + plain_h + gap_after_plain
    chip_positions = []
    cur = ty
    for ri, row in enumerate(chip_rows):
        row_h = chip_row_heights[ri]
        cx = pad
        row_pos = []
        for ic, label, tw in row:
            iy = cur + (row_h - ic.height) // 2
            tx = cx + ic.width + chip_icon_text_gap
            row_pos.append((ic, cx, iy, label, tx, cur + row_h // 2))
            cx += ic.width + chip_icon_text_gap + tw + chip_gap
        chip_positions.append(row_pos)
        cur += row_h + (chip_row_gap if ri < len(chip_rows) - 1 else 0)
    if chip_rows:
        ty = cur + gap_chips_items
    item_positions = []
    for row in item_rows:
        row_top = ty
        icons = row["icons"]
        total_w = sum(i.width for i in icons) + sc(3) * (len(icons) - 1)
        ix0 = pad + max(0, (icon_w - total_w) // 2)
        icon_positions = []
        cx = ix0
        for ic in icons:
            icon_positions.append((ic, cx, row_top + (row["h"] - ic.height) // 2))
            cx += ic.width + sc(3)
        item_positions.append((row, row_top, icon_positions))
        ty += row["h"] + item_gap
    if item_rows:
        ty -= item_gap
    footer_top = ty + sc(12)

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

    btn_x = W - pad - btn_w
    btn_y = H - sc(12) - btn_h
    state = {"hover": False, "closed": False, "photo": None, "registered": False}
    api = getattr(pet, "boss_api", None)

    def redraw():
        if state["closed"]:
            return
        try:
            canvas.delete("all")
        except Exception:
            return
        bg = theme.make_panel(W, H, bg_rgb=theme.PANEL_BG_RGB,
                              bg_alpha=242, border=True,
                              border_rgb=theme.BORDER_RGB, s=ui).copy()
        icon = _icon_image(icon_name, ui)
        if icon is None:
            icon = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        ix, iy = pad, (header_h - icon.height) // 2
        _paste(bg, icon, ix, iy)
        sep = theme.make_separator(W - pad * 2, s=ui)
        _paste(bg, sep, pad, header_h - sep.height // 2)
        btn_bg = theme.button_bg(btn_w, btn_h, state["hover"], ui)
        _paste(bg, btn_bg, btn_x, btn_y)
        for row_positions in chip_positions:
            for ic, ix, iy, _label, _tx, _tcy in row_positions:
                _paste(bg, ic, ix, iy)
        for _row, _row_top, icon_positions in item_positions:
            for ic, px, py in icon_positions:
                _paste(bg, ic, px, py)
        state["photo"] = theme.photo(win, bg)
        canvas.create_image(0, 0, anchor="nw", image=state["photo"])

        title_x = ix + icon.width + sc(8)
        theme.canvas_text(canvas, title_x, header_h // 2, str(title), title_font,
                          fill="#ffe745" if warn else "#f4f4f4", anchor="w",
                          thickness=max(1, sc(1)))
        ty_text = body_top + line_h // 2
        for ln in lines:
            if ln:
                theme.canvas_text(canvas, pad, ty_text, ln, body_font,
                                  fill="#f4f4f4", anchor="w",
                                  thickness=max(1, sc(1)))
            ty_text += line_h
        for row_positions in chip_positions:
            for _ic, _ix, _iy, label, tx, tcy in row_positions:
                if label:
                    theme.canvas_text(canvas, tx, tcy, label, body_font,
                                      fill="#f4f4f4", anchor="w",
                                      thickness=max(1, sc(1)))
        for row, row_top, _icon_positions in item_positions:
            row_lines = row["lines"]
            text_top = row_top + max(
                0, (row["h"] - len(row_lines) * line_h) // 2)
            tx0 = pad + icon_w + gap_x
            for j, ln in enumerate(row_lines):
                if ln:
                    theme.canvas_text(canvas, tx0, text_top + line_h // 2
                                      + j * line_h, ln, body_font,
                                      fill="#f4f4f4", anchor="w",
                                      thickness=max(1, sc(1)))
        if footer_lines:
            fy = footer_top + line_h // 2
            for ln in footer_lines:
                if ln:
                    theme.canvas_text(canvas, pad, fy, ln, body_font,
                                      fill="#b8c0d6", anchor="w",
                                      thickness=max(1, sc(1)))
                fy += line_h
        theme.canvas_text(canvas, btn_x + btn_w // 2, btn_y + btn_h // 2,
                          "关闭", btn_font, fill="#f4f4f4", anchor="center",
                          thickness=max(1, sc(1)))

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
    if modal:
        try:
            win.grab_set()
        except Exception:
            pass
        try:
            root.wait_window(win)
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