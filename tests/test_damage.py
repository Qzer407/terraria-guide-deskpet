# -*- coding: utf-8 -*-
"""伤害结算：防御减伤保底、暴击率/倍率与结算顺序。

只验纯函数与常量，不建桌宠实例。对照原版 Classic：
  · 减伤 = max(1, round(攻击 - 防御))，每点防御减 1 伤、保底 1
  · 基础暴击 4%，暴击伤害 ×2；暴击先翻倍，再扣防御（与 mob.on_hit 顺序一致）
"""
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from harness import check, check_true, finish, info  # noqa: E402

from deskpet import config as og  # noqa: E402


def main():
    # ---- 1. 防御减伤 ----
    # 木箭总伤 9，撞僵尸防 6：9 - 6 = 3
    check("9 攻撞 6 防 = 3", 3, og.reduce_damage(9, 6), 0, "点")
    # 防御高于攻击：保底 1，不出现负数/零
    check("5 攻撞 6 防保底 1", 1, og.reduce_damage(5, 6), 0, "点")
    # 零防御：全额 9
    check("9 攻撞 0 防 = 9", 9, og.reduce_damage(9, 0), 0, "点")

    # ---- 2. 暴击常量 ----
    check_true("基础暴击率 4%", abs(og.CRIT_CHANCE - 0.04) < 1e-12,
               "CRIT_CHANCE=%.2f" % og.CRIT_CHANCE)
    check_true("暴击伤害 ×2", abs(og.CRIT_MULT - 2.0) < 1e-12,
               "CRIT_MULT=%.1f" % og.CRIT_MULT)

    # ---- 3. 结算顺序：先暴击翻倍，再扣防御 ----
    # 非暴击：reduce(9, 6) = 3
    normal = og.reduce_damage(og.ARROW_DMG, 6)
    check("非暴击 9 撞 6 防", 3, normal, 0, "点")
    # 暴击：9 × 2 = 18，再减 6 = 12
    crit_attack = og.ARROW_DMG * og.CRIT_MULT
    crit = og.reduce_damage(crit_attack, 6)
    check("暴击 18 撞 6 防 = 12", 12, crit, 0, "点")
    info("木箭总伤", "ARROW_DMG=%d（弓 %d + 箭 %d）"
         % (og.ARROW_DMG, og.BOW_DMG, og.ARROW_AMMO_DMG))


main()
sys.exit(finish())
