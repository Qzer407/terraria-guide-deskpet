# -*- coding: utf-8 -*-
"""泰拉瑞亚原版风格的自绘右键菜单。

原生 `tk.Menu` 在 Windows 上只能改纯色底，贴不进原版 UIPanel/勾选图标；
这里用 Toplevel + Canvas + 原版贴图做一套菜单，同时保留 `tk.Menu` 的
公开方法（add_*/index/type/entrycget/nametowidget/tk_popup/unpost），
`menu.py` 和既有测试脚本可以原样调用。

行为对齐原生右键菜单：悬停高亮、级联子菜单、勾选/单选、点击外部或 Esc
收起、点命令后先收菜单再执行回调（避免在 grab 里重入 Tk）。
"""
from __future__ import annotations

import itertools
import time

import tkinter as tk
from tkinter import font as tkfont

from deskpet import visibility, win32
from deskpet.ui import terraria_theme as theme

_MENU_SEQ = itertools.count(1)


def _paste(dst, src, x: int, y: int):
    """把 RGBA 小块叠到 dst 上，自动裁掉越界部分。"""
    x, y = int(x), int(y)
    x0 = max(0, x)
    y0 = max(0, y)
    x1 = min(dst.width, x + src.width)
    y1 = min(dst.height, y + src.height)
    if x1 <= x0 or y1 <= y0:
        return
    piece = src.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    dst.alpha_composite(piece, (x0, y0))


