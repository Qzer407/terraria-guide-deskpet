# -*- coding: utf-8 -*-
"""史莱姆战斗场：把 mobs / projectile / guide_ai / arena 串起来的一层薄壳。

怪的素材、血量、跳跃参数全在 `mobs.SPECS["slime"]`，向导怎么打全在 `guide_ai`，
这里只负责**一件事**：什么时候把史莱姆放出来、什么时候收场。

要加新怪物，先看 `mobs.py` 末尾的 SPECS；要改打法，看 `guide_ai.py`。
"""
from __future__ import annotations
from deskpet import timebase

import random
import time
import tkinter as tk

import deskpet.config as og
import deskpet.mobs as mobs
import deskpet.paths as paths
import deskpet.world as world
from deskpet.combat import guide_ai, projectile, target
from deskpet.render import arena

projectile.bind(paths.WOODEN_ARROW)

# 老名字留着：别的模块（和以前的脚本）还在 import battle.KEY / battle.click_through
KEY = arena.KEY
KEY_RGB = arena.KEY_RGB
click_through = arena.click_through

# 怪看不见向导多久算「跟丢了」：这之后它自己游走，再过这么久就走掉
GIVE_UP = 15.0


class BattleScene:
    """史莱姆上门。对外只暴露 active / start / stop / shoot_at / win。"""

    def __init__(self, pet):
        self.pet = pet
        self.stage = arena.Stage(pet)
        self.particles = arena.Particles(self.stage)
        self.arrows_sys = projectile.Arrows(self.stage, pet)
        # 箭要能借着这层画布给被误伤的兔子冒烟（见 projectile.step）
        self.arrows_sys.particles = self.particles
        self.ai = guide_ai.GuideFighter(pet, self.arrows_sys, shoot_gap=og.BOW_USE)
        # 向导自己也算一个「可被射中」的目标：以后挂了 ranged 的怪能打到他，
        # 向导的箭因为 team 不同不会误伤自己
        self.guide_target = target.GuideTarget(pet)
        self.active = False
        self.mob = None
        self.spec_key = "slime"
        self.job = None
        self._t = 0.0
        self._lost_since = 0.0       # 从什么时候起看不见向导了
        self.fps = 0.0
        self._nframes = 0
        self._fps_t0 = 0.0

    # ---------------- 兼容旧属性 ---------------- #
    @property
    def win(self):
        return self.stage.win

    @property
    def canvas(self):
        return self.stage.canvas

    @property
    def arrows(self):
        return self.arrows_sys.arrows

    @arrows.setter
    def arrows(self, value):
        self.arrows_sys.arrows = value

    @property
    def slime(self):
        """老代码叫它 slime。"""
        return self.mob

    # ---------------- 开始 / 收场 ---------------- #
    def start(self, spec_key: str | None = None) -> bool:
        """放一只怪出来。spec_key 为空时问主人：「随机生成」池里勾了谁就刷谁。

        菜单手点「史莱姆」永远给 spec_key="slime"（想看点什么是玩家的自由）；
        自己登场的那种走 `pet.random_mob_key()` —— 池里只有一种就是它，
        史莱姆和僵尸都勾了才按系统时钟偏向（白天史莱姆、夜里僵尸）。
        """
        if self.active:
            return False
        pet = self.pet
        if pet.mode in ("drag", "fall"):
            return False
        # 怪都到家门口了，睡着也给他叫起来
        pet.wake("史莱姆上门")
        if not self.stage.ensure():
            return False

        key = spec_key or pet.random_mob_key()
        self.spec_key = key
        spec = mobs.SPECS[key]
        body_h = pet.k * 56.0
        sw = max(10, int(body_h * spec.w_ratio))
        # 射程要容得下「走位半步」：贴脸时往一侧挪 0.55 个身位，人还得在射程里，
        # 否则一走位就脱离射程、停火不动，看着像卡住了
        self.ai.range = max(150.0, sw * 3.4)

        w, h = pet._win_size()
        cx = pet.x + w / 2.0
        # 刷怪线跟着人站的那条线走：人站到窗口 / 任务栏上，怪就从那条平台上刷出来，
        # 不再永远锁在屏幕最底下
        ground, lo, hi = pet.spawn_line()
        # 原版史莱姆一跳只前进约一个身位，两次跳之间还要站一会儿，
        # 出现距离按这个节奏收短，不然得等七八秒才开打
        far = max(140.0, min(520.0, 520.0 * (sw / 120.0)))
        # 站在平台上时别从屏幕边上的半空里刷：夹在平台两个边之间
        room = (hi - lo) - sw * 1.2
        dist = min(far, max(40.0, room * 0.5))
        side = random.choice((-1, 1))
        start_x = max(lo + sw * 0.6, min(cx + side * dist, hi - sw * 0.6))
        if abs(start_x - cx) < sw * 0.6:
            start_x = max(lo + sw * 0.6, min(cx - side * dist, hi - sw * 0.6))

        self.stage.clear()
        self.arrows_sys.arrows = []
        self.particles.items = []
        self.mob = mobs.Mob(spec, pet, self.stage, self.particles, start_x, ground,
                            dir_=1 if start_x > cx else -1, cool=0.0,
                            arrows=self.arrows_sys, bounds=(lo, hi))
        self.ai.reset(home_x=pet.x)

        self.stage.show()
        pet.face_to(start_x)
        # 玩家正在砍树 / 钓鱼 / 挖矿时别把人从动作里拽出来：优先级 0 > 1。
        # 以前这行无条件 set_mode("idle")，树砍到一半就散场了。
        if pet.gate.allows("idle"):
            pet.set_mode("idle")

        self._t = timebase.now()
        self.active = True
        self.fps = 0.0
        self._nframes = 0
        self._fps_t0 = self._t
        self._loop()
        return True

    def stop(self):
        self.active = False
        if self.job is not None:
            try:
                self.pet.root.after_cancel(self.job)
            except Exception:
                pass
            self.job = None
        self.arrows_sys.clear()
        self.particles.clear()
        self.stage.destroy()
        self.mob = None

    # ---------------- 接管操控：自己射 ---------------- #
    def shoot_at(self, hx, hy, tx, ty):
        """从手部朝鼠标射一箭（接管时点左键用）。方向就是出手那一刻的朝向。"""
        if not self.stage.show():
            return
        self.arrows_sys.shoot_at(hx, hy, tx, ty)
        if self.job is None:
            self._t = timebase.now()
            self._loop()

    # ---------------- 主循环 ---------------- #
    def _loop(self):
        if not self.active and not self.arrows_sys.arrows and not self.particles.items:
            self.job = None
            self.stage.hide()
            return
        now = timebase.now()
        try:
            self._step(now)
        except tk.TclError:
            # 以前这里只把 active 置 False、流程不让它停 —— 那一层小窗口就留在
            # 屏幕上，怪的最后一张画面（常常是受伤白闪）定格在那儿，永远不动也
            # 永远不消失。收场要真收：销毁窗口、清掉怪。
            self.stop()
            return
        self.job = self.pet.root.after(30, self._loop)

    def _step(self, now):
        dt = min(0.06, max(0.001, now - self._t))
        self._t = now
        pet = self.pet
        mob = self.mob
        # 落点用怪自己那条线（生成时就定好了），别每帧跟着人跳来跳去
        ground = float(mob.ground) if mob is not None else float(pet.stand_feet())

        if mob is None:
            # 没有怪：只是接管操控射出去的箭还在飞
            self.arrows_sys.step(dt, (self.guide_target,), ground)
            self.particles.step(dt, ground)
            return

        # 怪和向导是两套东西：人被拎起来、人在下坠，都跟怪的节奏无关。
        # 以前这里 `if pet.mode in ("drag","fall"): self.stop()`，等于「一拖动
        # 整场戏就散场」；后来改成早退，又变成怪物定格。现在照常推进，
        # 只是 `GuideFighter.can_act` 会闭嘴 —— 人在被拖着，当然不该自己动。
        # 运动 + 行为（撞人 / 掉东西 / 碎块）全在 mob.step 里，
        # 这一层不再判断「有没有碰到向导」
        mob.step(dt, now)

        if getattr(mob, "leaving", False):
            # 离场：不射箭、不占「打怪」这一级，让它安静走出去
            self.ai.pending = None
        else:
            pet.gate.hold("combat", 0.4)
            self.ai.tick(now, mob)
        self.arrows_sys.step(dt, [mob, self.guide_target], ground)
        self.particles.step(dt, ground)
        mob.draw()

        # 看不见人（人上了别的层）：它自己溜达；溜达够久就散了，别永远在这一层转圈
        if not mob.dead and hasattr(mob, "sees_pet") and not mob.sees_pet():
            if not self._lost_since:
                self._lost_since = now
            elif now - self._lost_since > GIVE_UP:
                self._lost_since = 0.0
                pet.set_mode("idle")
                self.stop()
                return
        else:
            self._lost_since = 0.0

        if mob.gone(now):
            pet.set_mode("idle")
            self.stop()
            return

        self._nframes += 1
        if now - self._fps_t0 >= 1.0:
            self.fps = self._nframes / (now - self._fps_t0)
            self._nframes = 0
            self._fps_t0 = now

