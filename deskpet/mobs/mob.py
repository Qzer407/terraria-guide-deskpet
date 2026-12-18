# -*- coding: utf-8 -*-
"""一只在场上的怪：位置、血量、闪白、死亡计时。

**它本身不会撞人、不会掉东西、也不会碎** —— 那些在 `abilities.py` 里，
按 `MobSpec.behaviors` 挂成一串。这个类只负责三件事：

    1. 跟着 motion 挪，维持命中盒 / 接触范围这些几何量
    2. 挨打（on_hit）、掉血、死、什么时候算彻底收场
    3. 每帧把 `step` / `on_shatter` / `on_death` 三个钩子转发给挂上来的行为
"""
from __future__ import annotations
from deskpet import timebase

import math
import random
import time

from .abilities import BEHAVIORS
from .motion import MOTIONS
from .spec import MobSpec

import deskpet.art as pet_art
import deskpet.config as og
from deskpet import sfx

#: 离场兜底：超过这么多秒还没走出界，直接判它收场（多显示器 / bounds 异常大）
LEAVE_TIMEOUT = 10.0


class Mob:
    """一只怪。长什么样、多硬在 spec；怎么动在 motion；会做什么在 behaviors。"""

    #: 阵营。处在这边的目标会被 `team="mob"` 的箭打（远程怪射向导用）
    team = "mob"

    def __init__(self, spec: MobSpec, pet, stage, particles, x, ground,
                 dir_=-1, cool=None, arrows=None, bounds=None):
        self.spec = spec
        self.pet = pet
        self.stage = stage
        self.particles = particles
        self.arrows = arrows
        self.x = float(x)
        self.ground = float(ground)
        self.bounds = bounds          # 刷在平台上的话，(左界, 右界)：游走别走出平台
        self.feet_y = float(ground)
        self.dir = dir_
        self.dead = False
        self.gored = False
        self.dropped = False
        self.dead_t0 = None
        self.leaving = False          # 向导死亡后：停止追击，朝最近一边走出屏幕
        self.leave_t0 = 0.0           # 从哪一刻开始离场（超时兜底用）
        self.hp = spec.hp
        self.flash = 0.0
        self.flash_col = spec.flash_color
        self.crit = False
        self.cool = spec.spawn_cool if cool is None else cool
        self.item = None
        self._now = 0.0
        # 出手姿态 / 站定：由 behavior（abilities.Contact）写，绘制与运动读。
        # 分开一条通道是为了不让攻击去抢 motion 的 squash —— 那两个一帧一换会打架。
        self.atk = None
        self.hold = False

        body_h = pet_art.BASE * pet.k * 0.875
        self.w = max(10, int(body_h * spec.w_ratio))
        self.k = self.w / float(spec.sprite.fw)
        self.h = max(7, int(spec.sprite.fh * self.k))

        self.motion = MOTIONS.get(spec.motion, MOTIONS["chase"])(self, spec.params)
        # 挂行为：按 spec 里点名的顺序实例化。认不出来的名字直接跳过，
        # 别因为拼错一个词就把整只怪弄崩
        self.behaviors = [BEHAVIORS[b](spec) for b in spec.behaviors if b in BEHAVIORS]

        canvas = stage.canvas
        if canvas is not None:
            self.item = canvas.create_image(self.x - stage.vl, self.feet_y - stage.vt, anchor="s")

    def rescale(self, new_k=None):
        """大小档位变化：按新世界系数重算体型/命中盒（位置中心、脚线不变）。"""
        k = float(self.pet.k if new_k is None else new_k)
        body_h = pet_art.BASE * k * 0.875
        self.w = max(10, int(body_h * self.spec.w_ratio))
        self.k = self.w / float(self.spec.sprite.fw)
        self.h = max(7, int(self.spec.sprite.fh * self.k))

    # ---------------- 几何 ---------------- #
    def pet_center(self):
        """人的水平中心 + 脚线。脚线要跟着人实际站的地方走（窗口顶边 / 任务栏 / 地面），
        以前写死 `pet.ground` 会让怪一直对着屏幕最底下打。"""
        w, h = self.pet._win_size()
        return self.pet.x + w / 2.0, float(self.pet.stand_feet())

    def aim_y(self):
        return self.feet_y - self.h * self.spec.aim_dy

    def hit_test(self, x, y):
        sp = self.spec
        if sp.box_w > 0 and sp.box_h > 0:
            # 原版内部碰撞盒：游戏像素 × k，中心相对脚底 hit_dy*h
            hw = max(5.0, sp.box_w * self.k / 2.0)
            hh = max(5.0, sp.box_h * self.k / 2.0)
        else:
            hw = max(5.0, self.w * sp.hit_w)
            hh = max(5.0, self.h * sp.hit_h)
        return (abs(x - self.x) < hw
                and abs(y - (self.feet_y - self.h * sp.hit_dy)) < hh)

    def touching(self, pet_cx, pet_w):
        sp = self.spec
        if sp.contact_air_only and not self.motion.air:
            return False
        reach = sp.contact_w * self.w + sp.contact_pad * self.pet.k + sp.contact_pet * pet_w
        return abs(self.x - pet_cx) < reach

    def sees_pet(self) -> bool:
        """看得见向导吗 —— 只有「站在同一条线上」才算。

        人会跳上任务栏 / 窗口顶边、被打退时也会从平台边沿掉下去。以前怪只会盯着
        他的水平位置一路走，人上了另一层就贴着那片墙原地推，看着像卡死。
        现在看不见就自己溜达，等他又回到这条线上再接着追。
        """
        pet = self.pet
        tol = og.dist(60.0, getattr(pet, "zoom", pet.k))
        return abs(float(pet.stand_feet()) - self.ground) <= tol

    # ---------------- 钩子转发 ---------------- #
    def _fire(self, hook: str, ctx, *extra):
        for b in self.behaviors:
            fn = getattr(b, hook, None)
            if fn is not None:
                fn(self, ctx, *extra)

    @property
    def ctx(self):
        from types import SimpleNamespace
        return SimpleNamespace(pet=self.pet, arrows=self.arrows, ground=self.ground)

    # ---------------- 生命周期 ---------------- #
    def leave(self):
        """向导死亡后：停止追击 / 出手，朝离得最近的一边走出屏幕。"""
        if self.dead or self.gored:
            return
        self.leaving = True
        self.leave_t0 = self._now or timebase.now()
        self.atk = None
        self.hold = False

    def _step_leaving(self, dt, now):
        """离场走位：朝最近的屏幕边跑出去，动画照常播（不追人、不出手）。

        先让 motion 跑一帧把动画 / 挤压推进（它自己握着 mob，只收 dt, now），
        再把位置盖成「朝最近一边」的结果 —— 否则它一边离场一边又往人身上凑。

        速度按 3.6 px/tick 走（约 216 px/s，是走路的 3 倍）：以前用 1.2 px/tick，
        从屏幕中间走到边上要十几二十秒，看着就是「没走出去」。再加一条兜底的
        超时：10 秒还没出界（多显示器、bounds 异常大之类）就直接判它收场。
        """
        lo, hi = self.bounds or (self.stage.vl, self.stage.vl + self.stage.vw)
        side = -1 if (self.x - lo) < (hi - self.x) else 1
        x0 = self.x
        try:
            self.motion.step(dt, now)
        except Exception:
            # 离场不该被某个运动状态的小毛病带崩：走位在下面自己算
            pass
        speed = og.v(self.spec.params.get("leave_v", 3.6), self.pet.zoom)
        self.dir = side
        self.x = x0 + side * speed * dt
        # 离场路上不带受伤闪白：死前最后挨的那一下会把 flash 留在 1.0，
        # 不定格也至少白着走一段，看着像还在挨打
        self.flash = 0.0
        if self.leave_t0 and now - self.leave_t0 > LEAVE_TIMEOUT:
            self.x = lo - self.w * 2.0 if side < 0 else hi + self.w * 2.0

    def step(self, dt, now):
        self._now = now
        self.flash = max(0.0, self.flash - dt * 6.0)
        self.cool = max(0.0, self.cool - dt)
        if self.leaving:
            # 离场：不再追击、不出手、不掉东西，只朝最近一边走出去
            self._step_leaving(dt, now)
            return
        if not self.dead:
            self.motion.step(dt, now)
            self._fire("step", self.ctx, dt, now)
        else:
            self._step_dead(now)

    def _step_dead(self, now):
        age = now - (self.dead_t0 or now)
        self.flash = 1.0 if age < self.spec.die_flash else 0.0
        if not self.gored and age >= self.spec.die_flash:
            self.gored = True
            self._fire("on_shatter", self.ctx)
        if not self.dropped and age >= self.spec.die_drop:
            self.dropped = True
            self._fire("on_death", self.ctx)

    def gone(self, now) -> bool:
        if self.dead:
            return (now - (self.dead_t0 or now)) >= self.spec.die_total
        if self.leaving:
            # 离场走出左右界就收场（半个身子探出去就算走了，别等整只瓜在屏外）
            lo, hi = self.bounds or (self.stage.vl, self.stage.vl + self.stage.vw)
            return (self.x < lo - self.w * 0.6 or self.x > hi + self.w * 0.6)
        return False

    def kill(self, now=None):
        if self.dead:
            return
        self.dead = True
        self.dead_t0 = now if now is not None else self._now
        self.flash = 1.0
        self.atk = None          # 死在半招上：把出手姿态收掉，别带着前倾定格
        self.hold = False
        bestiary = getattr(self.pet, "bestiary", None)
        if bestiary is not None:
            bestiary.record(self.spec.key)
        if self.spec.cheer:
            try:
                self.pet.cheer()
            except Exception:
                pass

    # ---------------- 受击 ---------------- #
    def burst(self, x, y, power=1.0):
        """原版 Dust.NewDust 式挨打/落空尘土：初速 = 基准 + rand(-2..2)/轴。

        原版 Dust：每轴随机 ±2.0 px/tick，重力 0.1 px/tick²，水平 0.99/tick 摩擦；
        全部按游戏单位经 `og.v/acc` 换算，随世界缩放 zoom 一起变。
        """
        pet = self.pet
        zoom = getattr(pet, "zoom", pet.k)
        n = int(6 + 9 * power)
        for _ in range(n):
            vx_tick = random.uniform(-og.DUST_JITTER_TICK, og.DUST_JITTER_TICK)
            vy_tick = -1.0 + random.uniform(-og.DUST_JITTER_TICK, og.DUST_JITTER_TICK)
            scale = 1.0 + random.randint(-20, 20) * 0.01   # 原版 Dust scale 0.8~1.2
            r = max(0.5, 2.0 * scale * pet.k)
            self.particles.block(
                x, y, r, random.choice(self.spec.burst_cols),
                og.v(vx_tick, zoom), og.v(vy_tick, zoom),
                random.uniform(0.55, 0.95),
                grav=og.acc(og.DUST_GRAVITY, zoom),
                friction=og.DUST_FRICTION_TICK,
                stop_vy=40.0 * pet.k)

    def on_hit(self, x, y, damage=None, knockback=None):
        """挨了一下（向导的箭或小兵）。震退、闪白、按防御减伤掉血，血空了就死。

        已经在离场的怪不再挨打：向导死了之后，之前射出去的箭 / 小兵还会飞一会儿，
        打中就闪红 + 被震退，看着像「一直受伤走不出去」。原版人一死就没人打了。

        knockback：攻击方自带的原版击退值。传 None 时沿用箭的 0.18 身位常量；
        传数值时按 `0.045 * knockback` 折算（雀杖基础 4.0 恰好也是 0.18，
        Well Fed 的 minion_kb +0.5 让它变成 4.5 → 0.2025，多出原版的 12.5%）。
        """
        if self.dead or self.leaving:
            return
        attack = og.ARROW_DMG if damage is None else damage
        # Well Fed：原版全伤害 +5%、暴击 +2 个百分点（Player.cs L12618-12624）
        mods = self.pet.buffs.stats() if getattr(self.pet, "buffs", None) else {}
        attack = attack * (1.0 + mods.get("damage", 0.0))
        # 结算顺序（原版）：先按防御减伤，暴击再把「减防后的伤害」翻倍；
        # 不是先翻倍再减防（terraria.tools / ronlab Critical_hit / teemo 管线一致）。
        self.crit = random.random() < og.CRIT_CHANCE + mods.get("crit", 0.0)
        net = og.reduce_outgoing(attack, self.spec.defense)
        if self.crit:
            net *= og.CRIT_MULT
        self.hp -= net
        self.flash = 1.0
        sfx.play("hit")
        cx, _ = self.pet_center()
        away = 1.0 if self.x >= cx else -1.0
        # 震退只退一点点。以前 0.55 身位，一箭就是一次看得见的瞬移，
        # 而且下一步又走回来，整体像在原地抽搐。位移按原版击退抗性折减：
        # 高抗性怪（僵尸 50% / 宁芙 60%）只被推相应比例，低抗性的史莱姆吃满。
        resist = float(getattr(self.spec, "kb_resist", 0.0) or 0.0)
        if knockback is None:
            push = self.w * 0.18
        else:
            try:
                push = self.w * 0.045 * max(0.0, float(knockback))
            except (TypeError, ValueError):
                push = self.w * 0.18
        self.x += away * push * (1.0 - resist)
        self.particles.flash(x - self.stage.vl, y - self.stage.vt,
                             max(4.0, self.w * 0.24))
        self.burst(x - self.stage.vl, y - self.stage.vt, 0.6)
        self._fire("on_hit", self.ctx, x, y)
        if self.hp <= 0:
            self.kill(self._now)

    # ---------------- 绘制 ---------------- #
    def draw(self):
        canvas = self.stage.canvas
        if canvas is None or self.item is None:
            return
        v = self.motion.visual()
        # 出手的姿态盖在运动姿态上：蓄力下压 / 扑出去前倾，都在这条通道里
        atk = self.atk or {}
        squash = atk.get("squash", v.get("squash", 1.0))
        lean = atk.get("lean", v.get("lean", 0.0))
        flash = round(self.flash, 1)
        flip = self.spec.sprite.facing(self.dir)
        img = self.spec.sprite.frame(v.get("idx", 0), self.k, flip=flip,
                                     squash=squash, flash=flash, lean=lean)
        tag = (self.spec.key, v.get("idx", 0), img.size, flip,
               round(squash, 2), flash, round(lean, 1))
        photo = self.stage.photo(img, tag)
        try:
            canvas.itemconfig(self.item, image=photo)
            # 帧底自带的透明空行（foot_pad 源像素）：anchor="s" 把帧底贴到脚线，
            # 空行会把脚顶在半空。和向导 render 同一套补偿 —— 整体下移 foot_pad*k，
            # 让真正的脚底落在脚线上，空行掉到脚线以下。
            drop = self.spec.sprite.foot_pad * self.k
            canvas.coords(self.item, self.x - self.stage.vl,
                          self.feet_y + drop - self.stage.vt)
            canvas.itemconfig(self.item, state=("hidden" if self.gored else "normal"))
        except Exception:
            pass



