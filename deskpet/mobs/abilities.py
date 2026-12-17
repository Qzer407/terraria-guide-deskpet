# -*- coding: utf-8 -*-
"""怪物行为：**一只怪"会做什么"，按名字挂上去，不写进 Mob 里**。

以前「贴身撞人」「死了掉金币」「碎成 gore」这三件事写死在 `Mob.step` /
`Mob._step_dead` 里，每只怪都被迫全有。现在它们是四个可插拔的行为：

    "contact"  近战：贴到向导身上就造成一次接触伤害（有冷却）
    "ranged"   远程：进入射程后每隔 shot_gap 朝向导射一发
    "drops"    掉落：死亡时按 drops 表掉东西
    "gore"     碎块：死亡瞬间把立绘切片弹出去

在 `MobSpec.behaviors` 里按顺序列出来即可，例如：

    behaviors=("contact", "drops", "gore")      # 会撞人的近战怪
    behaviors=("ranged", "drops", "gore")       # 站桩射手
    behaviors=("contact", "ranged", "drops", "gore")   # 又会撞又会射

加一种行为 = 写一个 `Behavior` 子类 + 在 `BEHAVIORS` 里登记。
行为只能通过 `mob` 和 `ctx` 动东西，不许直接碰场景类。
"""
from __future__ import annotations

import math
import random

from PIL import Image

from .sprite import sheet
from .. import scaling
import deskpet.config as og


class Behavior:
    """一个可插拔的行为。数据（spec）在构造时拿，运行时靠 mount 到的 mob。"""

    #: true 时即便挂了也不会被调用 —— 留给以后「关掉某只怪的某能力」
    enabled = True

    def __init__(self, spec):
        self.spec = spec

    # ---- 钩子：默认什么都不做，子类挑需要的覆盖 ----
    def step(self, mob, ctx, dt, now):
        """每帧（活着的时候）。"""

    def on_hit(self, mob, ctx, x, y):
        """挨了一下（箭命中 / 被踩）。"""

    def on_shatter(self, mob, ctx):
        """死亡白闪结束那一刻（原版 gore 从这里开始）。"""

    def on_death(self, mob, ctx):
        """该掉东西的时刻。"""


# --------------------------------------------------------------------------- #
# 近战：蓄力 → 扑 → 收招
# --------------------------------------------------------------------------- #
# 出手的三段。以前"贴身就掉心情"是一瞬间的事：看不出是谁打的、没有躲的余地、
# 怪的立绘也毫无反应。现在走过去打的怪先压一下身子（windup），再扑出去（strike），
# 扑空就收招（recover）—— 和原版怪物抬手再撞是同一个节奏。
ATK_IDLE, ATK_WINDUP, ATK_STRIKE, ATK_RECOVER = "idle", "windup", "strike", "recover"


