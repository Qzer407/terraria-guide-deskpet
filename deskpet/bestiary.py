# -*- coding: utf-8 -*-
"""怪物图鉴记录：按怪物 key 累计击杀数，随存档持久化（桌宠自建玩法，非原版图鉴 UI）。"""
from __future__ import annotations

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

    def summary(self) -> str:
        if not self.kills:
            return "还没有记录，打败怪物后会自动登记"
        parts = []
        for key, n in sorted(self.kills.items(), key=lambda kv: (-kv[1], kv[0])):
            label = LABELS.get(key, key)
            parts.append("%s×%d" % (label, n))
        return "、".join(parts)

    def to_state(self) -> dict:
        return {k: int(v) for k, v in self.kills.items() if v > 0}