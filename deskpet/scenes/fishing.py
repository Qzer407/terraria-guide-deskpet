# -*- coding: utf-8 -*-
"""钓鱼：甩竿 → 浮标漂着 → 咬钩 → 收线，钓上来一条鱼或者一个木匣。

为什么不做成 `scenes.RULES` 里的一场：它是**菜单点的一次性动作**，和砍树
同一个性质（人在干活，不是敌人来了）。所以由 `ui/actions.fish` 起头、
主循环每帧 `tick`。这条分工写在 `scenes/tree.py` 的模块注释里，钓鱼照着走。

画法：
* 竿子画在人的手上 —— `art.render(rod=True)`，原版木钓竿 48x42 按 1:1 贴，
  握把压在拳头上，竿梢指向前上方。
* 鱼线和浮标画在**主画布**上。砍树要另开窗口是因为树有 142 游戏像素高，
  塞不进 64 的格子；浮标只离人 30 游戏像素，把窗口左右撑开一点（FISH_PAD_X）
  就放得下，没必要再养一个 topmost 窗口。

时间（`WAIT`）不是原版常量：原版钓鱼的等待是按水体大小和渔力掷骰的，
wiki 只说要等一会儿。桌面上取 2.6~5.4 秒；木匣独立掷骰 10%（默认无药水，
见 CRATE_CHANCE 出处），其余钓获为鱼。
"""
from __future__ import annotations
from deskpet import timebase

import math
import random
import time

import deskpet.art as pet_art
from deskpet import fx, sfx

# 甩竿时窗口左右各撑开多少（游戏像素）：浮标落在身前 68 格像素处，
# 不撑开就会被画布右边切掉半个。竿梢改到原版竿尖（右上端）后比旧版再往外
# 伸约 27 像素，留边按「竿梢 + 浮标 + 3px 浮标头」都落在画布内重算过。
FISH_PAD_X = 44
FISH_PAD_TOP = 12       # 竿梢比手高出小半个人，得往头顶借一点

# 鱼线得压在主立绘上面：以前只 raise 了浮标、没 raise 线，线又是暗灰 1px，
# 被立绘整条盖在后面看起来就是「没有鱼线」。现在用原版浅色鱼线观感 +
# 每帧 sprite.draw 之后 front() 重提「线 → 浮标」。
# 等待时长：原版木钓竿渔力 5 时浮标计时约 660/(1~2 + 5/30 + 1~2) ≈ 4.4 秒，
# 有 1/60 概率 +60 提前咬钩；桌宠取 2.6~5.4 秒覆盖这个分布。
# 木匣 10%（原版无宝匣药水时独立 10% 掷骰）；其余为森林基础鱼种鲈鱼。
# 出处：Terraria 1.4.5.8 Projectile.cs FishingCheck / AI_061_FishingBobber（L71902-71918）。
CAST = 0.45             # 甩出去
WAIT = (2.6, 5.4)       # 浮标在水面等鱼咬钩
BITE = 0.55             # 咬钩到收线之间（浮标下沉 + 水花）
REEL = 0.40             # 收线回来

# 浮标落点离身体中心多远（游戏像素）。得比竿梢更远（竿梢在体侧偏外
# 约 61 像素），否则鱼线是往回拉的、看着像挂在竿上；68 刚好甩出一小段弧。
REACH = 68.0
# 木匣概率：原版宝匣独立掷骰，默认 10%（宝匣药水 25%）；桌宠无药水，取默认 10%。
# 出处：Kiwix《Fishing》、灰机 wiki《钓鱼》、switchbladegaming 引 1.4.5.8 代码。
CRATE_CHANCE = 0.10
# 木钓竿渔力 5（全钓竿最低档，8 木合成）；可钓鲈鱼(Bass)、木匣等基础渔获。
# 桌宠无渔力/鱼饵数值系统，WAIT 时长按掷骰简化，渔力仅作数值档案备查。
# 出处：terrariamap《Wood Fishing Pole》、IGN Fishing、lootlore 钓鱼指南。


