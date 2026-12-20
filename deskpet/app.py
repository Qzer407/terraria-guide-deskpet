# -*- coding: utf-8 -*-
"""向导桌宠 —— 《泰拉瑞亚》的向导住在 Windows 桌面上。

功能：
  · 无边框、透明、置顶、可拖拽的窗口，桌面上只有角色本身
  · 自主散步、转身、缩成一团、打滚、跳跃、睡觉
  · 三套配色、三档大小 + 自定义系数、跟随鼠标、开机自启
  · 接管操控：A/D 移动 · 空格跳 · 左键朝鼠标射箭
  · 随机事件：蓝史莱姆上门，向导射箭还击
  · 饱食度 / 心情 / 亲密度随时间变化，自动存档

运行：pythonw main.py
"""
from __future__ import annotations

import ctypes
import math
import os
import random
import sys
import time
import tkinter as tk

from PIL import ImageFont

import deskpet.config as og
import deskpet.hotkey as hotkey
import deskpet.input_hook as input_hook
import deskpet.art as pet_art
import deskpet.appearances as appearances
import deskpet.character as character
import deskpet.win32 as win32
from deskpet import (action_priority, bestiary as bestiary_mod, boss_hotkey,
                     buffs as buffs_mod, crash,
                     death_text, fx, inventory as inventory_mod, loot, perch,
                     scaling, scenes, sfx, simclock, sprite, states, state_schema,
                     store, timebase, visibility, world)
from deskpet.eye_helper import PlayerEyeHelper
from deskpet.body import jump_takeoff
from deskpet.loot import (ITEM_GRAB_RANGE, ITEM_GRAB_SPEED,
                          ITEM_GRAB_SPEED_MAX, ITEM_PULL_SPEED_X,
                          LOOT_LIFE, LOOT_MAX)
from deskpet.scenes import bunny as bunny_scene
from deskpet.combat import melee as melee_mod
from deskpet.combat import minion as minion_mod
from deskpet.scenes import fishing as fishing_scene
from deskpet.scenes import grave as grave_scene
from deskpet.scenes import mining as mining_scene
from deskpet.scenes import nymph, slime as battle, tree as chop_scene
from deskpet.ui import actions, menu, terraria_widgets
from deskpet.ui import terraria_theme as ui_theme
from deskpet.ui.terraria_dialogs import show_dialog
from deskpet.win32 import (KEY, cursor_pos, enable_dpi_awareness,
                           foreground_window, make_noactivate, single_instance,
                           virtual_screen, window_rect, work_area)

# 测试和工具脚本一直按 `from deskpet.app import PICKUP_CLIP` 这么用，
# 这些名字只是从各子系统重新导出，本模块内部不再自己算第二份。
__all__ = [
    "DeskPet", "main", "enable_dpi_awareness", "window_rect", "PET_BASE",
    "HEADROOM", "ITEM_GRAB_RANGE", "ITEM_GRAB_SPEED",
    "ITEM_GRAB_SPEED_MAX", "ITEM_PULL_SPEED_X", "LOOT_MAX", "LOOT_LIFE",
]

PET_BASE = 64           # 画布基准（**游戏像素**）：56/0.875，和 art.BASE 同源
HEADROOM = 26.667       # 角色上方留给粒子和气泡的空间（游戏像素 = 100/3.75）
TAIL_ROOM = 0           # 底部留白
# 挥斧时窗口临时加宽 / 加高（游戏像素）。立绘那 64x64 的一格只有左右各 12 格空，
# 原版斧子 28 格长，绕握把抡到收势那帧必然出格 —— 原版是画在世界里不裁，
# 桌面宠物只能把窗口临时撑开。身体位置不动，砍完就收回去。
CHOP_PAD_X = 14
CHOP_PAD_TOP = 10
# 雀杖（38x38 原版物品图）useStyle=1 抬手挥杖时会甩到头顶上方：
# 按立绘 56 帧高的同一把尺子，顶部要留 26 游戏像素才不被窗口裁掉。
STAFF_PAD_X = 14
STAFF_PAD_TOP = 26

# 档位 = **世界缩放**：1.0 就是原版 100%（1 游戏像素 = 1 桌面像素，
# 1920 宽的屏正好放 120 格，角色 56 桌面像素高）。
# 菜单只保留「小 / 中 / 大」三档：小=原最小(1.0)、中=原中等(3.75)、大=原大(4.95)；
# 其余大小由「自定义」面板用同一套世界系数连续调整。
SIZES = {"小": 1.0, "中": 3.75, "大": 4.95}
CUSTOM_SCALE = "自定义"
CUSTOM_SCALE_MIN = 0.5
CUSTOM_SCALE_MAX = 8.0
CUSTOM_SCALE_STEP = 0.1
_LEGACY_NAMED_SIZES = {"芝麻": 1.0, "袖珍": 1.575, "迷你": 2.1,
                       "小": 2.7, "中": 3.75, "大": 4.95}


def clamp_custom_scale(value) -> float:
    """自定义系数夹在可渲染范围内，并保留两位小数。"""
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = SIZES["小"]
    if not math.isfinite(v):
        v = SIZES["小"]
    return round(max(CUSTOM_SCALE_MIN, min(CUSTOM_SCALE_MAX, v)), 2)


def normalize_scale_state(state: dict):
    """把老存档的档位名迁到「小 / 中 / 大 / 自定义」，返回 (name, custom)。"""
    try:
        version = int(state.get("scale_version", 1))
    except (TypeError, ValueError):
        version = 1
    raw_name = state.get("scale_name")
    custom_raw = state.get("scale_custom")
    if raw_name is None:
        name = "小"
    elif version < 2:
        name = raw_name
        if name == "芝麻":
            name = "小"
        elif name in _LEGACY_NAMED_SIZES and name not in ("中", "大"):
            custom_raw = _LEGACY_NAMED_SIZES[name]
            name = CUSTOM_SCALE
        elif name not in SIZES and name != CUSTOM_SCALE:
            name = "小"
    else:
        name = raw_name
    if name not in SIZES and name != CUSTOM_SCALE:
        name = "小"
    if custom_raw is None:
        base = SIZES["小"] if name == CUSTOM_SCALE else SIZES.get(name, SIZES["小"])
    else:
        base = custom_raw
    return name, clamp_custom_scale(base)

# 随机场景的间隔不在这里了：看 `deskpet/scenes/__init__.py` 的 RULES
# （每场戏带自己的 first / gap，加场景只改那张表）

# ---- 「随机生成」能勾选的生物 ----
# 菜单「事件 → 随机生成」下面挂的就是这张表，勾上的才进随机池。
# key 用 mobs.SPECS 里的键（史莱姆 / 僵尸），或者场景自己的名字（迷失女孩 / 兔子）。
SPAWN_KINDS = (("slime", "史莱姆"), ("zombie", "僵尸"),
               ("lost_girl", "迷失女孩"), ("bunny", "兔子"))
SPAWN_LABELS = dict(SPAWN_KINDS)

# 跟随鼠标时的步态门限（屏幕像素）：太远就跑，够近了走回去，中间留迟滞
FOLLOW_RUN_GAP = 300.0
FOLLOW_WALK_GAP = 200.0

# 拖到窗口顶边松手时，脚底离顶边多近算「落在上面了」（屏幕像素，会乘 ui）
ATTACH_TOL = 64.0

# 按住之后要走多远才算「拖」，不到就只当是点击（屏幕像素，会乘 ui）。
# 光标分离是触屏/触控板时代的通用做法：按下本身不该有任何位移。
# 取 10 而不是 5：人手「点一下」的时候光标也会飘 3~6 像素（实测触摸板更大），
# 5 像素的门槛会被当成拖动，窗口跟着走一下 —— 现场反馈就是这个。
DRAG_START_PX = 10.0

