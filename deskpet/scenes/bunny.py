# -*- coding: utf-8 -*-
"""兔子：桌面上溜达的原版小动物（Bunny）。

它不主动打架，就是「活的背景」：在地上跳着走，人一靠近就跑开，
待够了就跳出屏幕。原版素材 30x28 一帧、横排 7 帧的跑跳循环，
按 1:1 像素尺子贴（和角色、史莱姆同一把尺子）。

**它现在也会挨箭**：向导在打架时射偏 / 兔子挡在弹道上，兔子会被打中。
原版 Bunny 只有 5 HP、木箭 5 伤 —— 一箭就死（[wiki] Bunny / [wiki] Wooden Arrow）。
死的时候闪白一下、**噗地散成一团白烟加几块肉色碎屑**（原版小动物被击杀就是这个手感），
然后原地消失，**不掉东西**。

窗口只有兔子那么大，每一跳直接搬窗口 —— 和掉落物、树是同一套做法，
比开一块大画布省事，也不用管透明区域的命中。
"""
from __future__ import annotations
from deskpet import timebase

import math
import random
import time
import tkinter as tk

from PIL import Image, ImageTk

import deskpet.config as og
import deskpet.paths as paths
from deskpet import scaling, visibility
from deskpet import sfx
from deskpet.win32 import KEY, make_click_through, place_below, virtual_screen

SRC_W, SRC_H = 30, 28      # 原版 Bunny 一帧
N_FRAMES = 7               # 跑跳循环
# 兔子走原版 Passive AI（#7：走、跳坑、吃击退）；wiki 未公开 critter 跳跃滞空/距离/
# 高度/逃离触发距离的数值，下面 HOP_* / REST / FLEE_REACH / LIFE / FLEE_LIFE 均为
# 桌面观感值，列入待评估，未照搬原版物理。
HOP_TIME = 0.42            # 一跳的滞空时间（原版跳跃感偏轻）
HOP_DIST = 22.0            # 一跳走多远（游戏像素）
HOP_PEAK = 9.0             # 跳多高（游戏像素）
REST = (0.35, 1.1)         # 落地后歇多久
FLEE_REACH = 96.0          # 人离这么近就逃（游戏像素）
LIFE = (22.0, 40.0)        # 待多久自己走掉（秒）
FLEE_LIFE = (6.0, 10.0)    # 被赶来赶去时缩到这么长，别赖着不走

# 挨箭：[wiki] 普通兔子 5 HP / 0 防；木箭 9 伤撞 0 防=9，一箭死。
# 血量接 config 常量，受击走减防 + 暴击，与怪物/女孩口径一致。
BUNNY_HITS = og.BUNNY_HP
HIT_FLASH = 0.16           # 挨打闪白多久
DIE_TIME = 0.15            # 挨打就冒烟，本体再白闪一下就走（别拖成 0.2s，像卡了一下）
# 原版兔兔**不掉钱**（Wiki 统计表的 Coins 是 No coins，只有金兔等变体才值钱），
# 所以这里默认不掉落。想让它掉就写 "coin"，走既有掉落回路不用改别处。
DROP_KIND = None

_FRAMES: dict[int, list] = {}


def frames(w: int, h: int) -> list[Image.Image]:
    """把 7 帧缩到窗口大小（最近邻，保持像素块）。"""
    key = (w, h)
    got = _FRAMES.get(key)
    if got is not None:
        return got
    sheet = Image.open(paths.BUNNY_SHEET).convert("RGBA")
    out = []
    for i in range(N_FRAMES):
        f = sheet.crop((i * SRC_W, 0, (i + 1) * SRC_W, SRC_H))
        out.append(f.resize((w, h), Image.NEAREST))
    _FRAMES[key] = out
    return out


