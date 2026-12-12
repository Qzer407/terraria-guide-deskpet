# -*- coding: utf-8 -*-
"""随机事件：迷失女孩 → 宁芙。

素材全部来自游戏原版（本机 Terraria 的 xnb 解出来，和 guide_official.png 同一像素尺度）：
    assets/source/lost_girl_sheet.png   20x322  7 帧 x 20x46   f0 伪装站姿 … f6 宁芙站姿
    assets/source/nymph_sheet.png       38x784  14 帧 x 38x56  宁芙动作循环

流程（这一段是本文件独有的「剧本」，别的怪不走这条线）：
    SPAWN     淡入（缩放进场 + 扬灰）
    WAIT      站着装可怜，每 1.6s 抖一下；20s 没人来就走掉；向导会自己走过来看
    TRANSFORM 播原版 7 帧变形（0.05s/帧）
    FIGHT     宁芙近战：贴地走过来撞人；**这里换成了通用 Mob**（mobs.SPECS["nymph"]）
    DIE       白闪 → 碎成 gore → 掉金币（Mob 的死亡流程）
    DONE      收场

为什么要分两套：女孩是「站着等」的剧情 NPC，宁芙才是会打架的怪。
怪物那一半（血量、命中盒、碎块、掉币、运动）全在 mobs.py，这个文件只管剧本。
"""
from __future__ import annotations

import math
import os
import random
import time
import tkinter as tk

import arena
import guide_ai
import mobs
import projectile

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets", "source")

# 女孩的帧表（变身动画就用它前 7 帧）
LG_PATH = os.path.join(ASSETS, "lost_girl_sheet.png")
LG_FW, LG_FH, LG_N = 20, 46, 7

# 时间参数
WAIT_LIFE = 20.0        # 没人靠近多久走掉
TRANS_DT = 0.05         # 变形每帧
SPAWN_T = 0.40

# 触发距离（屏幕像素，会乘 ui）
TRIGGER = 250.0

# 喊打喊杀的节奏：射程、间隔都跟打史莱姆保持一致
SHOOT_GAP = 0.9         # 向导自动射箭间隔（0.52 秒拉弓 + 间隙）
CONTACT_WARMUP = 0.6    # 变身完先给 0.6 秒，别一出场就撞

GIRL = mobs.Sprite(LG_PATH, LG_FW, LG_FH, n=LG_N, foot_pad=2)


