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

import deskpet.config as og
import deskpet.input_hook as input_hook
import deskpet.art as pet_art
from deskpet import scenes
from deskpet.scenes import nymph, slime as battle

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

# 随机场景的间隔不在这里了：看 `deskpet/scenes/__init__.py` 的 RULES
# （每场戏带自己的 first / gap，加场景只改那张表）

# 跟随鼠标时的步态门限（屏幕像素）：太远就跑，够近了走回去，中间留迟滞
FOLLOW_RUN_GAP = 300.0
FOLLOW_WALK_GAP = 200.0

# 拖到窗口顶边松手时，脚底离顶边多近算「落在上面了」（屏幕像素，会乘 ui）
ATTACH_TOL = 64.0

# 自动跳窗口（自己随机跑别人标题栏上站着）：关掉，只在菜单里手动触发
AUTO_PERCH = False

# 掉落的加速度（px/s²，会乘 ui）。以前按「每帧加固定像素」写，掉下来一闪就到底；
# 现在按时间积分，并且限一个终端速度，不然从屏幕顶上掉下来会越掉越快、后半段糊成一条线
FALL_GRAVITY = 1500.0
FALL_MAX_VY = 750.0

# 掉落物：最多留几件、多久没人捡就消失
LOOT_MAX = 6
LOOT_LIFE = 120.0

