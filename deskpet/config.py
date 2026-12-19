# -*- coding: utf-8 -*-
"""泰拉瑞亚原版数值层。

这个文件只回答一个问题：**原版游戏里到底是什么值**，以及怎么换算到桌面宠物的像素。
不放任何表现逻辑，谁要用谁 import。

数值来源分两类，注释里逐条注明：

    [代码] 本机 Terraria.exe 反编译出来的硬常量（Terraria.NPC / Terraria.Projectile）
    [wiki] 官方 wiki 明确写出的数值

单位：泰拉瑞亚 1 tick = 1/60 秒，1 格 = 16 游戏像素，角色帧高 56 游戏像素。
**本文件以下的长度一律是「游戏像素」，不是桌面像素**；要换成桌面像素乘 `k(zoom)`。

换算思路
--------
桌面宠物把原版画布整体放大 `zoom` 倍（zoom = 世界缩放，1.0 就是原版 100%：
1 游戏像素 = 1 桌面像素，1920 宽的屏正好放下 120 格）。

    DENSITY  1 游戏像素 = 多少桌面像素 @zoom=1（原版 100% 缩放就是 1.0）
    k(zoom)  = DENSITY * zoom       道具/角色/场地的统一换算

    速度    v (px/tick)   ->  v * 60 * k        (px/s)
    加速度  a (px/tick²)  ->  a * 3600 * k      (px/s²)
    高度    h (px)        ->  h * k             (px)

以前这里写死 `3.75 * zoom`，那个 3.75 的来历是「画布 240 × 0.875 / 帧高 56」，
等于把「画布宽 240」当成世界基准，一屏只放得下 32 格，物理观感被放大 3.4 倍
（详见 docs/原版数值对照.md 第七轮）。现在画布基准就是 64 游戏像素（56/0.875），
密度单拎出来，想回到原版密度就把 DENSITY 留 1.0、档位选 1.0 档。
"""
from __future__ import annotations

import math

TICK = 1.0 / 60.0
# 原版苹果 DefaultToFood(22,22,26,18000)：useAnimation/useTime 都是 17 tick，
# 吃东西动画全程 17/60 ≈ 0.2833 秒（useStyle==2 EatFood）。
EAT_TICKS = 17
EAT_TIME = EAT_TICKS * TICK
# [代码] Player.ItemCheck_EmitFoodParticles：Dust 284；每 tick 50% 概率喷一粒
FOOD_DUST_TYPE = 284
FOOD_DUST_CHANCE = 0.5
# [代码] Item.cs L48256 DefaultToFood(22,22,26,18000)：Well Fed 26 号 buff 18000 tick
WELL_FED_BUFF = 26
WELL_FED_TICKS = 18000
TILE = 16.0             # [wiki] 1 格 = 16 游戏像素（原版物块原生 16×16）
FRAME_H = 56.0          # [wiki] 玩家帧高 56 游戏像素（玩家帧盒 40×56）
FRAME_W = 40.0          # [wiki] 玩家帧宽 40 游戏像素（Terraria 论坛 / 问答站一致）

# 1 游戏像素 = 多少桌面像素（zoom = 1 时）。原版 100% 缩放是 1:1。
DENSITY = 1.0


# --------------------------------------------------------------------------- #
# 换算
# --------------------------------------------------------------------------- #
def k(zoom: float) -> float:
    """1 游戏像素等于多少桌面像素（zoom 是世界缩放，1.0 = 原版 100%）。"""
    return DENSITY * zoom


def tiles(n: float, zoom: float) -> float:
    """n 格 -> 桌面像素。"""
    return n * TILE * k(zoom)


def v(v_tick: float, zoom: float) -> float:
    """px/tick -> 桌面 px/s。"""
    return v_tick * 60.0 * k(zoom)


def acc(a_tick: float, zoom: float) -> float:
    """px/tick² -> 桌面 px/s²。"""
    return a_tick * 3600.0 * k(zoom)


def dist(px: float, zoom: float) -> float:
    """游戏像素长度 -> 桌面像素。"""
    return px * k(zoom)


# --------------------------------------------------------------------------- #
# 向导（按「开局玩家」口径，不是原版城镇 NPC）
# --------------------------------------------------------------------------- #
# 玩家基础水平速度：11.36 格/s = 15 mph，折 3.03 px/tick，取 3.0。
# 来源：[wiki] Movement speed —— 所有人物初始水平速度 11 tiles/second (15 mph)。
PLAYER_VMAX = 3.0
# 旧名兼容：早期这里登记的是城镇 NPC 闲逛速度（NPC.AI_007 num22=1f），
# 现在向导按玩家口径走，直接等于玩家基础速度。
TOWN_VMAX = PLAYER_VMAX
TOWN_ACCEL = 0.07       # [代码] num23 = 0.07f 加速度

