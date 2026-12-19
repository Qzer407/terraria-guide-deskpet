# -*- coding: utf-8 -*-
"""随机事件：迷失女孩 → 宁芙。

素材全部来自游戏原版（本机 Terraria 的 xnb 解出来，和向导帧表同一像素尺度）：
    assets/characters/lost_girl/lost_girl_sheet.png   20x322  7 帧 x 20x46   f0 伪装站姿 … f6 宁芙站姿
    assets/characters/nymph/nymph_sheet.png       38x784  14 帧 x 38x56  宁芙动作循环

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
from deskpet import sfx
from deskpet import timebase

import math
import random
import time
import tkinter as tk

import deskpet.mobs as mobs
import deskpet.paths as paths
import deskpet.config as og
import deskpet.scaling as scaling
from deskpet import visibility
import deskpet.scaling as scaling
from deskpet.combat import guide_ai, projectile, target
from deskpet.render import arena

# 女孩的帧表（变身动画就用它前 7 帧）
LG_PATH = paths.LOST_GIRL_SHEET
LG_FW, LG_FH, LG_N = 20, 46, 7

# 时间参数
WAIT_LIFE = 20.0        # 没人靠近多久走掉
TRANS_DT = 0.05         # 变形每帧
SPAWN_T = 0.40

# 变身触发距离：12.5 格 = 200 游戏像素（原版条件②，另两条见 _tick_wait 注释）。
# 这里不写死屏幕像素，运行时乘 k 换算（见 _girl_trigger()）。

# 喊打喊杀的节奏：射程跟打史莱姆保持一致；开火间隔用原版木弓 useTime 25 tick
SHOOT_GAP = og.BOW_USE   # 25/60 = 0.4167s 一箭（Item.cs case 3480）
CONTACT_WARMUP = 0.6    # 变身完先给 0.6 秒，别一出场就撞
LOST_GIVE_UP = 15.0     # 看不见向导（人换了一层）这么久之后自行走掉

GIRL = mobs.Sprite(LG_PATH, LG_FW, LG_FH, n=LG_N, foot_pad=2)


class GirlTarget:
    """变身前的迷失女孩：可以挨箭（原版条件①：受伤就变身）。

    接口和 `combat.target.GuideTarget` 对齐：`hit_test` / `on_hit`，
    team 给 "mob"，这样向导阵营的箭能打到她，她自己不挨己方误伤。
    """

    team = "mob"

    def __init__(self, event):
        self.ev = event

    def hit_test(self, x, y):
        ev = self.ev
        if not ev.active or ev.state not in ("spawn", "wait"):
            return False
        cx = ev.x
        cy = ev.ground - LG_FH * ev.k * 0.5
        return (abs(x - cx) <= LG_FW * ev.k * 0.5
                and abs(y - cy) <= LG_FH * ev.k * 0.5)

    def on_hit(self, x, y, damage=None, knockback=None):
        ev = self.ev
        # 挨一箭就血不满 → 原版条件①直接触发变身。
        # 结算顺序与怪物一致：先减防，暴击再翻倍。
        attack = og.ARROW_DMG if damage is None else damage
        mods = ev.pet.buffs.stats() if getattr(ev.pet, "buffs", None) else {}
        attack = attack * (1.0 + mods.get("damage", 0.0))
        net = og.reduce_outgoing(attack, og.LOST_GIRL_DEFENSE)
        if random.random() < og.CRIT_CHANCE + mods.get("crit", 0.0):
            net *= og.CRIT_MULT
        ev.girl_hp -= net
        ev.flash = 1.0
        ev._dust(5)
        sfx.play("hit")
        # 击退（原版女孩抗性 50%）：位移公式与通用 Mob 一致，按自身帧宽×0.18×(1−抗性)。
        pet = ev.pet
        w, _ = pet._win_size()
        cx = pet.x + w / 2.0
        away = 1.0 if ev.x >= cx else -1.0
        resist = og.LOST_GIRL_KB_RESIST
        if knockback is None:
            push = LG_FW * ev.k * 0.18
        else:
            try:
                push = LG_FW * ev.k * 0.045 * max(0.0, float(knockback))
            except (TypeError, ValueError):
                push = LG_FW * ev.k * 0.18
        ev.x += away * push * (1.0 - resist)
        if ev.girl_hp <= 0:
            ev._become_nymph()
            ev._set_state("fight")
        else:
            # 没打死但已经受伤：同样按原版变身
            ev._set_state("transform")


class NymphEvent:
    """迷失女孩 / 宁芙事件。挂在 pet.event 上，与 pet.battle 互斥。"""

    def __init__(self, pet):
        self.pet = pet
        self.stage = arena.Stage(pet)
        self.particles = arena.Particles(self.stage)
        self.arrows_sys = projectile.Arrows(self.stage, pet)
        # 被误伤的兔子要用这层画布的粒子冒烟（见 projectile.step）
        self.arrows_sys.particles = self.particles
        self.ai = guide_ai.GuideFighter(pet, self.arrows_sys, shoot_gap=SHOOT_GAP)
        self.guide_target = target.GuideTarget(pet)
        self.girl_target = GirlTarget(self)
        self.job = None
        self.active = False
        self.state = "off"

        self.girl_item = None
        self.mob = None

        self.x = 0.0            # 她 / 它的中心 x（屏幕坐标）
        self.ground = 0.0       # 脚底 y
        self.bounds = None      # 刷在平台上时的左右边，不然就是虚拟屏
        self.k = 1.0            # 每个源像素多大
        self.dir = -1
        self.stage_t0 = 0.0

        self.squash = 1.0
        self.lean = 0.0
        self.idx = 0
        self.anim = 0.0
        self._lost_since = 0.0
        # 变身前女孩自己的血（原版 250 / 30 防）；变身之后归 mob.hp 管。
        self.girl_hp = og.LOST_GIRL_HP
        scaling.of(pet).register(self)

    def on_scale(self, scale):
        """大小档位变化：伪装态/宁芙体型按新世界系数重算，位置不动。"""
        if not self.active:
            return
        pet = self.pet
        self.k = pet.k
        if self.mob is not None:
            self.mob.rescale(pet.k)
        w = pet._win_size()[0]
        self.ai.range = max(150.0, w * 1.9)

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
        # 睡着也把他叫起来 —— 门口有人哭
        self.pet.wake("迷失女孩上门")

        if not self.stage.ensure():
            return False

        pet = self.pet
        w, h = pet._win_size()
        self.k = pet.k
        # 跟着人站的那条线（人站在窗口 / 任务栏上时，迷失女孩也出现在那条平台上）
        ground, lo, hi = pet.spawn_line()
        self.ground = ground
        self.bounds = (lo, hi)

        cx = pet.x + w / 2.0
        side = random.choice((-1, 1))
        self.x = cx + side * og.dist(random.uniform(420.0, 700.0), pet.zoom)
        pad = og.dist(40.0, pet.zoom)
        self.x = max(lo + pad, min(self.x, hi - pad))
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

    def force_leave(self):
        """向导死亡 / 脱战时主动收场。

        伪装态（spawn/wait/transform，mob 还是 None）没有怪可离场，以前干等
        WAIT_LIFE 才走，向导已死却一直 active，复活后 start() 被互斥检查挡掉、刷不出。
        这里伪装态直接切 leave 淡出；战斗态交给 mob.leave() 走出屏幕。
        """
        if not self.active:
            return
        if self.mob is None:
            self._set_state("leave")
        else:
            self.mob.leave()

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
        self.girl_hp = og.LOST_GIRL_HP

    def shoot_at(self, hx, hy, tx, ty):
        """接管时点左键：从手部朝鼠标射一箭（和史莱姆战同一个接口）。"""
        if not self.stage.show():
            return
        self.arrows_sys.shoot_at(hx, hy, tx, ty)

    # ---------------- 状态 ---------------- #
    def _set_state(self, state: str):
        self.state = state
        self.stage_t0 = timebase.now()

    def tick(self, t: float, dt: float):
        """由桌宠主循环每帧调用，别自己再起 after 循环。"""
        if not self.active:
            return
        try:
            # 人被拎起来 / 在下坠，跟这一场戏没关系：以前这里直接 stop()，
            # 一拖动迷失女孩就整场消失。她自己该抖就抖、该追就追，
            # 只是 `GuideFighter.can_act` 在拖拽期间会闭嘴不出手。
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
            # 变身前：箭只能打女孩（条件①受伤变身）；fight 阶段的箭在 _tick_mob 里推。
            if self.state in ("spawn", "wait", "transform"):
                self.arrows_sys.step(dt, [self.girl_target], self.ground)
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

    def _girl_trigger(self) -> float:
        """变身条件②的距离门限：12.5 格 = 200 游戏像素，折成桌面像素。"""
        return og.dist(og.LOST_GIRL_TRIGGER_PX, self.pet.zoom)

    def _tick_wait(self, age):
        pet = self.pet
        w, h = pet._win_size()
        cx = pet.x + w / 2.0
        gap = abs(cx - self.x)
        near = gap < self._girl_trigger()
        # 「同一条线」才算过来看她：站平台上时，人也在这块平台上（stand_feet 对齐）
        same_line = (pet.perch is None
                     or abs(pet.stand_feet() - self.ground)
                     < og.dist(60.0, pet.zoom))
        on_ground = (pet.mode in ("idle", "walk", "run", "land", "attack", "pet")
                     and same_line)
        # 原版变身三条件任一：
        #   ① 女孩血不满 —— 见 GirlTarget.on_hit（挨箭直接变身）
        #   ② 距离 <12.5 格且能直接看到玩家 —— 下面 near + same_line
        #   ③ 女孩正在移动（掉落 / 被击退）—— 桌宠里她一直站立，不会发生，留空
        self.squash = 1.0 + 0.012 * math.sin(age * 3.4)
        self.lean = 0.0
        # 待机帧循环 f0..f3（原版那点轻微姿势摆动）。这几帧帧高 / 脚底对齐一致，
        # 循环起来不会上下跳；f4..f6 是变身帧，只在 transform 阶段用。
        STEP = 0.35
        self.idx = [0, 1, 2, 3, 2, 1][int(age / STEP) % 6]
        # 谁过来就看着谁。以前 dir 是出生时定死的，向导绕到另一边她还朝老方向站着
        self.dir = 1 if cx > self.x else -1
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
                            dir_=self.dir, cool=CONTACT_WARMUP,
                            arrows=self.arrows_sys, bounds=self.bounds)
        w = pet._win_size()[0]
        # 射程和打史莱姆同一个量级（那边是 max(150, 史莱姆宽*3.4)）
        self.ai.range = max(150.0, w * 1.9)
        self.ai.reset(home_x=pet.x)
        self.ai.next_shot = timebase.now() + 0.6

    # ---------------- 战斗 / 死亡 ---------------- #
    def _tick_mob(self, t, dt):
        pet = self.pet
        mob = self.mob
        if mob is None:
            self._set_state("done")
            return

        mob.step(dt, t)
        # 别穿到屏幕外；刷在平台上就只在平台里走。
        # **离场时不夹**：以前这里每帧都把 x 夹回平台范围，向导一死、她往边外走
        # 一步就被拽回来，于是永远走不出屏幕 —— 这条就是「怪不出去」的直接原因。
        if not getattr(mob, "leaving", False):
            pad = og.dist(30.0, pet.zoom)
            lo, hi = (self.bounds if self.bounds else
                      (self.stage.vl, self.stage.vl + self.stage.vw))
            if hi - lo > pad * 2:
                mob.x = max(lo + pad, min(mob.x, hi - pad))
        self.x = mob.x
        self.dir = mob.dir

        if not mob.dead:
            # 撞人由 mob 自己的 "contact" 行为负责，这里不再判接触
            if not getattr(mob, "leaving", False):
                pet.gate.hold("combat", 0.4)     # 正打着：占住「打怪」这一级
                self.ai.tick(t, mob)
            # 人在另一层（跳上平台 / 掉下去了）：她自己在那一层游走，久了就走掉
            if hasattr(mob, "sees_pet") and not mob.sees_pet():
                if not self._lost_since:
                    self._lost_since = t
                elif t - self._lost_since > LOST_GIVE_UP:
                    self._set_state("leave")
                    self._lost_since = 0.0
            else:
                self._lost_since = 0.0

        # 箭由这一层自己管：目标就是面前这只宁芙；向导也在表里（远程怪打他）
        self.arrows_sys.step(
            dt, [self.guide_target] if mob.dead else [mob, self.guide_target],
            self.ground)

        if mob.dead and self.state != "die":
            self._set_state("die")
        # 死了演完、或向导倒下后她走出屏幕，都该收场。
        # 以前这里写在 `if mob.dead:` 里面 —— 离场的怪 never dead，于是场景永远
        # active：下一次「召唤迷失女孩」被 start() 的 active 检查挡掉（点了不出来），
        # 而且 state_idle 里 `fighting = battle.active or event.active` 一直是 True，
        # 连地上的钱都不捡了。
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
            idx, flash = self.idx, 0.0
        img = GIRL.frame(idx, self.k, flip=GIRL.facing(self.dir),
                         squash=self.squash, flash=flash, lean=self.lean)
        tag = ("girl", idx, img.size, GIRL.facing(self.dir), round(self.squash, 2),
               round(flash, 1), round(self.lean, 1))
        photo = self.stage.photo(img, tag)
        canvas.itemconfig(self.girl_item, image=photo)
        # 帧底 2 行透明空行：和向导 / 怪物同一套补偿，整体下移 foot_pad*k 让脚底落线
        drop = GIRL.foot_pad * self.k
        canvas.coords(self.girl_item, self.x - self.stage.vl,
                      self.ground + drop - self.stage.vt)

    # ---------------- 扬灰 ---------------- #
    def _dust(self, n=6):
        pet = self.pet
        cols = ("#b9ad9c", "#9a8f80", "#cfc4b2")
        for _ in range(n):
            r = max(1, int(round(random.uniform(1.2, 2.8) * scaling.of(pet).k)))
            side = random.choice((-1, 1))
            x = self.x - self.stage.vl + random.uniform(0, 12) * side
            y = self.ground - self.stage.vt - random.uniform(0.5, 3.7) * pet.k
            self.particles.block(x, y, r, random.choice(cols),
                                 side * random.uniform(5.3, 18.7) * pet.k,
                                 -random.uniform(5.3, 21.3) * pet.k,
                                 random.uniform(0.30, 0.60))