# 走到多近才开始吸：按「身位」算，0.55 个身位差不多是手能够到的距离。
# 以前是固定 150*ui（芝麻档约 187px = 2.4 个身位），人物还隔着老远东西就飞起来了，
# 看着像「人没走到、东西自己先飘过来」，飞行动画和走路动作对不上。
PICKUP_REACH = 0.55
# 东西掉在地上先搁这么久再伸手，别一落地就扑
PICKUP_ARM = 0.12
# 第一段「吸」的时长：东西从地上飞到**手边**（人还没抬手）。
# 这段不能省 —— 掉落物在战斗层地面上，跟手差好几百像素，
# 要是抬手的同时东西还在半路，就会出现「空手举到嘴边」的样子。
PICKUP_FLY = 0.22
# 捡东西的动作：腰侧(24) 伸手 → 抬(23) → 抓(22)，就这三帧。
# 后面的 19/0 是「把手放下」，手位会突然横移 15px（身前 → 身侧），
# 东西跟着手走会一格一格地瞬移，所以不收进动作里 —— 抓到手就定格，
# 最后一起回 idle，看着是「拿起来收进兜了」。
PICKUP_CLIP = (24, 23, 22)
PICKUP_FPS = 9.0
# 第几帧算「手到位、东西进手」。吸附的飞行时长**由它推出来**，
# 这样「东西到手」和「手抬到那一格」永远是同一帧 —— 不再各算各的时间。
PICKUP_GRAB = 2
# 到手之后手举着东西定格多久，然后才消失回 idle
PICKUP_TAKE = 0.10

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
        self.in_flight = False      # 正被吸向手里：位置交给 _tick_pickups，别在 _tick_loot 里抖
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
        # 拿到手里的那件（拾取动作第二阶段）：画在**主画布**上，不靠掉落物那个小窗口
        self._hand_item = None
        self._hand_photo = None
        self._click_job = None
        self._fleeing = False

        # 掉落物：史莱姆死后掉在地上的铜币 / 凝胶，向导会自己走过去捡
        self.loot = []
        self.loot_target = None
        self.next_loot_at = 0.0
        self._loot_tick = 0.0
        self._flying = []           # 正在被吸向手里的掉落物（吸附飞行）
        # 掉落物种类 → 到手之后的结算。加新掉落物：这里加一行 + pet_art.loot_image 加图标，
        # 吸附动画是共用的，不用动
        self._loot_take = {
            "coin": self._take_coin,
            "coin_silver": self._take_silver,
            "coin_gold": self._take_gold,
        }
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
        self._down_queued = False    # 接管时按 S：从平台上下去
        self._ignore_land = None     # (hwnd, 顶边, 截止时间)：刚按 S 下来的那块平台
        self._click = None
        self.hook = input_hook.InputHook(self._on_key, self._on_click)

        # ---- 随机场景（剧本）----
        # 用哪个场景、多久来一次，全在 scenes.RULES 那张表里。这里只负责建实例，
        # 并按表上的 first 时间窗给出「第一次什么时候来」
        self.battle = battle.BattleScene(self)
        self.event = nymph.NymphEvent(self)
        self.next_scene = {}
        for _rule in scenes.RULES:
            if not hasattr(self, _rule.enabled):
                setattr(self, _rule.enabled, bool(state.get(_rule.enabled, True)))
            self.next_scene[_rule.key] = time.time() + random.uniform(*_rule.first)

        # 数值
        self.hunger = float(state.get("hunger", 80))
        self.mood = float(state.get("mood", 82))
        self.intimacy = float(state.get("intimacy", 0))
        # 打赢了要挥手，但地上还有战利品时先记账、捡完再挥
        self._cheer_pending = False
        self._cheer_since = 0.0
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

    def stand_feet(self):
        """脚底那条线的屏幕 y：站在平台上就是平台顶边，否则是地面。

        怪、箭、粒子以前全按 `pet.ground`（工作区地面）算，所以人站到窗口
        或任务栏上以后，怪的落点、瞄准线还死死盯在屏幕底部。
        """
        return self._stand_y() + self._win_size()[1]

    def _try_land_platform(self, prev_feet, feet):
        """这一帧下落有没有跨过某条能站的顶边（窗口标题栏 / 任务栏）。

        以前只有「当前 perch」和「地面」两条落脚线：从任务栏往上一跳，
        会直接穿过下面的窗口掉回桌面 —— 明明那块标题栏是可以站的。
        跨过就踩上去，返回 True。
        """
        cx = self.x + self._win_size()[0] / 2.0
        # 刚从这块平台上按 S 下来：脚正好贴着它的顶边，不排除掉的话
        # 下一帧就会被判成「又踩住了」，人原地不动、只在原地冒灰
        skip = None
        ig = self._ignore_land
        if ig is not None:
            if time.time() > ig[2]:
                self._ignore_land = None
            elif prev_feet <= ig[1] + 2.0:
                skip = ig[0]
            else:
                self._ignore_land = None
        best = None
        for hwnd, (l, tt, r, b) in self._perch_candidates():
            if self.perch and hwnd == self.perch["hwnd"]:
                continue
            if hwnd == skip:
                continue
            if not (l <= cx <= r):
                continue
            if prev_feet - 1.0 <= tt <= feet:
                if best is None or tt < best[1]:
                    best = (hwnd, tt, (l, tt, r, b))
        if best is None:
            return False
        hwnd, tt, rect = best
        h = self._win_size()[1]
        self._ignore_land = None            # 踩到别处了，刚离开的那块不用再记
        self.perch = {"hwnd": hwnd, "rect": rect,
                      "until": time.time() + random.uniform(25, 55)}
        self.y = float(tt - h)
        self.vy = 0.0
        self.jz = 0.0
        self.jv = 0.0
        self._place()
        self.spawn_dust(3)
        return True

    # ------------------------------------------------------------------ #
    # 菜单与事件
    # ------------------------------------------------------------------ #
    # ---- 兼容旧属性：老代码 / 测试按名字读「下一次什么时候」----
    # 真正的存储是 next_scene 这张表（按 scenes.RULES 的 key 索引）
    @property
    def next_battle(self):
        return self.next_scene.get("battle", 0.0)

    @next_battle.setter
    def next_battle(self, value):
        self.next_scene["battle"] = value

    @property
    def next_event(self):
        return self.next_scene.get("event", 0.0)

    @next_event.setter
    def next_event(self, value):
        self.next_scene["event"] = value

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
        evt_menu.add_separator()
        evt_menu.add_command(label="叫迷失女孩来", command=self.summon_lost_girl)
        self.event_var = tk.BooleanVar(value=self.event_on)
        evt_menu.add_checkbutton(label="随机刷新迷失女孩", variable=self.event_var,
                                 command=self._toggle_event)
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
        w, h = self._win_size()
        feet = self.y + h
        # 拖着它的时候别把它从窗口上摘下来：只要还落在这个窗口上方，就掉回窗口顶边；
        # 拖远了才当真掉到地面
        if self.perch is not None:
            rect = window_rect(self.perch["hwnd"])
            if not rect or not (rect[0] - 40 <= self.x + w / 2 <= rect[2] + 40) \
                    or not (rect[1] - 420 <= feet <= rect[1] + 80):
                self.perch = None
        # 从桌面直接把它拎到某个窗口顶边上松手：脚底对上了就吸附上去，
        # 不能一路掉回地面（以前只有「本来就在窗口上」才认，等于拖上去永远站不住）
        if self.perch is None:
            self._attach_under_feet(feet)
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

    @property
    def scene(self):
        """当前在打的那一层：宁芙事件优先，否则史莱姆场。

        接管时点左键射箭要射在**正在用**的那一层的画布上，
        以前写死 `self.battle.shoot_at`，宁芙战里射出去的箭画在另一层，打不到她。
        """
        return self.event if self.event.active else self.battle

    def _speed(self):
        """像素/秒。走速取原版城镇 NPC 的上限：1 px/tick = 225*zoom px/s。

        原来按 72*zoom 写，折算下来只有 0.32 px/tick，是原版的三分之一，
        看起来像慢动作。换回原版后同一屏走过去的时间才对得上游戏里的观感。
        """
        return og.v(og.TOWN_VMAX, self.zoom)

    # ---------------- 战斗相关 ---------------- #
    def face_to(self, x):
        """转向某个屏幕 x（只在方向真的变了才改，避免反复重烘帧）。"""
        w = self._win_size()[0]
        want = 1 if x > self.x + w / 2 else -1
        if want != self.dir:
            self.dir = want

    def hand_pos(self):
        """持弓那只手（也就是弓心）在屏幕上的位置。

        直接用渲染时给弓用的那个锚点（pet_art.hand_tip），所以箭一定是从弓心射出去的；
        以前这里另写了一套 0.21 身位的偏移，箭会比弓低一截、偏一手宽。

        坐标要按**立绘正方形边长**算，不能用窗口高度：立绘是 anchor="s" 贴在窗口底边，
        上方还给气泡留了 HEADROOM，窗口比立绘高 100*zoom。之前乘的是窗口高度，
        箭口比弓心高出约 20px（芝麻档），看着就像「从脸上射出去的」。
        """
        w, h = self._win_size()
        ax, ay = pet_art.hand_tip(pet_art.ATTACK_FRAME)
        if self.dir > 0:                 # 原版精灵朝左，朝右时整帧镜像，手也跟着翻
            ax = 1.0 - ax
        top = h - w                      # 立绘顶边在窗口里的 y（立绘宽高相等）
        return self.x + ax * w, self.y + top + ay * w

    def hit_by_mob(self, dx=0.0):
        """被怪撞到，晃一下。近战接触伤害统一走这里，跟是哪只怪无关。"""
        if self.mode in ("drag", "fall"):
            return
        self.set_mode("land", 0.28)
        self.mood = max(0.0, self.mood - 1.2)

    # 老名字留着：外部脚本 / 旧测试可能还在调
    hit_by_slime = hit_by_mob

    def walk_to(self, tx, min_gap: float = 24.0):
        """散步速度走到 tx（窗口左边缘坐标）。走位、凑近迷失女孩都用它。

        min_gap 是「差这么点就不走了」的死区，防止在目标点附近来回抖。
        """
        if self.dragging or self.mode in ("drag", "fall", "eat", "cheer"):
            return False      # 玩家正拎着它：任何 AI 想让它走都不算数
        w = self._win_size()[0]
        vl, vt, vr, vb = virtual_screen()
        tx = max(vl + 8, min(tx, vr - w - 8))
        if abs(tx - self.x) < min_gap:
            return False
        self.target_x = tx
        self.dir = 1 if tx > self.x else -1
        self._fleeing = True
        # 只在「从别的状态切进走路」时重设一次。以前无条件 set_mode，
        # 而 set_mode 会把 mode_t0 拨到现在，动画帧号恒等于 0 —— 每帧调用
        # walk_to 的场合（走向迷失女孩、走位）就成了「腿定住、人平移」。
        if self.mode != "walk":
            self.set_mode("walk")
        return True

    def flee_to(self, tx):
        """被史莱姆逼着挪位置：散步速度走过去（不跑，跑起来太急）。"""
        return self.walk_to(tx)

    def cheer(self):
        """打赢了，挥挥手 —— 但要**排在拾取后面**。

        以前 kill() 一调就立刻 set_mode("pet", 1.1)，而掉落物要到
        die_drop 才生成：结果怪一倒先挥 1.1 秒，钱掉在地上没人捡，
        打完怪的第一眼是「莫名其妙一个动作」。现在只记账，
        等战利品收完（或确认没有掉落）再挥。
        """
        self.mood = min(100.0, self.mood + 6)
        self.intimacy += 1
        self._cheer_pending = True
        self._cheer_since = time.perf_counter()

    def _tick_cheer(self, t):
        """把欠着的那次挥手补上：手上没东西了才挥。"""
        if not self._cheer_pending:
            return
        # 怪倒了但这场还没收场（尸体动画、掉落还没生成）时不能庆祝：
        # 以前只看「地上有没有东西」，从死到掉钱之间那几帧是空的，
        # 0.5 秒一到就当场挥起来 —— 打完怪先看见一个莫名其妙的动作。
        if self.battle.active or self.event.active:
            return
        if self.loot or self._flying:
            if t - self._cheer_since < 8.0:   # 一直有东西就等，但别无限等
                return
            self._cheer_pending = False       # 等太久了（捡不到），算了不挥
            return
        if t - self._cheer_since < 0.5:       # 给 die_drop 一点时间把东西掉出来
            return
        self._cheer_pending = False
        if self.mode in ("idle", "walk", "run", "land"):
            self.set_mode("cheer", 0.75)

    # ---------------- 掉落物 ---------------- #
    def drop_loot(self, sx, sy, kind="coin"):
        """在 (sx, sy) 掉一件原版掉落物，等向导自己走过去捡。

        kind 就是 pet_art.LOOT_PATHS 里的键：coin / coin_silver / coin_gold。
        新种类要同时补 pet_art.LOOT_PATHS 的图标和 self._loot_take 的结算。
        """
        if kind not in pet_art.LOOT_PATHS:
            kind = "coin"
        # 银币、金币的原图更高一点，按同一基准缩放，看着才有大小差
        base = {"coin": 22.0, "coin_silver": 24.0, "coin_gold": 26.0}.get(kind, 22.0)
        size = int(max(14, base * self.zoom))
        photo = ImageTk.PhotoImage(pet_art.loot_image(kind, size))
        vl, vt, vr, vb = virtual_screen()
        x = max(vl + 6, min(sx - size / 2, vr - size - 6))
        # 掉在「怪脚下那条线」上：人在窗口 / 任务栏上打怪时，钱别掉回屏幕底部
        y = (sy if sy else self.stand_feet()) - size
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
            if dot.in_flight:
                # 飞行中的位置由 _tick_pickups 算，这里别再用浮动去抢
                alive.append(dot)
                continue
            if time.time() - dot.born > LOOT_LIFE:
                dot.destroy()
                if dot is self.loot_target:
                    self.loot_target = None
                continue
            bob = abs(math.sin(t * 2.6 + dot.x * 0.02)) * 3.0 * self.ui
            dot.move_to(dot.x, dot.base_y - bob)
            alive.append(dot)
        self.loot = alive

    def _hand_at(self, frame, iw, ih):
        """某一精灵帧上拳头的位置（中心点，画布坐标）。

        归一化的拳头坐标由 pet_art.hand_tip() 按肤色像素质心算出来；
        iw / ih 是「要握在手里的东西」的宽高，往手外侧让开半个、纵向坐在拳面之上，
        这样手会露在东西底下，看着是真握着。
        """
        hx, hy = pet_art.hand_tip(frame)
        sign = -1.0                     # 立绘朝左（dir<=0）时手在左边，镜像要翻
        if self.dir > 0:
            hx = 1.0 - hx
            sign = 1.0
        w, _h = self._win_size()
        return hx * w + sign * iw * 0.18, hy * w - ih * 0.42 + HEADROOM * self.zoom

    def _hand_anchor(self, iw, ih):
        """「手里」在哪儿：吃苹果动画第 0 帧（手停在腰侧那帧）苹果出现的位置。

        以后说「手里 / 手心」一律指这个锚点，换算别在别处重写（见 docs/手中锚点.md）。
        """
        return self._hand_at(self.CLIPS["eat"][0][0], iw, ih)

    def _start_pickup(self, dot):
        """伸手把地上的东西抓到手里。

        分两段，顺序不能反：
          ① 先「吸」：人站着不动，东西从地上飞到**手边**（PICKUP_FLY）；
             掉落物在战斗层地面上，跟手差两三百像素，要是抬手的同时
             东西还在半路，看上去就是「空着手举到嘴边」。
          ② 东西到手边了，**才**抬手（24→23→22），东西跟着手上到抓取帧；
             到手的时刻和手抬到位是同一帧。
          ③ 到手后每帧按当前帧的手心重算位置，定格 PICKUP_TAKE 再收进兜。
        """
        if getattr(dot, "in_flight", False) or dot not in self.loot:
            return
        if self._flying:                          # 上一件还没收完，排在后面
            return
        if self.mode == "pickup":                 # 动作已经在放了，别叠第二次
            return
        if time.time() - getattr(dot, "born", 0.0) < PICKUP_ARM:
            return                                # 刚落地，先让它停稳
        dot.in_flight = True
        # 飞过来的路上先把它提到最上层：主窗口和掉落物窗口都是 topmost，
        # 谁后激活谁在上面，点一下桌宠硬币就被压在身下
        try:
            dot.win.lift()
        except Exception:
            pass
        if dot is self.loot_target:
            self.loot_target = None
        # 站住再吸：走动时手在摆，东西没法对准，先回 idle 定住
        if self.mode in ("walk", "run"):
            self.set_mode("idle")
        # 第一段终点：起手帧(24，腰侧)那只手边；第二段才跟手到 22
        hx0, hy0 = self._hand_at(PICKUP_CLIP[0], dot.size, dot.size)
        self._flying.append({
            "dot": dot, "x0": dot.x, "y0": dot.y,
            "t0": time.perf_counter(), "fly": PICKUP_FLY,
            "reach": (self.x + hx0 - dot.size / 2,      # 掉落物窗口左上角
                      self.y + hy0 - dot.size / 2),
            "stage": 1, "release": None,
        })

    def _hold_in_hand(self, dot):
        """到手之后：每帧把东西摆到「当前这一帧」的手心上，跟着手动。

        这里改成画在**主画布**上（和吃苹果那个一样），不再移动掉落物那个小窗口。
        原因是两个窗口都是 topmost：点一下桌宠、拖一下它，主窗口就跑到小窗口上面，
        硬币立刻变成「压在手下」。画在画布上再 tag_raise 到立绘之上，
        不管谁被激活，它在手里永远是最上面那层。
        """
        t = time.perf_counter()
        seq = self.CLIPS["pickup"][0]
        frame = seq[self._clip_pos(t, "pickup")] if self.mode == "pickup" else seq[-1]
        hx, hy = self._hand_at(frame, dot.size, dot.size)
        if self._hand_item is None:
            try:
                dot.win.withdraw()          # 小窗口收起来，改由画布上的这一件顶班
            except Exception:
                pass
            self._hand_photo = dot.photo
            self._hand_item = self.canvas.create_image(
                hx, hy, image=self._hand_photo, anchor="center")
        else:
            self.canvas.itemconfig(self._hand_item, image=dot.photo)
            self._hand_photo = dot.photo
            self.canvas.coords(self._hand_item, hx, hy)
        self.canvas.tag_raise(self._hand_item)

    def _drop_hand_item(self):
        """手里那件收掉（进了兜 / 被打断 / 到点定格结束）。"""
        if self._hand_item is not None:
            try:
                self.canvas.delete(self._hand_item)
            except Exception:
                pass
            self._hand_item = None
        self._hand_photo = None

    def _tick_pickups(self, t):
        """① 吸到手边 → ② 抬手抓（东西跟手） → ③ 定格收掉。"""
        if not self._flying:
            return
        clip_len = len(PICKUP_CLIP) / PICKUP_FPS
        keep = []
        for f in self._flying:
            dot = f["dot"]
            if dot not in self.loot:      # 飞行途中被清掉了（超时 / 被顶掉）就别再动它
                self._drop_hand_item()
                continue
            if f["stage"] == 1:
                k = (t - f["t0"]) / f["fly"]
                if k < 1.0:
                    e = 1.0 - (1.0 - k) ** 2      # 先快后慢，贴到手边时慢下来
                    dot.move_to(f["x0"] + (f["reach"][0] - f["x0"]) * e,
                                f["y0"] + (f["reach"][1] - f["y0"]) * e)
                    # 飞过来的这一段还在独立小窗口里（它可能在主窗口外面），
                    # 每帧提一次，免得被激活过的主窗口压到身下
                    try:
                        dot.win.lift()
                    except Exception:
                        pass
                    keep.append(f)
                    continue
                # 东西已经到手边：现在才抬手，物品跟手一起升到抓取帧
                f["stage"] = 2
                f["release"] = t + clip_len + PICKUP_TAKE
                self.set_mode("pickup", clip_len + PICKUP_TAKE)
            self._hold_in_hand(dot)
            if t >= f["release"]:
                self._finish_pickup(dot)
            else:
                keep.append(f)
        self._flying = keep

    def _finish_pickup(self, dot):
        """到手了：收掉图标，按种类结算。"""
        self._drop_hand_item()
        if dot in self.loot:
            self.loot.remove(dot)
        dot.destroy()
        if dot is self.loot_target:
            self.loot_target = None
        self._collect_loot(dot)

    def _collect_loot(self, dot):
        take = self._loot_take.get(dot.kind)
        if take:
            take(dot)

    def _abort_pickup(self):
        """玩家按方向键要走：手上的东西直接进兜，别拿动作把人钉在原地。"""
        for f in list(self._flying):
            self._finish_pickup(f["dot"])
        self._flying = []
        if self.mode == "pickup":
            self.set_mode("idle")

    def _dir_pressed(self):
        k = self.keys
        return any(x in k for x in (input_hook.VK_A, input_hook.VK_D,
                                    input_hook.VK_LEFT, input_hook.VK_RIGHT))

    def _take_coin(self, dot):
        self.coins += 1
        self.mood = min(100.0, self.mood + 0.8)

    def _take_silver(self, dot):
        self.coins += 10
        self.mood = min(100.0, self.mood + 2.0)

    def _take_gold(self, dot):
        self.coins += 100
        self.mood = min(100.0, self.mood + 4.0)

    def _same_level(self, dot, tol: float = 40.0) -> bool:
        """这件掉落物是不是掉在「我脚下这条线」上。

        以前只比水平距离：人站在窗口上，地面上那枚硬币横向正好在脚边，
        也会被判成「够得着」，于是伸手去抓一个二十几层楼下的东西。
        """
        return abs((dot.base_y + dot.size) - self.stand_feet()) <= tol * self.ui

    def _nearest_loot(self):
        w, _h = self._win_size()
        cx = self.x + w / 2
        best, bestd = None, 1e9
        for dot in self.loot:
            if dot.in_flight or not self._same_level(dot):
                continue
            d = abs(dot.x + dot.size / 2 - cx)
            if d < bestd:
                best, bestd = dot, d
        return best, bestd

    def _check_pickup(self):
        """走到手边（约 0.55 个身位）才伸手，且一次只捡最近的一件。

        以前是把范围内所有东西同时启动吸附：掉三个金币会一起飞，
        一次抬手收三件，动作和物品对不上。现在串行 —— 捡完一件
        才轮到下一件，每件都有自己的伸手动作。
        """
        w, _h = self._win_size()
        cx = self.x + w / 2
        reach = max(w * PICKUP_REACH, 38.0 * self.ui)
        best, bestd = None, 1e9
        for dot in self.loot:
            if dot.in_flight or not self._same_level(dot):
                continue
            d = abs(dot.x + dot.size / 2 - cx)
            if d < reach and d < bestd:
                best, bestd = dot, d
        if best is not None:
            self._start_pickup(best)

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
        # 站在窗口 / 任务栏上时只在平台范围内挪：为了一枚硬币走出边缘会直接掉下去
        if self.perch is not None:
            rect = window_rect(self.perch["hwnd"])
            if rect is not None:
                tx = max(rect[0] + 2, min(tx, rect[2] - w - 2))
        if abs(tx - self.x) < 4:
            self._start_pickup(dot)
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
        try:
            if getattr(self.event, "win", None) is not None:
                own.add(self.event.win.winfo_id())
        except Exception:
            pass
        return own

    def _body_h(self):
        """角色本体（不含头顶那块留白）在屏幕上的高度，判断「顶边上方放不放得下」。"""
        return PET_BASE * self.zoom * 0.875

    def _covered_at(self, hwnd, x, y):
        """屏幕点 (x, y) 上最上层的窗口是不是别人（自己家的窗口不算遮挡）。

        用 WindowFromPoint 取命中窗口再归一化到顶层：点击穿透的透明像素会自动落到下面那层，
        所以「窗口被另一个窗口盖住」这件事能直接问出来。自己进程的窗口（桌宠本体、菜单、
        掉落物、战斗层、弹窗）一律不算遮挡，否则右键菜单一压在目标标题栏上就全废了。
        """
        try:
            import ctypes.wintypes as wt
            u = ctypes.windll.user32
            hit = u.WindowFromPoint(wt.POINT(int(x), int(y)))
            if not hit:
                return False
            GA_ROOT = 2
            root = u.GetAncestor(hit, GA_ROOT) or hit
            if root == hwnd:
                return False
            if root in self._own_hwnds():
                return False
            pid = ctypes.c_ulong(0)
            u.GetWindowThreadProcessId(root, ctypes.byref(pid))
            return pid.value != os.getpid()
        except Exception:
            return False

    def _perchable(self, hwnd):
        """这个窗口能不能站：可见、没最小化、有标题、够大、顶边在屏幕上、标题栏没被盖住。

        例外是 Windows 任务栏（Shell_TrayWnd）：它没有标题、贴在屏幕边上，
        普通窗口那几条筛子都不适用，但它顶上那条边正好能站人。
        """
        if not hwnd:
            return None
        try:
            if hwnd in self._own_hwnds():
                return None
            import ctypes.wintypes as wt
            u = ctypes.windll.user32
            if not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
                return None
            GA_ROOT = 2
            if (u.GetAncestor(hwnd, GA_ROOT) or hwnd) != hwnd:
                return None
            cls = ctypes.create_unicode_buffer(128)
            u.GetClassNameW(hwnd, cls, 128)
            rect = window_rect(hwnd)
            if rect is None:
                return None
            l, t, r, b = rect
            if cls.value == "Shell_TrayWnd":
                # 任务栏：横着的一条，够长就算；顶边在屏幕中部以下才有地方站
                if r - l < 320 or b - t < 20:
                    return None
                vl, vt, vr, vb = virtual_screen()
                if t - self._body_h() < vt + 2:
                    return None          # 任务栏贴在屏幕上沿，站不下整只人
                return hwnd, rect
            if cls.value in ("Progman", "WorkerW",
                             "Windows.UI.Core.CoreWindow"):
                return None
            if u.GetWindowTextLengthW(hwnd) <= 0:
                return None
            if r - l < 320 or b - t < 160:
                return None
            vl, vt, vr, vb = virtual_screen()
            # 顶边上方要放得下整只角色：放不下就别选它，否则一站上去人就压在标题栏上、
            # 脑袋还顶出屏幕（以前只挡了 40px，矮窗口照样被选中）
            if t - self._body_h() < vt + 2:
                return None
            if t > vb - 120:
                return None
            # 标题栏得要露在外面：被别的窗口压住的不能当平台
            if self._covered_at(hwnd, (l + r) / 2, t + 4):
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

    def _candidate_hwnds(self):
        """候选窗口句柄，按可信度排：当前前台 → 菜单弹出前记下的 → 鼠标底下 → 从最上层往下扫。"""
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
        cands.extend(self._z_order_windows())
        return cands

    def _perch_candidates(self):
        """按上面的顺序，筛出所有「能站」的窗口（同一个句柄只留一次）。"""
        out, seen = [], set()
        for hwnd in self._candidate_hwnds():
            if not hwnd or hwnd in seen:
                continue
            seen.add(hwnd)
            got = self._perchable(hwnd)
            if got:
                out.append(got)
        return out

    def _perch_target(self):
        """要站哪个窗口。

        前台、菜单弹出前记下的、鼠标底下那个先试；都不行就从最上层往下扫一遍，
        挑第一个能站的。右键菜单会把前台抢到自己身上，而那些全屏 / 最大化的窗口
        顶边在屏幕外根本站不住——所以这里只认「能站的」，不认「当前前台的」。
        """
        for got in self._perch_candidates():
            return got
        return None

    def _attach_under_feet(self, feet):
        """松手时脚底正好落在某条窗口顶边附近，就吸附上去。

        拖动只能改 x/y，本来不会改 perch，所以以前从桌面拎到窗口上一松手就掉回地面。
        这里补上「落到哪条顶边上就站哪条」，容差按 ui 缩放，手感才一致。
        """
        w, h = self._win_size()
        cx = self.x + w / 2
        tol = ATTACH_TOL * self.ui
        for hwnd, (l, t, r, b) in self._perch_candidates():
            if abs(feet - t) > tol:
                continue
            if not (l - 40 <= cx <= r + 40):
                continue
            self.perch = {"hwnd": hwnd, "rect": (l, t, r, b),
                          "until": time.time() + random.uniform(25, 55)}
            self.y = float(t - h)
            self._place()
            return True
        return False

    def perch_on_window(self, announce=False):
        """挑前台窗口的顶边跳上去；够不着或者窗口太小就放弃，并把原因记在 _perch_reason。"""
        self._perch_reason = ""
        if self.mode in ("drag", "fall", "eat", "cheer", "roll", "curl", "turn", "attack"):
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
        if self.event.active:
            messagebox.showinfo("跳上窗口", "先把眼前这位处理完再说。")
            return
        if not self.perch_on_window():
            messagebox.showinfo("跳上窗口", self._perch_reason or "没找到能站的窗口。")

    def _hop_down(self):
        if self.perch is not None:
            rect = window_rect(self.perch["hwnd"])
            top = float(rect[1]) if rect else float(self.y + self._win_size()[1])
            # 记一下「刚离开哪块平台」：下一帧开始下落时脚正好贴在它顶边上，
            # 不排除掉就会立刻又被判成「踩住了」
            self._ignore_land = (self.perch["hwnd"], top, time.time() + 0.8)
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

    def _is_taskbar(self, hwnd):
        """这个句柄是不是 Windows 任务栏。"""
        try:
            cls = ctypes.create_unicode_buffer(128)
            ctypes.windll.user32.GetClassNameW(hwnd, cls, 128)
            return cls.value == "Shell_TrayWnd"
        except Exception:
            return False

    def _tick_perch(self, t, dt):
        """站在窗口顶边：窗口上下动就跟着动，窗口没了就掉下去。"""
        # 打着架的时候不许把人从平台上赶下来 —— 以前这里无条件 _hop_down()，
        # 于是「一开打就落回地面」，看着就像怪和战斗永远只能发生在屏幕最底下。
        # 战斗中只做最基本的有效性检查（窗口还在、人还在它顶上），到点也不赶人。
        if self.battle.active or self.event.active:
            if self.perch is None:
                return
            rect = window_rect(self.perch["hwnd"])
            if rect is None:
                self._hop_down()
                return
            l, top, r, b = rect
            w, h = self._win_size()
            if r - l < 120 or not (l <= self.x + w / 2 <= r):
                self._hop_down()
                return
            self.y += (float(top - h) - self.y) * min(1.0, dt * 14)
            self._place()
            self.perch["rect"] = rect
            return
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
        taskbar = self._is_taskbar(self.perch["hwnd"])
        w, h = self._win_size()
        if r - l < (120 if not taskbar else 200):
            self._hop_down()
            return
        # 角色中心一走出窗口的水平范围就立刻掉：以前留了 40px 容差，那一段就是悬空
        if not (l <= self.x + w / 2 <= r):
            self._hop_down()
            return
        # 窗口被挪到贴屏幕上沿、顶上站不下整只人了，也别硬站
        vl, vt, vr, vb = virtual_screen()
        if top - self._body_h() < vt + 2:
            self._hop_down()
            return
        # 站着的那块标题栏被别的窗口盖住了就下来，不能踩着别人的窗口悬浮。
        # 任务栏例外：它顶边上面本来就是桌面，用「该点最上层窗口」判会误判成被盖住。
        if not taskbar and self._covered_at(self.perch["hwnd"], self.x + w / 2, top + 4):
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
            self.next_battle = time.time() + random.uniform(
                *next(r.gap for r in scenes.RULES if r.key == "battle"))

    def _toggle_battle(self):
        self.battle_on = bool(self.battle_var.get())

    # ---------------- 迷失女孩 ----------------
    def summon_lost_girl(self):
        """菜单手动叫她来（调试 / 观赏都方便）。"""
        if self.event.active or self.battle.active:
            return
        if self.event.start():
            self.next_event = time.time() + random.uniform(
                *next(r.gap for r in scenes.RULES if r.key == "event"))

    def _toggle_event(self):
        self.event_on = bool(self.event_var.get())

    # ---------------- 跳跃 ----------------
    def jump(self):
        """原地蹦一下。"""
        if self.mode in ("drag", "fall", "jump"):
            return
        self._start_jump()

    def _start_jump(self):
        self.jz = 0.0
        self._ignore_land = None      # 主动跳：上一块平台照样能落回去
        # 原版基础跳高 6.27 格 = 100.33 游戏像素，换算成等效初速度（见 original.py）
        self.jv = og.v(og.JUMP_V_EQ, self.zoom)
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
                      input_hook.VK_RIGHT, input_hook.VK_SPACE, input_hook.VK_S):
            return
        if msg in (input_hook.WM_KEYDOWN, input_hook.WM_SYSKEYDOWN):
            if vk == input_hook.VK_SPACE and vk not in self.keys:
                self._jump_queued = True
            if vk == input_hook.VK_S and vk not in self.keys:
                self._down_queued = True     # 从平台上下来（没站在平台上是空响）
            self.keys.add(vk)
        else:
            self.keys.discard(vk)

    def _on_click(self, x, y):
        if self.takeover:
            self._click = (x, y)

    def _fire_at(self, tx, ty):
        """朝鼠标射一箭：方向取「手部 → 鼠标」的初始朝向。"""
        now = self.now()
        if now < self.next_shot:          # 攻速限速：原版木弓 useTime 30 tick = 0.5 秒一箭
            return
        self.next_shot = now + og.BOW_USE
        w = self._win_size()[0]
        self.dir = 1 if tx > self.x + w / 2 else -1
        self.attack_until = now + og.BOW_USE
        hx, hy = self.hand_pos()
        self.scene.shoot_at(hx, hy, tx, ty)

    def _tick_takeover(self, t, dt, ground_y):
        w, h = self._win_size()
        vl, vt, vr, vb = virtual_screen()

        # 一次性动作（吃苹果 / 摸头 / 换配色 / 射箭 / 捡东西）有自己的播放窗口，
        # 接管不能把它顶掉：否则苹果刚生成、下一帧就被切回 idle（看着就是「出现了但不吃」），
        # 捡东西同理 —— 动作一开始就被 walk/idle 覆盖，手上永远看不到东西。
        if self.mode == "pickup" and self._dir_pressed():
            self._abort_pickup()                 # 玩家要走：东西直接进兜，不拖着动作
        if self.mode_until and self.mode in ("eat", "pet", "cheer", "transform", "attack", "pickup"):
            if t < self.mode_until:
                if self.mode == "eat":
                    self._sync_food(t)
                self.y = ground_y - self.jz
                self._place()
                return
            if self.food_item:                  # 到点还没被咬掉的苹果收走
                self.canvas.delete(self.food_item)
                self.food_item = None
            self.set_mode("idle")

        # 从平台上下来会进 fall，但 _tick 里那条 `elif m == "fall"` 排在 `elif takeover`
        # 后面，接管时永远轮不到 —— 不自己走一遍物理就会「啪」一下瞬移落地。
        if self.mode == "fall":
            prev_feet = self.y + h
            self.vy = min(FALL_MAX_VY * self.ui, self.vy + FALL_GRAVITY * self.ui * dt)
            self.y += self.vy * dt
            feet = self.y + h
            if self.y >= ground_y:
                self.y = ground_y
                self.vy = 0.0
                self.set_mode("land", 0.26)
            elif self._try_land_platform(prev_feet, feet):
                self.set_mode("land", 0.2)   # 半路踩到别的平台就站住
            self._place()
            return

        keys = self.keys

        if self._down_queued:
            self._down_queued = False
            if self.perch is not None or self._hop is not None:
                self._hop_down()             # S：从平台上直接下去，落回地面
                self._place()
                return

        if self._jump_queued:
            self._jump_queued = False
            if self.jz <= 0.5 and self.mode != "drag":
                self.jv = og.v(og.JUMP_V_EQ, self.zoom)

        ax = (1 if (input_hook.VK_D in keys or input_hook.VK_RIGHT in keys) else 0) \
             - (1 if (input_hook.VK_A in keys or input_hook.VK_LEFT in keys) else 0)
        if ax:
            self.dir = ax
            # 手操就是原版玩家跑速 3 px/tick
            self.x += ax * og.v(3.0, self.zoom) * dt

        # 竖直：v -= g·dt；落回地面时压一下（精确积分，30fps 下跳高才不会少算）
        landed_other = False
        if self.jz > 0.0 or self.jv != 0.0:
            prev_feet = self.y + h
            _g = og.acc(og.GRAVITY, self.zoom)
            self.jz += self.jv * dt - 0.5 * _g * dt * dt
            self.jv -= _g * dt
            if self.jz <= 0.0:
                self.jz = 0.0
                self.jv = 0.0
                # 跳过界的时候正好落在一块标题栏 / 任务栏上就踩住它
                if self._try_land_platform(prev_feet, ground_y + h):
                    landed_other = True
                self.set_mode("land", 0.18)
            elif self.jv < 0.0 and self._try_land_platform(prev_feet, ground_y - self.jz + h):
                # 上升穿过平台、下落时踩到：就地站住
                self.jz = 0.0
                self.jv = 0.0
                landed_other = True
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
                self.set_mode("attack", og.BOW_USE)
            elif want == "land":
                self.set_mode("land", 0.18)
            else:
                self.set_mode(want)

        # 跳跃要能顶出屏幕上方，所以这里不走 _place 的 y 夹取
        self.x = max(vl - w * 0.25, min(self.x, vr - w * 0.75))
        if not landed_other:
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
        # 投喂原版苹果（assets/food/apple/apple.png，24x26）：苹果先从手掌里出现，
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
        aw, ah = self._food_photo.width(), self._food_photo.height()
        w, _h = self._win_size()
        # 这一帧的拳头位置：抬手的 24→23→22 三帧拳头一路往上，苹果跟着走
        ax, ay = self._hand_at(seq[idx], aw, ah)
        # 最后一帧往嘴边再靠一点，交代「送到嘴前了」
        if idx == self.EAT_BITE - 1:
            sign = 1.0 if self.dir > 0 else -1.0
            if self.dir > 0:
                mx = 1.0 - mx
            ax = mx * w + sign * aw * 0.46
            ay = my * w + 0.02 * w + HEADROOM * self.zoom
        self.canvas.coords(self.food_item, ax, ay)

    def wander(self, run=False):
        if self.mode in ("drag", "fall", "eat", "cheer", "curl", "roll", "turn", "attack"):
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
            f"金币 {self.coins} 枚")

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
            "偶尔还会遇到一个哭哭啼啼的迷失女孩，一靠近就变形成宁芙扑上来，\n"
            "得用箭把她打退——她掉的钱比史莱姆多。\n"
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
        # 越掉越拉长、脚往上收一点、身体轻微歪：一眼看得出是在空中掉，
        # 而不是一张站着的图被人往下搬
        k = i / max(1, n - 1)
        return dict(squash=1.0 + 0.16 * k, legs=1.2 * k, lean=3.5 * k)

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
    # 精灵表里唯一一张「张嘴」的帧。只有吃苹果能用到它：别的动作（挥手、庆祝、
    # 摸头）一旦停在这一帧，看着就是「嘴里在嚼、手上却没东西」，用户已经报过三次。
    MOUTH_FRAME = 19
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
        # 掉落用一条不循环的短序列：越掉越拉长，停在空中那段就一直保持拉长
        "fall":  ([0] * 6, 9.0, False, _pose_fall),
        "pet":   ([14, 15, 16, 17, 18, 17], 9.0, False, _pose_none),
        # 打赢庆祝：只甩 17/18 两帧（闭嘴、手在胸前挥），别碰 19
        "cheer": ([17, 18, 17, 18, 17, 18], 7.0, False, _pose_none),
        # 吃：手从腰侧(24)抬到胸口(23)再到脸侧(22)，苹果跟着手一路上来，
        # 最后张嘴咬(19)，再用 19/0 交替表示咀嚼、停在闭嘴
        "eat":   ([24, 23, 22, 19, 0, 19, 0, 19, 0, 0], 9.0, False, _pose_none),
        # 射箭：持弓定格在胸前(22)，举 0.52 秒等箭出去。
        # 只能用同一帧：弓的锚点按帧号查表，帧一变弓就跟着跳一格，看着像弓在抖。
        "attack": ([22], 1.0, False, _pose_none),
        # 捡东西：伸手 → 抬 → 抓 → 收。飞行时长按 PICKUP_GRAB 那一帧倒推，
        # 所以「东西进手」和「手抬到位」是同一帧（改帧率/帧号见顶部常量）
        "pickup": (list(PICKUP_CLIP), PICKUP_FPS, False, _pose_none),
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

    def _clip_pos(self, t, mode=None):
        """当前动作播到第几个（列表下标）。**只在这里算，别的地方别重写公式。**"""
        m = mode or (self.mode if self.mode in self.CLIPS else "idle")
        if m not in self.CLIPS:
            m = "idle"
        seq, fps, loop, _poser = self.CLIPS[m]
        idx = int((t - self.mode_t0) * fps)
        return idx % len(seq) if loop else min(idx, len(seq) - 1)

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
        return frames[self._clip_pos(t, m)]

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

    def spawn_dust(self, n=5):
        """落地那一下从脚边扬起的一小撮灰：有这口灰，砸下来才有落地的分量。"""
        w, h = self._win_size()
        cx = w * 0.5
        cy = h - 4.0 * self.zoom * 6
        cols = ("#9a8f80", "#aea292", "#887d6f")
        for _ in range(n):
            r = max(1, int(random.uniform(1.2, 2.6) * self.ui))
            side = random.choice((-1, 1))
            x0 = cx + random.uniform(2.0, 11.0) * self.zoom * 3 * side
            # 用矩形不用椭圆：_step_particles 每帧只给两个坐标，椭圆要四个会抛 TclError
            item = self.canvas.create_rectangle(x0 - r, cy - r, x0 + r, cy + r,
                                                fill=random.choice(cols), width=0)
            self.particles.append({
                "item": item, "photo": None, "x": x0, "y": cy, "r": r,
                "vx": side * random.uniform(0.8, 2.4) * self.zoom * 2,
                "vy": -random.uniform(0.5, 1.6) * self.zoom * 2,
                "life": random.uniform(0.30, 0.55),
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
            r = p.get("r")
            if r:
                # 扬灰是画布矩形，得给全四个坐标，给两个会抛 TclError
                self.canvas.coords(p["item"], p["x"] - r, p["y"] - r,
                                   p["x"] + r, p["y"] + r)
            else:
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
            # 以前这里直接 return，一个画布操作的 Tcl 报错就能把整只桌宠冻住（主循环再也不排下一帧）。
            # 只有窗口真的没了才收工，别的一律当这一帧没画成，下一帧照跑。
            try:
                if not self.root.winfo_exists():
                    return
            except Exception:
                return
            print("tick: TclError, 跳过这一帧", file=sys.stderr)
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
        # 鼠标按在它身上就是拖：别的分支这时一律不许抢位置。
        # 以前只靠 on_drag 设一次 "drag"，鼠标不动的那几帧会被 walk（AI 回的指令）
        # 顶掉，y 又被往地面上拽 —— 看着就是拖着的向导上下闪。
        if self.dragging and self.mode != "drag":
            self.set_mode("drag")
        m = self.mode
        fighting = self.battle.active or self.event.active
        if self._hop is not None:
            self._tick_hop(t)
        elif self.takeover:
            self._tick_takeover(t, dt, ground_y)
        elif m == "idle":
            # 地上有东西就先捡东西，捡完了才轮到自己瞎逛。
            # 站在平台上也算：同一层掉的战利品凭什么不捡（以前 `not self.perch`
            # 把整个平台上的人都排除在外，打赢了钱就躺在脚边没人要）
            if (self.loot and not self.dragging and not fighting
                    and not self.follow and not self.takeover):
                self._go_loot()
            # 隔一阵子跳到前台窗口的标题栏上站一会儿（AUTO_PERCH 关着就只剩菜单手动触发）
            elif (AUTO_PERCH and time.time() > self.next_perch and not self.dragging
                    and not fighting and not self.perch and not self.follow
                    and not self.takeover):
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
            boost = og.RUN_BOOST if m == "run" else 1.0
            # 走位（_fleeing）不再额外加速：跑起来是 2 倍速 ×1.8，看着像瞬移，
            # 一箭的工夫就从史莱姆旁边闪到半个屏幕外。走位就该是散步的速度。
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
            # 按时间积分，别按帧加固定像素：后者在 24ms 的主循环里会快到像瞬移
            prev_feet = self.y + h
            self.vy = min(FALL_MAX_VY * self.ui, self.vy + FALL_GRAVITY * self.ui * dt)
            self.y += self.vy * dt
            feet = self.y + h
            if self.y >= ground_y:
                impact = abs(self.vy)
                self.y = ground_y
                self.vy = 0
                # 摔得够狠才扬灰：慢慢滑下来那种别跟着冒烟
                if impact > 300.0 * self.ui:
                    self.spawn_dust(max(3, min(8, int(impact / (220.0 * self.ui)))))
                self.set_mode("land", 0.26)
            elif self._try_land_platform(prev_feet, feet):
                # 半路踩到别的平台（窗口顶边 / 任务栏）：站上去，别一路掉到底
                self.set_mode("land", 0.2)
            self._place()
        elif m == "jump":
            _g = og.acc(og.GRAVITY, self.zoom)
            prev_feet = self.y + h
            self.jz += self.jv * dt - 0.5 * _g * dt * dt
            self.jv -= _g * dt
            if self.jz <= 0.0:
                self.jz = 0.0
                self.jv = 0.0
                if not self._try_land_platform(prev_feet, ground_y + h):
                    self.y = ground_y
                self.set_mode("land", 0.2)
            else:
                new_y = ground_y - self.jz
                # 下落途中跨过某块平台的顶边就地站住。以前只在「跳回原地」那一刻
                # 问一次，跳上窗口标题栏这种半路能踩的，永远判不到 —— 看着就是
                # 「跳上去了又掉下来」。
                if self.jv < 0.0 and self._try_land_platform(prev_feet, new_y + h):
                    self.jz = 0.0
                    self.jv = 0.0
                    self.set_mode("land", 0.2)
                else:
                    self.y = new_y
            self._place()
        elif m == "land":
            if t - self.mode_t0 > 0.26:
                self.set_mode("idle")
                self.next_wander = time.time() + random.uniform(5, 12)
        elif m in ("sleep", "eat", "pet", "cheer", "transform", "roll", "curl", "attack", "pickup"):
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

        # ---- 随机场景：按 scenes.RULES 那张表逐个问「该你了吗」 ----
        # 以前是两段并列的 if，加第三场就得再抄一段，「互斥」还得每段各写一遍。
        # 现在只在这里写一次：同一时刻只演一场，谁 active 就全家让路。
        if (not self.dragging and not self.takeover and not self.perch
                and not self._hop and self.mode in ("idle", "walk", "sleep")
                and not any(getattr(self, r.attr).active for r in scenes.RULES)):
            now_s = time.time()
            for rule in scenes.RULES:
                if not getattr(self, rule.enabled):
                    continue
                if now_s <= self.next_scene.get(rule.key, 0.0):
                    continue
                if getattr(self, rule.attr).start():
                    self.next_scene[rule.key] = now_s + random.uniform(*rule.gap)
                    break          # 一场开场了就收手，别同一帧再拉第二场

        # ---- 事件本体：自己推进状态机（不另起 after 循环） ----
        if self.event.active:
            self.event.tick(t, dt)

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
        self._tick_pickups(t)          # 吸附飞行每帧都要走，别跟着 _tick_loot 的 0.1s 节流
        if self.loot and not self.dragging and not fighting \
                and self.mode in ("idle", "walk", "run", "land"):
            # 打着的时候不弯腰捡钱：以前这一句让「最后一箭正好在脚边」的硬币
            # 在战斗中就被顺手收走，收尾就看不到「先捡再挥」了（测试也随机翻车）
            self._check_pickup()
        self._tick_cheer(t)            # 打赢的挥手排在拾取后面，捡完才挥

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
            # 立绘是后建的就会盖住先建的苹果 / 手里那件，必须重新提到最上层
            if self.food_item:
                self.canvas.tag_raise(self.food_item)
            if self._hand_item:
                self.canvas.tag_raise(self._hand_item)
        if photo is not self.sprite_photo:
            self.canvas.itemconfig(self.sprite_item, image=photo)
            self.canvas.coords(self.sprite_item, w / 2, h)
            self.sprite_photo = photo
            if self.food_item:
                self.canvas.tag_raise(self.food_item)
            if self._hand_item:
                self.canvas.tag_raise(self._hand_item)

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
            "event_on": bool(self.event_on),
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
            self.event.stop()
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
