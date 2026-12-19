# -*- coding: utf-8 -*-
"""怪物数值卡：一只怪「是什么」全在这张卡上，它「怎么做」在 behaviors 里。

加一只怪要写的就是这么一张卡（见 registry.py 的两个现成例子）。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .sprite import Sprite


@dataclass
class MobSpec:
    """一只怪的全部数值。

    分三块：
      1. 长相与体型  —  sprite / w_ratio
      2. 打起来的手感 —  hp / 命中盒 / 接触伤害 / 死亡节奏
      3. 会做什么      —  behaviors（见 abilities.py 的注册表）

    第 3 块是这一版新加的：以前「会撞人」「会掉东西」「死了会碎」是写死在
    `Mob` 里的，现在改成按名字挂上去。一只怪可以只有 `drops` 没有 `contact`
    （站着不动的宝箱怪），也可以同时 `contact` + `ranged`（近战还会扔东西）。
    """

    key: str
    sprite: Sprite
    hp: int = 3
    defense: int = 0                 # 原版防御：打怪 outgoing = max(1, 攻击 - ceil(防/2))，保底 1
    contact_damage: int = 0          # 原版接触伤害（扑到身上那一下）
    w_ratio: float = 32 / 56          # 身宽 = 向导身体高 × 这个比例
    motion: str = "chase"
    params: dict = field(default_factory=dict)

    # ---- 会做什么（abilities.BEHAVIORS 里的键，按顺序每帧调用）----
    behaviors: tuple = ("contact", "drops", "gore")

    # 命中盒（都被当成矩形，占自身宽/高的多少）
    hit_w: float = 0.30
    hit_h: float = 0.55
    hit_dy: float = 0.48              # 盒子中心相对脚底往上多少
    aim_dy: float = 0.55              # 箭瞄身体多高（相对脚往上）

    # 原版内部碰撞盒（游戏像素）。0 = 回落到上面的身体比例近似。
    # 只有查到反编译 / 源码出处才填；查不到的一律留 0，不许按贴图非透明区自估。
    box_w: float = 0.0
    box_h: float = 0.0

    # 接触伤害
    contact_w: float = 0.0            # 自身宽的多少
    contact_pet: float = 0.30         # 向导宽的多少
    contact_pad: float = 0.0          # 固定长度（游戏像素，乘 k 换成桌面像素）
    contact_air_only: bool = False    # 只有腾空时才撞人（史莱姆是扑上去才算）
    hit_cool: float = 1.3
    spawn_cool: float = 0.0           # 出场多久内不撞人

    # 击退抗性 0~1：受击震退位移 × (1 - kb_resist)。0 = 吃满击退，1 = 完全不退。
    # 原版 SetDefaults：史莱姆 0% / 僵尸 50% / 宁芙 40%（NPC.cs type 196 knockBackResist=0.4f）。
    kb_resist: float = 0.0

    # 出手（只有「走过去打」的近战怪用得上，见 abilities.Contact）：
    # 蓄力 → 扑 → 收招。以前一贴身就是一瞬间掉心情，看不出是谁打的，
    # 也没有躲的余地 —— 原版怪物扑过来之前都有个抬手/下压的动作。
    atk_windup: float = 0.30          # 蓄力多久（后仰、下压，给人反应）
    atk_strike: float = 0.14          # 扑出去那一瞬
    atk_recover: float = 0.26         # 收招，收完才回身接着追
    atk_lunge: float = 0.20           # 扑多远（自身宽的倍数，真位移，命中盒跟着走）
    atk_reach: float = 1.15           # 出手判定 = 接触范围 × 这个（>1 才够得着）

    # 远程（behaviors 里挂了 "ranged" 才生效）
    shot_gap: float = 2.0             # 几秒一发
    shot_range: float = 420.0         # 多近才开始射（游戏像素，乘世界缩放 zoom）
    shot_dy: float = 0.0              # 从身体多高处射出（相对脚底往上，0 = aim_dy）

    # 死亡
    die_flash: float = 0.10           # 先白闪这么久
    die_drop: float = 0.45            # 什么时候掉战利品
    die_total: float = 1.15           # 多久算彻底收场

    # 碎块（behaviors 里挂了 "gore" 才生效）
    gore_cols: int = 4
    gore_rows: int = 5
    gore_blood: bool = True

    # 掉落（behaviors 里挂了 "drops" 才生效）：(kind, 最少, 最多, 概率)
    drops: tuple = ()

    cheer: bool = True
    flash_color: tuple = (255, 255, 255)
    burst_cols: tuple = ("#cfc4b2", "#9a8f80", "#b9ad9c")   # 受击/那一下的碎屑配色