# 原版 Player.originalRunSpeed = 3f、runAcceleration = 0.08f、runSlowdown = 0.2f。
# 来源：反编译 Player.cs L2508 / L2522 / L2524（移动逻辑 L20994-21305）。
# 移动速度加成（Well Fed 等）同 L28732-28733：runAcceleration 与 maxRunSpeed 同乘 moveSpeed。
PLAYER_RUN_ACCEL = 0.08
PLAYER_RUN_SLOWDOWN = 0.2

# 原版没有单独的「跑步 1.6 倍」：按下左右键最高就是 3 px/tick（180 px/s），
# 跑/走只是动画状态；之前自造的 1.6 倍会让向导跑得比原版玩家快 60%。
RUN_BOOST = 1.0

# --------------------------------------------------------------------------- #
# Fighter AI（宁芙 type 196）：Terraria.NPC.AI_003_Fighters
# --------------------------------------------------------------------------- #
FIGHT_VMAX = 2.0        # [代码] 最大水平速度 2f
FIGHT_ACCEL = 0.07      # [代码] 加速度 0.07f
FIGHT_TURN = 0.8        # [代码] 超速时地面 velocity *= 0.8f（这里只记着，追击用不到）

# --------------------------------------------------------------------------- #
# 重力与跳跃（玩家默认值，向导沿用同一套）
# --------------------------------------------------------------------------- #
GRAVITY = 0.4           # [wiki] 玩家重力 0.4 px/tick²   (= 1440 px/s²)
JUMP_V = 5.01           # [wiki] 起跳初速 5.01 px/tick
JUMP_HOLD = 15          # [wiki] 起跳后 15 tick 基本匀速
JUMP_PEAK = 100.33      # [wiki] 基础跳高 6.27 格 = 100.33 px
FALL_VMAX = 10.0        # [wiki] 下落终端速度 37.5 格/s = 600 px/s

# 原版 Player.cs 起跳（jumpHeight = 15）：按住跳跃时前 15 tick 每 tick 把
# velocity.Y 重置为 -jumpSpeed(5.01) 匀速上升，之后才按 gravity=0.4 减速；
# 中途松键立刻转重力（短跳）。body.jump_step 按同一流程逐 tick 积分，
# 满跳模拟顶点约 101.67 px，与 wiki 6.27 格(100.33)基本一致。
# JUMP_V_EQ 仅保留给历史测试/外部脚本的等效抛物线用法。
JUMP_V_EQ = math.sqrt(2.0 * GRAVITY * JUMP_PEAK)

# --------------------------------------------------------------------------- #
# 史莱姆：Terraria.NPC.AI_001_Slimes
# --------------------------------------------------------------------------- #
SLIME_JUMP_V = 6.0      # [代码] 普通跳 velocity.Y = -6f
SLIME_JUMP_VX = 2.0     # [代码] velocity.X += 2 * direction
SLIME_BIG_V = 8.0       # [代码] 大跳 velocity.Y = -8f
SLIME_BIG_VX = 3.0      # [代码] velocity.X += 3 * direction
SLIME_REST = 120 * TICK     # [代码] ai[0] = -120，落地 2 秒后再跳
SLIME_BIG_REST = 200 * TICK  # [代码] ai[0] = -200，大跳后要 3.33 秒
SLIME_WINDUP = 30 * TICK     # [代码] 起跳前 30 tick 抖动（aiAction = 1）
SLIME_BIG_EVERY = 4          # [代码] 连跳 4 次来一次大跳（ai[0] 到 -360 走大跳分支）

# --------------------------------------------------------------------------- #
# 木弓 / 木箭
# --------------------------------------------------------------------------- #
BOW_USE = 25 * TICK     # [代码] Item.cs case 3480：useTime = useAnimation = 25 tick
BOW_SHOT_V = 6.6        # [代码] SetDefaults1(99) shootSpeed = 6.6f（case 3480 未覆盖）
ARROW_V = 3.0           # [代码] Item.cs case 40：木箭 shootSpeed = 3.0f
ARROW_V_TOTAL = BOW_SHOT_V + ARROW_V        # PickAmmo: speed += item.shootSpeed → 9.6 px/tick
ARROW_LEN = 32          # [素材] wooden_arrow.png 就是 32 游戏像素长 = 0.57 倍身高
ARROW_LIFE_TICKS = 1200  # [代码] Projectile.SetDefaults type 1 (Wooden Arrow): timeLeft = 1200

# 箭画多长（游戏像素）：原版木箭 14x32（宽×高），按 1:1 贴；只影响画多大，不影响飞多快。
ARROW_DRAW = 32