class TerrariaMenu:
    """自绘原版风格菜单；API 兼容 tk.Menu 的常用子集。"""

    def __init__(self, master=None, owner=None, font=None, tearoff=0, **kw):
        self.master = master
        self.owner = owner
        if isinstance(master, TerrariaMenu):
            self.root = master.root
            self._root_menu = master._root_menu
            self.ui = master.ui
            self._parent_menu = master
        else:
            self.root = (master.winfo_toplevel()
                         if hasattr(master, "winfo_toplevel") else master)
            self._root_menu = self
            self.ui = max(1.0, float(getattr(owner, "ui", 1.0) or 1.0))
            self._parent_menu = None
        self.name = ".!terrariamenu%d" % next(_MENU_SEQ)
        self.entries: list[dict] = []
        self._child_menus: dict[str, TerrariaMenu] = {}
        self._font_cache: dict = {}
        self._win = None
        self._canvas = None
        self._photo = None
        self._layout: list[dict] = []
        self._layout_by_idx: dict[int, dict] = {}
        self._width = 0
        self._height = 0
        self._geom = None
        self._hover = None
        self._open_menus: list[TerrariaMenu] = []
        self._poll_job = None
        self._opened_at = 0.0
        self._toggle_w = 0
        self._arrow_w = 0
        self._right_col = 0
        self._row_x = 0
        self._pad_x = 0

    # ---------------- tk.Menu 兼容 API ---------------- #
    def __str__(self):
        return self.name

    def add_command(self, label="", command=None, **kw):
        self.entries.append({"type": "command", "label": str(label),
                             "command": command, "variable": kw.get("variable"),
                             "value": kw.get("value")})

    def add_cascade(self, label="", menu=None, **kw):
        entry = {"type": "cascade", "label": str(label), "command": None,
                 "menu": menu, "variable": None, "value": None}
        self.entries.append(entry)
        if isinstance(menu, TerrariaMenu):
            self._child_menus[menu.name] = menu

    def add_separator(self, **kw):
        self.entries.append({"type": "separator", "label": "", "command": None,
                             "variable": None, "value": None})

    def add_checkbutton(self, label="", variable=None, command=None, **kw):
        self.entries.append({"type": "checkbutton", "label": str(label),
                             "command": command, "variable": variable,
                             "value": kw.get("value")})

    def add_radiobutton(self, label="", variable=None, value=None,
                        command=None, **kw):
        self.entries.append({"type": "radiobutton", "label": str(label),
                             "command": command, "variable": variable,
                             "value": value})

    def index(self, i):
        if i == "end":
            return len(self.entries) - 1 if self.entries else None
        n = int(i)
        if n < 0:
            n += len(self.entries)
        if not (0 <= n < len(self.entries)):
            raise tk.TclError("bad menu entry index %r" % (i,))
        return n

    def type(self, i):
        return self.entries[int(self.index(i))]["type"]

    def entrycget(self, i, option):
        entry = self.entries[int(self.index(i))]
        if option == "label":
            return entry.get("label", "")
        if option == "menu":
            sub = entry.get("menu")
            return str(sub) if sub is not None else ""
        if option == "value":
            return entry.get("value")
        if option == "variable":
            var = entry.get("variable")
            return str(var) if var is not None else ""
        if option == "state":
            return "normal"
        raise tk.TclError("unknown option %r" % (option,))

    def nametowidget(self, name):
        name = str(name)
        if name == self.name:
            return self
        sub = self._child_menus.get(name)
        if sub is not None:
            return sub
        for child in self._child_menus.values():
            try:
                return child.nametowidget(name)
            except Exception:
                pass
        raise KeyError(name)

    # ---------------- 内部：尺寸与绘制 ---------------- #
    def _font(self, px: int, bold: bool = False) -> tkfont.Font:
        key = (int(px), bool(bold))
        got = self._font_cache.get(key)
        if got is not None:
            return got
        size = -max(6, theme.sc(self.ui, px))
        f = tkfont.Font(root=self.root, family=theme.FONT_FAMILY, size=size,
                        weight="bold" if bold else "normal")
        self._font_cache[key] = f
        return f

    def _compute_layout(self):
        ui = self.ui
        sc = lambda v: theme.sc(ui, v)
        lab_font = self._font(14)
        has_ind = any(e["type"] in ("checkbutton", "radiobutton")
                      for e in self.entries)
        has_cascade = any(e["type"] == "cascade" for e in self.entries)
        toggle_w = sc(14) if has_ind else 0
        arrow = (theme.scaled_texture("icon_next.png", ui)
                 if has_cascade else None)
        arrow_w = arrow.width if arrow is not None else 0
        # 原版 UIKeybindingToggleListItem：行底条从 X 铺满整行；文字 X+8；
        # 开关贴图 X = 行右 - 14 - 10（最右侧），完全不是现在的左侧图标列。
        row_x = sc(4)
        right_col = sc(10) + max(toggle_w, arrow_w)
        pad_x = sc(12)  # row_x + 8
        row_h = sc(30)
        sep_h = sc(9)
        top_pad = sc(6)
        bottom_pad = sc(6)
        min_w = sc(172 if self._parent_menu is None else 148)
        max_label = 0
        for e in self.entries:
            if e["type"] == "separator":
                continue
            max_label = max(max_label, int(lab_font.measure(e.get("label", ""))))
        content_w = pad_x + max_label + sc(6) + right_col + row_x
        W = max(min_w, content_w)
        layout, by_idx = [], {}
        y = top_pad
        for idx, e in enumerate(self.entries):
            if e["type"] == "separator":
                row = {"idx": idx, "entry": e, "type": "separator",
                       "top": y, "h": sep_h}
                y += sep_h
            else:
                row = {"idx": idx, "entry": e, "type": e["type"],
                       "top": y, "h": row_h}
                y += row_h
            layout.append(row)
            by_idx[idx] = row
        H = y + bottom_pad
        self._layout = layout
        self._layout_by_idx = by_idx
        self._width = W
        self._height = H
        self._toggle_w = toggle_w
        self._arrow_w = arrow_w
        self._right_col = right_col
        self._row_x = row_x
        self._pad_x = pad_x
        return W, H

    def _entry_on(self, entry) -> bool:
        var = entry.get("variable")
        if var is not None:
            try:
                return bool(var.get())
            except Exception:
                return False
        return False

    def _selected(self, entry) -> bool:
        if entry["type"] == "radiobutton":
            var = entry.get("variable")
            if var is not None:
                try:
                    return str(var.get()) == str(entry.get("value"))
                except Exception:
                    return False
        return False

    def _render_background(self, hover_idx):
        W, H = self._width, self._height
        ui = self.ui
        sc = lambda v: theme.sc(ui, v)
        out = theme.make_panel(W, H, bg_rgb=theme.PANEL_BG_RGB,
                               bg_alpha=theme.PANEL_BG_ALPHA, border=True,
                               border_rgb=theme.BORDER_RGB, s=ui).copy()
        row_x = sc(4)
        row_w = W - 2 * row_x
        for row in self._layout:
            top, rh = row["top"], row["h"]
            if row["type"] == "separator":
                line = theme.make_separator(W - sc(20), s=ui)
                _paste(out, line, sc(10), top + (rh - line.height) // 2)
                continue
            entry = row["entry"]
            hovered = row["idx"] == hover_idx
            # 原版设置行底条：常态 _color*180/255，悬停 _color 完整亮度
            strip = theme.settings_row(row_w, rh, hovered, s=ui)
            _paste(out, strip, row_x, top)
            cy = top + rh // 2
            right_edge = W - row_x - sc(10)
            if entry["type"] in ("checkbutton", "radiobutton"):
                on = (self._entry_on(entry) if entry["type"] == "checkbutton"
                      else self._selected(entry))
                img = theme.toggle_image(on, ui, hover=hovered)
                _paste(out, img, right_edge - img.width, cy - img.height // 2)
            elif entry["type"] == "cascade":
                arrow = theme.scaled_texture("icon_next.png", ui)
                _paste(out, arrow, right_edge - arrow.width,
                       cy - arrow.height // 2)
        return out

    def _redraw(self):
        canvas = self._canvas
        if canvas is None:
            return
        # 先渲染底图并生成 PhotoImage，再清屏重画；渲染期间保留旧帧不露黑块
        W, H = self._width, self._height
        bg = self._render_background(self._hover)
        ph = theme.photo(self._win, bg)
        try:
            canvas.delete("all")
        except Exception:
            return
        self._photo = ph
        canvas.create_image(0, 0, anchor="nw", image=ph)
        ui = self.ui
        sc = lambda v: theme.sc(ui, v)
        lab_font = self._font(14)
        tx = sc(12)  # 原版：row.X + 8（row.X 距菜单左缘 4）
        for row in self._layout:
            if row["type"] == "separator":
                continue
            entry = row["entry"]
            cy = row["top"] + row["h"] // 2
            # 原版 UIKeybindingToggleListItem：常态 Color.Silver，悬停 Color.White；
            # 选中态只由右侧 Settings_Toggle 两帧（带中心点/实心）表示，不再用金黄文字。
            fill = (theme.WHITE_HEX if row["idx"] == self._hover
                    else theme.SILVER_HEX)
            theme.canvas_text(canvas, tx, cy, entry.get("label", ""),
                              lab_font, fill=fill, anchor="w",
                              thickness=max(1, sc(1)))

    def _row_at(self, y):
        for row in self._layout:
            if row["top"] <= y < row["top"] + row["h"]:
                if row["type"] == "separator":
                    return None
                return row["idx"]
        return None

    # ---------------- 窗口显示 / 关闭 ---------------- #
    def _register(self, win):
        api = getattr(self.owner, "boss_api", None)
        if api is not None:
            try:
                api.register_window(win)
            except Exception:
                pass

    def _unregister(self, win):
        api = getattr(self.owner, "boss_api", None)
        if api is not None:
            try:
                api.unregister_window(win)
            except Exception:
                pass

    @staticmethod
    def _clamp_pos(x, y, w, h):
        try:
            _mr, wr, _hm = win32.monitor_info_at(x, y)
            left, top, right, bottom = wr
        except Exception:
            left, top = 0, 0
            right, bottom = 1920, 1080
        margin = 4
        if x + w > right - margin:
            x = right - w - margin
        if y + h > bottom - margin:
            y = bottom - h - margin
        x = max(left + margin, min(x, right - w - margin))
        y = max(top + margin, min(y, bottom - h - margin))
        return int(x), int(y)

    def _make_window(self, x, y):
        W, H = self._width, self._height
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.overrideredirect(True)
        try:
            win.attributes("-topmost", visibility.of(self.owner).topmost)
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
        canvas.bind("<Motion>", self._on_motion)
        canvas.bind("<Leave>", self._on_leave)
        canvas.bind("<Button-1>", self._on_click)
        win.bind("<Escape>", lambda _e: self._root_menu._close_all())
        self._win = win
        self._canvas = canvas
        self._geom = (int(x), int(y), int(W), int(H))
        self._register(win)
        if not self._boss_hidden():
            win.deiconify()
            try:
                win.lift()
            except Exception:
                pass

    def _boss_hidden(self) -> bool:
        api = getattr(self.owner, "boss_api", None)
        return bool(getattr(api, "hidden", False))

    def _open_root_at(self, x, y):
        self._compute_layout()
        W, H = self._width, self._height
        x, y = self._clamp_pos(int(x), int(y), W, H)
        self._make_window(x, y)
        self._redraw()
        self._opened_at = time.monotonic()
        self._open_menus = [self]
        if not self._boss_hidden():
            try:
                self._win.focus_force()
            except Exception:
                pass
        self._schedule_poll()

    def _open_as_sub(self, parent: "TerrariaMenu", row_top: int):
        root = self._root_menu
        if self._win is not None:
            return
        self._compute_layout()
        W, H = self._width, self._height
        px, py, pw, _ph = parent._geom
        ui = self.ui
        gap = theme.sc(ui, 2)
        x = px + pw - gap
        y = py + int(row_top) - theme.sc(ui, 4)
        # 先按右侧摆；右边放不下就翻到父菜单左侧
        try:
            _mr, wr, _hm = win32.monitor_info_at(px + pw // 2, py + 10)
            left, top, right, bottom = wr
        except Exception:
            left, top, right, bottom = 0, 0, 1920, 1080
        if x + W > right - 4 and px - W + gap >= left + 4:
            x = px - W + gap
        x, y = self._clamp_pos(x, y, W, H)
        self._make_window(x, y)
        self._redraw()
        if self not in root._open_menus:
            root._open_menus.append(self)

    def tk_popup(self, x, y, entry=""):
        root = self._root_menu
        root._close_all()
        root._open_root_at(x, y)

    def post(self, x, y, entry=""):
        self.tk_popup(x, y, entry)

    def unpost(self):
        self._root_menu._close_all()

    def grab_release(self):
        pass

    def _schedule_poll(self):
        try:
            self._poll_job = self._win.after(40, self._poll)
        except Exception:
            self._poll_job = None

    def _poll(self):
        self._poll_job = None
        root = self._root_menu
        win = root._win
        if win is None:
            return
        try:
            if not win.winfo_exists():
                return
        except Exception:
            return
        if time.monotonic() - root._opened_at > 0.2:
            try:
                pressed = (win32.async_key_state(0x01) & 0x8001) \
                    or (win32.async_key_state(0x02) & 0x8001)
            except Exception:
                pressed = 0
            if pressed:
                try:
                    cx, cy = win32.cursor_pos()
                except Exception:
                    cx = cy = -99999
                if not any(m._contains(cx, cy) for m in list(root._open_menus)):
                    root._close_all()
                    return
        try:
            root._poll_job = win.after(40, root._poll)
        except Exception:
            root._poll_job = None

    def _contains(self, cx, cy) -> bool:
        if self._geom is None:
            return False
        x, y, w, h = self._geom
        return x - 2 <= cx <= x + w + 2 and y - 2 <= cy <= y + h + 2

    def _destroy_window(self):
        root = self._root_menu
        win = self._win
        self._win = None
        self._canvas = None
        self._photo = None
        self._hover = None
        self._geom = None
        if self in root._open_menus:
            root._open_menus = [m for m in root._open_menus if m is not self]
        if win is not None:
            self._unregister(win)
            try:
                win.destroy()
            except Exception:
                pass

    def _close_all(self):
        root = self._root_menu
        job = getattr(root, "_poll_job", None)
        root._poll_job = None
        if job is not None and root._win is not None:
            try:
                root._win.after_cancel(job)
            except Exception:
                pass
        for m in list(root._open_menus):
            m._destroy_window()
        root._open_menus = []

    def _close_child_submenus(self):
        root = self._root_menu

        def _descendants(menu):
            out = []
            for m in list(root._open_menus):
                cur = m._parent_menu
                while cur is not None:
                    if cur is menu:
                        out.append(m)
                        break
                    cur = cur._parent_menu
            return out

        for m in _descendants(self):
            m._destroy_window()

    # ---------------- 鼠标事件 ---------------- #
    def _on_leave(self, _event):
        win = self._win
        if win is None:
            return
        try:
            win.after(25, self._check_leave)
        except Exception:
            pass

    def _check_leave(self):
        win = self._win
        if win is None:
            return
        try:
            if not win.winfo_exists():
                return
        except Exception:
            return
        try:
            cx, cy = win32.cursor_pos()
        except Exception:
            return
        if self._contains(cx, cy):
            return
        # 光标进了自己的子菜单：父菜单的级联项保持高亮（原生菜单行为）
        for m in list(self._root_menu._open_menus):
            cur = m
            while cur is not None and cur is not self:
                cur = cur._parent_menu
            if cur is self and m is not self and m._contains(cx, cy):
                return
        if self._hover is not None:
            self._hover = None
            self._redraw()

    def _on_motion(self, event):
        idx = self._row_at(event.y)
        if idx == self._hover:
            return
        self._hover = idx
        self._redraw()
        entry = self.entries[idx] if idx is not None else None
        if entry is not None and entry["type"] == "cascade":
            self._close_child_submenus()
            sub = entry.get("menu")
            row = self._layout_by_idx.get(idx)
            if sub is not None and row is not None:
                sub._open_as_sub(self, row["top"])
        else:
            self._close_child_submenus()

    def _on_click(self, event):
        idx = self._row_at(event.y)
        if idx is None:
            return
        self._activate(idx)

    def _activate(self, idx: int):
        entry = self.entries[idx]
        typ = entry["type"]
        if typ == "cascade":
            self._hover = idx
            self._redraw()
            self._close_child_submenus()
            sub = entry.get("menu")
            row = self._layout_by_idx.get(idx)
            if sub is not None and row is not None:
                sub._open_as_sub(self, row["top"])
            return
        if typ == "separator":
            return
        root = self._root_menu
        if typ == "checkbutton":
            var = entry.get("variable")
            if var is not None:
                try:
                    var.set(not bool(var.get()))
                except Exception:
                    pass
        elif typ == "radiobutton":
            var = entry.get("variable")
            if var is not None:
                try:
                    var.set(entry.get("value"))
                except Exception:
                    pass
        cmd = entry.get("command")
        root._close_all()
        if cmd is not None:
            try:
                root.root.after(1, cmd)
            except Exception:
                try:
                    cmd()
                except Exception:
                    pass