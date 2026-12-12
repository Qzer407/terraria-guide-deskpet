# -*- coding: utf-8 -*-
"""向导打怪的那双手 —— 和「打的是谁」无关，只认目标的三样东西：

    mob.x          目标中心的屏幕 x
    mob.aim_y()    箭该瞄多高（每只怪身体高度不同）
    mob.dead       死了就别再对着它射

以前这套逻辑在 `battle.py` 和 `nymph.py` 里各写了一份，而且细节还不一样
（一边用「排除拖拽/坠落」判能不能动，另一边用白名单判），加第三只怪又要抄第三份。
现在两个场景都是 `GuideFighter` 的实例，只是把 `range` 和节奏当参数传进来。

它负责三件事：
    1. 进射程才开火，节奏固定 0.9 秒一箭（拉弓 0.52 + 收手 0.38，看着是一瞄一射）
    2. 目标贴到跟前就往另一侧散步挪半步（不是跑，跑起来像瞬移）
    3. 被接管 / 被拖拽 / 在坠落时彻底闭嘴，一下都不出手
"""
from __future__ import annotations

DRAW_DELAY = 0.17       # set_mode("attack") 之后多久真的把箭放出去（抬手那一下）
DRAW_HOLD = 0.52        # 攻击姿势保持多久


class GuideFighter:
    def __init__(self, pet, arrows, *, shoot_gap=0.9, kite_cd=1.15,
                 kite_step=0.55, kite_at=0.3):
        self.pet = pet
        self.arrows = arrows
        self.shoot_gap = shoot_gap
        self.kite_cooldown = kite_cd
        self.kite_step = kite_step     # 走位一步几个身位
        self.kite_at = kite_at         # 贴到射程的几分之一开始走位
        self.range = 165.0             # 由场景决定（史莱姆按体型、宁芙按身位）
        self.next_shot = 0.0
        self.kite_cd = 0.0
        self.pending = None
        self.home_x = pet.x

    # ---------------- 生命周期 ---------------- #
    def reset(self, home_x=None):
        self.home_x = self.pet.x if home_x is None else home_x
        self.next_shot = 0.0
        self.kite_cd = 0.0
        self.pending = None

    @property
    def can_act(self) -> bool:
        """能不能自己动：被拖、在坠落、在吃东西、被接管都不算。"""
        pet = self.pet
        return pet.mode not in ("drag", "fall", "eat") and not getattr(pet, "takeover", False)

    # ---------------- 每帧 ---------------- #
    def tick(self, now, mob):
        pet = self.pet
        if mob is None or getattr(mob, "dead", False) or not self.can_act:
            # 接管时把已经抬起来的那一箭也取消：否则接管瞬间还会飞出一根
            self.pending = None
            return

        w = pet._win_size()[0]
        dx = mob.x - (pet.x + w / 2.0)

        if abs(dx) < self.range and now >= self.next_shot:
            pet.face_to(mob.x)
            pet.set_mode("attack", DRAW_HOLD)
            self.next_shot = now + self.shoot_gap
            self.pending = now + DRAW_DELAY

        if self.pending is not None and now >= self.pending:
            self.pending = None
            hx, hy = pet.hand_pos()
            self.arrows.shoot_at(hx, hy, mob.x, mob.aim_y())

        if now >= self.kite_cd and abs(dx) < self.range * self.kite_at:
            self.kite(dx, w, now)

    # ---------------- 走位 ---------------- #
    def kite(self, dx, w, now):
        """目标贴脸了，往空的一侧挪半步。

        距离按「身位」算，不按「射程的多少倍」：后者会直接撤出射程，
        怪追不上，战斗就变成打靶。0.55 身位是散步 0.6 秒能走完的量，
        再远就走不完、被撞断，看着像原地踏步。
        """
        pet = self.pet
        away = -1.0 if dx < 0 else 1.0        # dx>0 = 目标在右边，往左退
        # 那边贴着屏幕边就换一边
        try:
            vl = pet.root.winfo_vrootx()
            vw = max(400, pet.root.winfo_vrootwidth())
        except Exception:
            vl, vw = 0, 1920
        left_room = pet.x - vl
        right_room = (vl + vw) - (pet.x + w)
        if away < 0 and left_room < w * 0.6:
            away = 1.0
        elif away > 0 and right_room < w * 0.6:
            away = -1.0
        # 从出发点飘太远就往回走
        drift = pet.x - self.home_x
        step = away * w * self.kite_step
        if abs(drift) > w * 1.1 and abs(drift + step) > abs(drift):
            away = -away
            step = away * w * self.kite_step
        if pet.walk_to(pet.x + step):
            self.kite_cd = now + self.kite_cooldown
        else:
            self.kite_cd = now + 0.45
