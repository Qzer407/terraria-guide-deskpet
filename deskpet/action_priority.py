# -*- coding: utf-8 -*-
from deskpet import timebase
"""向导动作的统一优先级闸门。

用户定的层级（数字越小越优先）：

| 级别 | 谁 | 例子 |
| --- | --- | --- |
| 0 player | 玩家选择的动作 | 菜单点的砍树 / 钓鱼 / 挖矿 / 摸头 / 投喂 / 散步 / 跳跃 / 上窗 / 睡觉 |
| 1 combat | 和怪物相关的 AI | 射箭、走位、被扑退、清场 |
| 2 grave  | 挖掘墓碑 | 复活后走过去、连挥三镐 |
| 3 loot_walk | 走向掉落物 | 捡钱、捡掉落物、走过去捡（实际抓取走原版 GrabItems） |
| 4 idle   | AI 自发（兜底） | 发呆、瞎逛、上窗、犯困 |

实现用「租约」而不是锁：谁在动就 `hold` 一小会儿（默认 0.4 秒，每帧续期），
到期自动失效。这样中途被打断（拖动、切场景、异常）也不会把闸门卡死 —— 之前
挖墓碑和状态机互相抢 mode，来回拉锯就是这么来的。

用法只有两句：

    if not pet.gate.allows("grave"):      # 上面有人占着，这轮让路
        return
    pet.gate.hold("grave", 0.5)           # 我在动，往下续租
"""
import time

PLAYER, COMBAT, GRAVE, LOOT_WALK, IDLE = 0, 1, 2, 3, 4

RANK = {"player": PLAYER, "combat": COMBAT, "grave": GRAVE,
        "loot_walk": LOOT_WALK, "idle": IDLE}

LABEL = {PLAYER: "玩家动作", COMBAT: "打怪", GRAVE: "挖墓碑",
         LOOT_WALK: "走向掉落物", IDLE: "自发动作"}


class Gate:
    def __init__(self):
        self._holds = {}

    def hold(self, name: str, seconds: float = 0.4):
        """占住闸门一段时间（每帧调就等于一直占着）。"""
        self._holds[name] = (RANK[name], timebase.now() + seconds)

    def release(self, name: str):
        self._holds.pop(name, None)

    def top(self):
        """当前最高的占用：返回 (级别, 名字)。没人占就是 (IDLE, "idle")。"""
        now = timebase.now()
        live = [(r, n) for n, (r, until) in self._holds.items() if until > now]
        if not live:
            return (IDLE, "idle")
        return min(live)

    def allows(self, name: str) -> bool:
        """我这个级别现在能不能动手（同级别互相允许）。"""
        return RANK[name] <= self.top()[0]

    def who(self) -> str:
        return self.top()[1]