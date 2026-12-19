# -*- coding: utf-8 -*-
"""伤害结算：防御减半减伤、暴击率/倍率与结算顺序。

只验纯函数与常量，不建桌宠实例。对照原版 Classic（普通模式）：
  · 玩家受击 incoming：floor(攻击 - 防御×0.5)，保底 1
  · 玩家打怪 outgoing：攻击 - ceil(防御/2)，保底 1
  · 基础暴击 4%，暴击伤害 ×2；先减防，暴击再翻倍（与 mob.on_hit 顺序一致）
来源：ronlab《Defense》、中文 wiki《防御力》；teemo v1.4.5.8 outgoing 管线。
"""
import sys
import os
import math

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from harness import check, check_true, finish, info  # noqa: E402

from deskpet import config as og  # noqa: E402


def main():
    # ---- 1. 玩家受击 incoming：防御×0.5 后向下取整 ----
    # 史莱姆 7 撞向导 3 防：floor(7 - 1.5) = floor(5.5) = 5
    check("7 攻撞 3 防 = 5", 5, og.reduce_incoming(7, 3), 0, "点")
    # 僵尸 14 撞 3 防：floor(14 - 1.5) = floor(12.5) = 12
    check("14 攻撞 3 防 = 12", 12, og.reduce_incoming(14, 3), 0, "点")
    # 攻击低于减伤：保底 1，不出现负数/零
    check("1 攻撞 30 防保底 1", 1, og.reduce_incoming(1, 30), 0, "点")

    # ---- 2. 玩家打怪 outgoing：ceil(防御/2) ----
    # 木箭总伤 9，撞史莱姆防 2：9 - ceil(1) = 8
    check("9 攻撞 2 防 = 8", 8, og.reduce_outgoing(9, 2), 0, "点")
    # 撞僵尸防 6：9 - ceil(3) = 6
    check("9 攻撞 6 防 = 6", 6, og.reduce_outgoing(9, 6), 0, "点")
    # 撞宁芙防 16：9 - ceil(8) = 1，保底 1
    check("9 攻撞 16 防保底 1", 1, og.reduce_outgoing(9, 16), 0, "点")
    # 零防御：全额 9
    check("9 攻撞 0 防 = 9", 9, og.reduce_outgoing(9, 0), 0, "点")
    # 奇数防御：ceil(3/2)=2，9-2=7（不是 9-1=8）
    check("9 攻撞 3 防 = 7", 7, og.reduce_outgoing(9, 3), 0, "点")

    # ---- 3. 暴击常量 ----
    check_true("基础暴击率 4%", abs(og.CRIT_CHANCE - 0.04) < 1e-12,
               "CRIT_CHANCE=%.2f" % og.CRIT_CHANCE)
    check_true("暴击伤害 ×2", abs(og.CRIT_MULT - 2.0) < 1e-12,
               "CRIT_MULT=%.1f" % og.CRIT_MULT)

    # ---- 4. 结算顺序：先减防，暴击再翻倍（原版顺序） ----
    # 1.4.5.8：木弓 13 + 木箭 5 = 18 伤（Item.cs case 3480 / case 40 + PickAmmo）
    normal = og.reduce_outgoing(og.ARROW_DMG, 6)
    check("非暴击 18 撞 6 防", 15, normal, 0, "点")
    # 暴击：先减防 18 - ceil(6/2)=15，再 ×2 = 30（不是先翻倍 36 再减防）
    crit = og.reduce_outgoing(og.ARROW_DMG, 6) * og.CRIT_MULT
    check("暴击 减防后翻倍 = 30", 30, crit, 0, "点")
    # 暴击保底：18 - ceil(16/2)=10，暴击 ×2 = 20
    crit_min = og.reduce_outgoing(og.ARROW_DMG, 16) * og.CRIT_MULT
    check("暴击减防后 = 20", 20, crit_min, 0, "点")
    info("木箭总伤", "ARROW_DMG=%d（弓 %d + 箭 %d）"
         % (og.ARROW_DMG, og.BOW_DMG, og.ARROW_AMMO_DMG))

    # 公式自检：减半口径下，防御减半减伤，不应出现 1:1 全额抵扣
    assert og.reduce_incoming(20, 10) == math.floor(20 - 10 * 0.5) == 15
    assert og.reduce_outgoing(20, 10) == 20 - math.ceil(10 / 2.0) == 15
    # 暴击在减防后翻倍：20 撞 10 防先减到 15，暴击 ×2 = 30
    assert og.reduce_outgoing(20, 10) * og.CRIT_MULT == 30


main()
sys.exit(finish())
