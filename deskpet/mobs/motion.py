# -*- coding: utf-8 -*-
"""运动方式：只管「怎么挪」，不管「挪过去干什么」。

和上一层（`MobSpec`）的分工：spec 说用哪种运动、给什么参数；
这里的类只碰 mob 的 x / feet_y / squash / anim，别的一概不碰。

加一种运动 = 写一个 `Motion` 子类 + 在 `MOTIONS` 里登记。
"""
from __future__ import annotations

import math
import random

import deskpet.config as og


class Motion:
    """所有运动方式的共同接口。只碰 mob 的 x / feet_y / squash / anim。"""

    def __init__(self, mob, params: dict):
        self.mob = mob
        self.p = params or {}
        self.squash = 1.0
        self.anim = 0.0
        self.air = False
        self.moving = False

    def step(self, dt, now):
        raise NotImplementedError

    def visual(self) -> dict:
        return dict(idx=0, squash=self.squash, lean=0.0)


class Static(Motion):
    """钉在原地不动 —— 站着不动的 NPC / 盆栽 / 宝箱怪用它。"""

    def step(self, dt, now):
        self.air = False
        self.moving = False

    def visual(self):
        return dict(idx=0, squash=self.squash, lean=0.0)


class SlimeHop(Motion):
    """原版 AI_001_Slimes：落地站 rest → 起跳前 windup 抖动 → 抛物线 → 落地。

    参数全是原版 tick 值（见 config.py），换皮成绿/紫史莱姆只要改 jump_v / rest。
    """

    def __init__(self, mob, params):
        super().__init__(mob, params)
        p = self.p
        self.jump_v = p.get("jump_v", og.SLIME_JUMP_V)
        self.big_v = p.get("big_v", og.SLIME_BIG_V)
        self.jump_vx = p.get("jump_vx", og.SLIME_JUMP_VX)
        self.big_vx = p.get("big_vx", og.SLIME_BIG_VX)
        self.rest = p.get("rest", og.SLIME_REST)
        self.big_rest = p.get("big_rest", og.SLIME_BIG_REST)
        self.windup = p.get("windup", og.SLIME_WINDUP)
        self.pace = p.get("pace", 0.35)       # 只压等待时间，跳高跳距保持原版
        self.big_every = p.get("big_every", og.SLIME_BIG_EVERY)
        self.vy = 0.0
        self.vx = 0.0
        self.t = float(self.rest)             # 出场那一下就直接起跳
        self.hops = 0
        self.last_big = False
        self.landed = 0.0
        self.lost = False
        self.wander_dir = 1

    def step(self, dt, now):
        mob = self.mob
        zoom = mob.pet.zoom
        cx, ground = mob.pet_center()
        dist = mob.x - cx
        self.lost = not mob.sees_pet()
        self.t += dt
        squash = 1.0

        if self.air:
            # 精确积分（y += v·dt + ½a·dt²）：主循环只有 30fps，
            # 用朴素的「先加再走」每帧都会少算一点，跳高会矮 10% 以上
            g = og.acc(og.GRAVITY, zoom)
            mob.feet_y += self.vy * dt + 0.5 * g * dt * dt
            self.vy += g * dt
            mob.x += self.vx * dt
            if mob.bounds is not None:
                lo, hi = mob.bounds
                if mob.x < lo or mob.x > hi:
                    # 刷在平台上就只在平台里面蹦，别跳到半空外面去
                    mob.x = max(lo, min(hi, mob.x))
                    self.vx = -self.vx * 0.4
            if mob.feet_y >= ground:
                mob.feet_y = ground
                self.air = False
                self.vy = 0.0
                self.vx = 0.0
                self.t = 0.0
                self.hops += 1
                self.landed = 0.10            # 落地压一下，0.1 秒回弹
                squash = 0.78
        elif not mob.dead:
            rest = (self.big_rest if self.last_big else self.rest) * self.pace
            self.landed = max(0.0, self.landed - dt)
            if self.landed > 0:
                squash = 0.78 + 0.22 * (1.0 - self.landed / 0.10)
            t0 = max(0.0, rest - self.windup * self.pace)
            if self.t >= t0:                  # 起跳前抖动（原版 aiAction = 1）
                k = min(1.0, (self.t - t0) / self.windup)
                squash = 0.82 + 0.06 * math.sin(k * math.pi * 6.0)
            if self.t >= rest:
                big = self.hops >= self.big_every
                jv = self.big_v if big else self.jump_v
                rv = self.big_vx if big else self.jump_vx
                self.vy = -og.v(jv, zoom)
                if self.lost:
                    # 看不见人就朝自己那边蹦，别一直朝着人所在的墙上撞
                    if random.random() < 0.5:
                        self.wander_dir = -self.wander_dir
                    self.vx = math.copysign(og.v(rv, zoom) * 0.6, self.wander_dir)
                else:
                    self.vx = math.copysign(og.v(rv, zoom), -dist if abs(dist) > 1.0 else 1.0)
                self.last_big = big
                if big:
                    self.hops = 0
                self.air = True
                self.t = 0.0
                squash = 1.08
        self.squash = squash

    def visual(self):
        return dict(idx=0, squash=self.squash, lean=0.0)