# [代码] Projectile.AI_001（木箭 aiStyle=1）逐行核对：整个分支不修改 velocity.Y，
# 木箭没有重力（沿出手方向直线飞，直到命中或 timeLeft=1200 tick 结束）。
# 旧值 0.02 是估算的「弱下坠」，与反编译源不符，已归零。
ARROW_G = 0.0


# --------------------------------------------------------------------------- #
# 战斗数值（Classic 模式，照搬原版真实 HP / 防御 / 伤害）
# --------------------------------------------------------------------------- #
# 承伤公式（Classic 普通模式）：防御只抵**一半**伤害，不是 1:1 全额减。
#   玩家受击（incoming）：net = floor(攻击 - 防御×0.5)，保底 1
#   玩家打怪（outgoing）：net = 攻击 - ceil(防御/2)，保底 1
# 难度因子：Classic 0.5 / Expert 0.75 / Master 1.0；桌宠只做 Classic。
# 来源：ronlab《Defense》、中文 wiki《防御力》公式 net=⌊攻-防·f⌋；
#       teemo v1.4.5.8 outgoing 管线 damage − ceil(enemy_defense/2)。
# 下限：无神圣护盾时任何攻击至少造成 1 点（暴击至少 2）。


def reduce_incoming(attack: float, defense: float) -> int:
    """玩家（向导）被打：floor(攻击 - 防御×0.5)，保底 1。"""
    return max(1, math.floor(attack - defense * 0.5))


def reduce_outgoing(attack: float, defense: float) -> int:
    """玩家打怪：攻击 - ceil(防御/2)，保底 1。"""
    return max(1, int(attack - math.ceil(defense / 2.0)))


# 兼容别名：旧调用点仍可引用；新代码按方向用具名函数。
reduce_damage = reduce_incoming


# 向导的生命/防御 —— **玩家口径，不是原版 NPC 数值**（2026-12-15 用户指定）。
# 原版向导（Guide）是 Max Life 250、Defense 30、接触伤 10、击退抗性 50%；
# 其余普通城镇 NPC 为 250/15（骷髅商人 30 例外）。照搬 250/30 怪基本咬不死人
# （僵尸 14 攻撞 30 防，每下保底 1 点，250 血要贴脸咬六分钟以上），所以改成
# 「穿木套装的玩家」：生命 100、防御 3。
# 木套装 = 木头盔 1 + 木胸甲 1 + 木护胫 0 + 套装奖励 1 = 3 防御（Desktop 版）。
# 来源：terrariamap《Guide》250/30/10/50%、teemo NPC 表；Kiwix《Armor》Wood 1/1/0 合计 3。
GUIDE_MAX_HP = 100
GUIDE_DEFENSE = 3
# 玩家初始魔力：原版角色开局 statManaMax2 = 20（GameContent Player.cs 初始化 +20，
# Terraria Wiki《Mana》初始 20 / 上限 200）。桌宠暂无耗魔行为，面板按原版 HUD 显示。
PLAYER_BASE_MANA = 20
# 兜底接触伤：仅当 hit_by_mob 未传伤害来源时用；实战怪都传各自 contact_damage。
# 原版玩家无接触伤害概念（须持武器）；此值 10 与原版向导 NPC 接触伤 10 数值巧合一致，作桌宠兜底。
GUIDE_CONTACT_DMG = 10

# 蓝史莱姆（NPC ID 1，Classic）：HP 25、接触伤害 7、防御 2。
# 来源：中文 Terraria Wiki《蓝史莱姆》、GameFAQs 图鉴、3DM 图鉴。
SLIME_HP = 25
SLIME_DEFENSE = 2
SLIME_CONTACT_DMG = 7

# 僵尸（NPC ID 3，Classic 肉前）：HP 45、接触伤害 14、防御 6。
# 来源：terrariazenith.com、ronlab Kiwix《Zombie》、中文 Wiki《僵尸》。
ZOMBIE_HP = 45
ZOMBIE_DEFENSE = 6
ZOMBIE_CONTACT_DMG = 14

# 宁芙（NPC ID 196，Classic）：HP 300、接触伤害 35、防御 16。
# 来源：terrariazenith.com、terraria.tools《Nymph》。
NYMPH_HP = 300
NYMPH_DEFENSE = 16
NYMPH_CONTACT_DMG = 35

# 迷失女孩（NPC ID 195，Classic）：变身前的伪装形态，HP 250、接触伤害 10、防御 30。
# 她的防御比变身后的宁芙还高，是原版的反差设定。
# 来源：terrariazenith.com《Lost Girl》、terraria.tools《Lost Girl》、
# terraria.wiki.gg《Nymph》页面值（damage 10 / life 250 / defense 30）。
LOST_GIRL_HP = 250
LOST_GIRL_DEFENSE = 30
# 伪装态不主动攻击；变身宁芙后走 NYMPH_CONTACT_DMG。此值为原版存档预留，暂无调用点。
LOST_GIRL_CONTACT_DMG = 10
# 迷失女孩击退抗性 50%（Very weak 之上，Med 档）；变身宁芙后走 NYMPH 0.60。
# 来源：terrariazenith《Lost Girl》Knockback Taken 50%。
LOST_GIRL_KB_RESIST = 0.50
# 变身触发距离：12.5 格 = 200 游戏像素，且必须能直接看到玩家（同一条线）。
# 来源：[wiki] Nymph —— 三条件任一：血不满 / 距离<12.5 格且可见 / 正在移动。
LOST_GIRL_TRIGGER_PX = 12.5 * TILE

