# -*- coding: utf-8 -*-
"""战斗舞台：一块铺满整块虚拟屏幕、鼠标完全穿透的透明画布。

史莱姆、宁芙（以后还有别的怪）**共用同一层** —— 加新怪不该再开一个新窗口、
再抄一遍穿透样式和 PhotoImage 缓存。这里只管「在哪画」「怎么缓存」，
不关心画的是什么：怪物、箭、粒子都由上层自己往上放。

坐标约定（全项目一致）：
    逻辑坐标 = 屏幕坐标（含虚拟屏原点 vl/vt，多显示器也对）
    画布坐标 = 屏幕坐标 - (vl, vt)
"""
from __future__ import annotations

import ctypes
import tkinter as tk

from PIL import Image, ImageTk

from deskpet import visibility

# 纯品红当透明键：木箭的棕色和桌宠那层用的咖啡色键太接近，会互相吃掉
KEY = "#FF00FE"
KEY_RGB = (255, 0, 254)


def click_through(hwnd: int):
    """让窗口整块鼠标穿透、不进任务栏、不抢焦点。"""
    try:
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_NOACTIVATE = 0x08000000
        WS_EX_TOOLWINDOW = 0x00000080
        u = ctypes.windll.user32
        style = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
        u.SetWindowLongW(
            hwnd, GWL_EXSTYLE,
            style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW,
        )
        u.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0027 | 0x0004)
    except Exception:
        pass


class Stage:
    """全屏透明层。`ensure()` 建窗（幂等），`show()` 亮出来，`destroy()` 收干净。"""

    def __init__(self, pet):
        self.pet = pet
        self.win = None
        self.canvas = None
        self.vl = 0
        self.vt = 0
        self.vw = 1920
        self.vh = 1080
        self._photos: dict = {}
        self._shown = False
        self._applied_topmost = None

    # ---------------- 窗口 ---------------- #
    def ensure(self) -> bool:
        r = self.pet.root
        try:
            self.vl = r.winfo_vrootx()
            self.vt = r.winfo_vrooty()
            self.vw = max(400, r.winfo_vrootwidth())
            self.vh = max(400, r.winfo_vrootheight())
        except tk.TclError:
            return False
        if self.win is not None:
            return True
        try:
            win = tk.Toplevel(r)
            win.overrideredirect(True)
            win.config(bg=KEY)
            try:
                win.wm_attributes("-transparentcolor", KEY)
            except Exception:
                pass
            win.attributes("-topmost", visibility.of(self.pet).topmost)
            win.geometry(f"{self.vw}x{self.vh}+{self.vl}+{self.vt}")
            canvas = tk.Canvas(win, width=self.vw, height=self.vh,
                               bg=KEY, highlightthickness=0, bd=0)
            canvas.pack()
            win.update_idletasks()
            try:
                hwnd = win.winfo_id()
                parent = ctypes.windll.user32.GetParent(hwnd)
                click_through(parent or hwnd)
            except Exception:
                pass
            win.withdraw()
        except tk.TclError:
            return False
        self.win, self.canvas = win, canvas
        visibility.of(self.pet).register_window(win)
        return True

    def show(self) -> bool:
        if not self.ensure():
            return False
        # 老板键藏起来期间，场景 tick 别把这层又亮回桌面
        vis = visibility.of(self.pet)
        if vis.hidden:
            return False
        try:
            top = vis.topmost
            # 每帧都 deiconify/attributes("-topmost") 会让 Windows 反复重排 Z 序、
            # 把刚浮出的墓碑提示/菜单压下去。只在状态变化时下发。
            if not self._shown or self.win.state() == "withdrawn":
                if self.win.state() == "withdrawn":
                    self.win.deiconify()
                self._shown = True
            if self._applied_topmost != top:
                self.win.attributes("-topmost", top)
                self._applied_topmost = top
        except tk.TclError:
            return False
        return True

    def hide(self):
        self._shown = False
        if self.win is None:
            return
        try:
            self.win.withdraw()
        except tk.TclError:
            pass

    def destroy(self):
        if self.canvas is not None:
            try:
                self.canvas.delete("all")
            except tk.TclError:
                pass
        if self.win is not None:
            visibility.of(self.pet).unregister_window(self.win)
            try:
                self.win.destroy()
            except tk.TclError:
                pass
        self.win = None
        self.canvas = None
        self._shown = False
        self._applied_topmost = None
        self._photos.clear()

    def exists(self) -> bool:
        try:
            return self.win is not None and bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def clear(self):
        """把画布上的东西全清掉（换一场战斗时用），窗口留着。"""
        if self.canvas is None:
            return
        try:
            self.canvas.delete("all")
        except tk.TclError:
            pass

    @property
    def hwnd(self):
        """给桌宠那个「别挡住自己窗口」的列表用（拿不到就 None）。"""
        if not self.exists():
            return None
        try:
            return self.win.winfo_id()
        except tk.TclError:
            return None

    # ---------------- 缓存 ---------------- #
    def photo(self, img: Image.Image, tag):
        """按 tag 缓存 PhotoImage —— 每帧 new 一张会一直涨内存。"""
        got = self._photos.get(tag)
        if got is not None:
            return got
        base = Image.new("RGB", img.size, KEY_RGB)
        base.paste(img, (0, 0), img)
        got = ImageTk.PhotoImage(base)
        self._photos[tag] = got
        return got

    # ---------------- 坐标 ---------------- #
    def to_canvas(self, x, y):
        return x - self.vl, y - self.vt


