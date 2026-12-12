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

import json
import math
import os
import random
import sys
import time
import tkinter as tk
from tkinter import messagebox

from PIL import ImageFont, ImageTk

import deskpet.config as og
import deskpet.input_hook as input_hook
import deskpet.art as pet_art
import deskpet.win32 as win32
from deskpet import loot, perch, scenes, sprite
from deskpet.body import fall_step, is_airborne, jump_step, jump_takeoff
from deskpet.loot import (LOOT_LIFE, LOOT_MAX, PICKUP_ARM, PICKUP_CLIP,
                          PICKUP_FLY, PICKUP_FPS, PICKUP_GRAB, PICKUP_REACH,
                          PICKUP_TAKE)
from deskpet.scenes import nymph, slime as battle
from deskpet.win32 import (KEY, cursor_pos, enable_dpi_awareness,
                           foreground_window, make_noactivate, single_instance,
                           virtual_screen, window_rect, work_area)

# 测试和工具脚本一直按 `from deskpet.app import PICKUP_CLIP` 这么用，
# 这些名字只是从各子系统重新导出，本模块内部不再自己算第二份。
__all__ = [
    "DeskPet", "main", "enable_dpi_awareness", "window_rect", "PET_BASE",
    "HEADROOM", "PICKUP_REACH", "PICKUP_ARM", "PICKUP_FLY", "PICKUP_CLIP",
    "PICKUP_FPS", "PICKUP_GRAB", "PICKUP_TAKE", "LOOT_MAX", "LOOT_LIFE",
]

APP_NAME = "向导桌宠"
# 沿用旧目录名：改了会读不到已有存档（尺寸档、配色、亲密度都在里面）
CONFIG_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "DeskPet")
CONFIG_PATH = os.path.join(CONFIG_DIR, "state.json")
STARTUP_DIR = os.path.join(
    os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup"
)
AUTOSTART_VBS = os.path.join(STARTUP_DIR, "DeskPet.vbs")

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