# 兔子（NPC ID 299，被动小动物）：HP 5、防御 0、无接触伤害。
# 来源：terrariazenith / 中文 wiki 兔兔页（life 5 / defense 0 / damage 0）。
BUNNY_HP = 5
BUNNY_DEFENSE = 0
BUNNY_CONTACT_DMG = 0       # 预留：兔子不主动攻击，暂无调用点
# 兔子击退抗性 0%（全额被击退）；不掉币。血月变体（腐化/血腥兔 250/10/15/50%）未做。
BUNNY_KB_RESIST = 0.0

# [代码] Item.cs 1.4.5.8：木弓 case 3480 调 SetDefaults1(99) 后覆盖 damage = 13、
# useAnimation = useTime = 25、value = 10500；木箭 case 40 damage = 5、shootSpeed = 3.0。
# 原版 Player.PickAmmo：Damage(弓) += num(箭) → 单发合计 13 + 5 = 18。
# 旧值 4 + 5 = 9 来自旧版 wiki，1.4.5.8 木弓已加强，已按反编译源更新。
BOW_DMG = 13
ARROW_AMMO_DMG = 5
ARROW_DMG = BOW_DMG + ARROW_AMMO_DMG

# 暴击：原版基础暴击率 4%（武器词条额外加成，木弓 +0），暴击伤害 ×2。
# 来源：terrariazenith《Wooden Bow》Critical 4%（4% base + 0% item）；
# 中文 wiki《暴击率》。桌宠暂无伤害数字，暴击只体现在伤害翻倍。
CRIT_CHANCE = 0.04
CRIT_MULT = 2.0

# 玩家死亡后隔多久复活（秒）。原版 Player.GetRespawnTime：经典单人不打 Boss 600 tick
# / 60 = 10 秒（专家 ×1.5 = 900 tick，多人 Boss 附近 +600 tick）；桌宠为经典模式取 10 秒。
GUIDE_REVIVE_SECONDS = 10.0
# 复活后的重生无敌帧：原版非 PvP 3 秒（180 tick），PvP 5 秒（300 tick）；桌宠为 PvE 取 3 秒。
# 来源：ronlab《Invincibility frame》重生档、teemo 系统拆解表 Respawn 180/300 tick。
REVIVE_INVULN = 3.0

# --------------------------------------------------------------------------- #
# 原版 Gore / Dust / 拾取判定常量
# --------------------------------------------------------------------------- #
# [代码] Terraria 1.4.5.8 反编译：
#   Gore.NewGore：velocity.Y -= rand(1.0..3.0) px/tick，velocity.X += rand(-2.0..2.0) px/tick；
#   Gore.Update：velocity.Y += 0.2f px/tick²。
#   Dust.NewDust：每轴叠加 rand(-20..20)*0.1 = -2.0..2.0 px/tick；
#   Dust.Update：velocity.Y += 0.1f px/tick²，velocity.X *= 0.99f / tick。
#   单位都是游戏像素 / tick，换桌面像素走 v() / acc()，随世界缩放 zoom。
GORE_GRAVITY = 0.2
GORE_SPAWN_VX_TICK = 2.0
GORE_SPAWN_VY_MIN_TICK = 1.0
GORE_SPAWN_VY_MAX_TICK = 3.0
DUST_GRAVITY = 0.1
DUST_JITTER_TICK = 2.0
DUST_FRICTION_TICK = 0.99
# 兔子（NPC ID 299）HitEffect 死亡分支：10 粒 type=5 白烟（SpeedX=2*hitDirection、
# SpeedY=-2），再 1 块 Gore_433。
BUNNY_DEATH_DUST_N = 10
BUNNY_DEATH_DUST_SX_TICK = 2.0
BUNNY_DEATH_DUST_SY_TICK = -2.0
BUNNY_GORE_COUNT = 1

# [代码] Player.cs：defaultItemGrabRange = 42 游戏像素；拾取判定是先把玩家
# hitbox（20×42 游戏像素）四周各扩 42 游戏像素，再与物品 hitbox 相交。
ITEM_GRAB_RANGE = 42.0
PLAYER_HITBOX_W = 20.0
PLAYER_HITBOX_H = 42.0

