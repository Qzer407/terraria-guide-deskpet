# -*- coding: utf-8 -*-
"""向导桌宠 —— 《泰拉瑞亚》的向导住在 Windows 桌面上。

功能：
  · 无边框、透明、置顶、可拖拽的窗口，桌面上只有角色本身
  · 自主散步、转身、缩成一团、打滚、跳跃、睡觉
  · 三套配色、六档大小、跟随鼠标、开机自启
  · 接管操控：A/D 移动 · 空格跳 · 左键朝鼠标射箭
  · 随机事件：蓝史莱姆上门，向导射箭还击
  · 饱食度 / 心情 / 亲密度随时间变化，自动存档

运行：pythonw main.py
"""
from __future__ import annotations

import ctypes
import json
import math
import os
import random
import sys
import time
import tkinter as tk
from tkinter import messagebox

from PIL import Image, ImageDraw, ImageFont, ImageTk

import battle
import input_hook
import pet_art

APP_NAME = "向导桌宠"
# 沿用旧目录名：改了会读不到已有存档（尺寸档、配色、亲密度都在里面）
CONFIG_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "DeskPet")
CONFIG_PATH = os.path.join(CONFIG_DIR, "state.json")
STARTUP_DIR = os.path.join(
    os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup"
)
AUTOSTART_VBS = os.path.join(STARTUP_DIR, "DeskPet.vbs")

# 透明色：取一个接近描边色、又不会出现在图案内部的深棕色
KEY = "#965C38"
KEY_RGB = (150, 92, 56)

PET_BASE = 240          # 角色绘制基准像素
HEADROOM = 100          # 角色上方留给粒子和气泡的空间
TAIL_ROOM = 0           # 底部留白

SIZES = {"芝麻": 0.26, "袖珍": 0.42, "迷你": 0.56, "小": 0.72, "中": 1.0, "大": 1.32}

# 随机事件（史莱姆上门）的间隔，单位秒
BATTLE_FIRST = (10.0, 25.0)     # 刚启动多久来第一只
BATTLE_GAP = (40.0, 100.0)      # 之后每两只之间

# 跟随鼠标时的步态门限（屏幕像素）：太远就跑，够近了走回去，中间留迟滞
FOLLOW_RUN_GAP = 300.0
FOLLOW_WALK_GAP = 200.0

# 掉落物：最多留几件、多久没人捡就消失
LOOT_MAX = 6
LOOT_LIFE = 120.0

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
]


# --------------------------------------------------------------------------- #
# Windows 小工具
# --------------------------------------------------------------------------- #
class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def enable_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def work_area():
    """主屏工作区（排除任务栏）。"""
    r = _RECT()
    try:
        ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)
        if r.right > 0 and r.bottom > 0:
            return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    w = ctypes.windll.user32.GetSystemMetrics(0)
    h = ctypes.windll.user32.GetSystemMetrics(1)
    return 0, 0, w, h


def virtual_screen():
    try:
        g = ctypes.windll.user32.GetSystemMetrics
        x, y = g(76), g(77)
        return x, y, x + g(78), y + g(79)
    except Exception:
        return 0, 0, 1920, 1080


def cursor_pos():
    import ctypes.wintypes as wt

    pt = wt.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def window_rect(hwnd: int):
    """窗口的真实可见矩形（DWM 扩展边框，去掉 Win10 那圈透明边）。"""
    r = _RECT()
    try:
        # DWMWA_EXTENDED_FRAME_BOUNDS = 9
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(
                hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) == 0 and r.right > r.left:
            return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    try:
        if ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r)):
            return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    return None


def foreground_window():
    """当前前台窗口：返回 (hwnd, (l, t, r, b))，拿不到就 None。"""
    try:
        u = ctypes.windll.user32
        hwnd = u.GetForegroundWindow()
        if not hwnd:
            return None
        if u.IsIconic(hwnd) or not u.IsWindowVisible(hwnd):
            return None
        if u.GetWindowTextLengthW(hwnd) <= 0:
            return None
        rect = window_rect(hwnd)
        if rect is None:
            return None
        l, t, r, b = rect
        if r - l < 320 or b - t < 160:
            return None
        return hwnd, rect
    except Exception:
        return None


def window_under_cursor():
    """鼠标指针底下那个顶层窗口（会被我们自己的窗口挡住，调用方自己排掉）。"""
    try:
        import ctypes.wintypes as wt
        u = ctypes.windll.user32
        pt = wt.POINT()
        u.GetCursorPos(ctypes.byref(pt))
        hwnd = u.WindowFromPoint(pt)
        if not hwnd:
            return None
        GA_ROOT = 2
        hwnd = u.GetAncestor(hwnd, GA_ROOT) or hwnd
        if not u.IsWindowVisible(hwnd):
            return None
        rect = window_rect(hwnd)
        if rect is None:
            return None
        l, t, r, b = rect
        if r - l < 320 or b - t < 160:
            return None
        return hwnd, rect
    except Exception:
        return None


def single_instance() -> bool:
    """用命名互斥量保证只跑一个实例。"""
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW(None, False, "TerrariaGuideDeskPetMutex")
        return kernel32.GetLastError() != 183
    except Exception:
        return True


def make_noactivate(hwnd: int):
    """置为不抢焦点的工具窗口，点击桌宠不会打断正在打字的程序。"""
    try:
        GWL_EXSTYLE = -20
        WS_EX_NOACTIVATE = 0x08000000
        WS_EX_TOOLWINDOW = 0x00000080
        u = ctypes.windll.user32
        style = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
        u.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
    except Exception:
        pass


def make_click_through(hwnd: int, key_rgb=KEY_RGB):
    """掉落物窗口不吃鼠标：透传点击，且不进任务栏、不抢焦点。

    坑：改完扩展样式必须把透明色键重新设一遍。SetWindowLong 动过样式之后，
    原来 Tk 设的 SetLayeredWindowAttributes 会失效，窗口直接变成一块黑方块。
    """
    try:
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_TOOLWINDOW = 0x00000080
        WS_EX_NOACTIVATE = 0x08000000
        LWA_COLORKEY = 0x00000001
        u = ctypes.windll.user32
        style = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
        u.SetWindowLongW(hwnd, GWL_EXSTYLE,
                         style | WS_EX_LAYERED | WS_EX_TRANSPARENT
                         | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        colorref = key_rgb[0] | (key_rgb[1] << 8) | (key_rgb[2] << 16)
        u.SetLayeredWindowAttributes(hwnd, colorref, 0, LWA_COLORKEY)
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# 掉落物：每件掉落在自己的一小块透明窗口里，落在桌面地上
# --------------------------------------------------------------------------- #
class LootDot:
    """桌面上一件掉落物。窗口只有图标那么大，用透明色键抠掉底色。"""

    def __init__(self, root, kind, x, y, size, photo):
        self.kind = kind
        self.size = size
        self.photo = photo          # 必须留引用，不然 PhotoImage 会被回收
        self.x = float(x)
        self.y = float(y)
        self.base_y = float(y)
        self.born = time.time()
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.config(bg=KEY)
        try:
            self.win.wm_attributes("-transparentcolor", KEY)
        except Exception:
            pass
        cv = tk.Canvas(self.win, width=size, height=size, bg=KEY,
                       highlightthickness=0, bd=0)
        cv.pack()
        cv.create_image(size / 2, size / 2, image=photo)
        self.win.geometry(f"{size}x{size}+{int(self.x)}+{int(self.y)}")
        self.win.update_idletasks()
        try:
            make_click_through(self.win.winfo_id())
        except Exception:
            pass

    def move_to(self, x, y):
        self.x, self.y = float(x), float(y)
        self.win.geometry(f"{self.size}x{self.size}+{int(self.x)}+{int(self.y)}")

    def destroy(self):
        try:
            self.win.destroy()
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# 字体
# --------------------------------------------------------------------------- #
def load_font(size: int):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def text_width(draw, text, font):
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0]