class Contact(Behavior):
    """近战。判定范围见 spec.contact_w / contact_pet / contact_pad。

    两种打法：
      * `contact_air_only=True`（史莱姆）：扑到身上才算。**它的一跳就是出手**，
        原版也是这样，所以不进那套蓄力状态机，保持一触即伤。
      * 其它（宁芙）：贴着向导就压身蓄力，0.3 秒后扑一下，扑中的那一下才算伤害。
        蓄力期间站定不动（mob.hold），给玩家「看到了、能拉开」的余地。

    冷却仍然写在 mob.cool 上，所以一只怪多个行为共用一个冷却；
    出手一整段（蓄力+扑+收招）也记进冷却里，不会收完招立刻再来一下。
    """

    def __init__(self, spec):
        super().__init__(spec)
        self.phase = ATK_IDLE
        self.t = 0.0
        self.struck = False       # 这一扑有没有打中（strike 整段只算一次，别连扣）

    # ---- 小工具 ---- #
    def _rest(self, mob):
        self.phase = ATK_IDLE
        self.t = 0.0
        self.struck = False
        mob.atk = None
        mob.hold = False

    def step(self, mob, ctx, dt, now):
        if mob.dead or mob.leaving:
            self._rest(mob)
            return
        pet = ctx.pet
        sp = self.spec
        w = pet._win_size()[0]
        cx = pet.x + w / 2.0

        # 腾空扑人（史莱姆）：跳过去撞上才算。跳本身就是它的出手动作
        if sp.contact_air_only:
            if mob.cool <= 0 and mob.touching(cx, w):
                mob.cool = sp.hit_cool
                if not getattr(pet, "takeover", False):
                    pet.hit_by_mob(mob.x - cx, sp.contact_damage, killer=sp.key)
                mob.burst(mob.x - mob.stage.vl,
                          mob.feet_y - mob.h * 0.5 - mob.stage.vt, 0.4)
            return

        # 接管时怪不出手，也不留半个架子挂在身上
        if getattr(pet, "takeover", False):
            self._rest(mob)
            return

        self.t += dt
        if self.phase == ATK_IDLE:
            mob.atk = None
            mob.hold = False
            # 站不到同一条线上就不出手：人跳到平台上时，怪在地上贴着那面墙
            # 也能「隔空打到」就太离谱了（见 Mob.sees_pet）
            if mob.cool <= 0 and mob.sees_pet() and mob.touching(cx, w):
                self.phase = ATK_WINDUP
                self.t = 0.0
                # 冷却从抬手就算，整整一段打完之前不会第二次抬手
                mob.cool = sp.hit_cool + sp.atk_windup + sp.atk_strike + sp.atk_recover
                mob.dir = 1 if cx > mob.x else -1
                mob.hold = True
                mob.motion.vx = 0.0

        elif self.phase == ATK_WINDUP:
            k = min(1.0, self.t / max(1e-6, sp.atk_windup))
            # 后坐下压：身子压低、往后仰一点，看得出「要来了」。
            # lean 的方向要跟着朝向走（精灵朝左/朝右镜像过，屏幕角度是反的）
            mob.atk = dict(squash=1.0 - 0.16 * k, lean=-6.0 * k * mob.dir)
            mob.x -= mob.dir * mob.w * 0.6 * dt      # 蓄力时往后坐一点点
            if self.t >= sp.atk_windup:
                self.phase = ATK_STRIKE
                self.t = 0.0
                self.struck = False
                self._lunge(mob)

        elif self.phase == ATK_STRIKE:
            k = min(1.0, self.t / max(1e-6, sp.atk_strike))
            mob.atk = dict(squash=1.0 + 0.10 * k, lean=5.0 * k * mob.dir)
            # 扑出去这一整段逐帧判，不是只在起跳那一帧判一次。
            # 以前只判一次，人被上一击的击退推开半步就永远落空 —— 这就是
            # 「迷失女孩攻击命中率太低」的直接原因（原版接触伤害是贴着就一直算）。
            if not self.struck:
                self.struck = self._strike_hit(mob, pet, cx, w)
            if self.t >= sp.atk_strike:
                if not self.struck:
                    # 整段都没够着：一小撮灰，别演成打中了
                    mob.burst(mob.x - mob.stage.vl,
                              mob.feet_y - mob.h * 0.1 - mob.stage.vt, 0.18)
                self.phase = ATK_RECOVER
                self.t = 0.0

        else:  # ATK_RECOVER
            k = 1.0 - min(1.0, self.t / max(1e-6, sp.atk_recover))
            mob.atk = dict(squash=1.0 + 0.04 * k, lean=3.0 * k * mob.dir)
            if self.t >= sp.atk_recover:
                self._rest(mob)

    def _lunge(self, mob):
        """扑出去那一下的位移：真位移，命中盒跟着走。只做一次。"""
        mob.x += mob.dir * mob.w * self.spec.atk_lunge

    def _strike_hit(self, mob, pet, cx, w) -> bool:
        """这一帧够不够得着向导。够着就伤人（无敌帧里会被吞掉，返回 False）。"""
        sp = self.spec
        reach = (sp.contact_w * mob.w + sp.contact_pad * pet.k
                 + sp.contact_pet * w) * sp.atk_reach
        if abs(mob.x - cx) >= reach:
            return False
        if not pet.hit_by_mob(mob.x - cx, sp.contact_damage, killer=sp.key):
            return False
        mob.burst(mob.x - mob.stage.vl,
                  mob.feet_y - mob.h * 0.5 - mob.stage.vt, 0.45)
        return True


# --------------------------------------------------------------------------- #
# 远程：站桩朝向导扔东西
# --------------------------------------------------------------------------- #
class Ranged(Behavior):
    """进入射程就朝向导射一发，弹道复用 `combat.projectile.Arrows`。

    用的是同一套箭，但箭上记了 `team="mob"`，只会打 `team="guide"` 的目标，
    打不到别的怪，也不会被向导自己的箭误伤。
    """

    def __init__(self, spec):
        super().__init__(spec)
        self.next_shot = 0.0

    def step(self, mob, ctx, dt, now):
        if mob.dead or ctx.arrows is None:
            return
        pet = ctx.pet
        sp = self.spec
        w = pet._win_size()[0]
        cx = pet.x + w / 2.0
        reach = og.dist(self.spec.shot_range, getattr(pet, "zoom", pet.k))
        if abs(mob.x - cx) > reach:
            return
        if now < self.next_shot:
            return
        self.next_shot = now + self.spec.shot_gap
        dy = self.spec.shot_dy or self.spec.aim_dy
        mob.dir = 1 if cx > mob.x else -1
        ctx.arrows.shoot_at(mob.x, mob.feet_y - mob.h * dy,
                            cx, pet.stand_feet() - pet._win_size()[1] * 0.5,
                            team="mob", damage=sp.contact_damage)


