# -*- coding: utf-8 -*-
"""原版素材风格的弹出小面板：随机生成 / 自定义大小 / 老板键。

视觉全部走 `terraria_theme` 的原版贴图九宫格；窗口大小与字体只跟系统 DPI
（`pet.ui`），不跟桌宠世界缩放系数 k 变化。为了兼容老脚本与既有回归测试，
每个面板仍保留同语义的 Tk 子控件（不布局、不显示，只承载变量/文字/命令）。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

from deskpet import hotkey, visibility
from deskpet.ui import actions
from deskpet.ui import terraria_theme as theme


def _paste(dst, src, x, y):
    x, y = int(x), int(y)
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(dst.width, x + src.width), min(dst.height, y + src.height)
    if x1 <= x0 or y1 <= y0:
        return
    dst.alpha_composite(src.crop((x0 - x, y0 - y, x1 - x, y1 - y)), (x0, y0))


# 三个小面板统一规格：宽度与老板键面板一致，底部按钮统一尺寸与横向排列。
PANEL_W = 284
PANEL_BTN_W = 60
PANEL_BTN_H = 28
PANEL_BTN_FONT = 13
PANEL_BTN_XS = (12, 112, 212)


class _TerrariaPanel(tk.Toplevel):
    """无边框透明角 Toplevel + Canvas 的公共底座。"""

    LOGICAL_W = 200
    LOGICAL_H = 160

    def __init__(self, pet, x, y):
        super().__init__(pet.root)
        self.pet = pet
        self.ui = max(1.0, float(getattr(pet, "ui", 1.0) or 1.0))
        self.W = theme.sc(self.ui, self.LOGICAL_W)
        self.H = theme.sc(self.ui, self.LOGICAL_H)
        self._canvas = None
        self._photo = None
        self._hover = None
        self._rects: list[tuple] = []
        self._font_cache: dict = {}
        self.withdraw()
        self.overrideredirect(True)
        try:
            self.attributes("-topmost", visibility.of(pet).topmost)
        except Exception:
            pass
        self.configure(bg=theme.BG_KEY)
        try:
            self.attributes("-transparentcolor", theme.BG_KEY)
        except Exception:
            pass
        self.geometry("%dx%d+%d+%d" % (self.W, self.H, int(x), int(y)))

    # -- 便捷换算 / 画布 --
    def sc(self, v):
        return theme.sc(self.ui, v)

    def _font(self, px: int, bold: bool = False) -> tkfont.Font:
        key = (int(px), bool(bold))
        got = self._font_cache.get(key)
        if got is not None:
            return got
        f = tkfont.Font(root=self, family=theme.FONT_FAMILY,
                        size=-self.sc(px),
                        weight="bold" if bold else "normal")
        self._font_cache[key] = f
        return f

    def _attach_canvas(self):
        c = tk.Canvas(self, width=self.W, height=self.H, bg=theme.BG_KEY,
                      highlightthickness=0, bd=0)
        c.pack(fill="both", expand=True)
        c.bind("<Motion>", self._on_motion)
        c.bind("<Leave>", self._on_leave)
        c.bind("<Button-1>", self._on_click)
        self._canvas = c
        self._bind_extra(c)
        return c

    def _bind_extra(self, canvas):
        pass

    def _finish(self):
        self.redraw()
        self.update_idletasks()
        api = getattr(self.pet, "boss_api", None)
        try:
            if api is not None:
                api.register_window(self)
        except Exception:
            pass
        if getattr(api, "hidden", False):
            return
        self.deiconify()
        try:
            self.lift()
            self.focus_force()
        except Exception:
            pass

    # -- 命中区 --
    def _add_rect(self, x, y, w, h, kind):
        self._rects.append((int(x), int(y), int(x + w), int(y + h), kind))

    def _hit(self, x, y):
        for x0, y0, x1, y1, kind in self._rects:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return kind
        return None

    def _on_motion(self, event):
        kind = self._hit(event.x, event.y)
        if kind != self._hover:
            self._hover = kind
            self.redraw()

    def _on_leave(self, _event):
        if self._hover is not None:
            self._hover = None
            self.redraw()

    def _on_click(self, event):
        kind = self._hit(event.x, event.y)
        if kind is not None:
            self._on_hit(kind)

    def _on_hit(self, kind):
        pass

    def redraw(self):
        pass


# --------------------------------------------------------------------------- #
# 随机生成勾选面板
# --------------------------------------------------------------------------- #
class SpawnPanel(_TerrariaPanel):
    LOGICAL_W = PANEL_W
    LOGICAL_H = 214

    def __init__(self, pet, x, y):
        super().__init__(pet, x, y)
        vars_map = pet._ensure_pool_vars()
        self._vars = vars_map
        self._proxies = {}
        # 保留同语义的 Tk Checkbutton（不布局）：兼容既有测试/脚本的查找方式
        for kind, label in pet.SPAWN_KINDS:
            var = vars_map[kind]
            cb = tk.Checkbutton(
                self, text=label, variable=var,
                command=lambda k=kind: self._proxy_toggle(k))
            self._proxies[kind] = cb
        self._attach_canvas()
        self._build_rects()
        self.bind("<Escape>", lambda _e: self.pet._close_spawn_panel())
        self._finish()

    def _build_rects(self):
        sc = self.sc
        self._rects = []
        for i, (kind, _label) in enumerate(self.pet.SPAWN_KINDS):
            y = sc(44) + i * sc(30)
            self._add_rect(sc(4), y, self.W - 2 * sc(4), sc(30), ("row", kind))
        top = sc(177)
        for kind, x in zip(("all_on", "all_off", "close"), PANEL_BTN_XS):
            self._add_rect(sc(x), top, sc(PANEL_BTN_W), sc(PANEL_BTN_H),
                           ("btn", kind))

    def _proxy_toggle(self, kind):
        self.pet.toggle_spawn(kind)
        self.redraw()

    def _on_hit(self, kind):
        if kind[0] == "row":
            k = kind[1]
            var = self._vars.get(k)
            on = not bool(var.get()) if var is not None else True
            self.pet.toggle_spawn(k, on)
            self.redraw()
        elif kind[1] == "all_on":
            self.pet._all_spawn(True)
            self.redraw()
        elif kind[1] == "all_off":
            self.pet._all_spawn(False)
            self.redraw()
        elif kind[1] == "close":
            self.pet._close_spawn_panel()

    def redraw(self):
        canvas = self._canvas
        if canvas is None or not self.winfo_exists():
            return
        sc = self.sc
        ui = self.ui
        W, H = self.W, self.H
        bg = theme.make_panel(W, H, bg_rgb=theme.PANEL_BG_RGB,
                              bg_alpha=theme.PANEL_BG_ALPHA, border=True,
                              border_rgb=theme.BORDER_RGB, s=ui).copy()
        sep = theme.make_separator(W - sc(20), s=ui)
        _paste(bg, sep, sc(10), sc(38) - sep.height // 2)

        row_x = sc(4)
        row_w = W - 2 * row_x
        right_edge = W - row_x - sc(10)
        for i, (kind, label) in enumerate(self.pet.SPAWN_KINDS):
            y = sc(44) + i * sc(30)
            var = self._vars.get(kind)
            on = bool(var.get()) if var is not None else False
            hovered = self._hover == ("row", kind)
            # 原版 UIKeybindingToggleListItem：文字在左 X+8，开关在最右
            strip = theme.settings_row(row_w, sc(30), hovered, s=ui)
            _paste(bg, strip, row_x, y)
            icon = theme.toggle_image(on, ui, hover=hovered)
            _paste(bg, icon, right_edge - icon.width,
                   y + (sc(30) - icon.height) // 2)

        _paste(bg, sep, sc(10), sc(168) - sep.height // 2)
        top = sc(177)
        for kind, x in zip(("all_on", "all_off", "close"), PANEL_BTN_XS):
            bimg = theme.button_bg(sc(PANEL_BTN_W), sc(PANEL_BTN_H),
                                   self._hover == ("btn", kind), ui)
            _paste(bg, bimg, sc(x), top)

        ph = theme.photo(self, bg)
        try:
            canvas.delete("all")
        except Exception:
            return
        self._photo = ph
        canvas.create_image(0, 0, anchor="nw", image=ph)

        title_font = self._font(15, True)
        row_font = self._font(14)
        btn_font = self._font(PANEL_BTN_FONT, True)
        theme.canvas_text(canvas, sc(14), sc(19), "随机生成", title_font,
                          fill="#f4f4f4", anchor="w", thickness=max(1, sc(1)))
        for i, (kind, label) in enumerate(self.pet.SPAWN_KINDS):
            y = sc(44) + i * sc(30) + sc(15)
            # 原版 UIKeybindingToggleListItem：常态 Silver，悬停 White；
            # 选中态只由右侧开关图标（带中心点帧/实心帧）表示。
            fill = (theme.WHITE_HEX if self._hover == ("row", kind)
                    else theme.SILVER_HEX)
            theme.canvas_text(canvas, sc(12), y, label, row_font,
                              fill=fill, anchor="w",
                              thickness=max(1, sc(1)))
        for text, x in zip(("全选", "全不选", "关闭"), PANEL_BTN_XS):
            theme.canvas_text(canvas, sc(x + PANEL_BTN_W / 2.0),
                              top + sc(PANEL_BTN_H / 2.0), text,
                              btn_font, fill="#f4f4f4", anchor="center",
                              thickness=max(1, sc(1)))


# --------------------------------------------------------------------------- #
# 自定义大小面板
# --------------------------------------------------------------------------- #
class ScalePanel(_TerrariaPanel):
    LOGICAL_W = PANEL_W
    LOGICAL_H = 126

    # 紧凑排版：标题 / 分隔线 32 / 中间一行（± 32×36 + 读数框 112×36，整行居中）
    # / 分隔线 84 / 关闭 60×28（与老板键面板底部按钮统一）。读数框里只显示系数数值本身。
    ROW_Y = 40
    ROW_H = 36
    BTN_W = 32
    ROW_SHIFT = (LOGICAL_W - 216) // 2
    MINUS_X = 12 + ROW_SHIFT
    BOX_X = 52 + ROW_SHIFT
    BOX_W = 112
    PLUS_X = 172 + ROW_SHIFT
    CLOSE_X = PANEL_BTN_XS[1]
    CLOSE_Y = 90
    CLOSE_W = PANEL_BTN_W
    CLOSE_H = PANEL_BTN_H
    SEP2_Y = 84

    def __init__(self, pet, x, y, step: float, lo: float, hi: float):
        super().__init__(pet, x, y)
        self.step = float(step)
        self.lo = float(lo)
        self.hi = float(hi)
        self._editing = False
        self._edit_buf = ""
        self._edit_replace = False
        self._title_lab = tk.Label(self, text="自定义大小", anchor="w",
                                   font=pet._panel_font(10))
        self.value_var = tk.StringVar(master=self,
                                      value="%.2f" % pet.scale_custom)
        self._value_lab = tk.Label(self, textvariable=self.value_var,
                                   anchor="center",
                                   font=pet._panel_font(12, "bold"), width=8)
        self._minus_btn = tk.Button(
            self, text="－", command=lambda: self._adjust(-self.step))
        self._plus_btn = tk.Button(
            self, text="＋", command=lambda: self._adjust(self.step))
        self._close_btn = tk.Button(self, text="关闭",
                                    command=pet._close_scale_panel)
        self._attach_canvas()
        self._build_rects()
        self.bind("<Key>", self._on_key)
        self._finish()

    def _build_rects(self):
        sc = self.sc
        self._rects = []
        self._add_rect(sc(self.MINUS_X), sc(self.ROW_Y), sc(self.BTN_W),
                       sc(self.ROW_H), ("minus",))
        self._add_rect(sc(self.PLUS_X), sc(self.ROW_Y), sc(self.BTN_W),
                       sc(self.ROW_H), ("plus",))
        self._add_rect(sc(self.BOX_X), sc(self.ROW_Y), sc(self.BOX_W),
                       sc(self.ROW_H), ("value",))
        self._add_rect(sc(self.CLOSE_X), sc(self.CLOSE_Y), sc(self.CLOSE_W),
                       sc(self.CLOSE_H), ("close",))

    def _sync_value(self):
        current = "%.2f" % self.pet.scale_custom
        try:
            if self.value_var.get() != current:
                self.value_var.set(current)
        except Exception:
            pass
        return current

    def _adjust(self, delta):
        self._editing = False
        self._edit_replace = False
        actions.step_custom_scale(self.pet, delta)
        self._sync_value()
        self.redraw()

    def _begin_edit(self):
        self._editing = True
        self._edit_buf = "%.2f" % self.pet.scale_custom
        self._edit_replace = True
        self.redraw()
        try:
            self.focus_force()
            self.focus_set()
        except Exception:
            pass

    def _cancel_edit(self):
        self._editing = False
        self._edit_replace = False
        self.redraw()

    def _commit_edit(self):
        buf = self._edit_buf.strip()
        self._editing = False
        self._edit_replace = False
        if buf:
            try:
                val = float(buf)
            except ValueError:
                val = None
            if val is not None and val == val:
                actions.set_custom_scale(self.pet, val)
        self._sync_value()
        self.redraw()

    def _on_key(self, e):
        ks = e.keysym
        if ks in ("Return", "KP_Enter"):
            if self._editing:
                self._commit_edit()
                return "break"
            return
        if ks == "Escape":
            if self._editing:
                self._cancel_edit()
            else:
                self.pet._close_scale_panel()
            return "break"
        if not self._editing:
            return
        if ks == "BackSpace":
            if self._edit_replace:
                self._edit_buf = ""
                self._edit_replace = False
            else:
                self._edit_buf = self._edit_buf[:-1]
            self.redraw()
            return "break"
        ch = e.char
        if ks.startswith("KP_") and len(ks) == 4:
            ch = ks[3:]
        if len(ch) == 1 and ch in "0123456789.":
            if self._edit_replace:
                self._edit_buf = ""
                self._edit_replace = False
            if len(self._edit_buf) < 6:
                self._edit_buf += ch
            self.redraw()
            return "break"

    def _on_hit(self, kind):
        if self._editing and kind[0] != "value":
            self._editing = False
            self._edit_replace = False
        if kind[0] == "minus":
            self._adjust(-self.step)
        elif kind[0] == "plus":
            self._adjust(self.step)
        elif kind[0] == "value":
            self._begin_edit()
        elif kind[0] == "close":
            self.pet._close_scale_panel()

    def redraw(self):
        canvas = self._canvas
        if canvas is None or not self.winfo_exists():
            return
        sc = self.sc
        ui = self.ui
        W, H = self.W, self.H
        self._sync_value()
        bg = theme.make_panel(W, H, bg_rgb=theme.PANEL_BG_RGB,
                              bg_alpha=theme.PANEL_BG_ALPHA, border=True,
                              border_rgb=theme.BORDER_RGB, s=ui).copy()
        sep = theme.make_separator(W - sc(20), s=ui)
        _paste(bg, sep, sc(10), sc(32) - sep.height // 2)
        # 中间系数框：原版 InnerPanelBackground + Settings_Inputs_Border
        box_x = sc(self.BOX_X)
        box_y = sc(self.ROW_Y)
        box_w = sc(self.BOX_W)
        box_h = sc(self.ROW_H)
        box = theme.make_spliced("inner_panel_background.png", box_w, box_h,
                                 border=4, rgb=(255, 255, 255), alpha=255,
                                 s=ui)
        _paste(bg, box, box_x, box_y)
        active = self._editing or self._hover == ("value",)
        frame = theme.make_spliced(
            "settings_inputs_border.png", box_w, box_h, border=6,
            rgb=theme.GOLD_RGB if active else (255, 255, 255),
            alpha=255 if self._editing else 215, s=ui)
        _paste(bg, frame, box_x, box_y)
        for kind, x, y, w, h in (
                ("minus", self.MINUS_X, self.ROW_Y, self.BTN_W, self.ROW_H),
                ("plus", self.PLUS_X, self.ROW_Y, self.BTN_W, self.ROW_H),
                ("close", self.CLOSE_X, self.CLOSE_Y,
                 self.CLOSE_W, self.CLOSE_H)):
            bimg = theme.button_bg(sc(w), sc(h), self._hover == (kind,), ui)
            _paste(bg, bimg, sc(x), sc(y))
        _paste(bg, sep, sc(10), sc(self.SEP2_Y) - sep.height // 2)

        ph = theme.photo(self, bg)
        try:
            canvas.delete("all")
        except Exception:
            return
        self._photo = ph
        canvas.create_image(0, 0, anchor="nw", image=ph)

        title_font = self._font(15, True)
        val_font = self._font(16, True)
        btn_font = self._font(16, True)
        close_font = self._font(PANEL_BTN_FONT, True)
        theme.canvas_text(canvas, sc(14), sc(18), "自定义大小", title_font,
                          fill="#f4f4f4", anchor="w", thickness=max(1, sc(1)))
        if self._editing:
            shown = (self._edit_buf or "") + "│"
        else:
            shown = "%.2f" % float(self.pet.scale_custom)
        theme.canvas_text(canvas, box_x + box_w // 2, box_y + box_h // 2,
                          shown, val_font, fill="#ffe745", anchor="center",
                          thickness=max(1, sc(1)))
        theme.canvas_text(canvas, sc(self.MINUS_X + self.BTN_W / 2.0),
                          sc(self.ROW_Y + self.ROW_H / 2.0), "－", btn_font,
                          fill="#f4f4f4", anchor="center",
                          thickness=max(1, sc(1)))
        theme.canvas_text(canvas, sc(self.PLUS_X + self.BTN_W / 2.0),
                          sc(self.ROW_Y + self.ROW_H / 2.0), "＋", btn_font,
                          fill="#f4f4f4", anchor="center",
                          thickness=max(1, sc(1)))
        theme.canvas_text(canvas, sc(self.CLOSE_X + self.CLOSE_W / 2.0),
                          sc(self.CLOSE_Y + self.CLOSE_H / 2.0), "关闭",
                          close_font, fill="#f4f4f4", anchor="center",
                          thickness=max(1, sc(1)))


# --------------------------------------------------------------------------- #
# 老板键面板
# --------------------------------------------------------------------------- #
class HotkeyPanel(_TerrariaPanel):
    LOGICAL_W = PANEL_W
    LOGICAL_H = 148

    # 上下两条分隔线到中间输入框的距离保持相等：34→44 与 90→100 都是 10px。
    BOX_Y = 44
    BOX_H = 46
    SEP2_Y = 100
    BTN_Y = 108

    def __init__(self, pet, x, y):
        super().__init__(pet, x, y)
        pet._hk_tmp = dict(pet.hotkey)
        pet._hk_recording = False
        # 第一个子控件必须是带 font 的 Label（老测试用它量固定字号）
        self._title_lab = tk.Label(
            self, text="老板键（一键隐藏 / 显示）", anchor="w",
            font=pet._panel_font(9))
        self._key_lab = tk.Label(self, text=hotkey.pretty(pet.hotkey),
                                 anchor="center",
                                 font=pet._panel_font(12, "bold"), width=16)
        self._hint_lab = tk.Label(self, text="", anchor="center",
                                  font=pet._panel_font(8))
        self._edit_btn = tk.Button(self, text="修改",
                                   command=self.start_record)
        self._save_btn = tk.Button(self, text="保存",
                                   command=pet._save_hotkey_from_panel)
        self._cancel_btn = tk.Button(self, text="取消",
                                     command=pet._close_hotkey_panel)
        self._attach_canvas()
        self._build_rects()
        self.bind("<Key>", self._on_key)
        self.bind("<Escape>", lambda _e: pet._close_hotkey_panel())
        self._finish()

    def _build_rects(self):
        sc = self.sc
        self._rects = []
        for kind, x in zip(("edit", "save", "cancel"), PANEL_BTN_XS):
            self._add_rect(sc(x), sc(self.BTN_Y), sc(PANEL_BTN_W),
                           sc(PANEL_BTN_H), (kind,))

    def start_record(self):
        self.pet._hk_recording = True
        self.pet._boss_pressed = False
        self.pet._hk_tmp = dict(hotkey.DEFAULT_HOTKEY)
        self._key_lab.config(text="…")
        self._hint_lab.config(text="请按下新的组合键…")
        self.redraw()
        try:
            self.focus_force()
            self.focus_set()
        except Exception:
            pass

    def _on_key(self, e):
        if not getattr(self.pet, "_hk_recording", False):
            return
        vk = int(e.keycode)
        if vk == hotkey.VK_ESCAPE:
            return
        mods = hotkey.mods_pressed()
        if hotkey.is_modifier(vk):
            self.pet._hk_tmp.update(mods)
            self._key_lab.config(text=hotkey.pretty(self.pet._hk_tmp) + " + ?")
            self.redraw()
            return
        self.pet._hk_tmp = {"vk": vk, **mods}
        self.pet._hk_recording = False
        self._key_lab.config(text=hotkey.pretty(self.pet._hk_tmp))
        self._hint_lab.config(text="再点「保存」生效")
        self.redraw()

    def _on_hit(self, kind):
        if kind[0] == "edit":
            self.start_record()
        elif kind[0] == "save":
            self.pet._save_hotkey_from_panel()
        elif kind[0] == "cancel":
            self.pet._close_hotkey_panel()

    def redraw(self):
        canvas = self._canvas
        if canvas is None or not self.winfo_exists():
            return
        sc = self.sc
        ui = self.ui
        W, H = self.W, self.H
        key_text = str(self._key_lab.cget("text"))
        hint_text = str(self._hint_lab.cget("text"))
        bg = theme.make_panel(W, H, bg_rgb=theme.PANEL_BG_RGB,
                              bg_alpha=theme.PANEL_BG_ALPHA, border=True,
                              border_rgb=theme.BORDER_RGB, s=ui).copy()
        sep = theme.make_separator(W - sc(20), s=ui)
        _paste(bg, sep, sc(10), sc(34) - sep.height // 2)
        box_w, box_h = W - sc(28), sc(self.BOX_H)
        box = theme.make_spliced("inner_panel_background.png", box_w, box_h,
                                 border=4, rgb=(255, 255, 255), alpha=255,
                                 s=ui)
        _paste(bg, box, sc(14), sc(self.BOX_Y))
        frame = theme.make_spliced("settings_inputs_border.png", box_w, box_h,
                                   border=6, rgb=(255, 255, 255), alpha=215,
                                   s=ui)
        _paste(bg, frame, sc(14), sc(self.BOX_Y))
        _paste(bg, sep, sc(10), sc(self.SEP2_Y) - sep.height // 2)
        for kind, x in zip(("edit", "save", "cancel"), PANEL_BTN_XS):
            bimg = theme.button_bg(sc(PANEL_BTN_W), sc(PANEL_BTN_H),
                                   self._hover == (kind,), ui)
            _paste(bg, bimg, sc(x), sc(self.BTN_Y))

        ph = theme.photo(self, bg)
        try:
            canvas.delete("all")
        except Exception:
            return
        self._photo = ph
        canvas.create_image(0, 0, anchor="nw", image=ph)

        title_font = self._font(15, True)
        key_font = self._font(14, True)
        hint_font = self._font(9)
        btn_font = self._font(PANEL_BTN_FONT, True)
        theme.canvas_text(canvas, sc(14), sc(17), "老板键（一键隐藏 / 显示）",
                          title_font, fill="#f4f4f4", anchor="w",
                          thickness=max(1, sc(1)))
        # 提示文字放进中间框内，保证上下分隔线到输入框的距离对称
        key_cy = sc(self.BOX_Y + 15) if hint_text else sc(
            self.BOX_Y + self.BOX_H // 2)
        theme.canvas_text(canvas, W // 2, key_cy, key_text, key_font,
                          fill="#ffe745", anchor="center",
                          thickness=max(1, sc(1)))
        if hint_text:
            theme.canvas_text(canvas, W // 2, sc(self.BOX_Y + 32), hint_text,
                              hint_font, fill="#b8c0d6", anchor="center",
                              thickness=max(1, sc(1)))
        for text, x in zip(("修改", "保存", "取消"), PANEL_BTN_XS):
            theme.canvas_text(canvas, sc(x + PANEL_BTN_W / 2.0),
                              sc(self.BTN_Y + PANEL_BTN_H / 2.0), text,
                              btn_font, fill="#f4f4f4", anchor="center",
                              thickness=max(1, sc(1)))