class Bunny:
    """对外暴露 active / start / stop / tick，外加挨箭要用的 hit_test / on_hit。"""

    #: 箭按 team 过滤：向导的箭（team="guide"）才打兔子，怪的箭不打小动物。
    #: 名字别用 "mob"，否则会被向导的箭当成敌人 —— 那就不是误伤了。
    team = "bunny"

    def __init__(self, pet):
        self.pet = pet
        self.active = False
        self.win = None
        self.canvas = None
        self.item = None
        self.photo = None
        self.photos = []
        self.photos_flip = []
        self.w = 0
        self.h = 0
        self.x = 0.0            # 窗口左上角
        self.y = 0.0
        self.dir = 1
        self.phase = "rest"     # rest / hop
        self.t_next = 0.0       # 下一次起跳的时刻
        self.hop_t0 = 0.0
        self.hop_from = 0.0
        self.hop_to = 0.0
        self.deadline = 0.0
        self.leaving = False
        # 挨箭
        self.hp = BUNNY_HITS
        self.flash_until = 0.0       # 闪白到什么时候（perf_counter 钟）
        self.dying = False
        self.die_t0 = 0.0
        self.fx = None               # 死亡特效用的粒子系统，由 Arrows.step 注入
        self.photos_flash = []
        self.photos_flash_flip = []
        scaling.of(pet).register(self)

    def _load_frames(self):
        """按当前世界系数重建 7 帧 × 4 套（普通/翻转/闪白/翻转闪白）贴图。"""
        pet = self.pet
        k = pet.k
        self.w = max(10, int(round(SRC_W * k)))
        self.h = max(10, int(round(SRC_H * k)))
        self.photos = [ImageTk.PhotoImage(pet._to_photo(f))
                       for f in frames(self.w, self.h)]
        self.photos_flip = [ImageTk.PhotoImage(pet._to_photo(f))
                            for f in flipped_frames(self.w, self.h)]
        self.photos_flash = [ImageTk.PhotoImage(pet._to_photo(f))
                             for f in flash_frames(self.w, self.h)]
        self.photos_flash_flip = [
            ImageTk.PhotoImage(pet._to_photo(f))
            for f in flipped_frames(self.w, self.h, flash=True)]

    def on_scale(self, scale):
        """大小档位变化：原地重烘兔子帧并保持脚底/水平中心不变。"""
        if not self.active:
            return
        old_w, old_h = self.w, self.h
        old_cx = self.x + old_w / 2.0
        old_bottom = self.y + old_h
        self._load_frames()
        if (self.w, self.h) == (old_w, old_h):
            return
        vl, _vt, vr, _vb = virtual_screen()
        self.x = max(vl + 6, min(old_cx - self.w / 2.0, vr - self.w - 6))
        self.y = old_bottom - self.h
        self._cur = None
        self._pos = None
        if self.win is not None:
            self.win.config(width=self.w, height=self.h)
        if self.canvas is not None:
            self.canvas.config(width=self.w, height=self.h)
        self._place()

    # ---------------- 上场 / 收场 ---------------- #
    def start(self) -> bool:
        pet = self.pet
        if self.active:
            return False
        if pet.mode in ("drag", "fall"):
            return False
        k = pet.k
        self._load_frames()
        vl, _vt, vr, _vb = virtual_screen()
        cx = pet.x + pet._win_size()[0] * 0.5
        side = random.choice((-1, 1))
        # 从屏幕一侧进场：离人 120~260 像素，别一出现就贴脸
        sx = cx + side * random.uniform(120, 260) * k
        self.x = max(vl + 6, min(sx, vr - self.w - 6))
        self.y = pet.stand_feet() - self.h
        self.dir = 1 if cx > self.x else -1        # 先朝人这边
        self.phase = "rest"
        now = timebase.now()      # 主循环传进来的 t 就是这个钟
        self.t_next = now + random.uniform(0.2, 0.6)
        self.deadline = now + random.uniform(*LIFE)
        self.leaving = False
        self.hp = BUNNY_HITS
        self.flash_until = 0.0
        self.dying = False
        self.die_t0 = 0.0
        self._cur = None
        self._open()
        self.active = True
        self._pos = None
        self._place()
        return True

    def stop(self):
        self._close()
        self.active = False
        self.phase = "rest"

    def _open(self):
        pet = self.pet
        self.win = tk.Toplevel(pet.root)
        self.win.overrideredirect(True)
        # 兔子跟人同进退：人没勾「总在最前」时兔子也别置顶。否则会出现
        # 「任务栏把向导盖住了、兔子还在任务栏上面跳」——看着就像人没了。
        self.win.attributes("-topmost", bool(int(pet.root.attributes("-topmost") or 0)))
        self.win.config(bg=KEY)
        try:
            self.win.wm_attributes("-transparentcolor", KEY)
        except Exception:
            pass
        self.canvas = tk.Canvas(self.win, width=self.w, height=self.h, bg=KEY,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self.item = self.canvas.create_image(0, 0, image=self.photos[0], anchor="nw")
        try:
            make_click_through(self.win.winfo_id())
        except Exception:
            pass
        # 兔子在人后面：后建的 Toplevel 默认压在人身上，排一次 Z 序
        try:
            pet.root.lift()
            place_below(self.win.winfo_id(), pet.root.winfo_id())
        except Exception:
            pass
        visibility.of(pet).register_window(self.win)

    def _close(self):
        if self.win is not None:
            visibility.of(self.pet).unregister_window(self.win)
            try:
                self.win.destroy()
            except Exception:
                pass
        self.win = None
        self.canvas = None
        self.item = None
        self.photo = None

    # ---------------- 每帧 ---------------- #
    def _place(self):
        """搬窗口。整数坐标没变就不发 geometry —— 实测兔子 57% 的搬动是原地重复。"""
        if self.win is None:
            return
        pos = (int(round(self.x)), int(round(self.y)), self.w, self.h)
        if pos == getattr(self, "_pos", None):
            return
        self._pos = pos
        self.win.geometry("%dx%d+%d+%d" % (pos[2], pos[3], pos[0], pos[1]))

    def _set_frame(self, idx: int, flip: bool, flash: bool = False):
        if self.canvas is None:
            return
        idx = max(0, min(N_FRAMES - 1, idx))
        key = (idx, flip, flash)
        if getattr(self, "_cur", None) == key:
            return
        self._cur = key
        if flash:
            im = (self.photos_flash_flip if flip else self.photos_flash)[idx]
        else:
            im = (self.photos_flip if flip else self.photos)[idx]
        self._photo = im            # 留个引用，别让 PhotoImage 被 GC 掉
        self.canvas.itemconfig(self.item, image=im)

    # ---------------- 挨箭 ---------------- #
    def accepts(self, team: str) -> bool:
        """只有向导的箭能打兔子。怪物的箭（team="mob"）照原版不误伤小动物。"""
        return team == "guide" and not self.dying

    def hit_test(self, x: float, y: float) -> bool:
        """屏幕坐标命中判定。

        窗口按原版帧开，但四角是透明色键；收紧到中心 76% 的盒子里，
        箭擦着耳朵过去不算打中。
        """
        if not self.active or self.dying or self.win is None:
            return False
        cx = self.x + self.w * 0.5
        cy = self.y + self.h * 0.5
        return abs(x - cx) <= self.w * 0.38 and abs(y - cy) <= self.h * 0.38

    def on_hit(self, x: float, y: float, damage=None):
        if not self.active or self.dying:
            return
        attack = og.ARROW_DMG if damage is None else damage
        mods = self.pet.buffs.stats() if getattr(self.pet, "buffs", None) else {}
        attack = attack * (1.0 + mods.get("damage", 0.0))
        net = og.reduce_outgoing(attack, og.BUNNY_DEFENSE)
        if random.random() < og.CRIT_CHANCE + mods.get("crit", 0.0):
            net *= og.CRIT_MULT
        self.hp -= net
        self.flash_until = timebase.now() + HIT_FLASH
        # 命中方向：箭从哪边来（= 方向往哪飞），原版 Dust.NewDust 用 hitDirection 甩烟
        self._hit_dir = 1 if (self.x + self.w * 0.5) >= x else -1
        sfx.play("hit")
        if self.hp <= 0:
            self._die()
            return
        # 还有血：受惊，朝箭来的反方向蹦，并提前离场
        self.dir = self._hit_dir
        self.phase = "rest"
        self.t_next = timebase.now()
        self.deadline = min(self.deadline,
                            timebase.now() + random.uniform(*FLEE_LIFE))

    def _die(self):
        self.dying = True
        self.die_t0 = timebase.now()
        self.phase = "rest"          # 死相用站立帧，别再往前扑
        self.flash_until = 0.0
        sfx.play("hurt")             # 原版小动物死是一声短促叫，不是中箭那声「叮」
        # 烟在「打死的这一瞬」就冒，不等白闪结束 —— 之前放在消失那一步，
        # 命中到冒烟隔着 0.2 秒，看着像卡了一下才出特效
        self._puff()

    def _puff(self):
        """死亡特效：按原版 NPC ID 299 的 HitEffect 分支。

        原版：10 粒 Dust type=5（SpeedX = 2*hitDirection, SpeedY = -2，叠加
        Dust.NewDust 每轴 ±2.0 px/tick 抖动；重力 0.1 px/tick²、水平 0.99/tick 摩擦）
        + 1 块 Gore_433（初速 X ±2.0、Y -1~-3 px/tick，重力 0.2 px/tick²）。
        全部按游戏单位经 og.v/acc 换算，随世界缩放 zoom 缩放。
        """
        fx = getattr(self, "fx", None)
        stage = getattr(fx, "stage", None)
        if fx is None or stage is None or getattr(stage, "canvas", None) is None:
            return
        pet = self.pet
        k = pet.k
        zoom = getattr(pet, "zoom", k)
        hit_dir = 1 if getattr(self, "_hit_dir", 1) >= 0 else -1
        cx = self.x + self.w * 0.5 - stage.vl
        cy = self.y + self.h * 0.55 - stage.vt
        # Dust.NewDust(position, width, height, 5, 2*hitDirection, -2)：位置在兔子 hitbox 内随机
        for _ in range(og.BUNNY_DEATH_DUST_N):
            px = self.x + random.uniform(0.0, max(1.0, self.w)) - stage.vl
            py = self.y + random.uniform(0.0, max(1.0, self.h)) - stage.vt
            vx_tick = (og.BUNNY_DEATH_DUST_SX_TICK * hit_dir
                       + random.uniform(-og.DUST_JITTER_TICK, og.DUST_JITTER_TICK))
            vy_tick = (og.BUNNY_DEATH_DUST_SY_TICK
                       + random.uniform(-og.DUST_JITTER_TICK, og.DUST_JITTER_TICK))
            r = random.uniform(1.6, 2.6) * k
            fx.block(px, py, r, random.choice(("#ffffff", "#f3f3f3", "#e9e9e9")),
                     og.v(vx_tick, zoom), og.v(vy_tick, zoom),
                     random.uniform(0.34, 0.60),
                     grav=og.acc(og.DUST_GRAVITY, zoom),
                     friction=og.DUST_FRICTION_TICK,
                     stop_vy=40.0 * k)
        # Gore.NewGore(position, velocity, 433)：肉块 1 块，原版随机初速 + gore 重力
        for _ in range(og.BUNNY_GORE_COUNT):
            vx_tick = random.uniform(-og.GORE_SPAWN_VX_TICK, og.GORE_SPAWN_VX_TICK)
            vy_tick = -random.uniform(og.GORE_SPAWN_VY_MIN_TICK,
                                      og.GORE_SPAWN_VY_MAX_TICK)
            r = max(0.8, random.uniform(2.5, 4.0) * k)
            fx.block(cx, cy, r,
                     random.choice(("#f7b6bf", "#ea93a0", "#d9737f")),
                     og.v(vx_tick, zoom), og.v(vy_tick, zoom),
                     random.uniform(0.45, 0.80),
                     grav=og.acc(og.GORE_GRAVITY, zoom),
                     stop_vy=40.0 * k)
        fx.flash(cx, cy, max(5.0, self.w * 0.32), life=0.09)

    def _drop_and_vanish(self):
        pet = self.pet
        # 烟已经在 _die 里冒过了，这里只关窗、掉东西
        if DROP_KIND:
            cx = self.x + self.w * 0.5
            feet = self.y + self.h
            try:
                pet.drop_loot(cx, feet, DROP_KIND)
            except Exception:
                pass
        self.stop()

    # ---------------- 溜达 ---------------- #
    def tick(self, t: float):
        if not self.active:
            return
        pet = self.pet
        k = pet.k
        vl, _vt, vr, _vb = virtual_screen()
        if self.win is None:
            self.stop()
            return

        # 被打死了：闪白一下、原地消失，然后把铜币掉在它脚下
        if self.dying:
            elapsed = t - self.die_t0
            self._set_frame(0, self.dir > 0, flash=elapsed < DIE_TIME * 0.75)
            if elapsed >= DIE_TIME:
                self._drop_and_vanish()
            return

        flash = t < self.flash_until

        # 人一靠近就逃：方向拨开，状态从「歇着」立刻转「跳」
        cx_pet = pet.x + pet._win_size()[0] * 0.5
        cx_bun = self.x + self.w * 0.5
        near = (not self.leaving) and abs(cx_pet - cx_bun) < FLEE_REACH * k
        if near:
            away = 1 if cx_bun >= cx_pet else -1
            if self.dir != away:
                self.dir = away
            if self.phase == "rest" and t >= self.t_next:
                self.t_next = t          # 立刻起跳

        # 时间到：朝外走，直到出屏
        if t > self.deadline:
            self.leaving = True
            self.dir = 1 if cx_bun >= cx_pet else -1

        if self.phase == "rest":
            self._set_frame(0, self.dir > 0, flash=flash)
            if t >= self.t_next:
                self.phase = "hop"
                self.hop_t0 = t
                self.hop_from = self.x
                dist = HOP_DIST * k * (1.35 if (near or self.leaving) else 1.0)
                self.hop_to = self.x + self.dir * dist
        else:
            span = HOP_TIME * (0.82 if (near or self.leaving) else 1.0)
            u = (t - self.hop_t0) / span
            if u >= 1.0:
                self.x = self.hop_to
                self.phase = "rest"
                self.t_next = t + random.uniform(*REST) * (0.45 if near else 1.0)
            else:
                self.x = self.hop_from + (self.hop_to - self.hop_from) * u
                # 抛物线：4h·u(1-u)，一跳一个拱
                self.y = (pet.stand_feet() - self.h
                          - 4.0 * HOP_PEAK * k * u * (1.0 - u))
                self._set_frame(int(u * N_FRAMES), self.dir > 0, flash=flash)

        self.y = pet.stand_feet() - self.h if self.phase == "rest" else self.y
        self._place()

        # 出屏就收场（离场时才算，平时可能站在屏幕边上）
        if self.leaving and (self.x < vl - self.w or self.x > vr):
            self.stop()

    # 兼容老写法
    def update(self, t):
        self.tick(t)


def flash_frames(w: int, h: int) -> list[Image.Image]:
    """挨打闪白：原版受击就是整只变白一瞬，不是叠个红框。

    用每帧自己的 alpha 当遮罩刷成一整块白，形状不变、边缘还是像素边，
    「嘭」地一闪比发光滤镜更像 Terraria。
    """
    key = (w, h, "flash")
    got = _FRAMES.get(key)
    if got is not None:
        return got
    out = []
    for f in frames(w, h):
        white = Image.new("RGBA", f.size, (255, 255, 255, 255))
        white.putalpha(f.getchannel("A"))
        out.append(white)
    _FRAMES[key] = out
    return out


def flipped_frames(w: int, h: int, flash: bool = False) -> list[Image.Image]:
    """朝右的一套。

    原版 `Bunny.png` 是**朝左**画的：眼睛在距左侧 6~7 像素那一列，耳朵和脸都在左边，
    身子的重量也压在左边（左边 10 列 184 个不透明像素，右边 10 列 84 个）。
    所以**往右走**才要整帧镜像 —— 以前写成 `dir < 0` 时镜像，结果往左走显示朝右、
    往右走显示朝左，怎么看都是「反着跳」。
    """
    key = (w, h, "flip", bool(flash))
    got = _FRAMES.get(key)
    if got is not None:
        return got
    src = flash_frames(w, h) if flash else frames(w, h)
    out = [f.transpose(Image.FLIP_LEFT_RIGHT) for f in src]
    _FRAMES[key] = out
    return out
