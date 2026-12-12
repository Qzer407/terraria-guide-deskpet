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
# 近战：贴身就是伤害
# --------------------------------------------------------------------------- #
class Contact(Behavior):
    """贴身撞人。判定范围见 spec.contact_w / contact_pet / contact_pad。

    史莱姆是 `contact_air_only=True`（只有腾空扑到身上才算），宁芙是常驻接触。
    冷却由 `spec.hit_cool` 控制，写在 mob.cool 上，所以一只怪多个行为共用一个冷却。
    """

    def step(self, mob, ctx, dt, now):
        if mob.dead or mob.cool > 0:
            return
        pet = ctx.pet
        w = pet._win_size()[0]
        cx = pet.x + w / 2.0
        if not mob.touching(cx, w):
            return
        mob.cool = self.spec.hit_cool
        if not getattr(pet, "takeover", False):
            pet.hit_by_mob(mob.x - cx)
        mob.burst(mob.x - mob.stage.vl,
                  mob.feet_y - mob.h * 0.5 - mob.stage.vt, 0.4)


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
        w = pet._win_size()[0]
        cx = pet.x + w / 2.0
        reach = self.spec.shot_range * pet.ui
        if abs(mob.x - cx) > reach:
            return
        if now < self.next_shot:
            return
        self.next_shot = now + self.spec.shot_gap
        dy = self.spec.shot_dy or self.spec.aim_dy
        mob.dir = 1 if cx > mob.x else -1
        ctx.arrows.shoot_at(mob.x, mob.feet_y - mob.h * dy,
                            cx, pet.stand_feet() - pet._win_size()[1] * 0.5,
                            team="mob")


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
                    mob.pet.drop_loot(mob.x + random.uniform(-14, 14) * mob.pet.ui,
                                      mob.pet.stand_feet(), kind)
                except Exception:
                    pass


# --------------------------------------------------------------------------- #
# 碎块
# --------------------------------------------------------------------------- #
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
        top = mob.feet_y - mob.h
        for box, piece in pick:
            w = max(2, int(round(piece.width * mob.k)))
            h = max(2, int(round(piece.height * mob.k)))
            img = piece.resize((w, h), Image.NEAREST)
            px = mob.x - W * mob.k / 2 + (box[0] + cw / 2) * mob.k
            py = top + (box[1] + ch / 2) * mob.k
            ang = random.uniform(0, math.tau)
            spd = random.uniform(240, 520) * pet.zoom
            mob.particles.image(px - mob.stage.vl, py - mob.stage.vt, img,
                                ("gore", sp.sprite.path, box, round(mob.k, 3)),
                                math.cos(ang) * spd,
                                math.sin(ang) * spd - 200 * pet.zoom,
                                random.uniform(0.7, 1.2))
        if sp.gore_blood:
            for _ in range(10):
                r = max(1, int(random.uniform(1.0, 2.4) * pet.ui))
                px = mob.x - mob.stage.vl + random.uniform(-8, 8) * pet.zoom
                py = top - mob.stage.vt + random.uniform(6, H * mob.k * 0.8)
                mob.particles.block(px, py, r,
                                    random.choice(("#a3232b", "#7d1a20", "#c23a3f")),
                                    random.uniform(-70, 70) * pet.zoom,
                                    random.uniform(-90, -20) * pet.zoom,
                                    random.uniform(0.5, 1.0))


# 名字 -> 类。加一种行为就在这里加一行，并在 MobSpec.behaviors 里点名
BEHAVIORS: dict[str, type] = {
    "contact": Contact,
    "ranged": Ranged,
    "drops": Drops,
    "gore": Gore,
}