class Particles:
    """台面上的小东西：色块（血点、尘土、史莱姆碎块）和贴图碎块（gore）。

    两种都用同一套积分：`v += g·dt`、`pos += v·dt`，给了 ground 就落地反弹一下再躺平。
    """

    def __init__(self, stage: Stage):
        self.stage = stage
        self.items: list[dict] = []

    def clear(self):
        canvas = self.stage.canvas
        if canvas is not None:
            for p in self.items:
                try:
                    canvas.delete(p["item"])
                except tk.TclError:
                    pass
        self.items = []

    def _canvas(self):
        return self.stage.canvas

    def block(self, x, y, r, col, vx, vy, life, grav=320.0, tag=None,
              friction=None, stop_vy=40.0):
        """矩形色块粒子。

        friction 是「每 tick 水平速度乘数」（原版 Dust 是 0.99）；
        stop_vy 是落地反弹后判定停下的速度门限（桌面 px/s，按世界缩放传入）。
        """
        canvas = self._canvas()
        if canvas is None:
            return
        item = canvas.create_rectangle(x - r, y - r, x + r, y + r, fill=col, outline="", width=0)
        self.items.append({"kind": "block", "item": item, "x": x, "y": y, "r": r,
                           "vx": vx, "vy": vy, "life": life, "grav": grav,
                           "friction": friction, "stop_vy": stop_vy})

    def image(self, x, y, img: Image.Image, tag, vx, vy, life, grav=900.0,
              friction=None, stop_vy=40.0):
        canvas = self._canvas()
        if canvas is None:
            return
        photo = self.stage.photo(img, tag)
        item = canvas.create_image(x, y, image=photo, anchor="center")
        self.items.append({"kind": "img", "item": item, "x": x, "y": y,
                           "vx": vx, "vy": vy, "life": life, "grav": grav,
                           "friction": friction, "stop_vy": stop_vy})

    def flash(self, x, y, r, life=0.08, col="#ffffff"):
        canvas = self._canvas()
        if canvas is None:
            return
        item = canvas.create_oval(x - r, y - r, x + r, y + r, fill=col, outline="")
        self.items.append({"kind": "flash", "item": item, "x": x, "y": y,
                           "vx": 0.0, "vy": 0.0, "life": life, "grav": 0.0})

    def step(self, dt, ground=None):
        if not self.items:
            return
        canvas = self._canvas()
        keep = []
        for p in self.items:
            p["life"] -= dt
            if p["life"] <= 0 or canvas is None:
                if canvas is not None:
                    try:
                        canvas.delete(p["item"])
                    except tk.TclError:
                        pass
                continue
            if p["kind"] == "flash":
                keep.append(p)
                continue
            friction = p.get("friction")
            if friction is not None:
                p["vx"] *= friction ** (dt * 60.0)
            p["vy"] += p["grav"] * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            if ground is not None and p["y"] > ground:
                p["y"] = ground
                p["vy"] *= -0.35
                p["vx"] *= 0.6
                if abs(p["vy"]) < p.get("stop_vy", 40.0):
                    p["vy"] = 0.0
                    p["vx"] = 0.0
            try:
                if p["kind"] == "block":
                    r = p["r"]
                    canvas.coords(p["item"], p["x"] - r, p["y"] - r, p["x"] + r, p["y"] + r)
                else:
                    canvas.coords(p["item"], p["x"], p["y"])
            except tk.TclError:
                continue
            keep.append(p)
        self.items = keep