class NymphEvent:
    """迷失女孩 / 宁芙事件。挂在 pet.event 上，与 pet.battle 互斥。"""

    def __init__(self, pet):
        self.pet = pet
        self.stage = arena.Stage(pet)
        self.particles = arena.Particles(self.stage)
        self.arrows_sys = projectile.Arrows(self.stage, pet)
        self.ai = guide_ai.GuideFighter(pet, self.arrows_sys, shoot_gap=SHOOT_GAP)
        self.job = None
        self.active = False
        self.state = "off"

        self.girl_item = None
        self.mob = None

        self.x = 0.0            # 她 / 它的中心 x（屏幕坐标）
        self.ground = 0.0       # 脚底 y
        self.k = 1.0            # 每个源像素多大
        self.dir = -1
        self.stage_t0 = 0.0

        self.squash = 1.0
        self.lean = 0.0
        self.anim = 0.0

    # ---------------- 对外 ---------------- #
    @property
    def win(self):
        return self.stage.win

    @property
    def hp(self):
        """宁芙的血（还没变身时算 0）。"""
        return self.mob.hp if self.mob is not None else 0

    # ---------------- 生命周期 ---------------- #
    def start(self) -> bool:
        if self.active or self.pet.battle.active:
            return False
        if self.pet.mode in ("drag", "fall"):
            return False
        # 站在别人窗口上的时候先落地，不然会悬在半空开打
        if self.pet.perch is not None:
            self.pet._hop_down()

        if not self.stage.ensure():
            return False

        pet = self.pet
        w, h = pet._win_size()
        self.k = (240.0 * pet.zoom * 0.875) / 56.0
        self.ground = float(pet.ground)

        cx = pet.x + w / 2.0
        side = random.choice((-1, 1))
        self.x = cx + side * random.uniform(420, 700) * pet.ui
        self.x = max(self.stage.vl + 40 * pet.ui,
                     min(self.x, self.stage.vl + self.stage.vw - 40 * pet.ui))
        self.dir = 1 if self.x < cx else -1

        self.stage.clear()
        self.particles.items = []
        self.arrows_sys.arrows = []
        self.mob = None
        self.anim = 0.0
        self.squash = 0.6
        self.lean = 0.0
        self.girl_item = self.stage.canvas.create_image(
            self.x - self.stage.vl, self.ground - self.stage.vt, anchor="s")

        self.stage.show()
        self._set_state("spawn")
        self.active = True
        return True

    def stop(self):
        self.active = False
        self._set_state("off")
        if self.job is not None:
            try:
                self.pet.root.after_cancel(self.job)
            except Exception:
                pass
            self.job = None
        self.arrows_sys.clear()
        self.particles.clear()
        self.stage.destroy()
        self.girl_item = None
        self.mob = None

    def shoot_at(self, hx, hy, tx, ty):
        """接管时点左键：从手部朝鼠标射一箭（和史莱姆战同一个接口）。"""
        if not self.stage.show():
            return
        self.arrows_sys.shoot_at(hx, hy, tx, ty)

    # ---------------- 状态 ---------------- #
    def _set_state(self, state: str):
        self.state = state
        self.stage_t0 = time.perf_counter()

    def tick(self, t: float, dt: float):
        """由桌宠主循环每帧调用，别自己再起 after 循环。"""
        if not self.active:
            return
        pet = self.pet
        try:
            if pet.mode in ("drag", "fall"):
                self.stop()
                return
            if not self.stage.exists():
                self.stop()
                return
            age = t - self.stage_t0
            if self.state == "spawn":
                self._tick_spawn(age)
            elif self.state == "wait":
                self._tick_wait(age)
            elif self.state == "transform":
                self._tick_transform(age)
            elif self.state in ("fight", "die"):
                self._tick_mob(t, dt)
            else:  # done / leave
                if self.state == "leave":
                    # 没人理她：缩下去淡出，别硬消失
                    self.squash = max(0.45, 1.0 - age * 0.9)
                if age > 0.6:
                    self.stop()
                    return
            self.particles.step(dt, self.ground - self.stage.vt)
            self._draw(t)
        except tk.TclError:
            # 画布出错只当这一帧没画成，别把事件循环掐死
            return

    # ---------------- 女孩阶段 ---------------- #
    def _tick_spawn(self, age):
        k = min(1.0, age / SPAWN_T)
        self.squash = 0.6 + 0.4 * k
        if age >= SPAWN_T:
            self.squash = 1.0
            self._dust(6)
            self._set_state("wait")

    def _tick_wait(self, age):
        pet = self.pet
        w, h = pet._win_size()
        cx = pet.x + w / 2.0
        gap = abs(cx - self.x)
        near = gap < TRIGGER * pet.ui
        on_ground = pet.mode in ("idle", "walk", "run", "land", "attack", "pet") and pet.perch is None
        # 一个人在那儿发抖：小幅呼吸 + 左右轻晃，别像贴纸一样钉着
        self.squash = 1.0 + 0.012 * math.sin(age * 3.4)
        self.lean = 1.5 * math.sin(age * 1.7)
        if near and on_ground:
            pet.face_to(self.x)
            self._set_state("transform")
            return
        # 向导看见有人蹲在那儿，会自己走过去看 —— 走的过程里一进 TRIGGER 就变身，
        # 所以这里只管朝她走，不用自己判断停在哪
        if not near and not pet.takeover and on_ground:
            pet.walk_to(self.x - w / 2.0, min_gap=6.0)
        if age > WAIT_LIFE:
            self._set_state("leave")

    def _tick_transform(self, age):
        self.squash = 1.0 + 0.10 * math.sin(min(1.0, age / (TRANS_DT * LG_N)) * math.pi)
        if age >= TRANS_DT * LG_N:
            self.squash = 1.0
            self.lean = 0.0
            self._dust(8)
            self._become_nymph()
            self._set_state("fight")

    def _become_nymph(self):
        """女孩原地变成宁芙：之后的血量/命中盒/碎块全交给通用 Mob。"""
        pet = self.pet
        spec = mobs.SPECS["nymph"]
        if self.girl_item is not None:
            try:
                self.stage.canvas.itemconfig(self.girl_item, state="hidden")
            except tk.TclError:
                pass
        self.mob = mobs.Mob(spec, pet, self.stage, self.particles, self.x, self.ground,
                            dir_=self.dir, cool=CONTACT_WARMUP)
        w = pet._win_size()[0]
        # 射程和打史莱姆同一个量级（那边是 max(150, 史莱姆宽*3.4)）
        self.ai.range = max(150.0, w * 1.9)
        self.ai.reset(home_x=pet.x)
        self.ai.next_shot = time.perf_counter() + 0.6

    # ---------------- 战斗 / 死亡 ---------------- #
    def _tick_mob(self, t, dt):
        pet = self.pet
        mob = self.mob
        if mob is None:
            self._set_state("done")
            return
        w = pet._win_size()[0]
        cx = pet.x + w / 2.0

        mob.step(dt, t)
        # 别穿到屏幕外
        pad = 30 * pet.ui
        mob.x = max(self.stage.vl + pad, min(mob.x, self.stage.vl + self.stage.vw - pad))
        self.x = mob.x
        self.dir = mob.dir

        if not mob.dead:
            # 接触伤害：贴到身上就算撞（原版 Newton 那一下）
            if mob.cool <= 0 and mob.touching(cx, w):
                mob.cool = mob.spec.hit_cool
                if not pet.takeover:
                    pet.hit_by_slime(mob.x - cx)
                mob.burst(mob.x - self.stage.vl,
                          mob.feet_y - mob.h * 0.5 - self.stage.vt, 0.4)
            self.ai.tick(t, mob)

        # 箭由这一层自己管：目标就是面前这只宁芙
        self.arrows_sys.step(dt, [] if mob.dead else [mob], self.ground)

        if mob.dead:
            if self.state != "die":
                self._set_state("die")
            if mob.gone(t):
                self._set_state("done")

    # ---------------- 绘制 ---------------- #
    def _draw(self, t):
        canvas = self.stage.canvas
        if canvas is None:
            return
        if self.state in ("fight", "die", "done") and self.mob is not None:
            self.mob.draw()
            return
        if self.girl_item is None:
            return
        if self.state == "transform":
            idx = min(LG_N - 1, int((t - self.stage_t0) / TRANS_DT))
            flash = max(0.0, 0.55 - (t - self.stage_t0) * 2.2)
        else:
            idx, flash = 0, 0.0
        img = GIRL.frame(idx, self.k, flip=(self.dir < 0),
                         squash=self.squash, flash=flash, lean=self.lean)
        tag = ("girl", idx, img.size, self.dir < 0, round(self.squash, 2),
               round(flash, 1), round(self.lean, 1))
        photo = self.stage.photo(img, tag)
        canvas.itemconfig(self.girl_item, image=photo)
        canvas.coords(self.girl_item, self.x - self.stage.vl, self.ground - self.stage.vt)

    # ---------------- 扬灰 ---------------- #
    def _dust(self, n=6):
        pet = self.pet
        cols = ("#b9ad9c", "#9a8f80", "#cfc4b2")
        for _ in range(n):
            r = max(1, int(random.uniform(1.2, 2.8) * pet.ui))
            side = random.choice((-1, 1))
            x = self.x - self.stage.vl + random.uniform(0, 12) * side
            y = self.ground - self.stage.vt - random.uniform(2, 14) * pet.zoom
            self.particles.block(x, y, r, random.choice(cols),
                                 side * random.uniform(20, 70) * pet.zoom,
                                 -random.uniform(20, 80) * pet.zoom,
                                 random.uniform(0.30, 0.60))