# --------------------------------------------------------------------------- #
# 掉落
# --------------------------------------------------------------------------- #
class Drops(Behavior):
    """按 spec.drops 掉东西：(kind, 最少, 最多, 概率)。"""

    def on_death(self, mob, ctx):
        for kind, lo, hi, chance in self.spec.drops:
            if chance < 1.0 and random.random() > chance:
                continue
            for _ in range(random.randint(lo, hi)):
                try:
                    # 落在**向导脚下那条线**上，不是怪的脚线：史莱姆常常在半空被打死，
                    # 用 mob.feet_y 会把钱挂在离地几十像素的空中，
                    # `_same_level` 判不过去，向导永远不捡，钱就在那儿飘着。
                    mob.pet.drop_loot(
                        mob.x + random.uniform(-14.0, 14.0) * mob.pet.k,
                        mob.pet.stand_feet(), kind)
                except Exception:
                    pass


# --------------------------------------------------------------------------- #
# 碎块
# --------------------------------------------------------------------------- #
def blood_debris_radius(pet) -> int:
    """死亡血点碎屑半径：走全局缩放接口，随档位系数一起放大缩小。"""
    return max(1, int(round(random.uniform(1.0, 2.4) * scaling.of(pet).k)))


class Gore(Behavior):
    """把立绘按网格切碎弹出去 —— 原版怪物死亡的那套 gore。

    直接用当前这一帧的源图切，碎片配色和本人一致。
    """

    def on_shatter(self, mob, ctx):
        canvas = mob.stage.canvas
        sp = mob.spec
        if canvas is None:
            return
        src = sheet(sp.sprite.path)
        if sp.sprite.n > 1:
            idx = int(mob.motion.visual().get("idx", 0)) % sp.sprite.n
            src = src.crop((0, idx * sp.sprite.fh, sp.sprite.fw, (idx + 1) * sp.sprite.fh))
        if sp.sprite.facing(mob.dir):
            src = src.transpose(Image.FLIP_LEFT_RIGHT)
        W, H = src.size
        cols = max(1, sp.gore_cols)
        rows = max(1, sp.gore_rows)
        cw, ch = max(1, W // cols), max(1, H // rows)
        cells = []
        for r in range(rows):
            for c in range(cols):
                box = (c * cw, r * ch, (c + 1) * cw, (r + 1) * ch)
                piece = src.crop(box)
                if piece.getbbox() is None:
                    continue
                cells.append((box, piece))
        if not cells:
            return
        random.shuffle(cells)
        pick = cells[:max(6, min(len(cells), 10))]

        pet = mob.pet
        zoom = getattr(pet, "zoom", pet.k)
        top = mob.feet_y - mob.h
        # 原版 Gore.NewGore：初速继承尸体速度后加 X ±2.0、Y -1.0~-3.0 px/tick；
        # 重力 0.2 px/tick²（Gore.Update）。全部按世界缩放 zoom 换算。
        for box, piece in pick:
            w = max(2, int(round(piece.width * mob.k)))
            h = max(2, int(round(piece.height * mob.k)))
            img = piece.resize((w, h), Image.NEAREST)
            px = mob.x - W * mob.k / 2 + (box[0] + cw / 2) * mob.k
            py = top + (box[1] + ch / 2) * mob.k
            vx_tick = random.uniform(-og.GORE_SPAWN_VX_TICK, og.GORE_SPAWN_VX_TICK)
            vy_tick = -random.uniform(og.GORE_SPAWN_VY_MIN_TICK,
                                      og.GORE_SPAWN_VY_MAX_TICK)
            mob.particles.image(
                px - mob.stage.vl, py - mob.stage.vt, img,
                ("gore", sp.sprite.path, box, round(mob.k, 3)),
                og.v(vx_tick, zoom), og.v(vy_tick, zoom),
                random.uniform(0.7, 1.2),
                grav=og.acc(og.GORE_GRAVITY, zoom),
                stop_vy=40.0 * pet.k)
        if sp.gore_blood:
            # 血点按原版 Dust.NewDust：每轴 ±2 px/tick 抖动，重力 0.1，水平 0.99/tick 摩擦。
            for _ in range(10):
                r = blood_debris_radius(pet)
                px = mob.x - mob.stage.vl + random.uniform(-2.1, 2.1) * pet.k
                py = top - mob.stage.vt + random.uniform(6, H * mob.k * 0.8)
                vx_tick = random.uniform(-og.DUST_JITTER_TICK, og.DUST_JITTER_TICK)
                vy_tick = -1.0 + random.uniform(-og.DUST_JITTER_TICK, og.DUST_JITTER_TICK)
                mob.particles.block(
                    px, py, r, random.choice(("#a3232b", "#7d1a20", "#c23a3f")),
                    og.v(vx_tick, zoom), og.v(vy_tick, zoom),
                    random.uniform(0.5, 1.0),
                    grav=og.acc(og.DUST_GRAVITY, zoom),
                    friction=og.DUST_FRICTION_TICK,
                    stop_vy=40.0 * pet.k)


# 名字 -> 类。加一种行为就在这里加一行，并在 MobSpec.behaviors 里点名
BEHAVIORS: dict[str, type] = {
    "contact": Contact,
    "ranged": Ranged,
    "drops": Drops,
    "gore": Gore,
}

