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

注意：原版城镇向导 NPC 不会射箭，这套战斗 AI 在原版没有对应行为。下列节拍与步长
（shoot_gap / DRAW_DELAY / DRAW_HOLD / kite_cd / kite_step / kite_at /
retreat_step / retreat_dur / range）都是桌面观感值，无原版数值可照搬，列入待评估。
"""
from __future__ import annotations

import math

import deskpet.config as og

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
        """能不能自己动：被拖、在坠落、在吃东西、被接管、**已经死了**都不算。

        `alive` 这条是补的：以前只排 drag/fall/eat/takeover，向导被打死、立绘都
        藏起来了，这套 AI 还在照常拉弓 —— 箭继续飞出去打正在离场的怪，怪就一直
        闪红挨打、被震退，看着像「卡在原地一直受伤」。死了就不该再出手。
        """
        pet = self.pet
        if not getattr(pet, "alive", True):
            return False
        gate = getattr(pet, "gate", None)
        if gate is not None and not gate.allows("combat"):
            # 玩家点了砍树 / 钓鱼 / 挖矿这类动作，就轮不到 AI 抢人（优先级 0 > 1）
            return False
        return pet.mode not in ("drag", "fall", "eat") and not getattr(pet, "takeover", False)

    # ---------------- 每帧 ---------------- #
    def tick(self, now, mob):
        pet = self.pet
        if mob is None or getattr(mob, "dead", False) or not self.can_act:
            # 接管时把已经抬起来的那一箭也取消：否则接管瞬间还会飞出一根
            self.pending = None
            self.retreat_x = None
            return
        # 不在同一条线上就别射了（人跳上平台 / 掉下去，怪在另一层）
        if hasattr(mob, "sees_pet") and not mob.sees_pet():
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
            self.arrows.shoot_at(hx, hy, *self._lead(hx, hy, mob))
            self._begin_retreat(now, dx, w, mob)

        if now >= self.kite_cd and abs(dx) < self.range * self.kite_at:
            self.kite(dx, w, now)

    # ---------------- 瞄准 ----------------
    def _lead(self, hx, hy, mob):
        """瞄「箭飞到的时候目标会在哪」，而不是它现在在哪。

        原版射箭是直线弹道，玩家自己会预判；这套 AI 以前只瞄当前坐标，
        宁芙常速 1.5 px/tick，箭飞到她要 0.2~0.4 秒，横向就让出 20~50 像素，
        比她的命中盒还宽 —— 命中率当然低（用户报的「命中率太低」）。
        提前量只用目标当前水平速度，竖直方向不值得预判（怪都在地上走）。
        """
        ty = mob.aim_y()
        d = math.hypot(mob.x - hx, ty - hy)
        speed = max(1.0, og.v(og.ARROW_V_TOTAL, self.pet.zoom))
        flight = d / speed
        motion = getattr(mob, "motion", None)
        vx = float(getattr(motion, "vx", 0.0) or 0.0)
        return mob.x + vx * flight, ty

    # ---------------- 拉扯 ---------------- #
    def _begin_retreat(self, now, dx, w, mob):
        """射完这一箭就退开半步 —— 拉开距离再打，不是站桩对轰。

        **只往远离怪的那一侧退**，退不动（贴屏幕边、或那一侧没空间）就站着打。
        以前这里会让向导「退太远就折返」，折返正好是朝怪的方向，看着就是
        「跑着跑着突然冲怪去了」，很乱。
        """
        if w <= 0 or self.retreat_step <= 0:
            return
        # 远距离不撤：只在目标已经逼到射程一半以内才退。
        # 以前每箭都退 0.55 身位，追得慢的怪（宁芙 90 px/s）永远够不到人，
        # 人被一路放到屏幕边上，看着就是「她一次都打不中」。
        if abs(dx) > self.range * 0.5:
            return
        away = -1.0 if dx > 0 else 1.0        # 怪在右边就往左退
        room = self._room(away, w)
        if room < w * 0.4:
            return                            # 那一侧没地方了，不硬退
        step = min(w * self.retreat_step, room - w * 0.2)
        if step <= 1.0:
            return
        self.retreat_x = self.pet.x + away * step
        self.retreat_until = now + self.retreat_dur

    def _room(self, away, w):
        """往 away 这一侧还有多少像素可以走（到屏幕边为止）。"""
        try:
            vl = self.pet.root.winfo_vrootx()
            vw = max(400, self.pet.root.winfo_vrootwidth())
        except Exception:
            vl, vw = 0, 1920
        if away < 0:
            return self.pet.x - vl
        return (vl + vw) - (self.pet.x + w)

    # ---------------- 走位 ---------------- #
    def kite(self, dx, w, now):
        """目标贴脸了，往远离它的那一侧挪半步。

        距离按「身位」算，不按「射程的多少倍」：后者会直接撤出射程，
        怪追不上，战斗就变成打靶。

        同样只往远离怪的方向走，那一侧贴边就不挪 —— 宁可被撞，也不朝怪跑。
        """
        pet = self.pet
        # dx>0 = 目标在右边，就往左退。以前这里写反了，等于追着目标走
        away = -1.0 if dx > 0 else 1.0
        if self._room(away, w) < w * 0.6:
            self.kite_cd = now + 0.45
            return
        if pet.walk_to(pet.x + away * w * self.kite_step):
            self.kite_cd = now + self.kite_cooldown
        else:
            self.kite_cd = now + 0.45
