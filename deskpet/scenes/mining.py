# -*- coding: utf-8 -*-
"""挖矿：对着脚下抡三镐，崩石块，掉石头和铜矿。

和砍树、钓鱼一样是「菜单点的一次性动作」，不进 `scenes.RULES`。
镐子画在手上（`art.render(pick=True)`，原版铜镐 32x32 按 1:1），
动作借原版玩家的四帧挥手 21→22→23→24，握把压在拳头上绕它转 ——
这套「四帧 + 手上握持物」在砍树上已经跑通，挖矿只换道具和角度。

为什么没有「矿脉」这个目标物：原版挖的是世界里的方块，桌面上没有世界。
这里落地处理成「敲地面」—— 每一镐从脚下崩石头渣，第三镐崩出矿，
石头和铜矿各走一趟掉落物流程，让向导自己走过去捡。
"""
from __future__ import annotations
from deskpet import timebase

import time

import deskpet.art as pet_art
from deskpet import fx, sfx

# 镐子抡起来比斧子更需要上下空间（起手在头顶、收势到脚前）。
# 铜镐 32 游戏像素，绕柄尾转到 122° 时能伸出身体两侧十几像素：
# pad 给少了镐会被画布裁掉半截，看着就是「镐不在手上」。左右 24 / 头顶 14 是
# 四帧全角度实测都不贴边的值（见 tests/test_work.py 的「镐子整把都在画布里」）。
MINE_PAD_X = 24
MINE_PAD_TOP = 14
# 镐头要挥到「脚底下那条地面线」以下 —— 原版挖的是脚下的方块，镐头本来就
# 落在地面下面一点。窗口底一直是脚底，不给这一截的话镐在 82°/122° 两帧
# 会有一小截被画布裁掉，看着就是「镐不在手上」。
MINE_PAD_BOTTOM = 30

SWING = 0.5             # 一镐：4 帧挥手 21→24 @8fps = 0.5 秒（和砍树节拍对齐）。
                        # 出处：原版铜镐 useTime 23 tick≈0.383s、铜斧 30 tick=0.5s；
                        # 桌宠镐/斧/墓碑统一取 0.5s 对齐节奏，分工具节拍待评估。
HITS = 3                # 三镐见矿
# 这一镐里「镐头砸到地面」的时刻（秒，不是占比）。镐的角度是
# -38° / 22° / 82° / 122°，第 4 帧（0.375~0.5s）才真正落到底；
# 以前写 0.30 —— 那会儿镐还横在胸前，石头已经崩出来了，看着就是「没挖到就出土」。
HIT_AT = 0.40
# 挖完掉什么：(种类, 件数)
DROP = (("stone", 2), ("copper_ore", 1))


class Mining:
    """挖矿这一场戏的全部状态。`app.DeskPet` 挂一个实例，主循环每帧 tick。"""

    def __init__(self, pet):
        self.pet = pet
        self.active = False
        self.t0 = 0.0
        self.hits = 0

    def start(self) -> bool:
        pet = self.pet
        if self.active:
            return False
        if pet.mode in ("drag", "fall", "jump", "sleep"):
            return False
        pet.dir = 1
        self.hits = 0
        self.t0 = timebase.now()
        self.active = True
        pet.set_mode("mine")
        return True

    def stop(self, drop=False):
        if drop and self.active and self.hits >= HITS:
            self._drop()
        if self.active and self.pet.mode == "mine":
            self.pet.set_mode("idle")
        self.active = False

    def tick(self, t):
        if not self.active:
            return
        pet = self.pet
        if pet.dragging or pet.mode != "mine":
            self.stop(drop=False)
            return
        el = t - self.t0
        # Well Fed：原版 pickSpeed -5% → 每镐耗时 ×(1-0.05)，总时长同比缩短
        mods = pet.buffs.stats() if getattr(pet, "buffs", None) else {}
        swing = SWING * max(0.2, 1.0 - mods.get("pick_speed", 0.0))
        if el >= HITS * swing:
            self.stop(drop=True)
            return
        done = int(el // swing)
        into = el - done * swing
        if into >= HIT_AT and self.hits <= done:
            self.hits = done + 1
            fx.stone(pet, 7 if self.hits < HITS else 11)
            sfx.play("dig")

    def _drop(self):
        """崩出来的石头和铜矿：落在脚前一点点，三件错开摆。"""
        pet = self.pet
        feet = pet.stand_feet()
        w = pet._win_size()[0]
        cx = pet.x + w * 0.5
        items = []
        for kind, n in DROP:
            items.extend([kind] * n)
        for i, kind in enumerate(items):
            off = (i - (len(items) - 1) / 2.0) * 10.0 * pet.k
            pet.drop_loot(cx + off + 9 * pet.k, feet, kind)
