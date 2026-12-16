# -*- coding: utf-8 -*-
"""原版 PlayerEyeHelper 状态机移植（Terraria 1.4.5.8）。

原版每游戏 tick（60Hz）调用 Update(player)：
* NormalBlinking：`t % 240 - 234` 决定闭眼，每 240 tick（4 秒）眨一次，
  234-235 半闭、236-237 全闭、238-239 半闭，其余睁眼。
* InBed：sleeping.timeSleeping < 60 睁眼，60..119 半闭，>=120 全闭。
* JustTookDamage：受击后 20 tick 闭眼（BlinkBecausePlayerGotHurt）。
桌宠没有风暴/酒醉/中毒/低蓝等状态，接口保留这些参数以便行为与原版一致。
"""
from __future__ import annotations


class PlayerEyeHelper:
    NORMAL = 0
    IN_STORM = 1
    IN_BED = 2
    JUST_TOOK_DAMAGE = 3
    MODERATELY_DAMAGED = 4
    IS_BLIND = 5
    IS_TIPSY = 6
    IS_POISONED = 7
    LOW_MANA = 8

    TIME_TO_ACT_DAMAGED = 20

    def __init__(self):
        self.state = self.NORMAL
        self.time_in_state = 0
        self.eye_frame_to_show = 0

    def update(self, *, sleeping=False, time_sleeping=0, moderately_damaged=False,
               tipsy=False, poisoned=False, low_mana=False, in_storm=False,
               blind=False, item_animation=False):
        self._set_state_by_info(
            sleeping=sleeping, moderately_damaged=moderately_damaged,
            tipsy=tipsy, poisoned=poisoned, low_mana=low_mana,
            in_storm=in_storm, blind=blind, item_animation=item_animation)
        self._update_eye_frame(sleeping=sleeping, time_sleeping=int(time_sleeping),
                               moderately_damaged=moderately_damaged)
        self.time_in_state += 1

    def _set_state_by_info(self, *, sleeping, moderately_damaged, tipsy,
                           poisoned, low_mana, in_storm, blind, item_animation):
        if blind:
            self._switch(self.IS_BLIND)
            return
        if self.state == self.JUST_TOOK_DAMAGE and self.time_in_state < self.TIME_TO_ACT_DAMAGED:
            return
        if sleeping:
            self._switch(self.IN_BED, reset=bool(item_animation))
            return
        if moderately_damaged:
            self._switch(self.MODERATELY_DAMAGED)
            return
        if tipsy:
            self._switch(self.IS_TIPSY)
            return
        if poisoned:
            self._switch(self.IS_POISONED)
            return
        if low_mana:
            self._switch(self.LOW_MANA)
            return
        if in_storm:
            self._switch(self.IN_STORM)
            return
        self._switch(self.NORMAL)

    def _update_eye_frame(self, *, sleeping, time_sleeping, moderately_damaged):
        frame = 0  # EyeOpen
        if self.state == self.NORMAL:
            num = self.time_in_state % 240 - 234
            if num >= 4:
                frame = 1  # half
            elif num < 2:
                frame = 1 if num >= 0 else 0
            else:
                frame = 2  # closed
        elif self.state in (self.IN_STORM, self.LOW_MANA):
            frame = 1 if self.time_in_state % 120 - 114 < 0 else 2
        elif self.state in (self.MODERATELY_DAMAGED, self.IS_TIPSY, self.IS_POISONED):
            frame = 1 if self.time_in_state % 120 - 100 < 0 else 2
        elif self.state == self.IN_BED:
            base = 1 if moderately_damaged else 0
            self.time_in_state = int(time_sleeping)
            if self.time_in_state >= 120:
                frame = 2
            elif self.time_in_state >= 60:
                frame = 1
            else:
                frame = base
        elif self.state == self.IS_BLIND:
            frame = 2
        elif self.state == self.JUST_TOOK_DAMAGE:
            frame = 2
        self.eye_frame_to_show = int(frame)

    def _switch(self, new_state, reset=False):
        if self.state != new_state or reset:
            self.state = new_state
            self.time_in_state = 0

    def blink_because_player_got_hurt(self):
        self._switch(self.JUST_TOOK_DAMAGE, reset=True)