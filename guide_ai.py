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
                 kite_step=0.55, kite_at=0.15, retreat_step=0.7,
                 retreat_dur=0.55):
        self.pet = pet
        self.arrows = arrows
        self.shoot_gap = shoot_gap
        self.kite_cooldown = kite_cd
        self.kite_step = kite_step     # 走位一步几个身位
        self.kite_at = kite_at         # 贴到射程的几分之一开始走位
        # 「拉扯」：每射完一箭主动退开半步，站定再射下一箭。
        # 步长用身位、速度还是散步速度（walk_to 本来就是 TOWN_VMAX），
        # 不跑。retreat_dur 是这一步最多走多久，走不到也停，免得一路后退。
        self.retreat_step = retreat_step
        self.retreat_dur = retreat_dur
        self.retreat_x = None          # 正在撤向的 x（None = 没在撤）
        self.retreat_until = 0.0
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
        self.retreat_x = None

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
            self.retreat_x = None
            return

        w = pet._win_size()[0]
        dx = mob.x - (pet.x + w / 2.0)

        # 撤退中：只管走，一箭都不放。走到位或超时就停，停稳了再瞄
        if self.retreat_x is not None:
            if now < self.retreat_until and abs(pet.x - self.retreat_x) > 3.0:
                pet.walk_to(self.retreat_x)
                return
            self.retreat_x = None
            self.next_shot = max(self.next_shot, now + 0.10)

        if abs(dx) < self.range and now >= self.next_shot:
            pet.face_to(mob.x)
            pet.set_mode("attack", DRAW_HOLD)
            self.next_shot = now + self.shoot_gap
            self.pending = now + DRAW_DELAY

        if self.pending is not None and now >= self.pending:
            self.pending = None
            hx, hy = pet.hand_pos()
            self.arrows.shoot_at(hx, hy, mob.x, mob.aim_y())
            self._begin_retreat(now, dx, w, mob)

        if now >= self.kite_cd and abs(dx) < self.range * self.kite_at:
            self.kite(dx, w, now)

    # ---------------- 拉扯 ---------------- #
    def _begin_retreat(self, now, dx, w, mob):
        """射完这一箭就退开半步 —— 拉开距离再打，不是站桩对轰。"""
        if w <= 0 or self.retreat_step <= 0:
            return
        away = -1.0 if dx > 0 else 1.0        # 怪在右边就往左退
        try:
            vl = self.pet.root.winfo_vrootx()
            vw = max(400, self.pet.root.winfo_vrootwidth())
        except Exception:
            vl, vw = 0, 1920
        left_room = self.pet.x - vl
        right_room = (vl + vw) - (self.pet.x + w)
        if away < 0 and left_room < w * 0.5:
            away = 1.0
        elif away > 0 and right_room < w * 0.5:
            away = -1.0
        # 往那边退也贴边的话就别退了，站着打
        room = left_room if away < 0 else right_room
        if room < w * 0.4:
            return
        step = min(w * self.retreat_step, room - w * 0.2)
        # 退得太远就往回拉：不设这道闸，一箭一步会把人一路顶到屏幕边，
        # 变成「俩人一起溜达」，不是拉扯。
        drift = self.pet.x - self.home_x
        if abs(drift + away * step) > w * 1.3 and abs(drift + away * step) > abs(drift):
            away = -away
            room = left_room if away < 0 else right_room
            step = min(w * self.retreat_step, max(0.0, room - w * 0.2))
            if step <= 1.0:
                return
        self.retreat_x = self.pet.x + away * step
        self.retreat_until = now + self.retreat_dur

    # ---------------- 走位 ---------------- #
    def kite(self, dx, w, now):
        """目标贴脸了，往空的一侧挪半步。

        距离按「身位」算，不按「射程的多少倍」：后者会直接撤出射程，
        怪追不上，战斗就变成打靶。0.55 身位是散步 0.6 秒能走完的量，
        再远就走不完、被撞断，看着像原地踏步。
        """
        pet = self.pet
        # dx>0 = 目标在右边，就往左退。以前这里写反了，等于追着目标走
        away = -1.0 if dx > 0 else 1.0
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