# 掉落与拾取的参数（掉多少件、多久消失、吸多久、抓的哪三帧）都在 deskpet/loot.py。

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
]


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
        self.sprite = sprite.SpriteView(self)
        self.particles = []
        self.food_item = None
        self._click_job = None
        self._fleeing = False

        # 掉落物：史莱姆死后掉在地上的铜币 / 凝胶，向导会自己走过去捡
        # （账本和拾取动画都在 deskpet/loot.py）
        self.loot_sys = loot.LootSystem(self)
        self.perch_sys = perch.PerchSystem(self)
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
            rect = win32.window_rect(self.perch["hwnd"])
            if rect is not None:
                return float(rect[1] - self._win_size()[1])
        return float(self._ground_y())

    def stand_feet(self):
        """脚底那条线的屏幕 y：站在平台上就是平台顶边，否则是地面。

        怪、箭、粒子以前全按 `pet.ground`（工作区地面）算，所以人站到窗口
        或任务栏上以后，怪的落点、瞄准线还死死盯在屏幕底部。
        """
        return self._stand_y() + self._win_size()[1]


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
        self.perch_sys.fg_before_menu = foreground_window()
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
            rect = win32.window_rect(self.perch["hwnd"])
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
        if self.dragging or self.mode in ("drag", "fall", "eat"):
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
        """打赢了只记账（心情 + 亲密度），**不额外播动作**。

        这里前后改过三版：一开始 kill() 一调就 set_mode("pet")，怪一倒先挥
        1.1 秒、钱躺地上没人捡；后来改成欠着、等捡完再挥；再后来换成握拳。
        用户连着三次把这段叫「多余的动作」—— 打赢之后他只想看到「把东西捡走」，
        不想要任何附赠表演。所以动作取消，情绪数值照加。
        """
        self.mood = min(100.0, self.mood + 6)
        self.intimacy += 1

    # ---------------- 掉落物 ---------------- #
    # ---------------- 掉落物 ---------------- #
    # 实现在 deskpet/loot.py。下面这几个名字是测试、诊断脚本一直在用的，留成只读门面；
    # 真正写状态都在 LootSystem 里，别在别处再存一份。
    @property
    def loot(self):
        return self.loot_sys.dots

    @property
    def loot_target(self):
        return self.loot_sys.target

    @property
    def next_loot_at(self):
        return self.loot_sys.next_at

    @next_loot_at.setter
    def next_loot_at(self, when):
        # 测试和诊断脚本用它「按暂停」：把下一次出发时间推远，人就不会自己走去捡
        self.loot_sys.next_at = when

    @property
    def _flying(self):
        return self.loot_sys.flying

    @property
    def _hand_item(self):
        return self.loot_sys.hand_item

    def drop_loot(self, sx, sy, kind="coin"):
        """在 (sx, sy) 掉一件掉落物（怪死时由 mobs/abilities.py 调）。"""
        return self.loot_sys.drop(sx, sy, kind)

    def _same_level(self, dot, tol: float = 40.0) -> bool:
        return self.loot_sys.same_level(dot, tol)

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

    def _dir_pressed(self):
        """方向键正被按着吗（接管时用来打断吃东西 / 捡东西这些一次性动作）。"""
        k = self.keys
        return any(x in k for x in (input_hook.VK_A, input_hook.VK_D,
                                    input_hook.VK_LEFT, input_hook.VK_RIGHT))

    # ---------------- 站到窗口标题栏（实现在 perch.py） ---------------- #
    def _body_h(self):
        """角色本体（不含头顶那块留白）在屏幕上的高度，判断「顶边上方放不放得下」。"""
        return PET_BASE * self.zoom * 0.875

    def menu_perch(self):
        """菜单入口：站不上去要说清原因，不然看着就是「没反应」。"""
        if self.event.active:
            messagebox.showinfo("跳上窗口", "先把眼前这位处理完再说。")
            return
        if not self.perch_sys.perch_on_window():
            messagebox.showinfo("跳上窗口", self.perch_sys.reason or "没找到能站的窗口。")

    # 下面这些名字测试、场景、诊断脚本一直在用，是对 PerchSystem 的门面
    def _own_hwnds(self):
        return self.perch_sys.own_hwnds()

    def _covered_at(self, hwnd, x, y):
        return self.perch_sys.covered_at(hwnd, x, y)

    def _perchable(self, hwnd):
        return self.perch_sys.perchable(hwnd)

    def _perch_candidates(self):
        return self.perch_sys.candidates()

    def _attach_under_feet(self, feet):
        return self.perch_sys.attach_under_feet(feet)

    def perch_on_window(self, announce=False):
        return self.perch_sys.perch_on_window(announce)

    def _hop_down(self):
        return self.perch_sys.hop_down()

    def _tick_hop(self, t):
        return self.perch_sys.tick_hop(t)

    def _is_taskbar(self, hwnd):
        return self.perch_sys.is_taskbar(hwnd)

    def _tick_perch(self, t, dt):
        return self.perch_sys.tick(t, dt)

    def _try_land_platform(self, prev_feet, feet):
        return self.perch_sys.try_land_platform(prev_feet, feet)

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
        self.perch_sys.ignore_land = None   # 主动跳：上一块平台照样能落回去
        # 原版基础跳高 6.27 格 = 100.33 游戏像素，换算成等效初速度（见 original.py）
        self.jv = jump_takeoff(self.zoom)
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
            self.loot_sys.abort()                # 玩家要走：东西直接进兜，不拖着动作
        if self.mode_until and self.mode in ("eat", "pet", "transform", "attack", "pickup"):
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
            self.y, self.vy = fall_step(self.y, self.vy, dt, self.ui)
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
                self.jv = jump_takeoff(self.zoom)

        ax = (1 if (input_hook.VK_D in keys or input_hook.VK_RIGHT in keys) else 0) \
             - (1 if (input_hook.VK_A in keys or input_hook.VK_LEFT in keys) else 0)
        if ax:
            self.dir = ax
            # 手操就是原版玩家跑速 3 px/tick
            self.x += ax * og.v(3.0, self.zoom) * dt

        # 竖直：v -= g·dt；落回地面时压一下（精确积分，30fps 下跳高才不会少算）
        landed_other = False
        if is_airborne(self.jz, self.jv):
            prev_feet = self.y + h
            self.jz, self.jv = jump_step(self.jz, self.jv, dt, self.zoom)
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
    # 渲染（实现在 sprite.py）
    # ------------------------------------------------------------------ #
    MOUTH_FRAME = sprite.MOUTH_FRAME
    EAT_BITE = sprite.EAT_BITE
    CLIPS = sprite.CLIPS

    def _to_photo(self, img):
        return sprite.to_photo(img)

    def _clip_pos(self, t, mode=None):
        return self.sprite.clip_pos(t, mode)

    def _frame_for(self, t):
        return self.sprite.frame_for(t)

    def _prebake(self, modes=None):
        return self.sprite.prebake(modes)

    # 立绘 / 苹果这两件画布状态的读写也走门面：换配色、改大小、吃苹果都要碰到
    @property
    def sprite_item(self):
        return self.sprite.item

    @sprite_item.setter
    def sprite_item(self, value):
        self.sprite.item = value

    @property
    def sprite_photo(self):
        return self.sprite.photo

    @sprite_photo.setter
    def sprite_photo(self, value):
        self.sprite.photo = value

    @property
    def food_item(self):
        return self.sprite.food_item

    @food_item.setter
    def food_item(self, value):
        self.sprite.food_item = value

    @property
    def clips(self):
        return self.sprite.clips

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
                self.loot_sys.go()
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
                self.loot_sys.target = None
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
            self.y, self.vy = fall_step(self.y, self.vy, dt, self.ui)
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
            prev_feet = self.y + h
            self.jz, self.jv = jump_step(self.jz, self.jv, dt, self.zoom)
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
        elif m in ("sleep", "eat", "pet", "transform", "roll", "curl", "attack", "pickup"):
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
        self.loot_sys.tick_bob(t)
        self.loot_sys.tick_pickups(t)   # 吸附飞行每帧都要走，别跟着浮动那 0.1s 的节流
        if self.loot and not self.dragging and not fighting \
                and self.mode in ("idle", "walk", "run", "land"):
            # 打着的时候不弯腰捡钱：以前这一句让「最后一箭正好在脚边」的硬币
            # 在战斗中就被顺手收走，收尾就看不到「先捡再挥」了（测试也随机翻车）
            self.loot_sys.check_pickup()

        # ---- 数值衰减 ----
        if time.time() - self.last_decay > 20:
            self.last_decay = time.time()
            self.hunger = max(0.0, self.hunger - 0.6)
            target_mood = 45 + self.hunger * 0.4
            self.mood += (target_mood - self.mood) * 0.06

        # ---- 绘制 ----
        self.sprite.draw(t)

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
