# -*- coding: utf-8 -*-
"""增益 / 减益计时（与原版 Player.buffType / buffTime 同口径，单位 tick @60Hz）。

目前接入的是原版食物给的 26 号 Buff「吃得好 / Well Fed」：
* 苹果 ItemID 4009 在 Item.cs L48256 `DefaultToFood(22, 22, 26, 18000)`；
* `buffTime` 单位是 tick，18000 tick = 300 秒 = 5 分钟；
* 原版重复吃同类食物不叠加时长，只在剩余时间更短时刷新到新时长
  （Player.AddBuff_TryUpdatingExistingBuffTime）。
"""
from __future__ import annotations

WELL_FED = 26
WELL_FED_TICKS = 18000
# 原版 BuffID 216「雀宝宝 / BabyBird」（Lang BuffName.BabyBird），
# 由雀杖（ItemID 4281）施加：只要 Buff 生效且有雀杖，原版 Player.UpdateBuffs
# 会给没有雀宝宝的玩家补召一只，并把 buffTime 续到 18000 tick。
FINCH_BABY = 216
FINCH_BUFF_TICKS = 3600       # 原版使用物品/自动召唤 AddBuff 的初始时长
FINCH_BUFF_REFRESH = 18000    # Player.cs BuffID 216 分支每 tick 刷新的时长
MAX_TICKS = 24 * 3600 * 60  # 防坏档的硬上限（1 天）

# 原版 Player.cs L12613-12627（经典难度 Well Fed / buffType 26）逐项数值：
# statDefense +2；melee/magic/ranged crit +2；melee/magic/ranged/minion damage +5%；
# meleeSpeed +5%；minionKB +0.5；moveSpeed +20%；pickSpeed -5%（挖掘/砍伐快 5%）。
WELL_FED_STATS = {
    "defense": 2.0,
    "crit": 0.02,          # 2 个百分点
    "damage": 0.05,
    "melee_speed": 0.05,
    "minion_kb": 0.5,
    "move_speed": 0.20,
    "pick_speed": 0.05,
}
_STAT_KEYS = tuple(WELL_FED_STATS)


def _clean_type(value):
    try:
        t = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return t if 0 < t < 1024 else None


def _clean_ticks(value):
    try:
        n = int(value)
    except (TypeError, ValueError, OverflowError):
        return 0
    return max(0, min(MAX_TICKS, n))


class Buffs:
    """很小的增益表：`{buff_type: remaining_ticks}`。"""

    def __init__(self, raw=None):
        self.active: dict[int, int] = {}
        if isinstance(raw, dict):
            for k, v in raw.items():
                t = _clean_type(k)
                n = _clean_ticks(v)
                if t is not None and n > 0:
                    self.active[t] = n
        elif isinstance(raw, (list, tuple)):
            # 也接受 [[type, ticks], ...] 形式
            for pair in raw:
                if isinstance(pair, (list, tuple)) and len(pair) == 2:
                    t = _clean_type(pair[0])
                    n = _clean_ticks(pair[1])
                    if t is not None and n > 0:
                        self.active[t] = n

    def apply(self, buff_type: int, ticks: int) -> int:
        """原版 AddBuff 对已有 buff：时间更短才覆盖，不叠加。返回结算后的剩余 tick。"""
        t = _clean_type(buff_type)
        n = _clean_ticks(ticks)
        if t is None or n <= 0:
            return 0
        cur = self.active.get(t, 0)
        new = n if n > cur else cur
        self.active[t] = new
        return new

    def remove(self, buff_type: int):
        self.active.pop(_clean_type(buff_type), 0)

    def tick(self, ticks: int = 1):
        """推进给定 tick 数；到 0 自动移除。"""
        try:
            n = int(ticks)
        except (TypeError, ValueError, OverflowError):
            return
        if n <= 0:
            return
        for t in list(self.active):
            left = self.active[t] - n
            if left <= 0:
                self.active.pop(t, None)
            else:
                self.active[t] = left

    def remaining(self, buff_type: int) -> int:
        t = _clean_type(buff_type)
        return int(self.active.get(t, 0)) if t is not None else 0

    def has(self, buff_type: int) -> bool:
        return self.remaining(buff_type) > 0

    def stats(self) -> dict:
        """当前生效的原版属性加成（经典难度口径；没有 Well Fed 时全 0）。"""
        out = {k: 0.0 for k in _STAT_KEYS}
        if self.has(WELL_FED):
            for k, v in WELL_FED_STATS.items():
                out[k] = float(v)
        return out

    def weapon_knockback(self, base, summon: bool = False) -> float:
        """原版 Player.GetWeaponKnockback(Item sItem, float KnockBack)。

        原版 Player.cs L61625-61629：只有召唤武器（sItem.summon）才把
        `KnockBack += minionKB`；Well Fed 的 minion_kb = +0.5，非召唤武器
        不受影响。雀杖（ItemID 4281）召唤雀宝宝弹幕命中时通过这里取
        实际击退，保证 minion_kb 不是死数据。
        """
        try:
            kb = float(base)
        except (TypeError, ValueError, OverflowError):
            kb = 0.0
        if summon and self.has(WELL_FED):
            kb += float(WELL_FED_STATS["minion_kb"])
        return kb

    def to_state(self) -> dict:
        # JSON 键必须是字符串；读回时 _clean_type 会转回 int
        return {str(k): int(v) for k, v in self.active.items() if v > 0}

    def __len__(self):
        return len(self.active)