def wrap_text(draw, text, font, max_w):
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if text_width(draw, cur + ch, font) > max_w and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines or [""]


# --------------------------------------------------------------------------- #
# 桌宠主类
# --------------------------------------------------------------------------- #
class DeskPet:
    def __init__(self, state: dict):
        self.state = state
        self.root = tk.Tk()
        self.root.withdraw()
        self.ui = max(1.0, self.root.winfo_fpixels("1i") / 96.0)

        self.root.overrideredirect(True)
        self.root.attributes("-topmost", bool(state.get("topmost", True)))
        self.root.config(bg=KEY)
        try:
            self.root.wm_attributes("-transparentcolor", KEY)
        except Exception:
            pass

        self.scale_name = state.get("scale_name", "芝麻")
        self.zoom = SIZES.get(self.scale_name, 1.0) * self.ui

        W, H = self._win_size()
        self.canvas = tk.Canvas(self.root, width=W, height=H, bg=KEY,
                                highlightthickness=0, bd=0, cursor="hand2")
        self.canvas.pack()

        # 位置
        vl, vt, vr, vb = virtual_screen()
        wl, wt, wr, wb = work_area()
        self.ground = wb - int(6 * self.ui)   # 留一点地面余量，避免脚被屏幕边缘裁掉
        x = state.get("x")
        y = state.get("y")
        if x is None or y is None:
            x = wr - W - int(150 * self.ui)
            y = self.ground - H
        self.x = float(max(vl, min(x, vr - W)))
        self.y = float(max(vt, min(y, self.ground - H)))
        self.root.geometry(f"{W}x{H}+{int(self.x)}+{int(self.y)}")

        # 角色状态机
        self.mode = "idle"          # idle / walk / drag / fall / land / sleep / eat / pet
        self.mode_t0 = time.perf_counter()
        self.mode_until = 0.0
        self.dir = 1
        self.vx = 0.0
        self.vy = 0.0
        self.target_x = self.x
        self.blink_until = 0.0
        self.next_blink = time.time() + random.uniform(2, 5)
        self.next_wander = time.time() + random.uniform(9, 18)
        self.hover = False
        self.hover_since = 0.0
        self.dragging = False
        self.drag_moved = False
        self.drag_grab = (0, 0)
        self.press_pos = (0, 0)
        self.follow = bool(state.get("follow", False))
        form = state.get("form", "ash")
        self.form = pet_art.LEGACY_FORMS.get(form, form)
        if self.form not in pet_art.FORMS:
            self.form = "ash"
        self.sprite_item = None
        self.sprite_photo = None
        self.clips = {}
        self.particles = []
        self.food_item = None
        self._click_job = None
        self._fleeing = False

        # 掉落物：史莱姆死后掉在地上的铜币 / 凝胶，向导会自己走过去捡
        self.loot = []
        self.loot_target = None
        self.next_loot_at = 0.0
        self._loot_tick = 0.0
        self.coins = int(state.get("coins", 0))

        # 站到窗口标题栏上：perch 是当前站着的窗口，_hop 是一次跳跃的插值
        self.perch = None
        self._hop = None
        self.next_perch = time.time() + random.uniform(35, 80)

        # 接管操控：A/D 移动 · 空格跳 · 左键朝鼠标射箭
        self.takeover = False
        self.keys = set()
        self.jz = 0.0            # 离地高度
        self.jv = 0.0            # 竖直速度
        self.attack_until = 0.0
        self.next_shot = 0.0
        self._jump_queued = False
        self._click = None
        self.hook = input_hook.InputHook(self._on_key, self._on_click)

        # 随机事件：史莱姆上门
        self.battle = battle.BattleScene(self)
        self.battle_on = bool(state.get("battle_on", True))
        self.next_battle = time.time() + random.uniform(*BATTLE_FIRST)

        # 数值
        self.hunger = float(state.get("hunger", 80))
        self.mood = float(state.get("mood", 82))
        self.intimacy = float(state.get("intimacy", 0))
        self.last_save = time.time()
        self.last_decay = time.time()

        self._build_menu()
        self._bind_events()
        self.root.deiconify()
        self.root.update_idletasks()
        try:
            for hwnd in (self.root.winfo_id(), int(self.root.frame(), 16)):
                make_noactivate(hwnd)
        except Exception:
            pass

        self.t0 = time.perf_counter()
        self.next_tick = self.t0
        self.tick()
        self.root.after(900, self._prebake)

    # ------------------------------------------------------------------ #
    # 基础几何
    # ------------------------------------------------------------------ #
    def _win_size(self):
        w = int(PET_BASE * self.zoom)
        return w, int((PET_BASE + HEADROOM) * self.zoom)

    def _win_xy(self):
        return int(self.x), int(self.y)

    def _ground_y(self):
        """默认落脚点：工作区地面。"""
        return self.ground - self._win_size()[1]

    def _stand_y(self):
        """当前真正站的那条线。站在窗口上时是窗口顶边，否则是地面。

        跳跃、下坠、走路都得用这个，不然一站在窗口上跳一下就会掉到屏幕底下。
        """
        if self.perch is not None:
            rect = window_rect(self.perch["hwnd"])
            if rect is not None:
                return float(rect[1] - self._win_size()[1])
        return float(self._ground_y())

    # ------------------------------------------------------------------ #
    # 菜单与事件
    # ------------------------------------------------------------------ #
    def _build_menu(self):
        self.menu = tk.Menu(self.root, tearoff=0, font=("Microsoft YaHei UI", 10))

        form_menu = tk.Menu(self.menu, tearoff=0, font=("Microsoft YaHei UI", 10))
        self.form_var = tk.StringVar(value=self.form)
        for key in pet_art.FORM_ORDER:
            form_menu.add_radiobutton(
                label=pet_art.FORMS[key]["label"], value=key,
                variable=self.form_var, command=lambda k=key: self.switch_form(k))
        self.menu.add_cascade(label="配色", menu=form_menu)
        self.menu.add_separator()

        # 动作
        act_menu = tk.Menu(self.menu, tearoff=0, font=("Microsoft YaHei UI", 10))
        act_menu.add_command(label="摸摸头", command=self.pet_head)
        act_menu.add_command(label="喂点吃的", command=self.feed)
        act_menu.add_separator()
        act_menu.add_command(label="去散散步", command=self.wander)
        act_menu.add_command(label="跑两步", command=self.dash)
        act_menu.add_command(label="缩成一团", command=self.curl_up)
        act_menu.add_command(label="打个滚", command=self.roll)
        act_menu.add_command(label="跳一下", command=self.jump)
        act_menu.add_command(label="跳上窗口", command=self.menu_perch)
        act_menu.add_separator()
        act_menu.add_command(label="静立调息", command=self.sleep)
        self.menu.add_cascade(label="动作", menu=act_menu)

        # 事件
        evt_menu = tk.Menu(self.menu, tearoff=0, font=("Microsoft YaHei UI", 10))
        evt_menu.add_command(label="叫一只史莱姆来", command=self.summon_slime)
        self.battle_var = tk.BooleanVar(value=self.battle_on)
        evt_menu.add_checkbutton(label="随机刷新史莱姆", variable=self.battle_var,
                                 command=self._toggle_battle)
        self.menu.add_cascade(label="事件", menu=evt_menu)

        self.takeover_var = tk.BooleanVar(value=False)
        self.menu.add_checkbutton(
            label="接管", variable=self.takeover_var,
            command=self._toggle_takeover)

        self.menu.add_separator()
        self.follow_var = tk.BooleanVar(value=self.follow)
        self.menu.add_checkbutton(label="跟随鼠标", variable=self.follow_var,
                                  command=self._toggle_follow)

        size_menu = tk.Menu(self.menu, tearoff=0, font=("Microsoft YaHei UI", 10))
        self.size_var = tk.StringVar(value=self.scale_name)
        for name in SIZES:
            size_menu.add_radiobutton(label=name, value=name, variable=self.size_var,
                                      command=lambda n=name: self.set_scale(n))
        self.menu.add_cascade(label="大小", menu=size_menu)

        # 设置：置顶、开机自启这类低频开关收进二级菜单，一级菜单只留常用项
        set_menu = tk.Menu(self.menu, tearoff=0, font=("Microsoft YaHei UI", 10))
        self.topmost_var = tk.BooleanVar(value=bool(self.state.get("topmost", True)))
        set_menu.add_checkbutton(label="总在最前", variable=self.topmost_var,
                                 command=self._toggle_topmost)
        self.autostart_var = tk.BooleanVar(value=os.path.exists(AUTOSTART_VBS))
        set_menu.add_checkbutton(label="开机自启", variable=self.autostart_var,
                                 command=self._toggle_autostart)
        self.menu.add_cascade(label="设置", menu=set_menu)
        self.menu.add_separator()
        self.menu.add_command(label="看看状态", command=self.show_status)
        self.menu.add_command(label="关于", command=self.about)
        self.menu.add_command(label="退出", command=self.quit)

    def _bind_events(self):
        c = self.canvas
        c.bind("<ButtonPress-1>", self.on_press)
        c.bind("<B1-Motion>", self.on_drag)
        c.bind("<ButtonRelease-1>", self.on_release)
        c.bind("<Double-Button-1>", self.on_double)
        c.bind("<ButtonRelease-3>", self.on_menu)
        c.bind("<Enter>", self.on_enter)
        c.bind("<Leave>", self.on_leave)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

    def on_double(self, _e=None):
        """双击只算一次互动，不再切配色。"""
        if self._click_job:
            try:
                self.root.after_cancel(self._click_job)
            except Exception:
                pass
            self._click_job = None

    def cycle_form(self):
        i = pet_art.FORM_ORDER.index(self.form)
        self.switch_form(pet_art.FORM_ORDER[(i + 1) % len(pet_art.FORM_ORDER)])

    def on_menu(self, event):
        # 菜单一弹出来，前台窗口可能就变成自己了；先把它记下来，菜单里的
        # 「跳上窗口」才有目标可站
        self._fg_before_menu = foreground_window()
        # 菜单往下、往右挪一点，张开时光标不会正好压在第一个菜单项上，
        # 免得“点一下想关掉菜单”反而选中了「配色」「大小」。
        try:
            self.menu.tk_popup(event.x_root + 6, event.y_root + 18)
        finally:
            self.menu.grab_release()

    def on_enter(self, _e=None):
        self.hover = True
        self.hover_since = time.time()

    def on_leave(self, _e=None):
        self.hover = False

    def on_press(self, event):
        if self.takeover:
            return
        self.dragging = True
        self.drag_moved = False
        self.jz = 0.0
        self.jv = 0.0
        self.drag_grab = (event.x_root - self.x, event.y_root - self.y)
        self.press_pos = (event.x_root, event.y_root)
        self.vx = self.vy = 0.0

    def on_drag(self, event):
        if self.takeover or not self.dragging:
            return
        nx = event.x_root - self.drag_grab[0]
        ny = event.y_root - self.drag_grab[1]
        if abs(event.x_root - self.press_pos[0]) > 4 or abs(event.y_root - self.press_pos[1]) > 4:
            self.drag_moved = True
        self.x, self.y = float(nx), float(ny)
        self._place()
        if self.mode != "drag" and self.drag_moved:
            self.set_mode("drag")
            if self.food_item:
                self.canvas.delete(self.food_item)
                self.food_item = None

    def on_release(self, event):
        if self.takeover:
            self.dragging = False
            return
        was_moved = self.drag_moved
        self.dragging = False
        if not was_moved:
            # 稍等一下再摸头，好让双击有机会取消
            self._click_job = self.root.after(240, self.pet_head)
            return
        # 甩出去会有一点初速度
        self.vy = 0.0
        # 拖着它的时候别把它从窗口上摘下来：只要还落在这个窗口上方，就掉回窗口顶边；
        # 拖远了才当真掉到地面
        if self.perch is not None:
            rect = window_rect(self.perch["hwnd"])
            w, h = self._win_size()
            feet = self.y + h
            if not rect or not (rect[0] - 40 <= self.x + w / 2 <= rect[2] + 40) \
                    or not (rect[1] - 420 <= feet <= rect[1] + 80):
                self.perch = None
        self.set_mode("fall")

    # ------------------------------------------------------------------ #
    # 模式
    # ------------------------------------------------------------------ #
    def set_mode(self, mode, duration=0.0):
        self.mode = mode
        self.mode_t0 = time.perf_counter()
        self.mode_until = self.mode_t0 + duration if duration else 0.0

    def now(self):
        return time.perf_counter()

    def _speed(self):
        """像素/秒。乘以 zoom 让不同尺寸下手感一致。"""
        return 72.0 * self.zoom

    # ---------------- 战斗相关 ---------------- #
    def face_to(self, x):
        """转向某个屏幕 x（只在方向真的变了才改，避免反复重烘帧）。"""
        w = self._win_size()[0]
        want = 1 if x > self.x + w / 2 else -1
        if want != self.dir:
            self.dir = want

    def hand_pos(self):
        """持弓那只手（也就是弓）在屏幕上的位置。"""
        w, h = self._win_size()
        body_h = PET_BASE * self.zoom * 0.875
        hx = self.x + w / 2 + (0.21 * body_h if self.dir > 0 else -0.21 * body_h)
        hy = self.y + h - body_h * 0.38
        return hx, hy

    def hit_by_slime(self, dx=0.0):
        """被史莱姆扑到，晃一下。"""
        if self.mode in ("drag", "fall"):
            return
        self.set_mode("land", 0.28)
        self.mood = max(0.0, self.mood - 1.2)

    def flee_to(self, tx):
        """被史莱姆逼着挪位置：朝目标点小跑过去。"""
        if self.mode in ("drag", "fall", "eat"):
            return False
        w = self._win_size()[0]
        vl, vt, vr, vb = virtual_screen()
        tx = max(vl + 8, min(tx, vr - w - 8))
        if abs(tx - self.x) < 24:
            return False
        self.target_x = tx
        self.dir = 1 if tx > self.x else -1
        self._fleeing = True
        self.set_mode("run")
        return True

    def cheer(self):
        """打赢了，挥挥手。"""
        self.mood = min(100.0, self.mood + 6)
        self.intimacy += 1
        self.set_mode("pet", 1.1)

    # ---------------- 掉落物 ---------------- #
    def drop_loot(self, sx, sy):
        """史莱姆倒下的位置掉一枚原版铜币，等向导自己走过去捡。"""
        kind = "coin"
        size = int(max(14, 22 * self.zoom))
        photo = ImageTk.PhotoImage(pet_art.loot_image(kind, size))
        vl, vt, vr, vb = virtual_screen()
        x = max(vl + 6, min(sx - size / 2, vr - size - 6))
        y = self.ground - size
        dot = LootDot(self.root, kind, x, y, size, photo)
        self.loot.append(dot)
        # 掉太多就收走最早那件，别把桌面铺满
        while len(self.loot) > LOOT_MAX:
            old = self.loot.pop(0)
            old.destroy()
        self.next_loot_at = min(self.next_loot_at, time.time() + 0.8)
        return dot

    def _tick_loot(self, t):
        """掉落物的呼吸式上下浮动，超时没捡就消失。"""
        if not self.loot:
            return
        if t - self._loot_tick < 0.1:
            return
        self._loot_tick = t
        alive = []
        for dot in self.loot:
            if time.time() - dot.born > LOOT_LIFE:
                dot.destroy()
                if dot is self.loot_target:
                    self.loot_target = None
                continue
            bob = abs(math.sin(t * 2.6 + dot.x * 0.02)) * 3.0 * self.ui
            dot.move_to(dot.x, dot.base_y - bob)
            alive.append(dot)
        self.loot = alive

    def _pickup(self, dot):
        """走过去捡起来：加数量、冒一下光点、心情涨一点。"""
        if dot not in self.loot:
            return
        self.loot.remove(dot)
        dot.destroy()
        if dot is self.loot_target:
            self.loot_target = None
        if dot.kind == "coin":
            self.coins += 1
        self.mood = min(100.0, self.mood + 0.8)
        self.spawn_sparks(5)

    def _nearest_loot(self):
        w, _h = self._win_size()
        cx = self.x + w / 2
        best, bestd = None, 1e9
        for dot in self.loot:
            d = abs(dot.x + dot.size / 2 - cx)
            if d < bestd:
                best, bestd = dot, d
        return best, bestd

    def _check_pickup(self):
        w, h = self._win_size()
        cx = self.x + w / 2
        for dot in list(self.loot):
            if abs(dot.x + dot.size / 2 - cx) < max(16 * self.ui, w * 0.2):
                self._pickup(dot)

    def _go_loot(self):
        """挑最近的一件掉落物走过去；走不到（贴边）就隔几秒再试。"""
        if time.time() < self.next_loot_at:
            return
        dot, _dist = self._nearest_loot()
        if dot is None:
            return
        w, _h = self._win_size()
        vl, vt, vr, vb = virtual_screen()
        tx = max(vl + 6, min(dot.x + dot.size / 2 - w / 2, vr - w - 6))
        if abs(tx - self.x) < 4:
            self._pickup(dot)
            return
        self.loot_target = dot
        self.target_x = tx
        self.dir = 1 if tx > self.x else -1
        self.set_mode("run" if abs(tx - self.x) > 220 * self.ui else "walk")
        self.next_loot_at = time.time() + 3.0

    # ---------------- 站到窗口标题栏 ----------------
    def _own_hwnds(self):
        """自己和掉落物、战斗层的窗口句柄，判断前台窗口时要排掉。"""
        own = set()
        try:
            own.add(int(self.root.winfo_id()))
            own.add(int(self.root.frame(), 16))
        except Exception:
            pass
        for dot in self.loot:
            try:
                own.add(dot.win.winfo_id())
            except Exception:
                pass
        try:
            if getattr(self.battle, "win", None) is not None:
                own.add(self.battle.win.winfo_id())
        except Exception:
            pass
        return own

    def _perchable(self, hwnd):
        """这个窗口能不能站：可见、没最小化、有标题、够大、顶边在屏幕上、标题栏没被盖住。"""
        if not hwnd:
            return None
        try:
            if hwnd in self._own_hwnds():
                return None
            import ctypes.wintypes as wt
            u = ctypes.windll.user32
            if not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
                return None
            if u.GetWindowTextLengthW(hwnd) <= 0:
                return None
            GA_ROOT = 2
            if (u.GetAncestor(hwnd, GA_ROOT) or hwnd) != hwnd:
                return None
            cls = ctypes.create_unicode_buffer(128)
            u.GetClassNameW(hwnd, cls, 128)
            if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd",
                             "Windows.UI.Core.CoreWindow"):
                return None
            rect = window_rect(hwnd)
            if rect is None:
                return None
            l, t, r, b = rect
            if r - l < 320 or b - t < 160:
                return None
            vl, vt, vr, vb = virtual_screen()
            # 顶边跑到屏幕上沿以外（最大化）就没有落脚的地方
            if t < vt + 40 or t > vb - 120:
                return None
            return hwnd, rect
        except Exception:
            return None

    def _z_order_windows(self):
        """屏幕上从最前到最后的顶层窗口句柄。"""
        out = []
        try:
            import ctypes.wintypes as wt
            u = ctypes.windll.user32
            # 回调得挂住，不然被 gc 掉了枚举会中断
            self._enum_cb = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(
                lambda h, _l: (out.append(h), True)[1])
            u.EnumWindows(self._enum_cb, 0)
        except Exception:
            pass
        return out

    def _perch_target(self):
        """要站哪个窗口。

        前台、菜单弹出前记下的、鼠标底下那个先试；都不行就从最上层往下扫一遍，
        挑第一个能站的。右键菜单会把前台抢到自己身上，而那些全屏 / 最大化的窗口
        顶边在屏幕外根本站不住——所以这里只认「能站的」，不认「当前前台的」。
        """
        cands = []
        fg = foreground_window()
        if fg:
            cands.append(fg[0])
        cached = getattr(self, "_fg_before_menu", None)
        if cached:
            cands.append(cached[0])
        hit = window_under_cursor()
        if hit:
            cands.append(hit[0])
        for hwnd in cands:
            got = self._perchable(hwnd)
            if got:
                return got
        for hwnd in self._z_order_windows():
            got = self._perchable(hwnd)
            if got:
                return got
        return None

    def perch_on_window(self, announce=False):
        """挑前台窗口的顶边跳上去；够不着或者窗口太小就放弃，并把原因记在 _perch_reason。"""
        self._perch_reason = ""
        if self.mode in ("drag", "fall", "eat", "roll", "curl", "turn", "attack"):
            self._perch_reason = "它这会儿正忙（在拖 / 在跳 / 在吃 / 在打滚），等它站稳再试。"
            return False
        if self.perch or self._hop:
            self._perch_reason = "它已经站在窗口上了。"
            return False
        info = self._perch_target()
        if not info:
            self._perch_reason = ("没找到能站的窗口。\n"
                                  "最大化的窗口顶边在屏幕外，站不住；窗口小于 320×160 也会被跳过。\n"
                                  "把目标窗口还原成小窗口、露在最前面，再点一次「跳上窗口」。")
            return False
        hwnd, (l, t, r, b) = info
        if hwnd in self._own_hwnds():
            self._perch_reason = "找到的是它自己的窗口，换个窗口试试。"
            return False
        # 站到窗口顶边的中段，但尽量别离现在站的地方太远
        w, h = self._win_size()
        tx = max(l + 12, min(self.x, r - w - 12))
        self.perch = {"hwnd": hwnd, "rect": (l, t, r, b),
                      "until": time.time() + random.uniform(25, 55)}
        self._hop = {"t0": time.perf_counter(), "dur": 0.5,
                     "x0": self.x, "x1": tx,
                     "y0": self.y, "y1": t - h}
        self.dir = 1 if tx >= self.x else -1
        self.set_mode("jump")
        self.battle.stop()
        return True

    def menu_perch(self):
        """菜单入口：站不上去要说清原因，不然看着就是「没反应」。"""
        if not self.perch_on_window():
            messagebox.showinfo("跳上窗口", self._perch_reason or "没找到能站的窗口。")

    def _hop_down(self):
        self.perch = None
        self._hop = None
        if self.mode not in ("drag", "fall"):
            self.vy = 0.0
            self.set_mode("fall")

    def _tick_hop(self, t):
        hop = self._hop
        p = min(1.0, (t - hop["t0"]) / hop["dur"])
        e = 1.0 - (1.0 - p) ** 3           # 起跳快、落地稳
        self.x = hop["x0"] + (hop["x1"] - hop["x0"]) * e
        self.y = hop["y0"] + (hop["y1"] - hop["y0"]) * e
        self._place()
        if p >= 1.0:
            self._hop = None
            self.set_mode("idle")

    def _tick_perch(self, t, dt):
        """站在窗口顶边：窗口上下动就跟着动，窗口没了就掉下去。"""
        if self.takeover or self.battle.active:
            self._hop_down()
            return
        # 拖拽 / 跳跃 / 下坠期间不抢位置，让物理自己跑，
        # 落地线由 _stand_y() 兜着，落回来还是这条窗口顶边
        if self.dragging or self.mode in ("jump", "fall", "land", "drag"):
            return
        if time.time() > self.perch["until"]:
            self._hop_down()
            return
        rect = window_rect(self.perch["hwnd"])
        if rect is None:
            self._hop_down()
            return
        l, top, r, b = rect
        w, h = self._win_size()
        if r - l < 120:
            self._hop_down()
            return
        # 窗口横向跑远了就跟着跳下来，别悬在半空
        if self.x + w < l - 40 or self.x > r + 40:
            self._hop_down()
            return
        target_y = float(top - h)
        self.y += (target_y - self.y) * min(1.0, dt * 14)
        self._place()
        self.perch["rect"] = rect

    def summon_slime(self):
        if self.battle.active:
            return
        if self.battle.start():
            self.next_battle = time.time() + random.uniform(*BATTLE_GAP)

    def _toggle_battle(self):
        self.battle_on = bool(self.battle_var.get())

    # ---------------- 跳跃 ----------------
    def jump(self):
        """原地蹦一下。"""
        if self.mode in ("drag", "fall", "jump"):
            return
        self._start_jump()

    def _start_jump(self):
        self.jz = 0.0
        self.jv = 1150.0 * self.ui * math.sqrt(max(0.05, self.zoom))
        self.set_mode("jump")

    # ---------------- 接管操控 ----------------
    def _toggle_takeover(self):
        want = bool(self.takeover_var.get())
        if want == self.takeover:
            return
        self.takeover = want
        self.keys.clear()
        self._click = None
        self._jump_queued = False
        if want:
            if not self.hook.install():
                self.takeover = False
                self.takeover_var.set(False)
                messagebox.showwarning(
                    "接管失败", "没能装上键盘 / 鼠标钩子，接管操控没打开。")
                return
            self.next_wander = time.time() + 86400
        else:
            self.hook.uninstall()
            self.next_wander = time.time() + random.uniform(6, 14)
        self.jz = 0.0
        self.jv = 0.0
        self.y = self._ground_y()
        self._place()
        self.set_mode("idle")

    def _on_key(self, msg, vk):
        """钩子回调：只管记状态，判断和位移一律交给主循环。"""
        if not self.takeover:
            return
        if vk not in (input_hook.VK_A, input_hook.VK_D, input_hook.VK_LEFT,
                      input_hook.VK_RIGHT, input_hook.VK_SPACE):
            return
        if msg in (input_hook.WM_KEYDOWN, input_hook.WM_SYSKEYDOWN):
            if vk == input_hook.VK_SPACE and vk not in self.keys:
                self._jump_queued = True
            self.keys.add(vk)
        else:
            self.keys.discard(vk)

    def _on_click(self, x, y):
        if self.takeover:
            self._click = (x, y)

    def _fire_at(self, tx, ty):
        """朝鼠标射一箭：方向取「手部 → 鼠标」的初始朝向。"""
        now = self.now()
        if now < self.next_shot:          # 攻速限速，别一秒钟泼出去一片
            return
        self.next_shot = now + 0.42
        w = self._win_size()[0]
        self.dir = 1 if tx > self.x + w / 2 else -1
        self.attack_until = now + 0.34
        hx, hy = self.hand_pos()
        self.battle.shoot_at(hx, hy, tx, ty)

    def _tick_takeover(self, t, dt, ground_y):
        w, h = self._win_size()
        vl, vt, vr, vb = virtual_screen()
        keys = self.keys

        if self._jump_queued:
            self._jump_queued = False
            if self.jz <= 0.5 and self.mode != "drag":
                self.jv = 1150.0 * self.ui * math.sqrt(max(0.05, self.zoom))

        ax = (1 if (input_hook.VK_D in keys or input_hook.VK_RIGHT in keys) else 0) \
             - (1 if (input_hook.VK_A in keys or input_hook.VK_LEFT in keys) else 0)
        if ax:
            self.dir = ax
            self.x += ax * 250.0 * self.zoom * dt

        # 竖直：v -= g·dt；落回地面时压一下
        if self.jz > 0.0 or self.jv != 0.0:
            self.jv -= 1900.0 * self.ui * dt
            self.jz += self.jv * dt
            if self.jz <= 0.0:
                self.jz = 0.0
                self.jv = 0.0
                self.set_mode("land", 0.18)

        if self._click is not None:
            cx, cy = self._click
            self._click = None
            self._fire_at(cx, cy)

        if t < self.attack_until:
            want = "attack"
        elif self.jz > 0.5:
            want = "jump"
        elif self.mode == "land" and t - self.mode_t0 < 0.18:
            want = "land"
        elif ax:
            want = "walk"
        else:
            want = "idle"

        if want != self.mode:
            if want == "attack":
                self.set_mode("attack", 0.34)
            elif want == "land":
                self.set_mode("land", 0.18)
            else:
                self.set_mode(want)

        # 跳跃要能顶出屏幕上方，所以这里不走 _place 的 y 夹取
        self.x = max(vl - w * 0.25, min(self.x, vr - w * 0.75))
        self.y = ground_y - self.jz
        self.root.geometry(f"{w}x{h}+{int(self.x)}+{int(self.y)}")

    def pet_head(self):
        if self.mode == "drag":
            return
        self.mood = min(100.0, self.mood + 4)
        self.intimacy += 1
        self.set_mode("pet", 1.1)

    def switch_form(self, key: str, announce: bool = True):
        """换个配色：向导 / 霜色向导 / 赤岩向导。"""
        if key == self.form or key not in pet_art.FORMS:
            return
        self.form = key
        self.form_var.set(key)
        self.clips.clear()
        self.sprite_item and self.canvas.delete(self.sprite_item)
        self.sprite_item = None
        self.state["form"] = key
        # 换色特效：一圈光点 + 短暂抖动
        self.set_mode("transform", 0.75)
        self.spawn_sparks(10)
        self._prebake()

    def feed(self):
        if self.mode == "eat":
            return
        self.set_mode("eat", 1.5)
        self.hunger = min(100.0, self.hunger + 26)
        self.mood = min(100.0, self.mood + 8)
        self.intimacy += 1
        # 投喂原版苹果（assets/source/apple.png，24x26）：苹果先从手掌里出现，
        # 跟着抬起来的手一路送到嘴边，到张嘴那一帧（EAT_BITE）消失。
        apple = pet_art.apple_image(int(52 * self.zoom))
        self._food_photo = ImageTk.PhotoImage(self._to_photo(apple))
        if self.food_item:
            self.canvas.delete(self.food_item)
        self.food_item = self.canvas.create_image(
            0, 0, image=self._food_photo, anchor="center")
        self._sync_food(time.perf_counter())

    def _sync_food(self, t):
        """苹果蹲在拳头上，跟着抬手的帧一路升到嘴边，张嘴那一下（EAT_BITE）吃掉。"""
        if not self.food_item or not getattr(self, "_food_photo", None):
            return
        seq, fps, loop, _ = self.CLIPS["eat"]
        idx = min(len(seq) - 1, int((t - self.mode_t0) * fps))
        if idx >= self.EAT_BITE:
            self.canvas.delete(self.food_item)
            self.food_item = None
            return
        mx, my = pet_art.mouth_point()
        hx, hy = pet_art.hand_tip(seq[idx])
        # 立绘朝左（dir<=0）手和嘴都在左边，镜像时整份翻过来
        sign = -1.0
        if self.dir > 0:
            mx, hx = 1.0 - mx, 1.0 - hx
            sign = 1.0
        aw, ah = self._food_photo.width(), self._food_photo.height()
        w, _h = self._win_size()
        # 贴在拳头上：往手的外侧让半个苹果，纵向坐在拳面之上，手露在苹果底下
        ax = hx * w + sign * aw * 0.18
        ay = hy * w - ah * 0.42 + HEADROOM * self.zoom
        # 最后一帧往嘴边再靠一点，交代「送到嘴前了」
        if idx == self.EAT_BITE - 1:
            ax = mx * w + sign * aw * 0.46
            ay = my * w + 0.02 * w + HEADROOM * self.zoom
        self.canvas.coords(self.food_item, ax, ay)

    def wander(self, run=False):
        if self.mode in ("drag", "fall", "eat", "curl", "roll", "turn", "attack"):
            return
        if self.battle.active:
            return
        vl, vt, vr, vb = virtual_screen()
        w = self._win_size()[0]
        lo, hi = vl + 10, vr - w - 10
        if hi <= lo:
            return
        self.target_x = random.uniform(lo, hi)
        new_dir = 1 if self.target_x > self.x else -1
        mode = "run" if run else "walk"
        # 目的地多半在身后，先转个身再走，看着自然些
        if new_dir != self.dir and random.random() < 0.55:
            # 转身期间保持旧朝向，跳完落地那一刻才翻面
            self._pending_dir = new_dir
            self._after_turn = mode
            self.set_mode("turn", 0.62)
        else:
            self.dir = new_dir
            self.set_mode(mode)
        self.next_wander = time.time() + random.uniform(20, 40)

    def dash(self):
        self.wander(run=True)

    def curl_up(self):
        if self.mode in ("drag", "fall"):
            return
        self.set_mode("curl", random.uniform(3.5, 6.5))

    def roll(self):
        if self.mode in ("drag", "fall"):
            return
        self.set_mode("roll", 1.35)
        self.mood = min(100.0, self.mood + 2)

    def sleep(self, announce=True):
        self.set_mode("sleep")

    def show_status(self):
        messagebox.showinfo(
            "状态",
            f"饱食 {int(self.hunger)} · 心情 {int(self.mood)} · 亲密 {self.intimacy}\n"
            f"铜币 {self.coins} 枚")

    def about(self):
        messagebox.showinfo(
            f"关于{APP_NAME}",
            f"{APP_NAME} v1.2\n\n"
            "《泰拉瑞亚》向导像素桌宠，三种配色：向导 / 霜色向导 / 赤岩向导。\n"
            "右键点它有菜单；左键单击摸头，按住可以把它拎起来，松手会往下掉。\n"
            "菜单里勾「接管」后：A/D 左右跑、空格跳、左键朝鼠标射箭。\n"
            "大小有 6 档：芝麻 / 袖珍 / 迷你 / 小 / 中 / 大。\n"
            "偶尔会有史莱姆从屏幕边上跳过来找它打架，它会抬手射箭还击；\n"
            "打赢了掉铜币，它会自己走过去捡。\n"
            "它还会跳到你正在用的窗口顶边站着，窗口动了也跟着晃。\n\n"
            f"配置文件：{CONFIG_PATH}",
        )

    # ------------------------------------------------------------------ #
    # 变换
    # ------------------------------------------------------------------ #
    def _place(self):
        w, h = self._win_size()
        vl, vt, vr, vb = virtual_screen()
        self.x = max(vl - w * 0.35, min(self.x, vr - w * 0.65))
        # 站在窗口顶边时窗口可能靠近屏幕顶端，这时候允许整块向上探出去，
        # 只保住角色本体不被裁掉（HEADROOM 那块空白是可以出屏的）
        low = vt - h * 0.2
        if self.perch is not None or self._hop is not None:
            low = vt - HEADROOM * self.zoom
        self.y = max(low, min(self.y, self.ground - 8))
        self.root.geometry(f"{w}x{h}+{int(self.x)}+{int(self.y)}")

    def set_scale(self, name):
        old_w, old_h = self._win_size()
        self.scale_name = name
        self.zoom = SIZES.get(name, 1.0) * self.ui
        self.clips.clear()
        self.battle.stop()
        if self.sprite_item is not None:
            self.canvas.delete(self.sprite_item)
            self.sprite_item = None
        w, h = self._win_size()
        self.canvas.config(width=w, height=h)
        # 以脚底和水平中心为基准缩放，别让人在半空中漂着
        self.x += (old_w - w) / 2
        self.y = self.y + old_h - h
        self.y = min(self.y, self.ground - h)
        self._place()
        self.state["scale_name"] = name
        self._prebake()

    def _toggle_follow(self):
        self.follow = bool(self.follow_var.get())

    def _toggle_topmost(self):
        val = bool(self.topmost_var.get())
        self.root.attributes("-topmost", val)
        self.state["topmost"] = val

    def _toggle_autostart(self):
        try:
            if self.autostart_var.get():
                exe = sys.executable
                if exe.lower().endswith("python.exe"):
                    candid = exe[:-10] + "pythonw.exe"
                    if os.path.exists(candid):
                        exe = candid
                script = os.path.abspath(__file__)
                vbs = (
                    'Set s = CreateObject("WScript.Shell")\r\n'
                    f's.CurrentDirectory = "{os.path.dirname(script)}"\r\n'
                    f's.Run """{exe}"" ""{script}""", 0, False\r\n'
                )
                # 用 UTF-16 写，避免路径里带中文时 cscript 解析出错
                with open(AUTOSTART_VBS, "w", encoding="utf-16") as f:
                    f.write(vbs)
            else:
                if os.path.exists(AUTOSTART_VBS):
                    os.remove(AUTOSTART_VBS)
        except Exception as exc:
            self.autostart_var.set(os.path.exists(AUTOSTART_VBS))
            messagebox.showwarning("设置失败", f"无法修改开机自启：{exc}")

    # ------------------------------------------------------------------ #
    # 渲染
    # ------------------------------------------------------------------ #
    def _to_photo(self, img: Image.Image) -> Image.Image:
        base = Image.new("RGBA", img.size, KEY_RGB + (255,))
        base.alpha_composite(img)
        return base.convert("RGB")

    # ------------------------------------------------------------------ #
    # 动画：每个状态预烘焙一组帧，循环播放（稳态零渲染开销）
    # ------------------------------------------------------------------ #
    # ------------------------------------------------------------------ #
    # 动画：直接播放游戏原版精灵帧；少数动作在原帧上叠几何变换
    # ------------------------------------------------------------------ #
    @staticmethod
    def _pose_none(i, n):
        return {}

    @staticmethod
    def _pose_sleep(i, n):
        ph = 2 * math.pi * i / n
        return dict(squash=0.86 + 0.015 * math.sin(ph))

    @staticmethod
    def _pose_curl(i, n):
        ph = 2 * math.pi * i / n
        return dict(curl=1.0, squash=0.88 + 0.035 * math.sin(2 * ph))

    @staticmethod
    def _pose_roll(i, n):
        return dict(roll=360.0 * i / n)

    @staticmethod
    def _pose_turn(i, n):
        k = i / max(1, n - 1)
        jump = math.sin(math.pi * k)
        return dict(squash=1.0 + 0.05 * jump, legs=3.2 * jump)

    @staticmethod
    def _pose_jump(i, n):
        # 腾空时人拉长一点，落地压缩交给 land
        return dict(squash=1.07, legs=0.0)

    @staticmethod
    def _pose_drag(i, n):
        ph = 2 * math.pi * i / n
        return dict(hold=True, legs=0.7 * abs(math.sin(ph)))

    @staticmethod
    def _pose_fall(i, n):
        return dict(squash=1.05)

    @staticmethod
    def _pose_land(i, n):
        k = i / max(1, n - 1)
        return dict(squash=0.84 + 0.16 * k)

    @staticmethod
    def _pose_transform(i, n):
        return dict(squash=1 + 0.13 * math.sin(math.pi * i / max(1, n - 1)))

    # mode: (帧序列, fps, 是否循环, pose 函数)
    # 帧号对应原版精灵表：0-1 站立 / 2-13 行走 / 14-19 挥手 / 20-25 伸手
    # 待机只用帧 0：帧 1 是迈步姿势，混进待机会每 1.6 秒闪一下腿，像原地抽搐
    EAT_BITE = 3          # eat 序列到这一步（张嘴帧 19）咬下去，苹果该消失了
    CLIPS = {
        "idle":  ([0], 1.0, True, _pose_none),
        "walk":  (list(range(2, 14)), 12.0, True, _pose_none),
        "run":   (list(range(2, 14)), 20.0, True, _pose_none),
        "turn":  ([0] * 8, 13.0, False, _pose_turn),
        "jump":  ([0], 8.0, True, _pose_jump),
        "curl":  ([0, 1] * 4, 3.0, True, _pose_curl),
        "roll":  ([0] * 12, 18.0, True, _pose_roll),
        "sleep": ([0], 1.5, True, _pose_sleep),
        "drag":  ([0, 1] * 4, 8.0, True, _pose_drag),
        "fall":  ([0], 8.0, True, _pose_fall),
        "pet":   ([14, 15, 16, 17, 18, 19], 9.0, False, _pose_none),
        # 吃：手从腰侧(24)抬到胸口(23)再到脸侧(22)，苹果跟着手一路上来，
        # 最后张嘴咬(19)，再用 19/0 交替表示咀嚼、停在闭嘴
        "eat":   ([24, 23, 22, 19, 0, 19, 0, 19, 0, 0], 9.0, False, _pose_none),
        "attack": ([17, 14, 15, 16], 7.7, False, _pose_none),
        "land":  ([0] * 6, 20.0, False, _pose_land),
        "transform": ([0] * 8, 16.0, False, _pose_transform),
    }

    IDLE_POSE = dict(squash=1.0, lean=0.0, legs=0.0)
    HOVER_POSE = dict(squash=1.02, lean=0.0, legs=0.0)

    def _bake(self, frame_index, pose):
        size = int(PET_BASE * self.zoom)
        return ImageTk.PhotoImage(
            self._to_photo(pet_art.render(form=self.form, frame_index=frame_index,
                                          size=size, **pose)))

    def _clip(self, mode):
        right = self.dir > 0          # 原版精灵朝左，向右走时镜像
        key = ("clip", mode, self.form, round(self.zoom, 3), right)
        got = self.clips.get(key)
        if got is None:
            seq, fps, loop, poser = self.CLIPS[mode]
            frames = []
            for i, idx in enumerate(seq):
                pose = dict(flip=right)
                pose.update(poser(i, len(seq)))
                if mode == "attack":
                    pose["bow"] = True     # 抬手射箭时手上要有弓
                frames.append(self._bake(idx, pose))
            got = (frames, fps, loop)
            self.clips[key] = got
        return got

    def _single(self, name, pose):
        key = (name, self.form, round(self.zoom, 3), self.dir > 0)
        img = self.clips.get(key)
        if img is None:
            img = self._bake(0, dict(pose, flip=self.dir > 0))
            self.clips[key] = img
        return img

    def _frame_for(self, t):
        """当前应显示的帧。"""
        m = self.mode
        if m not in self.CLIPS:
            m = "idle"
        # 悬停要持续一小会儿才算，否则窗口自己移动时鼠标在边缘反复进出，
        # 帧会在 hover 和 idle 之间来回跳，看着像抽搐
        if (self.hover and m == "idle" and not self.dragging
                and time.time() - self.hover_since > 0.15):
            return self._single("hover", self.HOVER_POSE)
        frames, fps, loop = self._clip(m)
        idx = int((t - self.mode_t0) * fps)
        idx = idx % len(frames) if loop else min(idx, len(frames) - 1)
        return frames[idx]

    # ------------------------------------------------------------------ #
    # 粒子
    # ------------------------------------------------------------------ #
    def spawn_sparks(self, n=10):
        """换配色时从脚下升起的光点。"""
        colors = [(255, 226, 140, 255), (255, 176, 58, 255), (255, 255, 255, 255)]
        w, h = self._win_size()
        for i in range(n):
            size = int(random.uniform(10, 22) * self.zoom)
            img = pet_art.render_spark(size, random.choice(colors))
            photo = ImageTk.PhotoImage(self._to_photo(img))
            ang = random.uniform(0, math.tau)
            r = random.uniform(w * 0.05, w * 0.3)
            x = w * 0.5 + math.cos(ang) * r
            y = h * 0.78 + math.sin(ang) * r * 0.5
            item = self.canvas.create_image(x, y, image=photo, anchor="center")
            self.particles.append({
                "item": item, "photo": photo, "x": x, "y": y,
                "vx": math.cos(ang) * 0.8 * self.zoom,
                "vy": -random.uniform(1.4, 2.6) * self.zoom,
                "life": random.uniform(0.8, 1.1),
            })

    def spawn_zzz(self):
        size = int(14 * self.zoom)
        w, h = self._win_size()
        x = w * 0.68 + random.uniform(-4, 4)
        y = h * 0.42
        item = self.canvas.create_text(x, y, text="Z", fill="#7a5236",
                                       font=("Segoe UI", max(8, int(size * 0.9)), "bold"))
        self.particles.append({"item": item, "photo": None, "x": x, "y": y,
                               "vx": 0.35 * self.zoom, "vy": -0.9 * self.zoom, "life": 1.0})

    def _step_particles(self, dt):
        alive = []
        k = dt * 25.0          # 旧速度是按 40ms 一帧写的
        for p in self.particles:
            p["life"] -= dt * 0.55
            if p["life"] <= 0:
                self.canvas.delete(p["item"])
                continue
            p["x"] += p["vx"] * k
            p["y"] += p["vy"] * k
            p["vy"] += 0.30 * self.zoom * k
            self.canvas.coords(p["item"], p["x"], p["y"])
            alive.append(p)
        self.particles = alive

    # ------------------------------------------------------------------ #
    # 主循环
    # ------------------------------------------------------------------ #
    def tick(self):
        try:
            self._tick()
        except tk.TclError:
            return
        self.root.after(24, self.tick)

    def _prebake(self, modes=None):
        """空闲时把其余动画帧烘焙好，避免切换状态时卡一下。"""
        modes = list(modes if modes is not None else
                     [m for m in self.CLIPS if ("clip", m, round(self.zoom, 3)) not in self.clips])
        if not modes:
            return
        self._clip(modes[0])
        self.root.after(120, lambda: self._prebake(modes[1:]))

    def _tick(self):
        t = time.perf_counter()
        dt = min(0.1, t - getattr(self, "_last_t", t))
        self._last_t = t
        w, h = self._win_size()
        ground_y = self._stand_y()

        # ---- 眨眼 ----
        if time.time() > self.next_blink:
            self.blink_until = t + 0.13
            self.next_blink = time.time() + random.uniform(2.2, 6.5)

        # ---- 状态机 ----
        m = self.mode
        fighting = self.battle.active
        if self._hop is not None:
            self._tick_hop(t)
        elif self.takeover:
            self._tick_takeover(t, dt, ground_y)
        elif m == "idle":
            # 地上有东西就先捡东西，捡完了才轮到自己瞎逛
            if (self.loot and not self.dragging and not fighting and not self.perch
                    and not self.follow and not self.takeover):
                self._go_loot()
            # 隔一阵子跳到前台窗口的标题栏上站一会儿
            elif (time.time() > self.next_perch and not self.dragging and not fighting
                    and not self.perch and not self.follow and not self.takeover):
                self.next_perch = time.time() + random.uniform(70, 160)
                if random.random() < 0.6:
                    self.perch_on_window()
            # 跟随鼠标 / 接管时不自己乱逛：否则漫游会偷偷改 target_x、还会插一段转身，
            # 和「去鼠标那儿」抢同一个目标，人就会停在原地一直迈步。
            elif (time.time() > self.next_wander and not self.dragging and not fighting
                    and not self.perch and not self.follow and not self.takeover):
                if random.random() < 0.55:
                    self.wander()
                else:
                    self.next_wander = time.time() + random.uniform(10, 22)
        elif m in ("walk", "run"):
            boost = 1.9 if m == "run" else 1.0
            if self._fleeing:
                boost *= 1.8
            speed = self._speed() * boost * (1.6 if t - self.mode_t0 < 0.2 else 1.0)
            dx = self.target_x - self.x
            if abs(dx) < 3:
                self._fleeing = False
                self.loot_target = None
                self.set_mode("idle")
                self.next_wander = time.time() + random.uniform(6, 16)
            else:
                self.dir = 1 if dx > 0 else -1
                step = self.dir * speed * dt
                if abs(step) > abs(dx):
                    step = dx
                prev_x = self.x
                self.x += step
                self.y += (ground_y - self.y) * min(1.0, dt * 12)
                self._place()
                # 兜底：顶到屏幕边或被夹住，一步都挪不动时别再原地踏步
                if abs(self.x - prev_x) < 0.02 and (t - self.mode_t0) > 0.5:
                    self._fleeing = False
                    self.set_mode("idle")
                    self.next_wander = time.time() + random.uniform(6, 16)
        elif m == "turn":
            if t - self.mode_t0 > 0.62:
                pending = getattr(self, "_pending_dir", None)
                if pending is not None:
                    self.dir = pending
                    self._pending_dir = None
                nxt = getattr(self, "_after_turn", None)
                self._after_turn = None
                self.set_mode(nxt or "idle")
        elif m == "drag":
            if not self.dragging and self.mode_until and t > self.mode_until:
                self.set_mode("fall")
        elif m == "fall":
            self.vy += 1.15 * self.ui
            self.y += self.vy
            if self.y >= ground_y:
                self.y = ground_y
                self.vy = 0
                self.set_mode("land", 0.26)
            self._place()
        elif m == "jump":
            self.jv -= 1900.0 * self.ui * dt
            self.jz += self.jv * dt
            if self.jz <= 0.0:
                self.jz = 0.0
                self.jv = 0.0
                self.y = ground_y
                self.set_mode("land", 0.2)
            else:
                self.y = ground_y - self.jz
            self._place()
        elif m == "land":
            if t - self.mode_t0 > 0.26:
                self.set_mode("idle")
                self.next_wander = time.time() + random.uniform(5, 12)
        elif m in ("sleep", "eat", "pet", "transform", "roll", "curl", "attack"):
            if self.mode_until and t > self.mode_until:
                self.set_mode("idle")
            elif m == "sleep" and random.random() < 0.06:
                self.spawn_zzz()
            elif m == "eat":
                self._sync_food(t)
                if self.food_item and t - self.mode_t0 > 1.5:
                    self.canvas.delete(self.food_item)
                    self.food_item = None

        # ---- 站在窗口上：跟窗口走（跳 / 掉 / 拖期间它自己让开） ----
        if self.perch is not None and self._hop is None:
            self._tick_perch(t, dt)

        # ---- 随机事件：史莱姆上门 ----
        if (self.battle_on and not self.battle.active and not self.dragging
                and not self.takeover and not self.perch and not self._hop
                and self.mode in ("idle", "walk", "sleep")
                and time.time() > self.next_battle):
            if self.battle.start():
                self.next_battle = time.time() + random.uniform(*BATTLE_GAP)

        # ---- 跟随鼠标 ----
        # 三个坑都在这里：
        # 1) 不能每帧都 set_mode，一重置动画就永远停第一帧；
        # 2) 判断距离必须用「夹取之后」的目标 —— 鼠标贴屏幕边时原始目标够不着，
        #    gap 永远大于阈值，就会在 walk / idle 之间每帧来回切，看着就是原地抽；
        # 3) 走 / 跑切换要留迟滞，否则在阈值附近会一帧走一帧跑，腿抽筋。
        if (self.follow and not self.takeover and not self.dragging and not self.perch
                and not self.battle.active and self.mode in ("idle", "walk", "run")):
            cx, cy = cursor_pos()
            vl, vt, vr, vb = virtual_screen()
            tx = max(0, min(cx - w / 2, vr - w))
            gap = abs(tx - self.x)
            # 起步门槛 / 停步门槛 / 走跑切换门槛，三档都乘 ui
            if gap < 10 * self.ui:
                if self.mode != "idle":
                    self.set_mode("idle")
            elif gap > 60 * self.ui:
                if gap > FOLLOW_RUN_GAP * self.ui:
                    want = "run"
                elif gap < FOLLOW_WALK_GAP * self.ui:
                    want = "walk"
                else:
                    # 迟滞带：维持当前步态，别在阈值上反复切
                    want = self.mode if self.mode in ("walk", "run") else "walk"
                if self.mode != want:
                    self.set_mode(want)
                self.target_x = tx
                self.dir = 1 if tx - self.x > 0 else -1

        # ---- 掉落物：浮动、超时清理、顺手捡 ----
        self._tick_loot(t)
        if self.loot and not self.dragging and self.mode in ("idle", "walk", "run", "land"):
            self._check_pickup()

        # ---- 数值衰减 ----
        if time.time() - self.last_decay > 20:
            self.last_decay = time.time()
            self.hunger = max(0.0, self.hunger - 0.6)
            target_mood = 45 + self.hunger * 0.4
            self.mood += (target_mood - self.mood) * 0.06

        # ---- 绘制 ----
        photo = self._frame_for(t)
        if self.sprite_item is None:
            self.sprite_item = self.canvas.create_image(w / 2, h, image=photo, anchor="s")
            # 立绘是后建的就会盖住先建的苹果，必须把苹果重新提到最上层
            if self.food_item:
                self.canvas.tag_raise(self.food_item)
        if photo is not self.sprite_photo:
            self.canvas.itemconfig(self.sprite_item, image=photo)
            self.canvas.coords(self.sprite_item, w / 2, h)
            self.sprite_photo = photo
            if self.food_item:
                self.canvas.tag_raise(self.food_item)

        if self.particles:
            self._step_particles(dt)

        # ---- 定期存档 ----
        if time.time() - self.last_save > 60:
            self.save()

    # ------------------------------------------------------------------ #
    def save(self):
        self.last_save = time.time()
        data = {
            "x": int(self.x), "y": int(self.y),
            "scale_name": self.scale_name,
            "form": self.form,
            "follow": self.follow,
            "topmost": bool(self.root.attributes("-topmost")),
            "hunger": round(self.hunger, 1),
            "mood": round(self.mood, 1),
            "intimacy": self.intimacy,
            "battle_on": bool(self.battle_on),
            "coins": int(self.coins),
        }
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def quit(self):
        try:
            self.battle.stop()
        except Exception:
            pass
        try:
            self.hook.uninstall()
        except Exception:
            pass
        self.save()
        try:
            self.root.destroy()
        except Exception:
            pass


def load_state():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def main():
    enable_dpi_awareness()
    if not single_instance():
        return
    state = load_state()
    pet = DeskPet(state)
    pet.root.mainloop()


if __name__ == "__main__":
    main()
