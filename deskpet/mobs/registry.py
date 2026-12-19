# -*- coding: utf-8 -*-
"""怪物名册：加一只新怪 = 在这里加一条。

    "slime": MobSpec(
        key="slime",
        sprite=Sprite(paths.BLUE_SLIME, 32, 22, n=1, eyes=((11, 9, 2, 3), (17, 9, 2, 3))),
        hp=og.SLIME_HP, defense=og.SLIME_DEFENSE, contact_damage=og.SLIME_CONTACT_DMG,
        w_ratio=32 / 56,
        motion="hop",
        params=dict(pace=0.35),
        drops=(("coin", 1, 1, 1.00),),
    )

一行运动、一行行为都不用写 —— 那些在 motion.py / abilities.py 里，所有怪共用。
"""
from __future__ import annotations

import deskpet.config as og
import deskpet.paths as paths

from .spec import MobSpec
from .sprite import Sprite

SPECS: dict[str, MobSpec] = {
    # 蓝史莱姆：一跳一跳靠近，扑到身上才算撞人（原版 AI_001_Slimes）
    "slime": MobSpec(
        key="slime",
        sprite=Sprite(paths.BLUE_SLIME, 32, 22, n=1,
                      eyes=((11, 9, 2, 3), (17, 9, 2, 3)), squash_spread=0.60),
        hp=og.SLIME_HP, defense=og.SLIME_DEFENSE, contact_damage=og.SLIME_CONTACT_DMG,
        # 原版 Classic：HP25 / 防2 / 接触7
        w_ratio=32 / 56,
        # 原版内部碰撞盒 24×18 游戏像素（反编译 SetDefaults，type 1）。
        box_w=24, box_h=18,
        motion="hop",
        params=dict(pace=0.35),        # 只压等待时间，跳高跳距保持原版
        behaviors=("contact", "drops", "gore"),
        hit_w=0.55, hit_h=0.95, hit_dy=0.55, aim_dy=0.75,
        contact_w=0.52, contact_pet=0.114, contact_air_only=True, hit_cool=2.2,
        kb_resist=0.0,
        die_flash=0.0, die_drop=0.0, die_total=1.05,
        gore_cols=4, gore_rows=5,
        drops=(("coin", 1, 1, 1.00),),
        burst_cols=("#3d7ae0", "#6ba8f5", "#1d3f86", "#dfe9ff"),
    ),
    # 僵尸：夜里从屏幕边上走过来撞人（原版 Fighter AI，type 3）
    # 原版 Classic：HP45 / 防6 / 接触14；NPC.cs SetDefaults：width 18, height 40。
    # AI_003_Fighters 里僵尸走默认档 num108 = 1f、每 tick +0.07f（顶速 1 px/tick）；
    # 旧值 1.2 是桌面自估，和反编译源对不上。
    "zombie": MobSpec(
        key="zombie",
        sprite=Sprite(paths.ZOMBIE_SHEET, 34, 46, n=3, foot_pad=0),
        hp=og.ZOMBIE_HP, defense=og.ZOMBIE_DEFENSE, contact_damage=og.ZOMBIE_CONTACT_DMG,
        w_ratio=34 / 56,
        box_w=18, box_h=40,
        motion="chase",
        params=dict(vmax=1.0, accel=og.FIGHT_ACCEL, stride=2.9, frames=3),
        behaviors=("contact", "drops", "gore"),
        hit_w=0.34, hit_h=0.82, hit_dy=0.60, aim_dy=0.62,
        contact_w=0.30, contact_pet=0.26, contact_pad=4.0, hit_cool=1.5,
        kb_resist=0.50,
        die_flash=0.10, die_drop=0.40, die_total=1.10,
        gore_cols=4, gore_rows=5,
        drops=(("coin", 1, 2, 1.00), ("coin_silver", 1, 1, 0.08)),
        burst_cols=("#7d8a63", "#556b3d", "#9a4d4d", "#c9c2a8"),
    ),
    # 宁芙：贴地走过来撞人（原版 AI_003_Fighters，type 196）
    # 原版满速 2 px/tick（NPC.cs AI_003_Fighters 196 分支上限 2f）；
    # NPC.cs SetDefaults：width 18, height 40, knockBackResist 0.4f。
    # 原版 Classic：HP300 / 防16 / 接触35。
    "nymph": MobSpec(
        key="nymph",
        sprite=Sprite(paths.NYMPH_SHEET, 38, 56, n=14, foot_pad=2),
        hp=og.NYMPH_HP, defense=og.NYMPH_DEFENSE, contact_damage=og.NYMPH_CONTACT_DMG,
        w_ratio=38 / 56,
        box_w=18, box_h=40,
        motion="chase",
        # 原版 Fighter AI 的顶速就是 2 px/tick（NPC.cs 的 type 196 走 2f）。
        # 以前桌面取 1.5，结果向导这边「射一箭退半步」，宁芙 90 px/s 追不上，
        # 一路被放到屏幕边都碰不到人 —— 用户报的「命中率太低」其实是追不上。
        params=dict(vmax=2.0, accel=og.FIGHT_ACCEL, stride=2.9, frames=14),
        behaviors=("contact", "drops", "gore"),
        hit_w=0.30, hit_h=0.58, hit_dy=0.48, aim_dy=0.53,
        contact_w=0.0, contact_pet=0.30, contact_pad=5.33, hit_cool=1.3,
        # NPC.cs SetDefaults type 196：knockBackResist = 0.4f（旧值 0.60 与源码不符）
        kb_resist=0.40,
        # 宁芙原版没有攻击帧（14 帧全是走 / 站），接触伤害就是「撞上去」。
        # 蓄力 0.30 秒是给人一个「她要出手了」的眼神提示，命中率不靠缩短它 ——
        # 靠的是扑出去那 0.14 秒逐帧判定（以前只判起跳那一帧）。
        atk_windup=0.30, atk_strike=0.14, atk_recover=0.26, atk_reach=1.30,
        die_flash=0.10, die_drop=0.45, die_total=1.15,
        gore_cols=4, gore_rows=5,
        drops=(("coin", 1, 3, 1.00), ("coin_silver", 1, 1, 0.12),
               ("coin_gold", 1, 1, 0.03)),
        burst_cols=("#b9ad9c", "#9a8f80", "#cfc4b2"),
    ),
}


def get(key: str) -> MobSpec:
    return SPECS[key]