# 受击：动作时长 / 无敌时间 / 被击退多远、退多久。
# 受击动作时长（后仰那一下），不是无敌帧。
HURT_TIME = 0.34
# 玩家无敌帧：原版默认 2/3 秒 = 40 tick（中文 wiki《伤害》、teemo.dev 系统拆解表）。
# 不设无敌的话两只怪贴上来会一秒扣七八下心情，看着像坏了。
INVULN_TIME = 40.0 / 60.0
KNOCK_DIST = 9.0        # 游戏像素：退半步（乘 k 换成桌面像素）
KNOCK_TIME = 0.16       # 这段位移摊到多少秒里，摊完就停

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
        # 存档字段全部校验/回退：坏 state.json 不能在启动阶段把进程搞崩。
        self.state = state_schema.sanitize_state(state)
        state = self.state
        self.root = tk.Tk()
        self.root.withdraw()
        # 回调里的异常别静悄悄烂掉：windowed 打包没有 stderr，一旦某条 after 链
        # 抛异常断掉，画面就定格在那里（怪不走、动作不结束），用户只看到「卡住」。
        # 这里把 traceback 追加进 %APPDATA%\DeskPet\crash.log。
        self.root.report_callback_exception = self._log_callback_error
        self.ui = max(1.0, self.root.winfo_fpixels("1i") / 96.0)

        self.root.overrideredirect(True)
        self.root.attributes("-topmost", bool(state.get("topmost", True)))
        self.root.config(bg=KEY)
        try:
            self.root.wm_attributes("-transparentcolor", KEY)
        except Exception:
            pass

        self.scale_name, self.scale_custom = normalize_scale_state(state)
        state["scale_name"] = self.scale_name
        state["scale_custom"] = self.scale_custom
        state["scale_version"] = 2
        self.zoom = self.scale_factor * self.ui
        # 全局缩放接口：所有可视化/面板统一从这里取 k、px、font，换档时 notify()
        self.scale_api = scaling.GlobalScale(self)
        # 老板键显隐接口：各模块建 Toplevel 后都要向它登记（必须在其它子系统之前创建）
        self.boss_api = visibility.BossVisibility(self)
        # 睡姿 / Zzz 位置固定用代码默认值，不再提供现场微调入口
        self.pad = 0            # 挥斧时窗口左右各撑开的像素（平时 0）
        self.pad_bottom = 0     # 脚底下面给道具（镐头挥到地面线以下）多留的一截
        self.pad_top = 0        # 同上，往头顶多留的高度

        W, H = self._win_size()
        self.canvas = tk.Canvas(self.root, width=W, height=H, bg=KEY,
                                highlightthickness=0, bd=0, cursor="hand2")
        self.canvas.pack()

        # 位置：按存档坐标（无效则主屏右侧）找所在显示器，按该屏工作区夹取
        vl, vt, vr, vb = virtual_screen()
        raw_x = state.get("x")
        raw_y = state.get("y")
        valid_saved = False
        if isinstance(raw_x, (int, float)) and isinstance(raw_y, (int, float)):
            valid_saved = (vl - W < raw_x < vr + W) and (vt - H < raw_y < vb + H)
        if valid_saved:
            probe_x, probe_y = float(raw_x) + W / 2.0, float(raw_y) + H / 2.0
        else:
            pw = work_area()
            probe_x = (pw[0] + pw[2]) / 2.0
            probe_y = (pw[1] + pw[3]) / 2.0
        mon_rect, work_rect, _hmon = win32.monitor_info_at(probe_x, probe_y)
        self.monitor_rect = mon_rect
        self.work_rect = work_rect
        self.ground = work_rect[3] - int(2 * self.ui)   # 留一点地面余量，避免脚被屏幕边缘裁掉
        wl, wt, wr, wb = work_rect
        if valid_saved:
            x, y = float(raw_x), float(raw_y)
        else:
            x = wr - W - int(150 * self.ui)
            y = self.ground - H
        self.x = float(max(wl, min(x, wr - W)))
        self.y = float(max(wt, min(y, max(wt, self.ground - H))))
        self.root.geometry(f"{W}x{H}+{int(self.x)}+{int(self.y)}")
        self._dpi_checked_at = 0.0
        self._hidden_since = None

        # 角色状态机
        self.mode = "idle"          # idle / walk / drag / fall / land / sleep / eat / pet
        self.mode_t0 = timebase.now()
        self.mode_until = 0.0
        self.dir = 1
        self.vx = 0.0
        self.vx_tick = 0.0       # 原版玩家水平速度（游戏 px/tick，Player.cs runAcceleration）
        self.vy = 0.0
        self.target_x = self.x
        # 原版 PlayerEyeHelper：每 tick 驱动眼皮帧（眨眼由它决定，不再随机计时）
        self.eye_helper = PlayerEyeHelper()
        self.sim_clock = simclock.SimClock()
        self._eye_accum = 0.0
        self.next_guard = 0.0          # 下一次「显示自愈」检查的时刻
        self.next_wander = timebase.now() + random.uniform(9, 18)
        self.hover = False
        self.hover_since = 0.0
        self.dragging = False
        self.drag_moved = False
        self.drag_grab = (0, 0)
        self.press_pos = (0, 0)
        self.follow = state_schema.safe_bool(state.get("follow", False), False)
        # 多外观档案（皮肤 → 我的外观）：先建表并同步给渲染层，再由 form 决定激活项
        self.appearances = appearances.AppearanceStore.from_state(state)
        self.appearances.sync_registry()
        form = state.get("form", "ash")
        self.form = pet_art.LEGACY_FORMS.get(form, form) if isinstance(form, str) else "ash"
        if appearances.is_form(self.form):
            pid = appearances.id_from_form(self.form)
            if pid is None or not self.appearances.has(pid):
                self.form = "ash"      # 外观档案被删/坏 id：退回内置玩家
        elif not pet_art.form_ok(self.form):
            self.form = "ash"          # 皮肤文件夹被删了：退回向导
        # 老存档把 custom 角色迁移成了外观 1：当时停在 ash 就恢复成该外观
        if (self.form == "ash" and self.appearances.legacy_migrated_id
                and self.appearances.has(self.appearances.legacy_migrated_id)):
            self.form = appearances.form_for(self.appearances.legacy_migrated_id)
        if appearances.is_form(self.form):
            pid = appearances.id_from_form(self.form)
            self.appearances.active_id = pid
            prof = self.appearances.get(pid)
            self.character = prof["character"].copy().sanitize()
            self.character.custom = True
        else:
            self.appearances.active_id = None
            # 内置皮肤各自独立，使用自己的默认配色预设，不套用自定义外观
            self.character = character.Character.default(
                self.form if self.form in pet_art.FORMS else "ash",
                custom=False)
        character.set_current(self.character)
        self._appearance_t0 = timebase.now()
        self.sprite = sprite.SpriteView(self)
        self.particles = []
        self.food_item = None
        self._click_job = None
        self._fleeing = False

        # 掉落物：怪死后掉在地上的钱币 / 战利品，向导会自己走过去捡
        # （账本和拾取动画都在 deskpet/loot.py）；史莱姆凝胶等缺现成贴图的掉落未实现
        self.loot_sys = loot.LootSystem(self)
        self.perch_sys = perch.PerchSystem(self)
        # 背包：10×5 主背包 + 钱币/弹药/垃圾桶；旧整数字段由 from_state 迁移。
        # pet.coins/apples/... 变成转发到背包的 property，底下一份数据源。
        self.inventory = inventory_mod.Inventory.from_state(
            state, legacy=state)
        # 增益/减益计时（原版 buffType/buffTime，60Hz tick）：目前接入 Well Fed 26
        self.buffs = buffs_mod.Buffs(state.get("buffs"))
        self.bestiary = bestiary_mod.Bestiary(state.get("bestiary"))
        # 音效：Windows 自带 winsound 放原版 wav，关掉就彻底不出声
        self.sound_on = state_schema.safe_bool(state.get("sound_on", True), True)
        sfx.set_enabled(self.sound_on)

        # 站到窗口标题栏上：perch 是当前站着的窗口，_hop 是一次跳跃的插值
        self.perch = None
        self._hop = None
        self.next_perch = timebase.now() + random.uniform(35, 80)
        self.next_doze = timebase.now() + random.uniform(60, 150)   # 自己犯困的骰子

        # 接管操控：A/D 移动 · 空格跳 · 左键朝鼠标射箭
        self.takeover = False
        self.keys = set()
        self.jz = 0.0            # 离地高度
        self.jv = 0.0            # 竖直速度
        self.jump_hold = 0.0     # 原版 jumpHeight 剩余保持 tick（15）
        self.attack_until = 0.0
        self.next_shot = 0.0
        self._jump_queued = False
        self._down_queued = False    # 接管时按 S：从平台上下去
        self._click = None
        self._auto_walk = False      # 菜单点的散步 / 跑：接管时也让路，一动手就交还
        self._follow_walk = False    # 这段走是跟鼠标走出来的：跟着走的下一帧还得认它
        # 受击：无敌到什么时候（perf_counter）、还剩多少击退距离、往哪边退
        self.invuln_until = 0.0
        self.knock_left = 0.0
        self.knock_dir = 1.0
        self.knock_speed = 0.0
        self._last_killer = None     # 最近一次受击来源（mob.spec.key），写墓碑死亡文字用
        self._last_hit_dir = 0       # 致死那一下的 hitDirection（墓碑水平初速用）
        # 战斗生命：木套装玩家口径 100 HP、防御 3；归零进入死亡 → 墓碑 → 离场 → 复活
        self.max_hp = og.GUIDE_MAX_HP
        self.hp = self.max_hp
        # 玩家魔力：原版初始 20（每颗魔力星 20），暂不参与施法，供原版背包面板显示。
        self.max_mana = og.PLAYER_BASE_MANA
        self.mana = self.max_mana
        # 动作优先级闸门：玩家动作 > 打怪 > 挖墓碑 > 拾取 > 自发动作。
        # 见 action_priority.py 顶部那张表；所有会「抢人」的来源都过它。
        self.gate = action_priority.Gate()
        self.alive = True
        self.revive_at = 0.0
        # 复活点（原版床 / SpawnX,SpawnY 语义）：上次睡觉的位置（中心 x、脚底 y）。
        # 没睡过床则为 None，复活时从屏幕正中间生成再掉下来。
        raw_spawn = state.get("sleep_spawn")
        self.sleep_spawn = None
        if isinstance(raw_spawn, dict):
            try:
                self.sleep_spawn = {"x": float(raw_spawn["x"]),
                                    "y": float(raw_spawn["y"])}
            except (KeyError, TypeError, ValueError):
                self.sleep_spawn = None
        self.tombstone = None          # 墓碑画布项（死亡期间立在脚下）
        self.death_x = 0.0
        self.death_y = 0.0
        self.hook = input_hook.InputHook(self._on_key, self._on_click)
        # 老板键：快捷键可在「设置 → 老板键」里改，配置落存档。走系统
        # RegisterHotKey（boss_hotkey.py），不再常驻全局键盘钩子；低级键鼠钩子
        # 只在接管操控打开时安装（见 _toggle_takeover），关闭接管立即卸载。
        self.hotkey = hotkey.normalize(state.get("hotkey", hotkey.DEFAULT_HOTKEY))
        self.boss_api.add_listener(self._on_boss_visibility)
        self._boss_pressed = False
        self._boss_hotkey_suspended = False
        self._no_global_hotkey = bool(state.get("_test_no_global_hotkey", False))
        self.boss_listener = boss_hotkey.BossHotkeyListener(self._on_boss_hotkey)
        if not self._no_global_hotkey:
            if not self.boss_listener.start(self.hotkey):
                crash.log_error("老板键注册", "RegisterHotKey 失败，快捷键 %s 可能被占用" % hotkey.pretty(self.hotkey))

        # ---- 随机场景（剧本）----
        # 用哪个场景、多久来一次，全在 scenes.RULES 那张表里。这里只负责建实例，
        # 并按表上的 first 时间窗给出「第一次什么时候来」
        self.battle = battle.BattleScene(self)
        self.event = nymph.NymphEvent(self)
        # 雀杖 / 雀宝宝（原版 ItemID 4281、ProjectileID 759、BuffID 216）：
        # 老档第一次升级时补发一把雀杖并记位，之后和原版一样：只要背包里有雀杖，
        # 启动 / 复活就 AutoFinchStaff 自动召出；死了随主人一起消失。
        self._finch_granted = state_schema.safe_bool(
            state.get("finch_staff_granted", False), False)
        if not self._finch_granted:
            if self.inventory.count_main("finch_staff") > 0:
                self._finch_granted = True
            elif self.inventory.add("finch_staff", 1) > 0:
                self._finch_granted = True
            # 背包 50 格全满时不记位，下次腾出空位再补发
        # 初始武器补齐并摆进快捷栏 1/2/3：铜短剑、木弓、雀杖
        # （老档第一次升级时执行一次；之后玩家自己拖动换位不再重置）
        self.inventory.ensure_starter_kit()
        self.minion = minion_mod.FinchMinion(self)
        self.minion.auto_finch_staff()
        # 近战挥刺（原版铜短剑 ProjectileID 938 / AI_161）
        self.melee = melee_mod.MeleeSystem(self)
        # 砍树：菜单点的一次性动作，不进 RULES（它不是敌人，是「他在干活」）
        self.chop = chop_scene.ChopTree(self)
        # 兔子：桌面上的原版小动物，不打架，纯溜达
        self.bunny = bunny_scene.Bunny(self)
        # 钓鱼 / 挖矿：菜单点的一次性动作，和砍树一样不进 RULES
        self.fishing = fishing_scene.Fishing(self)
        self.mining = mining_scene.Mining(self)
        # 墓碑：死亡时从死亡点抛出（抛出→弹跳→找 2 格宽平地放下，见 scenes/grave.py）
        self.graveyard = grave_scene.Graveyard(self)
        self.grave = grave_scene.Tombstone(self)
        self.grave_dig = grave_scene.GraveDig(self)
        self.next_scene = {}
        # 「事件 → 随机生成」勾了哪些生物，决定哪场戏会自己开。
        # 存档里有 spawn_pool 就用它；老存档只有三个老开关，按老开关反推池子，
        # 这样升级之后行为不变（以前默认三个都开 → 四只都进池）。
        raw_pool = state.get("spawn_pool")
        if isinstance(raw_pool, (list, tuple)):
            self.spawn_pool = {k for k in raw_pool if k in SPAWN_LABELS}
        else:
            self.spawn_pool = set()
            if bool(state.get("battle_on", True)):
                self.spawn_pool |= {"slime", "zombie"}
            if bool(state.get("event_on", True)):
                self.spawn_pool.add("lost_girl")
            if bool(state.get("bunny_on", True)):
                self.spawn_pool.add("bunny")
        self._sync_spawn_flags()
        # 「随机生成」的勾选面板（不是三级菜单：见 open_spawn_panel 的注释）
        self.pool_vars = {}
        self._ensure_pool_vars()
        self.spawn_panel = None
        self._panel_t0 = 0.0
        for _rule in scenes.RULES:
            self.next_scene[_rule.key] = timebase.now() + random.uniform(*_rule.first)

        # 数值。hunger/mood/intimacy 是桌宠养成条，原版玩家无此状态概念，
        # 初始值与衰减/增减幅度均为桌宠自造，非原版数值，列入待评估。
        self.hunger = state_schema.safe_float(state.get("hunger", 80), 80.0, 0.0, 100.0)
        self.mood = state_schema.safe_float(state.get("mood", 82), 82.0, 0.0, 100.0)
        self.intimacy = state_schema.safe_float(state.get("intimacy", 0), 0.0)
        self.last_save = timebase.now()
        self.last_decay = timebase.now()
        # 菜单「天气 → 雨天」点出来的手动雨：到点自己停，不改世界的真天气
        self._rain_until = 0.0

        self._build_menu()
        self._bind_events()
        self.root.deiconify()
        self.root.update_idletasks()
        try:
            for hwnd in (self.root.winfo_id(), int(self.root.frame(), 16)):
                make_noactivate(hwnd)
        except Exception:
            pass

        self.t0 = timebase.now()
        self.next_tick = self.t0
        self.tick()
        self.root.after(900, self._prebake)

    # ------------------------------------------------------------------ #
    # 基础几何
    # ------------------------------------------------------------------ #
    # 旧整数字段门面：实际数据全部存进 self.inventory，赋值按物品扣除/补齐。
    # 这样老代码（喂食、场景、测试）继续用 pet.apples/pet.coins 也不会出现两份账。
    def _inv_count(self, item_id):
        inv = getattr(self, "inventory", None)
        return inv.count_main(item_id) if inv is not None else 0

    def _inv_set_count(self, item_id, value):
        inv = getattr(self, "inventory", None)
        if inv is None:
            return
        try:
            n = max(0, int(value))
        except (TypeError, ValueError, OverflowError):
            n = 0
        cur = inv.count_main(item_id)
        if n > cur:
            inv.add(item_id, n - cur)
        elif n < cur:
            inv.remove(item_id, cur - n)

    @property
    def coins(self) -> int:
        inv = getattr(self, "inventory", None)
        return inv.coin_value() if inv is not None else 0

    @coins.setter
    def coins(self, value):
        inv = getattr(self, "inventory", None)
        if inv is not None:
            inv.set_coin_value(value)

    @property
    def apples(self) -> int:
        return self._inv_count("apple")

    def use_inventory_item(self, item_id: str) -> bool:
        """使用背包物品（原版「手持物品按左键」语义的统一入口）。

        桌宠没有单独的「双击使用」：切快捷栏 1/2/3 再左键才是原版使用方式。
        这里只保留给脚本 / 旧调用：按 item_id 在鼠标位置使用该武器。
        """
        inv = getattr(self, "inventory", None)
        if inv is None or inv.count_main(item_id) <= 0:
            return False
        try:
            tx, ty = cursor_pos()
        except Exception:
            w, _ = self._win_size()
            tx, ty = self.x + w + 40.0, self.y + 40.0
        if item_id == "finch_staff":
            mn = getattr(self, "minion", None)
            # 原版 SpawnMinionOnCursor：在光标处生成雀宝宝（36 tick 冷却）
            return bool(mn.use_finch_staff(at=(tx, ty)) if mn is not None else False)
        if item_id == "copper_shortsword":
            melee = getattr(self, "melee", None)
            return bool(melee.attack(tx, ty) if melee is not None else False)
        # 其他物品（木弓等）不走这个旧入口
        return False

    @apples.setter
    def apples(self, value):
        self._inv_set_count("apple", value)

    @property
    def fish(self) -> int:
        return self._inv_count("bass")

    @fish.setter
    def fish(self, value):
        self._inv_set_count("bass", value)

    @property
    def crates(self) -> int:
        return self._inv_count("crate")

    @crates.setter
    def crates(self, value):
        self._inv_set_count("crate", value)

    @property
    def stones(self) -> int:
        return self._inv_count("stone")

    @stones.setter
    def stones(self, value):
        self._inv_set_count("stone", value)

    @property
    def ores(self) -> int:
        return self._inv_count("copper_ore")

    @ores.setter
    def ores(self, value):
        self._inv_set_count("copper_ore", value)

    @property
    def tombstones(self) -> int:
        return self._inv_count("tombstone")

    @tombstones.setter
    def tombstones(self, value):
        self._inv_set_count("tombstone", value)

    @property
    def k(self) -> float:
        """1 游戏像素等于多少桌面像素（含 DPI）。长度换算一律走这里，
        不要直接乘 zoom —— zoom 是「世界缩放」，两者只在 DENSITY=1 时数值相等。

        实际数值由全局缩放接口 `self.scale_api.k` 提供，保持旧调用兼容。
        """
        return self.scale_api.k

    def _win_size(self):
        w = int(PET_BASE * self.k) + 2 * self.pad
        return w, int((PET_BASE + HEADROOM) * self.k)

    def _win_h(self) -> int:
        """**真实窗口高度** = 脚底那一截 + 脚下留白（`pad_bottom`）。

        `_win_size()` 的高度语义一直是「窗口顶到脚底」，怪、箭、粒子、
        落脚线全按它算，别动。挖矿 / 挖碑时镐头会挥到脚底下那条地面线以下，
        得单独在脚底下面多留一截，那块只给道具用，不算进落脚距离。
        """
        return self._win_size()[1] + self.pad_bottom

    def art_size(self) -> int:
        """立绘那一格的边长（不含挥斧留边）。"""
        return int(PET_BASE * self.k)

    def ui_px(self, value: float) -> int:
        """兼容门面：等价于 `self.scale_api.px(value)`。"""
        return self.scale_api.px(value)

    def ui_font(self, pt: float, weight: str | None = None):
        """兼容门面：等价于 `self.scale_api.font(pt, weight)`。"""
        return self.scale_api.font(pt, weight)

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

    def spawn_line(self):
        """刷怪那条线：(脚底 y, 左界, 右界)。

        站在任务栏 / 窗口上时，怪就刷在那块平台的顶面上、横向夹在平台两个边
        之间 —— 以前「站平台上不刷怪」一解除，怪会从屏幕边上的半空里走过来。
        """
        feet = float(self.stand_feet())
        if self.perch is not None:
            rect = win32.window_rect(self.perch["hwnd"])
            if rect is not None:
                return feet, float(rect[0]), float(rect[2])
        vl, vt, vr, vb = virtual_screen()
        return feet, float(vl), float(vr)

    def _direction_owner(self):
        """这一帧谁在用这个人的手脚。从上往下取第一个有人的那层：

            接管时（有操作）＞ 动作 ＞ 向导AI ＞ 接管时（无操作）＞ 跟随

        * 动作 = 菜单点的一次性动作（摸头 / 投喂 / 捡东西 / 蜷缩 / 打滚 / 睡觉 /
          射箭 / 捡钱），以及散步、跑这两个「自己走」的整段
        * 向导AI = 战斗、事件（含走向迷失女孩）、走位、捡东西的目标、瞎逛
        * 跟随鼠标排在最后：他自己有事就一律让路，只在真没事干的时候才接管方向
        """
        if self.takeover and states.input_pressed(self):
            return "input"
        if states.owns_action(self):
            return "action"
        if (self.battle.active or self.event.active or self._fleeing
                or self._auto_walk or self.loot_sys.target is not None
                or self.loot_sys.in_reach()):
            return "ai"
        if self.takeover:
            return "takeover"
        return "follow"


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
        """菜单内容在 ui/menu.py；这里只留在 __init__ 里的调用点。"""
        menu.build_menu(self)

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
            keys = [k for k, _ in pet_art.all_forms()]
            i = keys.index(self.form) if self.form in keys else 0
            self.switch_form(keys[(i + 1) % len(keys)])

    def on_menu(self, event):
        # 菜单一弹出来，前台窗口可能就变成自己了；先把它记下来，菜单里的
        # 「跳上窗口」才有目标可站
        self.perch_sys.fg_before_menu = foreground_window()
        self._close_spawn_panel()      # 右键重新开菜单时，旧的勾选面板先收掉
        self._close_scale_panel()
        # 菜单往下、往右挪一点，张开时光标不会正好压在第一个菜单项上，
        # 免得“点一下想关掉菜单”反而选中了「配色」「大小」。
        try:
            self.menu.tk_popup(event.x_root + 6, event.y_root + 18)
        finally:
            self.menu.grab_release()

    def on_enter(self, _e=None):
        self.hover = True
        self.hover_since = timebase.now()

    def on_leave(self, _e=None):
        self.hover = False

    def on_press(self, event):
        if self.takeover:
            return
        self.dragging = True
        self.drag_moved = False
        self.jz = 0.0
        self.jv = 0.0
        self.jump_hold = 0.0
        self.drag_grab = (event.x_root - self.x, event.y_root - self.y)
        self.press_pos = (event.x_root, event.y_root)
        self.vx = self.vy = 0.0
        self.vx_tick = 0.0

    def on_drag(self, event):
        if self.takeover or not self.dragging:
            return
        if not self.drag_moved:
            # 阈值之前一个像素都不搬：这是「点一下」和「拖一下」的分界线。
            limit = DRAG_START_PX * self.ui
            if (abs(event.x_root - self.press_pos[0]) <= limit
                    and abs(event.y_root - self.press_pos[1]) <= limit):
                return
            self.drag_moved = True
            # 越过阈值这一刻把基准重新锚在当前鼠标与窗口的位置上，
            # 窗口就不会因为「攒了几像素」而瞬移一下
            self.drag_grab = (event.x_root - self.x, event.y_root - self.y)
        nx = event.x_root - self.drag_grab[0]
        ny = event.y_root - self.drag_grab[1]
        self.x, self.y = float(nx), float(ny)
        self._place()
        if self.mode != "drag":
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
            # 保底：单击不该停在「被拎起来」那个姿势上，万一还是被切成了 drag 就放回来
            if self.mode == "drag":
                self.set_mode("idle")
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
        self.mode_t0 = timebase.now()
        self.mode_until = self.mode_t0 + duration if duration else 0.0
        # 菜单点的「散步 / 跑」才带这个标记：接管主循环凭它区分
        # 「动作在走」和「玩家按着方向键走出来的 walk」，别让一松手还顺着旧目标走
        if mode not in ("walk", "run", "turn"):
            self._auto_walk = False
        # 站住 / 睡觉 / 摸摸头等原地动作：清掉残留水平速度，别边睡边滑行
        if mode in ("idle", "sleep", "eat", "pet", "transform", "roll",
                    "curl", "chop", "mine", "fish", "drag", "turn"):
            self.vx_tick = 0.0
            self.vx = 0.0

    def now(self):
        return timebase.now()

    @property
    def scene(self):
        """当前在打的那一层：宁芙事件优先，否则史莱姆场。

        接管时点左键射箭要射在**正在用**的那一层的画布上，
        以前写死 `self.battle.shoot_at`，宁芙战里射出去的箭画在另一层，打不到她。
        """
        return self.event if self.event.active else self.battle

    def _speed(self):
        """像素/秒。玩家基础走速 3.0 px/tick（11.36 格/s = 15 mph，[wiki] Movement speed）。
        Well Fed 原版 moveSpeed +20%（Player.cs L12626）。"""
        boost = 1.0 + self.buffs.stats().get("move_speed", 0.0)
        return og.v(og.TOWN_VMAX, self.zoom) * boost

    def step_run_x(self, control, dt, on_ground: bool = True):
        """按原版 Player.cs 水平移动逻辑走一小步（游戏 60Hz tick）。

        - 加速：runAcceleration = 0.08 px/tick²（moveSpeed 加成同时乘给加速度与上限）
        - 松手：地面 runSlowdown = 0.2 px/tick²，空中减半
        - 反向：先按 runSlowdown 刹住反向速度，再按 runAcceleration 加速
        - 上限：maxRunSpeed = 3.0 px/tick（moveSpeed 加成后 ×1.2 = 3.6）
        """
        try:
            control = int(control)
        except (TypeError, ValueError):
            control = 0
        control = -1 if control < 0 else (1 if control > 0 else 0)
        boost = 1.0 + self.buffs.stats().get("move_speed", 0.0)
        vmax = og.PLAYER_VMAX * boost
        accel = og.PLAYER_RUN_ACCEL * boost
        slow = og.PLAYER_RUN_SLOWDOWN
        ticks = max(0.0, min(float(dt), 0.25)) * 60.0
        v = float(getattr(self, "vx_tick", 0.0))
        while ticks > 1e-9:
            s = 1.0 if ticks >= 1.0 else ticks
            ticks -= s
            if control < 0 and v > -vmax:
                if v > slow:
                    v -= slow * s
                v -= accel * s
                if v < -vmax:
                    v = -vmax
            elif control > 0 and v < vmax:
                if v < -slow:
                    v += slow * s
                v += accel * s
                if v > vmax:
                    v = vmax
            elif control == 0:
                sl = slow if on_ground else slow * 0.5
                if v > sl:
                    v -= sl * s
                elif v < -sl:
                    v += sl * s
                else:
                    v = 0.0
            self.x += og.v(v, self.zoom) * s / 60.0
        self.vx_tick = v
        self.vx = og.v(v, self.zoom)
        return self.x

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
        ax, ay = pet_art.hand_tip(pet_art.ATTACK_FRAME, self.form)
        # 持弓帧走原版玩家骨架，锚点是 Player_0 原生朝右坐标（见 HAND_OVERRIDE）；
        # 朝左时整帧镜像，手也跟着翻。以前按向导帧表一律当原生朝左，结果左右反了。
        if self.dir < 0:
            ax = 1.0 - ax
        top = h - w                      # 立绘顶边在窗口里的 y（立绘宽高相等）
        return self.x + ax * w, self.y + top + ay * w + int(round(2 * self.k))

    def hit_by_mob(self, dx=0.0, damage=None, killer=None):
        """被怪打到（近战扑中 / 箭射中）：后仰、被击退、半秒无敌、按防御扣血。

        dx 是伤害来源相对人中心的水平偏移（>0 表示从右边来），用来决定往哪边退。
        damage 是攻击原值；实际承伤 = reduce_incoming（Classic 减半口径，保底 1）。血归零进死亡流程。
        killer 是打死人的怪 key（mob.spec.key），记进墓碑 miscText 的死亡信息。
        """
        if not self.alive:
            return False
        if self.mode in ("drag", "fall") or self.takeover:
            return False
        now = timebase.now()
        if now < self.invuln_until:
            return False              # 无敌帧里的后续伤害直接吞掉
        attack = og.GUIDE_CONTACT_DMG if damage is None else damage
        defense = og.GUIDE_DEFENSE + self.buffs.stats().get("defense", 0.0)
        net = og.reduce_incoming(attack, defense)
        self._last_killer = killer
        self._last_hit_dir = -1 if dx >= 0 else 1
        # 原版：默认 40 tick(0.667s)；只擦到保底 1 点的伤害，无敌帧减半为 20 tick(0.33s)。
        iframe = INVULN_TIME * (0.5 if net <= 1 else 1.0)
        self.invuln_until = now + iframe
        if self.mode == "sleep":
            self.wake("挨打")          # 睡着被打，先醒
        self.eye_helper.blink_because_player_got_hurt()
        self.set_mode("hurt", HURT_TIME)
        self.dir = 1 if dx >= 0 else -1        # 面朝攻击来的方向，后仰才朝外
        self.knock_left = og.dist(KNOCK_DIST, self.zoom)
        self.knock_dir = -1.0 if dx >= 0 else 1.0
        self.knock_speed = self.knock_left / KNOCK_TIME
        self.hp -= net
        fx.hit_spark(self, dx)
        sfx.play_voice_hurt(self.character.voice_variant, self.character.voice_pitch)
        if self.hp <= 0:
            self._die()
        return True

    # ---------------- 死亡 / 离场 / 复活 ---------------- #
    def _mobs_leave(self):
        """场上所有战斗怪停止追击，朝离得最近的一边走出屏幕（兔子是被动生物，不走）。"""
        for sc in (self.battle, self.event):
            m = getattr(sc, "mob", None)
            if m is not None:
                m.leave()
            elif hasattr(sc, "force_leave"):
                # 伪装态（女孩还没变宁芙）没有怪可离场，主动切淡出收场，别卡 active
                sc.force_leave()
            # 手里没射出去的那一箭、和还在飞的箭一起收掉：人已经倒了，
            # 留着它们会追着离场的怪继续打，怪就一直闪红 + 被震退走不动
            ai = getattr(sc, "ai", None)
            if ai is not None:
                ai.pending = None
            for sysname in ("arrows_sys", "arrows"):
                arrows = getattr(sc, sysname, None)
                if arrows is not None:
                    try:
                        arrows.clear()
                    except Exception:
                        pass

    def _die(self):
        """血归零：藏起立绘、原地立墓碑、全场怪离场、记复活时刻。"""
        self.alive = False
        self.hp = 0
        self.death_x = self.x + self._win_size()[0] / 2.0
        self.death_y = self.stand_feet()
        self.set_mode("dead")
        self.knock_left = 0.0
        self.grave_dig.clear()
        try:
            self.melee.cancel()
        except Exception:
            pass
        try:
            if self.sprite_item is not None:
                self.canvas.itemconfig(self.sprite_item, state="hidden")
        except Exception:
            pass
        # 原版：死亡时墓碑从死亡位置被抛出，弹跳后落到 2 格宽平地；多块墓碑可共存。
        # miscText = 死亡信息 + 日期（Player.DropTombstone / Lang.CreateDeathMessage）；
        # 样式按 coinsOwned（原版铜币数）选，持 >10 金出金色墓碑。
        try:
            msg = death_text.misc_text(self._last_killer)
            self.grave = self.graveyard.spawn(
                self.death_x, self.death_y, misc_text=msg,
                hit_direction=self._last_hit_dir,
                coins_owned=int(self.coins))   # 背包 coins 已是原版铜币口径
        except Exception as exc:            # 立碑失败不能连带复活流程一起废掉
            crash.log_error("立墓碑", exc)
        self._last_killer = None
        self._last_hit_dir = 0
        # 原版人死 → 雀宝宝随 Buff 216 一起消失；复活时 AutoFinchStaff 再补召
        try:
            self.minion.despawn()
            self.buffs.remove(buffs_mod.FINCH_BABY)
        except Exception:
            pass
        self._mobs_leave()
        self.revive_at = timebase.now() + og.GUIDE_REVIVE_SECONDS
        sfx.play_voice_death()

    def die_demo(self):
        """菜单「事件 → 死亡」：立刻演一遍倒下 → 立碑 → 10 秒复活 → 走过去挖碑。

        现在按木套装玩家口径（100 血 / 3 防），Classic 减半口径下僵尸每下 12 点、史莱姆 5 点，
        被咬死是有可能的；这条入口留着随时看流程用。**不改任何数值**。
        """
        if not self.alive or self.takeover:
            return
        self.invuln_until = 0.0
        self.hp = 0
        self._last_killer = None
        self._last_hit_dir = 0
        self._die()

    def _revive(self):
        """复活：回满血、显回立绘；按原版出生点复活（上次睡觉处，没睡过则屏幕正中掉落）。"""
        self.alive = True
        self.hp = self.max_hp
        # 重生无敌帧：原版非 PvP 3 秒（180 tick），复活后这段时间不再挨怪打。
        self.invuln_until = timebase.now() + og.REVIVE_INVULN
        self.revive_at = 0.0
        try:
            if self.sprite_item is not None:
                self.canvas.itemconfig(self.sprite_item, state="normal")
        except Exception:
            pass
        # 优先去挖本次（最近）那块墓碑；如果它已经消失就退而挖场上最近放下的
        stone = self.grave
        if stone is None or not stone.alive():
            stone = self.graveyard.latest_placed()
        w, h = self._win_size()
        vl, vt, vr, vb = virtual_screen()
        # 复活会重置平台状态；先把旧 perch 清掉，落脚线才按地面 / 目标平台重算
        self.perch = None
        self._hop = None
        self.jz = 0.0
        self.jv = 0.0
        self.jump_hold = 0.0
        self.vy = 0.0
        self.vx_tick = 0.0
        self.vx = 0.0
        spot = getattr(self, "sleep_spawn", None)
        if isinstance(spot, dict):
            # 原版床设了出生点：按出生点所在显示器工作区夹取（支持多屏）。
            _mr, wr, _hmon = win32.monitor_info_at(float(spot["x"]), float(spot["y"]))
            self.work_rect, self.monitor_rect = wr, _mr
            self.ground = wr[3] - int(2 * self.ui)
            cx = max(wr[0] + w / 2.0 + 8.0,
                     min(float(spot["x"]), wr[2] - w / 2.0 - 8.0))
            feet = float(spot["y"])
            ground_feet = self._ground_y() + h
            self.x = cx - w / 2.0
            if feet < ground_feet - 8.0:
                # 上次睡在窗口 / 任务栏顶：平台还在就吸附回去，平台没了就从床高度掉下来
                self.y = feet - h
                self._place()
                if self.perch_sys.attach_under_feet(feet):
                    self.set_mode("idle")
                else:
                    self.set_mode("fall")
            else:
                self.y = float(self._stand_y())
                self._place()
                self.set_mode("idle")
        else:
            # 没睡过床：在当前显示器工作区正中间生成，然后受重力掉到落脚线
            ww, wh = self._win_size()
            wl, wt, wr, wb = win32.work_area_at(self.x + ww / 2.0,
                                                self.y + wh / 2.0)
            self.work_rect = (wl, wt, wr, wb)
            self.monitor_rect = win32.monitor_rect_at(self.x + ww / 2.0,
                                                      self.y + wh / 2.0)
            self.ground = wb - int(2 * self.ui)
            cx = (wl + wr) / 2.0
            cy = (wt + wb) / 2.0
            self.x = max(wl + 8.0, min(cx - ww / 2.0, wr - ww - 8.0))
            self.y = max(wt + 8.0, cy - self._win_h() / 2.0)
            self._place()
            self.set_mode("fall")
        self._place()
        if stone is not None and stone.alive():
            self.grave_dig.assign(stone)
        # 原版重生流程同样会调用 AutoFinchStaff：有雀杖就重新召出雀宝宝
        try:
            self.minion.auto_finch_staff()
        except Exception as exc:
            crash.log_error("雀宝宝复活召唤", exc)

    def _tick_knock(self, dt):
        """把剩下的击退距离走完。只挪 x，不改状态、不碰 y。"""
        if self.knock_left <= 0.5:
            self.knock_left = 0.0
            return
        step = min(self.knock_left, self.knock_speed * dt)
        self.x += self.knock_dir * step
        self.knock_left -= step
        self._place()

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

    # ---------------- 掉落物（实现在 loot.py） ---------------- #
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

    def drop_loot(self, sx, sy, kind="coin", *, stack=1):
        """在 (sx, sy) 掉一件掉落物（怪死时由 mobs/abilities.py 调）。"""
        return self.loot_sys.drop(sx, sy, kind, stack=stack)

    def _same_level(self, dot, tol=None) -> bool:
        return self.loot_sys.same_level(dot, tol)

    def _hand_at(self, frame, iw, ih):
        """某一精灵帧上拳头的位置（中心点，画布坐标）。

        归一化的拳头坐标由 pet_art.hand_tip() 按肤色像素质心算出来；
        iw / ih 是「要握在手里的东西」的宽高，往手外侧让开半个、纵向坐在拳面之上，
        这样手会露在东西底下，看着是真握着。
        """
        hx, hy = pet_art.hand_tip(frame, self.form)
        sign = -1.0                     # 立绘朝左（dir<=0）时手在左边，镜像要翻
        if self.dir > 0:
            hx = 1.0 - hx
            sign = 1.0
        w, _h = self._win_size()
        # 立绘整体下移了 2 游戏像素（脚贴地），拳头坐标也得跟着往下挪同样多
        foot = int(round(2 * self.k))
        return hx * w + sign * iw * 0.18, hy * w - ih * 0.42 + HEADROOM * self.k + foot

    def _dir_pressed(self):
        """方向键正被按着吗（接管时用来打断吃东西 / 捡东西这些一次性动作）。"""
        k = self.keys
        return any(x in k for x in (input_hook.VK_A, input_hook.VK_D,
                                    input_hook.VK_LEFT, input_hook.VK_RIGHT))

    # ---------------- 站到窗口标题栏（实现在 perch.py） ---------------- #
    def _body_h(self):
        """角色本体（不含头顶那块留白）在屏幕上的高度，判断「顶边上方放不放得下」。"""
        return PET_BASE * self.k * 0.875

    def menu_perch(self):
        """菜单入口：站不上去要说清原因，不然看着就是「没反应」。"""
        self.wake("动作")        # 动作排在睡觉前面：睡着点「上窗」也先起来
        if self.event.active:
            show_dialog(self, "上窗", "先把眼前这位处理完再说。")
            return
        if not self.perch_sys.perch_on_window():
            show_dialog(self, "上窗", self.perch_sys.reason or "没找到能站的窗口。")

    # ---------------- 天气 ---------------- #
    def rain_now(self, seconds=50.0):
        """菜单「天气 → 雨天」：手上这一场雨下 `seconds` 秒，到点自己停。

        只叠在真天气之上，**不改** world 的晴雨判定 —— 世界的雨是按钟点拨的，
        手动雨一过就该回到「今天这个点到底下不下」。
        """
        self._rain_until = timebase.now() + float(seconds)
        # 立刻给几滴，不然点完要等半秒才看见，像没生效
        if self.mode in ("idle", "walk", "run"):
            fx.rain(self, 3)
        return True

    def raining(self):
        """这一刻该不该飘雨丝：世界在下，或者手动那 50 秒还没过。"""
        return world.raining() or timebase.now() < self._rain_until

    def rain_left(self):
        """手动雨还剩几秒（0 = 没在手动下雨）。"""
        return max(0.0, self._rain_until - timebase.now())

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

    def summon_mob(self, key: str):
        """菜单点谁就给谁：spec 点明了，不再按系统时钟挑。"""
        if self.battle.active:
            return
        if self.battle.start(key):
            self.next_battle = timebase.now() + random.uniform(
                *next(r.gap for r in scenes.RULES if r.key == "battle"))

    def summon_slime(self):
        # 菜单点的是「史莱姆」，就永远给史莱姆；按系统时钟挑怪（白天史莱姆、夜里僵尸）
        # 是「随机刷怪」那一条的事。以前这里不传 spec，晚上一点就蹦出只僵尸。
        self.summon_mob("slime")

    def summon_zombie(self):
        """白天也能叫僵尸来（原版僵尸是夜里刷的，这里是手点，不按钟点）。"""
        self.summon_mob("zombie")

    def _toggle_battle(self):
        # 老接口：以前的「随机刷怪」单开关。现在统一由 spawn_pool 说了算，
        # 这里保留成「两只怪一起开关」的快捷方式，外部脚本和老测试还能调。
        self.battle_on = bool(self.battle_var.get())
        for kind in ("slime", "zombie"):
            self.spawn_pool.add(kind) if self.battle_on else self.spawn_pool.discard(kind)

    # ---------------- 「随机生成」的池子 ---------------- #
    def _sync_spawn_flags(self):
        """把池子翻成 RULES 认的那三个开关名。

        主循环只认 `battle_on / event_on / bunny_on`（见 scenes.RULES 的 enabled），
        而菜单勾的是**具体生物**，两边在这里对上：
        史莱姆或僵尸任一在池 → 战斗场；迷失女孩 → 事件场；兔子 → 兔子场。
        """
        self.battle_on = bool(self.spawn_pool & {"slime", "zombie"})
        self.event_on = "lost_girl" in self.spawn_pool
        self.bunny_on = "bunny" in self.spawn_pool
        # 菜单勾选框跟着池子走：老接口（_toggle_battle / _toggle_event / _toggle_bunny）
        # 改的是池子，菜单上的勾也得跟着变，别两处各存一份
        for kind, var in getattr(self, "pool_vars", {}).items():
            var.set(kind in self.spawn_pool)

    def toggle_spawn(self, kind, on=None):
        """勾上 / 取消一只生物。勾上的才会进随机生成。"""
        if kind not in SPAWN_LABELS:
            return
        if on is None:
            var = getattr(self, "pool_vars", {}).get(kind)
            on = bool(var.get()) if var else kind not in self.spawn_pool
        if on:
            self.spawn_pool.add(kind)
        else:
            self.spawn_pool.discard(kind)
        self._sync_spawn_flags()
        self._refresh_pool_vars()
        self.save()

    def _refresh_pool_vars(self):
        """把面板/菜单上那几格勾选框拉回和 spawn_pool 一致。

        勾选框懒建：面板没开过时 pool_vars 可以是空的，代码里别直接下标取。
        """
        for kind, var in getattr(self, "pool_vars", {}).items():
            try:
                var.set(kind in self.spawn_pool)
            except Exception:
                pass
        panel = getattr(self, "spawn_panel", None)
        if panel is not None and hasattr(panel, "redraw"):
            try:
                panel.redraw()
            except Exception:
                pass

    def _ensure_pool_vars(self):
        self.pool_vars = getattr(self, "pool_vars", {})
        for kind, _label in self.SPAWN_KINDS:
            if kind not in self.pool_vars:
                self.pool_vars[kind] = tk.BooleanVar(value=(kind in self.spawn_pool))
        self._refresh_pool_vars()
        return self.pool_vars

    # ---------------- 弹出面板（固定尺寸，只跟系统 DPI，不跟桌宠大小缩放） ---------------- #
    def _panel_px(self, v: float) -> int:
        """面板自己的像素尺寸：只乘系统 DPI（self.ui），不乘世界缩放 k。"""
        if not v:
            return 0
        dpi = max(1.0, float(getattr(self, "ui", 1.0)))
        return max(1, int(round(float(v) * dpi)))

    @staticmethod
    def _panel_font(pt: int, weight: str | None = None):
        """面板字体：和右键菜单一样固定字号，不随桌宠大小档位放大。"""
        if weight:
            return ("Microsoft YaHei UI", pt, weight)
        return ("Microsoft YaHei UI", pt)

    # ---------------- 「随机生成」的勾选面板 ---------------- #
    def open_spawn_panel(self, x=None, y=None):
        """点菜单里的「随机生成」开出勾选面板。

        为什么不做成三级菜单：Tk/Windows 的原生菜单**点一下 checkbutton 就
        unpost**，想多勾只能反复右键 —— 这是菜单控件的行为，没有开关能拦。
        所以这一项改成贴着菜单旁边的小面板：勾选时不动，点面板外面才收，
        外观照着菜单做（浅灰底、左对齐、紧凑行高）；面板尺寸固定，不跟
        桌宠大小系数缩放。
        """
        self._close_spawn_panel()
        self._close_scale_panel()
        px = self._panel_px
        off = px(14)
        if x is None or y is None:
            cx, cy = win32.cursor_pos()
            x, y = cx + off, cy + off
        x, y = int(x), int(y)
        # 原版素材小面板：先按固定逻辑尺寸（只乘系统 DPI）算好落点，再建窗口
        w = ui_theme.sc(self.ui, terraria_widgets.SpawnPanel.LOGICAL_W)
        h = ui_theme.sc(self.ui, terraria_widgets.SpawnPanel.LOGICAL_H)
        x, y = self._place_popup(x, y, w, h, px(6), px(12))
        win = terraria_widgets.SpawnPanel(self, x, y)
        self.spawn_panel = win
        # 面板尺寸固定（只跟系统 DPI），换档不需要重建/收起面板
        self._panel_t0 = timebase.now()
        self._panel_job = self.root.after(80, self._watch_spawn_panel)
        return win

    def popup_spawn_panel(self):
        """菜单里点「随机生成」走这里：等菜单收干净了再开面板。

        直接在菜单 command 里建 Toplevel，会踩进 tk_popup 的模态循环 ——
        那时候一泵 Windows 消息就等于在 grab 中间重入 Tk，真机上直接闪退。
        所以只记下光标位置，等菜单 unpost 之后再开。
        """
        try:
            x, y = win32.cursor_pos()
        except Exception:
            x = y = None
        self.root.after(60, lambda: self.open_spawn_panel(x, y))

    def _all_spawn(self, on):
        for kind, _label in self.SPAWN_KINDS:
            self.toggle_spawn(kind, bool(on))

    def _panel_rect(self):
        win = self.spawn_panel
        if win is None:
            return None
        try:
            x, y = win.winfo_rootx(), win.winfo_rooty()
            return x - 2, y - 2, x + win.winfo_width() + 2, y + win.winfo_height() + 2
        except Exception:
            return None

    def _watch_spawn_panel(self):
        """面板开着的时候盯着鼠标：点了面板外面的地方就收起来。

        刻意**不用**低层鼠标钩子（WH_MOUSE_LL）：钩子回调是在 Windows 消息
        处理的中间被系统调回来的，那一刻在回调里碰 Tk（`winfo_rootx`、
        `root.after`）等于重入 Tcl 解释器，真机上就是一勾选闪退。
        这里全部放在 Tk 自己的 after 定时器里，不存在重入。

        GetAsyncKeyState 拿的是键状态位：高位=此刻按着，低位=上次问过之后
        按过。单击只按几十毫秒，光看高位会漏，低位能稳稳抓到那一下。
        刚开的那 0.3 秒不查 —— 那一下点击是「点菜单」本身。
        """
        win = self.spawn_panel
        if win is None:
            return
        try:
            if not win.winfo_exists():
                self.spawn_panel = None
                return
        except Exception:
            self.spawn_panel = None
            return
        if timebase.now() - self._panel_t0 > 0.3:
            state = win32.async_key_state(0x01)
            rect = self._panel_rect()
            if rect and (state & 0x8000 or state & 0x0001):
                cx, cy = win32.cursor_pos()
                if not (rect[0] <= cx <= rect[2] and rect[1] <= cy <= rect[3]):
                    self._close_spawn_panel()
                    return
        self._panel_job = self.root.after(50, self._watch_spawn_panel)

    def _close_spawn_panel(self):
        win = getattr(self, "spawn_panel", None)
        self.spawn_panel = None
        hook = getattr(self, "_spawn_scale_hook", None)
        self._spawn_scale_hook = None
        if hook is not None:
            self.scale_api.unregister(hook)
        job = getattr(self, "_panel_job", None)
        self._panel_job = None
        if job is not None:
            try:
                self.root.after_cancel(job)     # 别让残留的 after 在销毁后还来查
            except Exception:
                pass
        if win is not None:
            self.boss_api.unregister_window(win)
            try:
                win.destroy()
            except Exception:
                pass

    # ---------------- 自定义大小面板 ---------------- #
    def open_scale_panel(self, x=None, y=None):
        """大小 → 自定义：仿照随机生成面板的小面板，+/− 连续调系数且不关闭。"""
        self._close_scale_panel()
        self._close_spawn_panel()
        self._close_hotkey_panel()
        if self.scale_name != CUSTOM_SCALE:
            # 从命名档位切到自定义时，以当前档位系数作为起点：否则用户在「大」
            # 点自定义会突然跳回上次（或默认 1.0）的小尺寸，再按 +/- 才回来。
            if self.scale_name in self.SIZES:
                lo = float(self.CUSTOM_SCALE_MIN)
                hi = float(self.CUSTOM_SCALE_MAX)
                self.scale_custom = round(max(lo, min(hi, float(self.scale_factor))), 2)
            actions.set_scale(self, CUSTOM_SCALE)
        px = self._panel_px
        if x is None or y is None:
            cx, cy = win32.cursor_pos()
            off = px(14)
            x, y = cx + off, cy + off
        x, y = int(x), int(y)
        w = ui_theme.sc(self.ui, terraria_widgets.ScalePanel.LOGICAL_W)
        h = ui_theme.sc(self.ui, terraria_widgets.ScalePanel.LOGICAL_H)
        x, y = self._place_popup(x, y, w, h, px(6), px(12))
        win = terraria_widgets.ScalePanel(
            self, x, y, CUSTOM_SCALE_STEP, CUSTOM_SCALE_MIN, CUSTOM_SCALE_MAX)
        self.scale_panel = win
        # 面板尺寸/字体固定（只跟系统 DPI），调整系数时只更新读数；点面板外面才收。
        self._scale_panel_t0 = timebase.now()
        self._scale_panel_job = self.root.after(80, self._watch_scale_panel)
        return win

    def popup_scale_panel(self):
        """菜单里点「自定义」走这里：等菜单 unpost 后再开，避免 grab 里重入。"""
        try:
            x, y = win32.cursor_pos()
        except Exception:
            x = y = None
        self.root.after(60, lambda: self.open_scale_panel(x, y))

    def _watch_scale_panel(self):
        win = getattr(self, "scale_panel", None)
        if win is None:
            return
        try:
            if not win.winfo_exists():
                self.scale_panel = None
                return
        except Exception:
            self.scale_panel = None
            return
        if timebase.now() - getattr(self, "_scale_panel_t0", 0.0) > 0.3:
            state = win32.async_key_state(0x01)
            try:
                x, y = win.winfo_rootx(), win.winfo_rooty()
                rect = (x - 2, y - 2, x + win.winfo_width() + 2,
                        y + win.winfo_height() + 2)
            except Exception:
                rect = None
            if rect and (state & 0x8000 or state & 0x0001):
                cx, cy = win32.cursor_pos()
                if not (rect[0] <= cx <= rect[2] and rect[1] <= cy <= rect[3]):
                    self._close_scale_panel()
                    return
        self._scale_panel_job = self.root.after(50, self._watch_scale_panel)

    def _close_scale_panel(self):
        win = getattr(self, "scale_panel", None)
        self.scale_panel = None
        job = getattr(self, "_scale_panel_job", None)
        self._scale_panel_job = None
        if job is not None:
            try:
                self.root.after_cancel(job)
            except Exception:
                pass
        if win is not None:
            self.boss_api.unregister_window(win)
            try:
                win.destroy()
            except Exception:
                pass

    # ---------------- 老板键面板 ---------------- #
    def popup_hotkey_panel(self):
        """设置 → 老板键：看当前快捷键，点「修改」按一组新组合，保存落存档。"""
        self._close_hotkey_panel()
        self._close_spawn_panel()
        self._close_scale_panel()
        # 配置面板打开期间暂停系统热键：点菜单「老板键」打开配置不能同时触发显隐；
        # 录制新组合时旧组合也不能被 RegisterHotKey 吞掉或把桌宠藏起来。
        self._suspend_boss_hotkey()
        px = self._panel_px
        cx, cy = cursor_pos()
        off = px(14)
        x, y = int(cx + off), int(cy + off)
        w = ui_theme.sc(self.ui, terraria_widgets.HotkeyPanel.LOGICAL_W)
        h = ui_theme.sc(self.ui, terraria_widgets.HotkeyPanel.LOGICAL_H)
        x, y = self._place_popup(x, y, w, h, px(6), px(12))
        win = terraria_widgets.HotkeyPanel(self, x, y)
        self.hotkey_panel = win
        # 面板尺寸固定（只跟系统 DPI），换档不重建/不强制关闭
        return win

    def _save_hotkey_from_panel(self):
        old = self.hotkey
        new = hotkey.normalize(getattr(self, "_hk_tmp", old))
        # 面板打开期间全局热键是停掉的，这里直接试注册新组合：
        # 成功才落存档并关面板；失败保持旧配置，面板留着让用户换一组。
        if getattr(self, "_no_global_hotkey", False):
            ok = True
        else:
            ok = self.boss_listener.update(new)
        if not ok:
            self.hotkey = old
            show_dialog(self, "老板键", "这个快捷键组合可能已被其他程序占用，请换一组再试。",
                        warn=True)
            return
        self.hotkey = new
        self._boss_hotkey_suspended = False
        self._hk_recording = False
        store.save(self)
        self._close_hotkey_panel()

    def _close_hotkey_panel(self):
        win = getattr(self, "hotkey_panel", None)
        self.hotkey_panel = None
        self._hk_recording = False
        if win is not None:
            self.boss_api.unregister_window(win)
            try:
                win.destroy()
            except Exception:
                pass
            # 面板关了才恢复当前老板键；保存成功时监听器已用新组合重启，
            # _boss_hotkey_suspended 已清，这里不会重复重启。
            self._resume_boss_hotkey()

    def random_mob_key(self):
        """随机生成时挑哪只怪：池里只有一种就给那一种，两种都在才按钟点偏向。

        原来是写死的「白天史莱姆、夜里僵尸」，现在勾选才是硬条件 ——
        只勾僵尸的话白天也来僵尸（手点的菜单本来就不按钟点，这里同理）。
        """
        pool = getattr(self, "spawn_pool", set())
        prefer = "zombie" if world.is_night() else "slime"
        other = "slime" if prefer == "zombie" else "zombie"
        if prefer in pool:
            return prefer
        if other in pool:
            return other
        return prefer

    # ---------------- 迷失女孩 ----------------
    def summon_lost_girl(self):
        """菜单手动叫她来（调试 / 观赏都方便）。"""
        if self.event.active or self.battle.active:
            return
        if self.event.start():
            self.next_event = timebase.now() + random.uniform(
                *next(r.gap for r in scenes.RULES if r.key == "event"))

    def _toggle_event(self):
        self.event_on = bool(self.event_var.get())
        if self.event_on:
            self.spawn_pool.add("lost_girl")
        else:
            self.spawn_pool.discard("lost_girl")

    def _toggle_bunny(self):
        self.bunny_on = bool(self.bunny_var.get())
        if self.bunny_on:
            self.spawn_pool.add("bunny")
        else:
            self.spawn_pool.discard("bunny")

    def summon_bunny(self):
        return self.bunny.start()

    # ---------------- 跳跃 ----------------
    def jump(self):
        sfx.play("jump")
        """原地蹦一下。睡着也照蹦：动作排在睡觉前面。"""
        self.wake("动作")
        if self.mode in ("drag", "fall", "jump"):
            return
        self._start_jump()

    def _start_jump(self):
        self.jz = 0.0
        self.perch_sys.ignore_land = None   # 主动跳：上一块平台照样能落回去
        # 原版 Player.cs：起跳 velocity.Y = -jumpSpeed(5.01)，jump = jumpHeight(15)
        self.jv = jump_takeoff(self.zoom)
        self.jump_hold = float(og.JUMP_HOLD)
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
        self._down_queued = False        # 不清的话切回来第一帧会莫名从平台上跳下去
        # 一次性动作留下的画布东西一起收：否则吃掉一半的苹果会永远挂在窗口里
        if self.food_item:
            self.canvas.delete(self.food_item)
            self.food_item = None
        self.attack_until = 0.0
        if want:
            self.next_wander = timebase.now() + 86400
            # 低级键鼠钩子只在接管操控期间安装；关闭接管立即卸载，空闲时不旁听全局输入。
            if not self.hook.installed:
                if not self.hook.install():
                    crash.log_error("接管钩子", "SetWindowsHookEx 安装失败，接管输入暂不可用")
        else:
            try:
                self.hook.uninstall()
            except Exception as exc:
                crash.log_error("卸载接管钩子", exc)
            self.next_wander = timebase.now() + random.uniform(6, 14)
        self.jz = 0.0
        self.jv = 0.0
        self.jump_hold = 0.0
        # 站窗口上切接管就留在平台上，别先摔回地面再弹回去
        self.y = self._stand_y()
        self._place()
        self.set_mode("idle")

    def _on_boss_hotkey(self):
        """RegisterHotKey 监听线程回调：只置标志，Tk/窗口操作留给主循环。"""
        if (getattr(self, "_boss_hotkey_suspended", False)
                or getattr(self, "hotkey_panel", None) is not None
                or getattr(self, "_hk_recording", False)):
            return
        self._boss_pressed = True

    def _suspend_boss_hotkey(self):
        """配置老板键/录制期间临时注销系统热键，避免触发显隐或吞掉按键。"""
        if getattr(self, "_boss_hotkey_suspended", False):
            return
        self._boss_hotkey_suspended = True
        self._boss_pressed = False
        if getattr(self, "_no_global_hotkey", False):
            return
        try:
            self.boss_listener.stop()
        except Exception:
            pass

    def _resume_boss_hotkey(self):
        """关闭老板键配置面板后恢复当前热键（隐藏状态下也要能唤醒）。"""
        if not getattr(self, "_boss_hotkey_suspended", False):
            return
        self._boss_hotkey_suspended = False
        if getattr(self, "_no_global_hotkey", False):
            return
        self._boss_pressed = False
        try:
            ok = self.boss_listener.update(self.hotkey)
        except Exception:
            ok = False
        if not ok:
            crash.log_error("老板键注册", "RegisterHotKey 失败，快捷键 %s 可能被占用"
                            % hotkey.pretty(self.hotkey))

    def _apply_boss_hotkey(self) -> bool:
        """把当前 self.hotkey 重新注册到系统；测试模式跳过真实注册。"""
        if getattr(self, "_no_global_hotkey", False):
            return True
        if getattr(self, "_boss_hotkey_suspended", False):
            return True
        ok = self.boss_listener.update(self.hotkey)
        if not ok:
            crash.log_error("老板键注册", "RegisterHotKey 失败，快捷键 %s 可能被其他程序占用"
                            % hotkey.pretty(self.hotkey))
        return ok

    @property
    def boss_hidden(self) -> bool:
        """兼容旧读法：真实状态统一由 `pet.boss_api` 保管。"""
        return self.boss_api.hidden

    @boss_hidden.setter
    def boss_hidden(self, value):
        api = getattr(self, "boss_api", None)
        if api is not None:
            api.set_hidden(bool(value))

    def _on_boss_visibility(self, hidden: bool):
        """老板键隐藏前清理临时交互；窗口显隐本身交给 BossVisibility。"""
        if not hidden:
            # 隐藏期间暂停模拟，恢复后不要用巨大的 dt 一次性补算，也避免绝对时间
            # 计时器把动画瞬间跳到结尾。冻结的持续时间由各个到点计时器自然承担。
            self._last_t = timebase.now()
            if getattr(self, "sim_clock", None) is not None:
                self.sim_clock.reset()
            loot_sys = getattr(self, "loot_sys", None)
            if loot_sys is not None:
                loot_sys.pause_resume()
            return
        self._hidden_since = timebase.now()
        if getattr(self, "food_item", None):
            try:
                self.canvas.delete(self.food_item)
            except Exception:
                pass
            self.food_item = None
        # 游离菜单面板直接收掉，别留下浮在桌面的小窗
        self._close_spawn_panel()
        self._close_hotkey_panel()
        self._close_scale_panel()

    def toggle_boss(self):
        """老板键：一键把桌宠整个藏起来 / 再叫出来；实现在 `visibility`。"""
        return self.boss_api.toggle()

    def _all_toplevels(self):
        """root 名下所有独立顶层窗口（兼容旧诊断脚本；显隐统一走 boss_api）。"""
        return [ch for ch in self.root.winfo_children()
                if isinstance(ch, tk.Toplevel)]

    def select_hotbar(self, index: int) -> bool:
        """1..9/0 键切换快捷栏（原版 Main.hotbar：main[0..9]）。"""
        inv = getattr(self, "inventory", None)
        if inv is None:
            return False
        changed = inv.select_hotbar(index)
        if changed:
            # 攻击中切武器：旧武器的模式不再延续
            self.attack_until = 0.0
        return changed

    def _on_key(self, msg, vk):
        """接管钩子回调：只记标志位，判断和位移一律交给主循环。"""
        if not self.takeover:
            return
        # 1..9 / 0：原版快捷栏选格（0x30='0' .. 0x39='9'）
        if 0x31 <= vk <= 0x39 or vk == 0x30:
            if msg in (input_hook.WM_KEYDOWN, input_hook.WM_SYSKEYDOWN):
                if vk not in self.keys:
                    idx = 9 if vk == 0x30 else vk - 0x31
                    self.select_hotbar(idx)
                self.keys.add(vk)
            else:
                self.keys.discard(vk)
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
        """按快捷栏当前选中的物品使用（原版左键使用手持物品）。

        - 铜短剑：近战挥刺（Projectile 938 / useTime 13 tick）
        - 木弓：朝鼠标射箭（useTime 30 tick）
        - 雀杖：原版 SpawnMinionOnCursor —— 在鼠标处召出雀宝宝（useTime 36 tick）
        - 空槽 / 非武器：不做事
        """
        now = self.now()
        inv = getattr(self, "inventory", None)
        item_id = inv.selected_item_id() if inv is not None else None
        w = self._win_size()[0]
        centered = self.x + w / 2
        if item_id == "copper_shortsword":
            melee = getattr(self, "melee", None)
            if melee is None or not melee.can_use(now):
                return
            self.dir = 1 if tx > centered else -1
            if not melee.attack(tx, ty, now=now):
                return
            self.attack_until = now + melee_mod.SHORTSWORD_USE_ANIMATION / 60.0
            return
        if item_id == "finch_staff":
            mn = getattr(self, "minion", None)
            if mn is None:
                return
            if not mn.use_finch_staff(now=now, at=(tx, ty)):
                return
            self.dir = 1 if tx > centered else -1
            self.attack_until = now + minion_mod.FINCH_USE_TIME / 60.0
            return
        # 原版木弓射箭（保留桌宠原有逻辑）
        if item_id != "wooden_bow":
            return
        if now < self.next_shot:          # 攻速限速：木弓 useTime 30 tick = 0.5 秒一箭
            return
        self.next_shot = now + og.BOW_USE
        self.dir = 1 if tx > centered else -1
        self.attack_until = now + og.BOW_USE
        hx, hy = self.hand_pos()
        self.scene.shoot_at(hx, hy, tx, ty)

    def _tick_takeover(self, t, dt, ground_y):
        """接管：实现在 states.takeover（和自动行走共用同一份下落 / 跳跃物理）。"""
        states.takeover(self, t, dt, ground_y)

    # ---------------------------------------------------------------- #
    # 互动与姿态（实现在 ui/actions.py）
    # ---------------------------------------------------------------- #
    def pet_head(self):
        self.gate.hold("player", 8.0)      # 玩家点的动作，8 秒内谁都别抢
        actions.pet_head(self)

    def switch_form(self, key: str, announce: bool = True):
        actions.switch_form(self, key, announce)

    def open_my_appearances(self):
        """皮肤 →「我的外观」：打开原版 UICharacterSelect 风格的角色选择面板。"""
        self._flush_appearance_playtime()
        self.appearances.sync_registry()
        from deskpet.ui import character_select
        return character_select.open_panel(self)

    def create_appearance(self, ch=None, return_to_select: bool = False):
        """「创建外观…」/ 选择面板的「新建」：新建一个独立外观档案。

        不传 `ch` 时打开原版创建角色面板；`return_to_select=True` 时取消会回到
        角色选择面板（从「我的外观」点新建）。面板保存后回调本方法并传入 ch。
        """
        if ch is not None:
            if not return_to_select:
                return self.apply_character(ch, create_new=True)
            # 选择面板「新建」：原版创建完回到选择玩家列表，不立刻替换正在显示的外观
            draft = ch.copy().sanitize()
            draft.custom = True
            prof = self.appearances.create(draft, name=draft.name)
            self.appearances.sync_registry()
            store.save(self)
            self.open_my_appearances()
            return prof
        self._flush_appearance_playtime()
        from deskpet.ui import char_creation
        on_cancel = self.open_my_appearances if return_to_select else None
        return char_creation.open_panel(
            self, create_new=True, on_cancel=on_cancel,
            return_to_select=return_to_select)

    def open_character_creator(self):
        """兼容旧入口：打开原版创建角色风格面板（新建外观）。"""
        return self.create_appearance()

    def _set_form_state(self, form: str, ch, custom: bool = False):
        """统一切换当前形态/角色数据并清掉外观缓存（不写档、不播特效）。"""
        ch = ch.copy().sanitize()
        ch.custom = bool(custom)
        self.character = ch
        character.set_current(self.character)
        self.form = form
        if hasattr(self, "form_var"):
            try:
                self.form_var.set(form)
            except Exception:
                pass
        self.state["form"] = form
        pet_art.invalidate_appearance()
        try:
            self.clips.clear()
        except Exception:
            pass
        if getattr(self, "sprite_item", None) is not None:
            try:
                self.canvas.delete(self.sprite_item)
            except Exception:
                pass
            self.sprite_item = None

    def _form_effects(self):
        self.set_mode("transform", 0.75)
        self.spawn_sparks(10)
        self._prebake()

    def _flush_appearance_playtime(self):
        """把当前激活外观自上次记账以来的在线时长累加到档案（store.save 钩子）。"""
        now = timebase.now()
        t0 = getattr(self, "_appearance_t0", None)
        self._appearance_t0 = now
        store_app = getattr(self, "appearances", None)
        if store_app is None or t0 is None:
            return
        pid = store_app.active_id
        if pid and store_app.has(pid) and self.form == appearances.form_for(pid):
            dt = now - t0
            if dt > 0:
                store_app.add_play_seconds(pid, dt)

    def apply_character(self, ch, create_new: bool = False, profile_id=None):
        """创建/更新外观档案并切换到它（兼容旧调用：不传参数时首次创建）。"""
        ch = ch.copy().sanitize()
        ch.custom = True
        target = None
        if profile_id is not None:
            target = self.appearances.get(profile_id)
        elif not create_new and self.appearances.active_id:
            target = self.appearances.get(self.appearances.active_id)
        if target is None:
            prof = self.appearances.create(ch, name=ch.name)
        else:
            prof = target
            if not ch.name:
                ch.name = prof["character"].name or appearances.default_profile_name(prof["id"])
            self.appearances.update_character(prof["id"], ch)
        pid = prof["id"]
        self._flush_appearance_playtime()
        self.appearances.active_id = pid
        self.appearances.touch_play(pid)
        self.appearances.sync_registry()
        self._appearance_t0 = timebase.now()
        self._set_form_state(appearances.form_for(pid), prof["character"],
                             custom=True)
        store.save(self)
        self._form_effects()

    def remove_appearance(self, pid):
        """删除外观；若删的是当前激活外观则退回内置「玩家」并写档。"""
        try:
            if isinstance(pid, bool):
                return False
            pid_int = int(pid)
        except (TypeError, ValueError, OverflowError):
            return False
        if pid_int <= 0 or not self.appearances.has(str(pid_int)):
            return False
        form = appearances.form_for(pid_int)
        was_active = self.form == form
        if was_active:
            self._flush_appearance_playtime()
        if not self.appearances.delete(str(pid_int)):
            return False
        self.appearances.sync_registry()
        if was_active:
            self.appearances.active_id = None
            self._appearance_t0 = timebase.now()
            self._set_form_state("ash", character.Character.default("ash", custom=False))
            store.save(self)
            self._form_effects()
        else:
            store.save(self)
        return True

    def feed(self):
        self.gate.hold("player", 8.0)
        actions.feed(self)

    def _toggle_sound(self):
        self.sound_on = bool(self.sound_var.get())
        sfx.set_enabled(self.sound_on)
        if self.sound_on:
            sfx.play("pickup")        # 打开的那一下给个反馈

    def chop_tree(self):
        self.gate.hold("player", 2.0)      # 起手那一小段，续租靠场景自己 active
        actions.chop_tree(self)

    def go_fishing(self):
        self.gate.hold("player", 2.0)
        actions.go_fishing(self)

    def mine(self):
        self.gate.hold("player", 2.0)
        actions.mine(self)

    
    def _apply_food(self):
        actions.apply_food(self)

    def wander(self, run=False):
        self.gate.hold("player", 8.0)
        actions.wander(self, run)

    def dash(self):
        self.gate.hold("player", 8.0)
        actions.dash(self)

    def curl_up(self):
        self.gate.hold("player", 3.0)
        actions.curl_up(self)

    def roll(self):
        self.gate.hold("player", 3.0)
        actions.roll(self)

    def record_sleep_spot(self):
        """原版把床设成出生点：记录这次睡觉的中心 x 与脚底 y，并持久化。"""
        w = self._win_size()[0]
        self.sleep_spawn = {"x": float(self.x + w / 2.0),
                            "y": float(self.stand_feet())}
        self.state["sleep_spawn"] = dict(self.sleep_spawn)
        store.save(self)

    def sleep(self, announce=True):
        # 不用占玩家级闸门：睡觉本身就是 idle 的产物，占住反而会把自己后续的
        # 犯困/醒来逻辑挡死。睡着时状态机只跑 sleep，战斗会通过 wake() 叫醒。
        actions.sleep(self, announce)

    def doze(self):
        """AI 犯困自己睡：不占玩家级别，谁有活干谁就能把它叫起来。"""
        actions.sleep(self, True)

    def wake(self, reason=""):
        return actions.wake(self, reason)

    def _drop_sleep_icon(self):
        """摘掉头顶那个 Zzz（不用等它自己到寿命）。"""
        for q in list(self.particles):
            if q.get("sleep_icon"):
                try:
                    self.canvas.delete(q["item"])
                except Exception:
                    pass
                self.particles.remove(q)

    def show_status(self):
        actions.show_status(self)

    def about(self):
        actions.about(self)

    def _log_callback_error(self, exc_type, exc, tb):
        """Tk 回调里的异常：只记日志，不弹窗、不打断其余循环。"""
        crash.log_error("tk 回调", exc)

    def _sync_monitor_geometry(self, x=None, y=None):
        """按点所在显示器更新 self.work_rect / self.ground，支持副屏与负坐标屏幕。"""
        if x is None or y is None:
            w, h = self._win_size()
            x = self.x + w / 2.0
            y = self.y + h / 2.0
        mon_rect, work_rect, _hmon = win32.monitor_info_at(x, y)
        if (mon_rect == getattr(self, "monitor_rect", None)
                and work_rect == getattr(self, "work_rect", None)):
            return False
        self.monitor_rect = mon_rect
        self.work_rect = work_rect
        self.ground = work_rect[3] - int(2 * self.ui)
        return True

    def _maybe_refresh_dpi(self, t):
        """跨到不同缩放比例的显示器时更新系统 DPI 系数。"""
        if t - getattr(self, "_dpi_checked_at", 0.0) < 0.5:
            return
        self._dpi_checked_at = t
        w, h = self._win_size()
        dpi = win32.monitor_dpi_at(self.x + w / 2.0, self.y + h / 2.0)
        if dpi and abs(dpi - self.ui) > 0.02:
            actions.refresh_dpi(self, max(1.0, float(dpi)))

    def _place_popup(self, x, y, w, h, gap=None, flip=None):
        """把弹出面板夹在光标所在显示器的工作区内（右/左翻页，支持负坐标副屏）。"""
        gap = self._panel_px(6) if gap is None else int(gap)
        flip = self._panel_px(12) if flip is None else int(flip)
        _mr, wr, _hmon = win32.monitor_info_at(x, y)
        left, top, right, bottom = wr
        x = int(x)
        y = int(y)
        if x + w + gap > right:
            x = x - w - flip
        if y + h + gap > bottom:
            y = bottom - h - gap
        x = max(left + gap, min(x, right - w - gap))
        y = max(top + gap, min(y, bottom - h - gap))
        return x, y

    def _place(self):
        w, h = self._win_size()[0], self._win_h()
        self._sync_monitor_geometry(self.x + w / 2.0, self.y + h / 2.0)
        vl, vt, vr, vb = virtual_screen()
        self.x = max(vl - w * 0.35, min(self.x, vr - w * 0.65))
        # 站在窗口顶边时窗口可能靠近屏幕顶端，这时候允许整块向上探出去，
        # 只保住角色本体不被裁掉（HEADROOM 那块空白是可以出屏的）
        wt = getattr(self, "work_rect", (vl, vt, vr, vb))[1]
        mt = getattr(self, "monitor_rect", (vl, vt, vr, vb))[1]
        low = wt - h * 0.2
        if self.perch is not None or self._hop is not None:
            low = mt - HEADROOM * self.k
        self.y = max(low, min(self.y, self.ground - 8))
        self.root.geometry(f"{w}x{h}+{int(self.x)}+{int(self.y)}")

    def _set_pad(self, px: int, top: int = 0, bottom: int = 0):
        """挥斧留边改了就重开画布：立绘按新宽度重烘，窗口左右对称撑开。

        self.x 一直是**窗口**左边，立绘在窗口里居中，所以窗口一撑宽就要把
        x 往左挪同样的量，屏幕上的角色才站得住不乱跳。

        bottom 只往脚底**下面**加高度（挖矿时镐头要挥到地面线以下），
        脚底线不动，所以 y 不用调。
        """
        px, top, bottom = int(px), int(top), int(bottom)
        if px == self.pad and top == self.pad_top and bottom == self.pad_bottom:
            return
        grew = px - self.pad
        self.pad = px
        self.pad_top = top
        self.pad_bottom = bottom
        self.x -= grew
        w, h = self._win_size()[0], self._win_h()
        self.canvas.config(width=w, height=h)
        # 不清缓存：clip() 的缓存键本来就带 pad / pad_top，两套留边各存各的。
        # 以前每次进出挥斧都清一次整表，回来时 idle/walk 要重新烘一遍才是白费。
        if self.sprite.item is not None:
            self.canvas.delete(self.sprite.item)
            self.sprite.item = None
            self.sprite.photo = None
        self._place()
        # 窗口尺寸一变，系统可能重新排一次 Z 序：树得还在人下面，斧子才压得住
        try:
            self.chop.restack()
        except Exception:
            pass
        # 贴图在 _tick 末尾统一重画（这里不重复 draw，免得一帧烘两遍）

    @property
    def scale_factor(self) -> float:
        """当前档位倍率（不含 DPI）：三档取 SIZES，自定义取 scale_custom。"""
        if self.scale_name == CUSTOM_SCALE:
            return float(self.scale_custom)
        return float(SIZES.get(self.scale_name, SIZES["小"]))

    def set_scale(self, name):
        actions.set_scale(self, name)

    def set_custom_scale(self, value):
        return actions.set_custom_scale(self, value)

    def step_custom_scale(self, delta):
        return actions.step_custom_scale(self, delta)

    def _toggle_follow(self):
        actions.toggle_follow(self)

    def _toggle_topmost(self):
        actions.toggle_topmost(self)

    def _toggle_autostart(self):
        actions.toggle_autostart(self)


    # ------------------------------------------------------------------ #
    # 渲染（实现在 sprite.py）
    # ------------------------------------------------------------------ #
    MOUTH_FRAME = sprite.MOUTH_FRAME
    CLIPS = sprite.CLIPS
    # 尺寸常量挂一份到类上：ui/actions.py 拿不到本模块的全局名（会循环导入），
    # 让它按 pet.SIZES / pet.HEADROOM 读，和这里的定义同源。
    PET_BASE = PET_BASE
    HEADROOM = HEADROOM
    SIZES = SIZES
    CUSTOM_SCALE = CUSTOM_SCALE
    CUSTOM_SCALE_MIN = CUSTOM_SCALE_MIN
    CUSTOM_SCALE_MAX = CUSTOM_SCALE_MAX
    CUSTOM_SCALE_STEP = CUSTOM_SCALE_STEP
    # 「事件 → 随机生成」的清单也挂一份：菜单模块只拿到 pet，不 import 本模块
    SPAWN_KINDS = SPAWN_KINDS
    SPAWN_LABELS = SPAWN_LABELS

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

    # ---------------------------------------------------------------- #
    # 粒子（实现在 fx.py）
    # ---------------------------------------------------------------- #
    def spawn_sparks(self, n=10):
        fx.sparks(self, n)

    def spawn_dust(self, n=5):
        fx.dust(self, n)

    def _step_particles(self, dt):
        fx.step(self, dt)


    # ------------------------------------------------------------------ #
    # 主循环
    # ------------------------------------------------------------------ #
    def tick(self):
        try:
            if self.boss_hidden:
                self._tick_hidden()
            else:
                self._tick()
        except tk.TclError as exc:
            # 以前这里直接 return，一个画布操作的 Tcl 报错就能把整只桌宠冻住（主循环再也不排下一帧）。
            # 只有窗口真的没了才收工，别的一律记日志、下一帧照跑。
            try:
                if not self.root.winfo_exists():
                    return
            except Exception:
                return
            crash.log_error("主循环 TclError", exc)
        except Exception as exc:
            # 任何非 Tcl 异常也不能让 after 链断掉：记 crash.log，继续排下一帧。
            crash.log_error("主循环", exc)
        try:
            self.root.after(self._next_delay(), self.tick)
        except tk.TclError:
            return

    def _tick_hidden(self):
        """老板键隐藏期间暂停模拟/绘制：只保留热键唤醒，CPU 占用降到几乎为零。"""
        if self._boss_pressed:
            self._boss_pressed = False
            if not getattr(self, "_boss_hotkey_suspended", False) \
                    and getattr(self, "hotkey_panel", None) is None:
                self.toggle_boss()

    def _next_delay(self):
        """下一帧隔多久（毫秒）。

        平时 24ms 就够（一次重绘约 32ms，一秒钟三十来帧）；**腾空时提到 12ms**：
        抛物线的顶点本来就慢，按 32ms 一帧画出来只有一帧位移不到半个像素，
        看着就是「跳到最高点卡了一下」。原版是 60fps，顶点那一段能看到四五帧在减速，
        所以只在跳 / 掉的时候加帧率，地面上的开销一点没变。
        老板键隐藏期间窗口不可见，直接降到 150ms 只等热键标志。
        """
        if getattr(self, "boss_hidden", False):
            return 150
        if self.mode in ("jump", "fall") or self.jz > 0.001 or self.jv != 0.0:
            return 12
        return 24

    def _tick(self):
        t = timebase.now()
        dt = min(0.1, t - getattr(self, "_last_t", t))
        self._last_t = t
        self._maybe_refresh_dpi(t)
        w, h = self._win_size()
        ground_y = self._stand_y()

        # 老板键切显隐（回调里只置标志，这里才动窗口）
        if self._boss_pressed:
            self._boss_pressed = False
            if not getattr(self, "_boss_hotkey_suspended", False) \
                    and getattr(self, "hotkey_panel", None) is None:
                self.toggle_boss()

        # ---- 显示自愈 ----
        # 现场反馈：全屏窗口之后再切回来就看不到它了，按 Win+D 回到桌面也看不到。
        # Windows 那边会把这几个 topmost 的透明小窗口一起藏掉（shell 的「显示桌面」
        # 连置顶窗口都藏），或者被别的程序抢走 topmost 位。这里每 1.5 秒问一次
        # 「我还看得见吗」，被藏了就 ShowWindow 回来、topmost 掉了就补上，不抢焦点。
        # 老板键手动藏起来的不算丢窗口，别自愈把它又弹回来。
        if not self.boss_hidden and timebase.now() > self.next_guard:
            self.next_guard = timebase.now() + 1.5
            try:
                root_id = self.root.winfo_id()
                win32.ensure_shown(
                    root_id, bool(int(self.root.attributes("-topmost") or 0)))
            except Exception:
                pass

        # ---- 统一 60Hz 模拟 tick：眨眼/眼皮、buffTime 与掉落物物理共用一条时钟 ----
        tick_steps = self.sim_clock.advance(dt)
        self._eye_accum += dt
        if tick_steps > 0:
            sleeping = self.mode == "sleep"
            time_sleeping = (int((timebase.now() - self.mode_t0) * 60.0)
                             if sleeping else 0)
            damaged = self.hp <= self.max_hp * 0.25
            for _ in range(tick_steps):
                self.eye_helper.update(
                    sleeping=sleeping, time_sleeping=time_sleeping,
                    moderately_damaged=damaged)
                # Buff 216 续时 / 补召，以及雀宝宝 AI 都走同一条 60Hz 时钟
                self.minion.tick_buff()
                if self.minion.active:
                    self.minion.step_tick()
                # 铜短剑挥刺（原版 AI_161，extraUpdates=1 → 每 tick 内部跑 2 次 Update）
                if self.melee.stab is not None:
                    self.melee.step_tick()
            # 原版 buffTime 同为 60Hz 递减；老板键隐藏时模拟暂停，buff 也停
            self.buffs.tick(tick_steps)

        # ---- 复活：死亡计时到点后把人叫回来 ----
        if not self.alive and timebase.now() >= self.revive_at:
            self._revive()

        # ---- 玩家点的持续动作：演到哪儿就占到哪儿 ----
        # 砍树 / 钓鱼 / 挖矿在跑的时候一直占住最高优先级（战斗、挖碑、拾取都得让），
        # 一收场立刻松手 —— 否则树都倒了还在挡，掉在地上的苹果十几秒没人捡。
        if self.chop.active or self.fishing.active or self.mining.active:
            self.gate.hold("player", 0.4)

        # ---- 状态机 ----
        # 鼠标按在它身上就是拖：别的分支这时一律不许抢位置。
        # 以前只靠 on_drag 设一次 "drag"，鼠标不动的那几帧会被 walk（AI 回的指令）
        # 顶掉，y 又被往地面上拽 —— 看着就是拖着的向导上下闪。
        # 但「按一下就走」不算拖：单击（按下没挪过鼠标）以前也会掉进这里被切成 drag，
        # 松手时 drag_moved 是 False 又走不到 fall，于是就卡在被拎起来那个姿势里，
        # 得再拖一次才放得下。所以要挪过鼠标才认。
        if self.dragging and self.drag_moved and self.mode != "drag":
            self.set_mode("drag")
        fighting = self.battle.active or self.event.active
        # 挖墓碑是「复活后必须做完」的一件正事，优先级高于散步 / 跟随 / 捡钱 / 睡觉。
        # 两步分开处理，别一刀切：
        #   · 走过去那一段仍然要 states.run 推进 walk（位移就在那条分支里，
        #     整段跳过人会站着不动、永远到不了碑前 —— 试过，26 秒一动不动）；
        #   · 到了碑前起镐（state="dig"）就必须独占：不然状态机每帧按 idle/walk
        #     把 mode 改掉，挖碑这边一看 mode 不是 mine 就退回 walk，来回抢。
        grave_task = self.grave_dig.active or self.grave_dig._pending is not None
        digging = self.grave_dig.state == "dig"
        if not self.alive:
            # 死亡期间：冻结一切自主动作（不走路、不打架、不跟随），怪在各自离场
            pass
        elif digging:
            # 起镐阶段：走位和动作全归 GraveDig
            pass
        elif self._hop is not None:
            self._tick_hop(t)
        elif self.takeover:
            self._tick_takeover(t, dt, ground_y)
        else:
            states.run(self, t, dt, ground_y)

        # ---- 受击后的击退：几帧里退完，只挪 x ----
        # 放在状态机之后：挨打那一帧已经把 mode 切成 hurt，这里只负责把人推开，
        # 不和 walk / jump / 站平台抢位置。
        self._tick_knock(dt)

        # ---- 站在窗口上：跟窗口走（跳 / 掉 / 拖期间它自己让开） ----
        if self.perch is not None and self._hop is None:
            self._tick_perch(t, dt)

        # ---- 随机场景（就是「刷怪」）----
        # 只负责在到点的时候放一只怪出来；怎么打、打谁全在 scenes 与 combat 里。
        # 站在任务栏 / 窗口上照样能刷：怪刷在那块平台的顶面（见 spawn_line）。
        # 睡着也能刷 —— 怪一出来会把人叫醒（各场景 start 里调 pet.wake()）。
        # 挨着这几条：同一时刻只演一场，谁 active 就全家让路。
        if (not self.dragging and not self.takeover and not self._hop
                and not self.boss_hidden and self.alive
                and not self.grave_dig.active
                and self.mode in ("idle", "walk", "sleep")
                # 只让「占桌面」的那几场互相让路；兔子这种活的背景不算
                and not any(getattr(self, r.attr).active
                            for r in scenes.RULES if r.blocking)):
            now_s = timebase.now()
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

        # ---- 砍树：树在自己的小窗口上，自己推进（不占 _tick 的分支）----
        self.chop.tick(t)

        # ---- 墓碑：抛出/弹跳/放下、石屑飘、复活后走过去挖 ----
        # 只有「人活着、没在忙别的」才轮到挖；死亡期间墓碑照常按物理落位。
        self.graveyard.tick(t)
        if self.alive and not self.dragging and not self.takeover:
            self.grave_dig.tick(t)

        # ---- 兔子：自己跳自己的 ----
        self.bunny.tick(t)

        # ---- 钓鱼 / 挖矿：没有自己的窗口，鱼线浮标就画在主画布上 ----
        self.fishing.tick(t)
        self.mining.tick(t)

        # 走位标记（_fleeing）只在戏里算数。戏演完了它还挂着的话（那趟走被中途
        # set_mode 打断过），下面跟随就会一直以为「他正忙着」，从此再也不跟。
        if not (self.battle.active or self.event.active):
            self._fleeing = False

        # ---- 跟随鼠标（优先级最低）----
        # 身上只能有一只手在用他。谁在用，只有一个判定：`_direction_owner()`
        # 那张阶梯（接管有操作 ＞ 动作 ＞ 向导AI ＞ 接管无操作 ＞ 跟随）。
        # 跟随是最后一名：他打架、走向迷失女孩、捡钱、散步、蹲下捡东西、
        # 播菜单动作，任何一件在干，都不许改他的方向。
        # 三个坑都在这里：
        # 1) 不能每帧都 set_mode，一重置动画就永远停第一帧；
        # 2) 判断距离必须用「夹取之后」的目标 —— 鼠标贴屏幕边时原始目标够不着，
        #    gap 永远大于阈值，就会在 walk / idle 之间每帧来回切，看着就是原地抽；
        # 3) 走 / 跑切换要留迟滞，否则在阈值附近会一帧走一帧跑，腿抽筋。
        # 站窗口 / 任务栏上也照样跟：走到平台边沿时 perch 自己会放手，
        # 人掉到下面那层再接着往鼠标那头走。
        # 「跟随自己走出来的 walk」不会被误判成向导AI：阶梯里散步看 `_auto_walk`、
        # 捡钱看 loot target，都不沾跟随，所以 owner 一直是 follow，不会走一帧停一帧。
        owner = self._direction_owner()
        if (self.follow and not self.dragging and self.alive and owner == "follow"
                and self.gate.allows("idle")
                and self.mode in ("idle", "walk", "run")):
            cx, cy = cursor_pos()
            wl, wt, wr, wb = win32.work_area_at(cx, cy)
            tx = max(wl, min(cx - w / 2, wr - w))
            gap = abs(tx - self.x)
            # 起步门槛 / 停步门槛 / 走跑切换门槛，三档都乘 ui
            if gap < 10 * self.ui:
                self._follow_walk = False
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
                self._follow_walk = True
                self.target_x = tx
                self.dir = 1 if tx - self.x > 0 else -1
        else:
            self._follow_walk = False

        # ---- 掉落物：浮动、超时清理、原版 GrabItems 逐 tick 抓取（用统一时钟）----
        self.loot_sys.tick_bob(t)
        self.loot_sys.tick_pickups(t, steps=tick_steps)

        # ---- 数值衰减 ----
        if timebase.now() - self.last_decay > 20:
            self.last_decay = timebase.now()
            self.hunger = max(0.0, self.hunger - 0.6)
            target_mood = 45 + self.hunger * 0.4
            self.mood += (target_mood - self.mood) * 0.06

        # ---- 绘制 ----
        # 挥斧时窗口临时撑开，好让 1:1 的斧子整把甩得开；别的时候收回去。
        # 放在绘制前：这一帧刚切进 chop 也能立刻撑开，不会第一下就削掉斧头。
        if self.mode == "chop":
            self._set_pad(int(round(CHOP_PAD_X * self.k)), int(round(CHOP_PAD_TOP * self.k)))
        elif self.mode == "mine":
            self._set_pad(int(round(mining_scene.MINE_PAD_X * self.k)),
                          int(round(mining_scene.MINE_PAD_TOP * self.k)),
                          int(round(mining_scene.MINE_PAD_BOTTOM * self.k)))
        elif self.mode == "fish":
            self._set_pad(int(round(fishing_scene.FISH_PAD_X * self.k)),
                          int(round(fishing_scene.FISH_PAD_TOP * self.k)))
        elif (self.mode == "attack" and getattr(self, "inventory", None) is not None
              and self.inventory.selected_item_id() == "finch_staff"):
            # 雀杖挥杖（原版 useStyle=1）需要头顶留白，铜短剑/木弓保持原尺寸
            self._set_pad(int(round(STAFF_PAD_X * self.k)),
                          int(round(STAFF_PAD_TOP * self.k)))
        else:
            self._set_pad(0, 0)
        self.sprite.draw(t)
        # 鱼线/浮标、被挖的矿块：立绘（以及 _set_pad 重建后的立绘）画完后
        # 重新提到上层，否则先建的它们会被后贴的立绘盖住（钓竿看起来没鱼线）。
        if self.mode == "fish":
            try:
                self.fishing.front()
            except Exception as exc:
                crash.log_error("钓鱼绘制", exc)
        elif self.mode == "mine":
            try:
                self.mining.front()
            except Exception as exc:
                crash.log_error("矿块绘制", exc)
        # 雀宝宝画在当前最上层的画布（战斗舞台 / 事件舞台 / 主画布）
        try:
            self.minion.draw()
        except Exception as exc:
            crash.log_error("雀宝宝绘制", exc)
        # 铜短剑挥刺弹幕（同雀宝宝：优先舞台画布，否则主画布合成防打洞）
        try:
            self.melee.draw()
        except Exception as exc:
            crash.log_error("短剑绘制", exc)

        # ---- 天气：下雨时在窗口顶上飘几条雨丝 ----
        # 只有雨、没有全屏叠加窗：为了天气给桌面铺一层透明全屏窗，每秒要重绘
        # 几十次，把刚压下去的稳态开销又抬回去不值当
        if (self.raining() and not self.dragging and not self.battle.active
                and self.mode in ("idle", "walk", "run") and random.random() < 0.12):
            fx.rain(self, 1)

        # 不能只在有粒子时才推进 fx.step：表情气泡（emote_bubble_state）也由它
        # 负责淡入→显示表情→两帧切换→到期清理。没有粒子时跳过会让气泡永远
        # 停在起始的空白淡入帧，6 秒后也不会消失（表现为“选完表情渲染不正常”）。
        self._step_particles(dt)

        # ---- 定期存档 ----
        if timebase.now() - self.last_save > 60:
            self.save()

    # ------------------------------------------------------------------ #
    def save(self):
        store.save(self)


    def quit(self):
        try:
            self.boss_listener.stop()
        except Exception:
            pass
        try:
            self.bunny.stop()
        except Exception:
            pass
        try:
            self.fishing.stop()
        except Exception:
            pass
        try:
            self.mining.stop()
        except Exception:
            pass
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
    """读存档（实现在 store.py；这里留着老名字，工具脚本还在用）。"""
    return store.load()


def main():
    try:
        enable_dpi_awareness()
    except Exception as exc:
        crash.log_error("DPI 初始化", exc)
    try:
        if not single_instance():
            return
    except Exception as exc:
        crash.log_error("单例锁", exc)
        return
    try:
        state = store.load()
        pet = DeskPet(state)
    except Exception as exc:
        crash.log_error("启动", exc)
        # 启动失败不能静默消失：向用户显示一次错误对话框（windowed 打包没有控制台）
        try:
            root = tk.Tk()
            root.withdraw()
            show_dialog(None, "DeskPet 启动失败",
                        "启动时出错，详情见 crash.log：\n%s" % exc,
                        warn=True, modal=True, root=root)
            root.destroy()
        except Exception:
            pass
        return
    pet.root.mainloop()


if __name__ == "__main__":
    main()


