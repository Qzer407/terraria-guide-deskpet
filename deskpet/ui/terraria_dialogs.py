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

from deskpet import win32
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


def show_dialog(pet=None, title: str = "", text: str = "", *,
                warn: bool = False, modal: bool = False, root=None):
    """打开泰拉瑞亚原版风格信息弹窗；返回 Toplevel。"""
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
    lines = _wrap_lines(text, body_font, max_text_w)

    header_h = sc(42)
    line_h = sc(22)
    btn_w, btn_h = sc(88), sc(30)
    body_w = max([body_font.measure(ln) for ln in lines] + [sc(180)])
    W = max(sc(270), pad * 2 + body_w + sc(8))
    H = (header_h + sc(12) + len(lines) * line_h + sc(14)
         + btn_h + sc(12))
    x, y = _clamp_center(root, W, H, pet)

    win = tk.Toplevel(root)
    win.withdraw()
    win.overrideredirect(True)
    try:
        win.attributes("-topmost", True)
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
        icon = theme.scaled_texture("chat.png", ui)
        ix, iy = pad, (header_h - icon.height) // 2
        _paste(bg, icon, ix, iy)
        sep = theme.make_separator(W - pad * 2, s=ui)
        _paste(bg, sep, pad, header_h - sep.height // 2)
        btn_bg = theme.button_bg(btn_w, btn_h, state["hover"], ui)
        _paste(bg, btn_bg, btn_x, btn_y)
        state["photo"] = theme.photo(win, bg)
        canvas.create_image(0, 0, anchor="nw", image=state["photo"])

        title_x = ix + icon.width + sc(8)
        theme.canvas_text(canvas, title_x, header_h // 2, str(title), title_font,
                          fill="#ffe745" if warn else "#f4f4f4", anchor="w",
                          thickness=max(1, sc(1)))
        ty = header_h + sc(12) + line_h // 2
        for ln in lines:
            if ln:
                theme.canvas_text(canvas, pad, ty, ln, body_font,
                                  fill="#f4f4f4", anchor="w",
                                  thickness=max(1, sc(1)))
            ty += line_h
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