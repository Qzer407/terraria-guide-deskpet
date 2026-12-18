# -*- coding: utf-8 -*-
"""怪物图鉴记录：击杀数 + 原版 CommonEnemyUICollectionInfoProvider 解锁分级。

原版 1.4.5.8（CommonEnemyUICollectionInfoProvider.GetUnlockStateByKillCount）：
普通敌怪以旗帜所需击杀数（CommonEnemy 默认 50）为满级，
* 0 → NotKnownAtAll_0
* >=1 → CanShowPortraitOnly_1
* >= full/5 (10) → CanShowStats_2
* >= full/2 (25) → CanShowDropsWithoutDropRates_3
* >= full (50) → CanShowDropsWithDropRates_4
桌宠没有原版图鉴 UI 与掉落率表，但分级/阈值与原版一致。
"""
from __future__ import annotations

# ItemID.Sets.DefaultKillsForBannerNeeded 的默认值
FULL_KILLS = 50

UNLOCK_NAMES = (
    "未发现",
    "仅肖像",
    "可看属性",
    "可看掉落（无掉率）",
    "可看掉落与掉率",
)

LABELS = {
    "slime": "蓝史莱姆",
    "zombie": "僵尸",
    "nymph": "宁芙",
    "lost_girl": "迷失女孩",
    "bunny": "兔兔",
}


class Bestiary:
    def __init__(self, raw=None):
        self.kills: dict[str, int] = {}
        if isinstance(raw, dict):
            for k, v in raw.items():
                if isinstance(k, str) and k:
                    try:
                        n = int(v)
                    except (TypeError, ValueError, OverflowError):
                        continue
                    if n > 0:
                        self.kills[k] = min(999999, n)

    def record(self, key: str, n: int = 1) -> int:
        if not isinstance(key, str) or not key:
            return 0
        cur = self.kills.get(key, 0) + max(0, int(n))
        self.kills[key] = min(999999, cur)
        return self.kills[key]

    def count(self, key: str) -> int:
        return int(self.kills.get(key, 0))

    def discovered(self) -> int:
        return len(self.kills)

    def unlock_state(self, key: str, full_kills: int = FULL_KILLS) -> int:
        """原版 GetUnlockStateByKillCount（0..4），quickUnlock=False。"""
        n = self.count(key)
        full = max(1, int(full_kills))
        if n >= full:
            return 4
        if n >= full // 2:
            return 3
        if n >= full // 5:
            return 2
        if n >= 1:
            return 1
        return 0

    def unlock_name(self, key: str, full_kills: int = FULL_KILLS) -> str:
        st = self.unlock_state(key, full_kills)
        return UNLOCK_NAMES[max(0, min(len(UNLOCK_NAMES) - 1, st))]

    def summary(self) -> str:
        if not self.kills:
            return "还没有记录，打败怪物后会自动登记"
        parts = []
        for key, n in sorted(self.kills.items(), key=lambda kv: (-kv[1], kv[0])):
            label = LABELS.get(key, key)
            parts.append("%s×%d〔%s〕" % (label, n,
                                         self.unlock_name(key)))
        return "、".join(parts)

    def to_state(self) -> dict:
        return {k: int(v) for k, v in self.kills.items() if v > 0}