class Fishing:
    """钓鱼这一场戏的全部状态。`app.DeskPet` 挂一个实例，主循环每帧 tick。"""

    def __init__(self, pet):
        self.pet = pet
        self.active = False
        self.phase = "idle"        # cast / wait / bite / reel
        self.t0 = 0.0              # 本阶段开始时刻
        self.wait_for = 0.0        # 这一竿要等多久
        self.line = None           # 鱼线（画布 line）
        self.bob_top = None        # 浮标上红
        self.bob_bot = None        # 浮标下白
        self._bob = (0.0, 0.0)     # 浮标当前的画布坐标
        self._tip = (0.0, 0.0)     # 竿梢当前的画布坐标

    # ---------------- 开场 / 收场 ---------------- #
    def start(self) -> bool:
        pet = self.pet
        if self.active:
            return False
        if pet.mode in ("drag", "fall", "jump", "sleep"):
            return False
        # 浮标甩在右边，人就朝右站
        pet.dir = 1
        self._build()
        self.phase = "cast"
        self.t0 = timebase.now()
        self.wait_for = random.uniform(*WAIT)
        self.active = True
        pet.set_mode("fish")
        return True

    def stop(self, drop=False):
        pet = self.pet
        if drop and self.active:
            self._drop()
        for item in (self.line, self.bob_top, self.bob_bot):
            if item is not None:
                try:
                    pet.canvas.delete(item)
                except Exception:
                    pass
        self.line = self.bob_top = self.bob_bot = None
        if self.active and pet.mode == "fish":
            pet.set_mode("idle")
        self.active = False
        self.phase = "idle"

    # ---------------- 画布上的三件东西 ---------------- #
    def _build(self):
        """鱼线 + 浮标。只在开竿时建一次，之后每帧只改坐标。"""
        pet = self.pet
        k = pet.k
        self.line = pet.canvas.create_line(0, 0, 0, 0, fill="#ece8d8",
                                           width=max(1, int(round(k))))
        # 原版浮标是上红下白的小圆头，这里用两个矩形拼（画布只有色键，不糊边）
        w = max(2, int(round(3 * k)))
        self.bob_top = pet.canvas.create_rectangle(0, 0, w, w, fill="#e23a2e", width=0)
        self.bob_bot = pet.canvas.create_rectangle(
            0, w, max(1, int(round(w * 0.6))), w + max(1, int(round(2 * k))),
            fill="#f4f4f4", width=0)
        self._bob = self._tip

    # ---------------- 几何 ---------------- #
    def _geom(self):
        """每帧现算的两个点：(竿梢, 浮标落点)，都是画布坐标。

        窗口的留边（pad）要到主循环末尾才生效，所以这里不缓存 —— 现算就永远对得上。
        """
        pet = self.pet
        k = pet.k
        w, h = pet._win_size()
        art = pet.art_size()          # 屏幕像素（和 render 的 size 同口径）
        tip = pet_art.rod_tip(art, True, pet.pad, pet.pad_top)
        tip = (tip[0], h - (art + pet.pad_top) + tip[1])
        # 身体中心 = 留边 + 32 游戏像素；浮标再往前 REACH。
        # 注意 art_size() 是**屏幕像素**，拿它乘 k 会多缩一次（第一版就这么把浮标
        # 甩到窗口外面的），这里一律用游戏像素换算
        base = (pet.pad + (pet_art.BASE * 0.5 + REACH) * k, h - 4.0 * k)
        return tip, base

    # ---------------- 每帧 ---------------- #
    def tick(self, t):
        if not self.active:
            return
        pet = self.pet
        # 优先级：被拎起来 / 动作被别的顶掉（接管动手时 states 会把 mode 换走）→ 收竿
        if pet.dragging or pet.mode != "fish":
            self.stop(drop=False)
            return

        tip, base = self._geom()
        self._tip = tip
        el = t - self.t0

        if self.phase == "cast":
            p = min(1.0, el / CAST)
            e = 1.0 - (1.0 - p) ** 2                # 甩出去：先快后慢
            x = tip[0] + (base[0] - tip[0]) * e
            y = tip[1] + (base[1] - tip[1]) * e - math.sin(math.pi * p) * 6.0 * pet.k
            self._bob = (x, y)
            if p >= 1.0:
                self._next("wait")
        elif self.phase == "wait":
            # 浮标随水轻轻上下；等的时长是开竿时掷好的
            x, y = base
            self._bob = (x, y + math.sin(el * 2.1) * 1.4 * pet.k)
            if el >= self.wait_for:
                self._next("bite")
                fx.splash(pet, x, y, 7)
                sfx.play("splash")
        elif self.phase == "bite":
            x, y = base
            # 先猛地沉下去，再回位 —— 就是原版「浮标一沉」的那一下
            dip = math.sin(min(1.0, el / BITE) * math.pi)
            self._bob = (x, y + dip * 5.0 * pet.k)
            if el >= BITE:
                self._next("reel")
        else:                                        # reel
            p = min(1.0, el / REEL)
            e = p * p
            self._bob = (base[0] + (tip[0] - base[0]) * e,
                         base[1] + (tip[1] - base[1]) * e)
            if p >= 1.0:
                self.stop(drop=True)
                return

        self._paint()

    def _next(self, phase):
        self.phase = phase
        self.t0 = timebase.now()

    def _paint(self):
        """把鱼线从竿梢拉到浮标，浮标画在线的末端。"""
        pet = self.pet
        if self.line is None:
            return
        k = pet.k
        x, y = self._bob
        try:
            pet.canvas.coords(self.line, self._tip[0], self._tip[1], x, y - 1.2 * k)
            w = max(2, int(round(3 * k)))
            pet.canvas.coords(self.bob_top, x - w / 2, y - w, x + w / 2, y)
            pet.canvas.coords(self.bob_bot, x - w * 0.3, y, x + w * 0.3,
                              y + max(1, int(round(2 * k))))
            # 浮标得压在立绘上面（立绘每换一帧都会重贴一张图）
            pet.canvas.tag_raise(self.bob_top)
            pet.canvas.tag_raise(self.bob_bot)
        except Exception:
            pass

    def front(self):
        """主循环在 sprite.draw 之后调：把鱼线和浮标重新提到最上层。

        Tk 的 z 序按创建先后排；立绘每换一帧 / _set_pad 重建都会盖到
        早先建好的 line 上，所以每帧画完立绘后都要按「线→浮标」重提一次。
        """
        if not self.active or self.line is None:
            return
        try:
            for item in (self.line, self.bob_top, self.bob_bot):
                if item is not None:
                    self.pet.canvas.tag_raise(item)
        except Exception:
            pass

    # ---------------- 钓上来什么 ---------------- #
    def _drop(self):
        """收线到底：在浮标落点掉一件战利品，走原来的掉落物流程（他会自己走过去捡）。"""
        pet = self.pet
        _tip, base = self._geom()
        kind = "crate" if random.random() < CRATE_CHANCE else "fish"
        pet.drop_loot(pet.x + base[0], pet.stand_feet(), kind)
