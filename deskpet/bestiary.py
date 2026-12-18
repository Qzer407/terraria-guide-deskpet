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

# ---------------------------------------------------------------------------
# 原版 Bestiary 数据（1.4.5.8 反编译源 Terraria/NPC.cs + ItemDropDatabase.cs）
#
# * 属性来自 NPC.SetDefaults（classic 难度）；
# * 星级来自 ContentSamples.GetNPCBestiaryRarityStarsCount；
# * 掉落来自 ItemDropDatabase.RegisterToNPC / RegisterToMultipleNPCs（普通模式，
#   WorldGen.SavedOreTiers 条件项 1786 因为 UI 不显示条件掉落，未收入）；
# * 兔兔 lifeMax=5 / damage=0，原版判定 CountsAsACritter=true，走
#   BestiaryEntry.Critter：只显示名称/肖像/击杀数/介绍，不显示属性与掉落；
# * value 单位为铜币（25=25铜；20000=2金币）。
# ---------------------------------------------------------------------------
ENTRIES = {
    "slime": {
        "npc_id": 1,
        "english": "Blue Slime",
        "sort_id": 1,
        "critter": False,
        "stars": 1,
        "rarity": 0,
        "damage": 7,
        "defense": 2,
        "life": 25,
        "knockback": 1.0,        # NPC.SetDefaults 未单独设 → 默认 1f
        "value": 25,             # 25 铜币
        "boss": False,
        "rare": False,
        "tags": ("surface", "day", "night"),
        "flavor": "简单的明胶状生物，见到什么东西都能一口吞下！但消化需要很长时间。",
        "drops": (
            {"item_id": 23, "name": "凝胶", "min": 1, "max": 2, "denom": 1},
            {"item_id": 1309, "name": "史莱姆法杖", "min": 1, "max": 1,
             "denom": 10000},
        ),
        "catch": None,
    },
    "zombie": {
        "npc_id": 3,
        "english": "Zombie",
        "sort_id": 2,
        "critter": False,
        "stars": 1,
        "rarity": 0,
        "damage": 14,
        "defense": 6,
        "life": 45,
        "knockback": 0.5,
        "value": 60,             # 60 铜币
        "boss": False,
        "rare": False,
        "tags": ("surface", "night"),
        "flavor": "开着门可能会让笨手笨脚的食脑怪趁虚而入，没有人喜欢这样。",
        "drops": (
            {"item_id": 216, "name": "镣铐", "min": 1, "max": 1, "denom": 50},
            {"item_id": 1304, "name": "僵尸臂", "min": 1, "max": 1,
             "denom": 250},
            {"item_id": 5332, "name": "毛绒Spiffo", "min": 1, "max": 1,
             "denom": 1500},
        ),
        "catch": None,
    },
    "bunny": {
        "npc_id": 46,
        "english": "Bunny",
        "sort_id": 5,
        "critter": True,
        "stars": 1,
        "rarity": 0,
        "damage": 0,
        "defense": 0,
        "life": 5,
        "knockback": 1.0,
        "value": 0,
        "boss": False,
        "rare": False,
        "tags": ("surface", "day"),
        "flavor": "毛茸茸的生物，喜欢安全、友善的地方。",
        "drops": (),
        "catch": {"item_id": 2019, "name": "兔兔"},
    },
    "lost_girl": {
        "npc_id": 195,
        "english": "Lost Girl",
        "sort_id": 4,
        "critter": False,
        "stars": 5,
        "rarity": 2,
        "damage": 10,
        "defense": 30,
        "life": 250,
        "knockback": 0.5,
        "value": 20000,          # Item.buyPrice(0, 2) = 2 金币
        "boss": False,
        "rare": True,
        "tags": ("underground", "caverns"),
        "flavor": "这个女孩赤裸而恐惧地伫立在世界深处，仿佛在等待有人来营救她，带她重返地面。",
        "drops": (
            {"item_id": 3102, "name": "金属探测器", "min": 1, "max": 1,
             "denom": 2},
        ),
        "catch": None,
    },
    "nymph": {
        "npc_id": 196,
        "english": "Nymph",
        "sort_id": 3,
        "critter": False,
        "stars": 5,
        "rarity": 2,
        "damage": 35,
        "defense": 16,
        "life": 300,
        "knockback": 0.4,
        "value": 20000,          # 2 金币
        "boss": False,
        "rare": True,
        "tags": ("underground", "caverns"),
        "flavor": "巧妙地伪装成一个迷路的女孩来欺骗探索者，然后以凶猛的力量攻击，她眼中充满了嗜血的欲望。",
        "drops": (
            {"item_id": 3102, "name": "金属探测器", "min": 1, "max": 1,
             "denom": 2},
        ),
        "catch": None,
    },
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