class WalkerChase(Motion):
    """原版 AI_003_Fighters：恒定顶速走过来，贴住就是接触伤害。

    宁芙用的就是这套（2 px/tick）。原版 `AI_007_TownEntities` 也是同一族，
    以后要做「会走路的怪」直接挂这个，改 vmax 就行。
    """

    def __init__(self, mob, params):
        super().__init__(mob, params)
        p = self.p
        self.vmax = p.get("vmax", og.FIGHT_VMAX)     # px/tick
        # 原版 Fighter AI 不是一开跑就全速：每 tick 只加 0.07（NPC.cs AI_003_Fighters
        # 里 `velocity.X += 0.07f`，上限 2f），0 到满速要 0.48 秒。
        # 这边以前直接按满速位移，起步那一下特别冲。
        self.accel = p.get("accel", og.FIGHT_ACCEL)
        # 一个走路循环走过几个身位。原版是 2px/tick + 15fps 动画、14 帧一循环，
        # 折算正好 ~2.9 身位；填 1.15 会让脚步快 2.6 倍，看着就是「腿空转、人在滑」。
        self.stride = p.get("stride", 2.9)
        self.stop_ratio = p.get("stop_ratio", 0.0)   # 贴到自身宽多少倍就停
        self.frames = p.get("frames", 14)            # 循环帧数（精灵表用）
        self.vx = 0.0
        self.wander_dir = 1           # 失去索敌后往哪边溜达
        self.wander_until = 0.0
        self.lost = False

    def step(self, dt, now):
        mob = self.mob
        if getattr(mob, "hold", False):
            # 出手期间站定：蓄力 / 扑出去 / 收招的位置由 abilities.Contact 摆，
            # 走位让开（否则它会一边抬手一边往人身上蹭，扑的距离就看不出来了）
            self.moving = False
            self.vx = 0.0
            self.squash = 1.0
            self.air = False
            return
        cx, _ = mob.pet_center()
        zoom = mob.pet.zoom
        prev_x = mob.x
        vmax = og.v(self.vmax, zoom)
        accel = og.acc(self.accel, zoom)
        self.lost = not mob.sees_pet()
        if self.lost:
            self._wander(dt, now, vmax, accel)
        else:
            self._chase(cx, dt, vmax, accel)
        moved = mob.x - prev_x
        # 朝向只看「人在哪边」，不看这一帧往哪挪 —— 挨箭震退时位移是反的，
        # 以前按位移算朝向，一挨打就猛地转身，看着像朝错方向。
        # 失去索敌的时候看向自己走的那一边。
        if self.lost:
            mob.dir = self.wander_dir
        elif abs(cx - mob.x) > 1.0:
            mob.dir = 1 if cx > mob.x else -1
        stride = max(8.0, mob.w * self.stride)
        self.anim = (self.anim + abs(moved) / stride) % 1.0
        self.moving = abs(moved) > 0.05
        self.squash = 1.0
        self.air = False

    def _chase(self, cx, dt, vmax, accel):
        mob = self.mob
        stop = mob.w * self.stop_ratio
        gap = abs(mob.x - cx) - stop
        if gap > 1.0:
            d = 1.0 if cx > mob.x else -1.0
            self.vx += d * accel * dt
            self.vx = max(-vmax, min(vmax, self.vx))
            mob.x += max(-gap, min(gap, self.vx * dt))
        else:
            self.vx *= 0.8 ** (dt * 60.0)
            if abs(self.vx) < 1.0:
                self.vx = 0.0

    def _wander(self, dt, now, vmax, accel):
        """看不见人就自己溜达：换方向、慢走、不走出脚下这块地方。

        以前只会朝人的水平位置推，人跳上平台 / 掉下去之后它就一直顶着那面空气，
        看着像卡死；现在到点换个方向，像原版那种「游荡」。
        """
        mob = self.mob
        if now >= self.wander_until:
            self.wander_dir = 1 if random.random() < 0.5 else -1
            self.wander_until = now + random.uniform(1.2, 2.8)
        speed = vmax * 0.45
        self.vx += self.wander_dir * accel * dt
        self.vx = max(-speed, min(speed, self.vx))
        x = mob.x + self.vx * dt
        lo, hi = self._bounds()
        if x < lo or x > hi:
            # 走到这块平台的边沿就掉头，别走出去悬空
            x = max(lo, min(hi, x))
            self.wander_dir = -self.wander_dir
            self.vx = 0.0
            self.wander_until = 0.0
        mob.x = x

    def _bounds(self):
        """能溜达的范围：刷在平台上就是那块平台的左右边，否则整块虚拟屏。"""
        mob = self.mob
        if mob.bounds is not None:
            lo, hi = mob.bounds
            pad = mob.w * 0.6
            if hi - lo > pad * 2:
                return lo + pad, hi - pad
        vl = mob.stage.vl
        vr = vl + mob.stage.vw
        return vl + mob.w * 0.5, vr - mob.w * 0.5

    def visual(self):
        n = max(1, int(self.p.get("frames", 14)))
        # 站着的时候回第 0 帧（原版就是这样）。以前停在哪儿就定格在那一帧，
        # 常见停在「一条腿迈出去」的中间帧，看着像半蹲着不动。
        idx = (int(self.anim * n) % n) if getattr(self, "moving", False) else 0
        return dict(idx=idx, squash=self.squash, lean=0.0)


# 名字 -> 类。加一种运动方式就在这里加一行
MOTIONS: dict[str, type] = {
    "static": Static,
    "hop": SlimeHop,
    "chase": WalkerChase,
}
