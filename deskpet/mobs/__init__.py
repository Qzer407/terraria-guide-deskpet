# -*- coding: utf-8 -*-
"""怪物系统：**数据 + 素材进来，一只会走的怪出去**。

    sprite.py     一张图 → 能镜像/压扁/闪白的一帧
    spec.py       数值卡 MobSpec
    motion.py     怎么挪（static / hop / chase）
    abilities.py  会做什么（contact / ranged / drops / gore）
    mob.py        在场上的那一只：位置、血量、死亡计时
    registry.py   名册 SPECS

典型用法：

    import deskpet.mobs as mobs
    spec = mobs.SPECS["slime"]
    m = mobs.Mob(spec, pet, stage, particles, x, ground, arrows=arrow_sys)
    m.step(dt, now)      # 运动 + 行为（撞人/射击）都在里面
    m.draw()
"""
from __future__ import annotations

from .abilities import BEHAVIORS, Behavior
from .mob import Mob
from .motion import MOTIONS, Motion, SlimeHop, Static, WalkerChase
from .registry import SPECS, get
from .spec import MobSpec
from .sprite import Sprite, sheet

__all__ = [
    "BEHAVIORS", "Behavior",
    "MOTIONS", "Motion", "Static", "SlimeHop", "WalkerChase",
    "SPECS", "get",
    "Mob", "MobSpec", "Sprite", "sheet",
]
