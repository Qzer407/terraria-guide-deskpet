# -*- coding: utf-8 -*-
"""原版投喂细节：Well Fed(26, 18000 ticks) 计时/存档、Dust 284 食物粒子、Item2 音效触发。"""
import random
import sys

from harness import ROOT, check_true, finish, pet, pump, close

sys.path.insert(0, ROOT)

from deskpet import buffs, config as og, sfx  # noqa: E402


def main():
    # ---- Buffs 数据模型（原版 AddBuff 语义） ----
    b = buffs.Buffs()
    check_true("Buff 初始为空", len(b) == 0 and not b.has(buffs.WELL_FED))
    check_true("apple DefaultToFood 常量对齐源码 26 / 18000",
               og.WELL_FED_BUFF == 26 and og.WELL_FED_TICKS == 18000
               and buffs.WELL_FED == 26 and buffs.WELL_FED_TICKS == 18000)
    check_true("施加 Well Fed 返回 18000", b.apply(26, 18000) == 18000
               and b.remaining(26) == 18000)
    check_true("重复施加时间更短不叠加（原版只刷新更短时间）",
               b.apply(26, 6000) == 18000 and b.remaining(26) == 18000)
    b.tick(17990)
    check_true("60Hz tick 递减", b.remaining(26) == 10)
    b.apply(26, 18000)
    check_true("剩余时间短于新时长时刷新到 18000",
               b.remaining(26) == 18000)
    b.tick(18000)
    check_true("到 0 自动移除", not b.has(26) and len(b) == 0)
    b2 = buffs.Buffs({"26": 500, "bad": 20, "27": -5})
    check_true("存档 JSON 字符串键清洗回 int",
               b2.remaining(26) == 500 and len(b2) == 1, str(b2.to_state()))
    check_true("to_state 往返", buffs.Buffs(b2.to_state()).remaining(26) == 500)

    # ---- 投喂集成：粒子 / buff / 音效 ----
    p = pet()
    try:
        sounds = []
        old_backend = sfx._backend
        sfx._backend = lambda path: (sounds.append(path) or True)
        p.apples = 3
        p.buffs = buffs.Buffs()
        p.particles.clear()
        random.seed(20261218)
        p.feed()
        pump(p, 0.12)
        dust = [q for q in p.particles if q.get("food_dust")]
        check_true("吃动画期间按 tick 概率喷出食物粒子（seed 固定 >0 粒）",
                   len(dust) > 0, "dust=%d" % len(dust))
        check_true("食物粒子来自原版 Dust 284 + 苹果染色（带 food_dust 标记）",
                   all(q.get("photo") is not None for q in dust)
                   and all("vx" in q and "vy" in q for q in dust))
        check_true("动画中途还没结算 buff/苹果",
                   p.buffs.remaining(26) == 0 and p.apples == 3
                   and p.mode == "eat")
        pump(p, 0.25)
        check_true("17 tick 吃完：施加 Well Fed 18000 tick",
                   p.buffs.remaining(26) > 17900
                   and p.buffs.remaining(26) <= 18000
                   and p.mode != "eat",
                   "rem=%s mode=%s" % (p.buffs.remaining(26), p.mode))
        check_true("吃完扣掉 1 个苹果", p.apples == 2)
        check_true("吃完播放 Item2 映射的 eat 音效",
                   any(str(s).endswith("eat.wav") for s in sounds), str(sounds))
        # 60Hz 真实递减
        r0 = p.buffs.remaining(26)
        pump(p, 0.5)
        r1 = p.buffs.remaining(26)
        check_true("模拟运行中 Well Fed 按 60Hz 真实递减",
                   20 <= (r0 - r1) <= 45, "%d -> %d" % (r0, r1))
        # 再吃一次刷新回 18000（不叠加超过 18000）
        p.apples = 2
        p.feed()
        pump(p, 0.35)
        check_true("再吃一个刷新回 18000 而不叠加",
                   p.buffs.remaining(26) > 17950
                   and p.buffs.remaining(26) <= 18000,
                   str(p.buffs.remaining(26)))
        check_true("食物粒子用原版 Dust 类型 284 常量",
                   og.FOOD_DUST_TYPE == 284 and og.FOOD_DUST_CHANCE == 0.5)
        # 原版 Well Fed 属性（Player.cs L12613-12627）
        p.buffs = buffs.Buffs()
        base_speed = p._speed()
        zero = p.buffs.stats()
        check_true("无 Well Fed 时加成为 0",
                   all(v == 0.0 for v in zero.values()), str(zero))
        p.buffs.apply(26, 18000)
        mods = p.buffs.stats()
        check_true("Well Fed 防御 +2 / 暴击 +2% / 伤害 +5%",
                   mods["defense"] == 2.0 and abs(mods["crit"] - 0.02) < 1e-9
                   and abs(mods["damage"] - 0.05) < 1e-9, str(mods))
        check_true("Well Fed 近战速度 +5% / 拾取速度 +5% / 移速 +20%",
                   mods["melee_speed"] == 0.05 and mods["pick_speed"] == 0.05
                   and abs(mods["move_speed"] - 0.20) < 1e-9, str(mods))
        check_true("Well Fed 实际提升桌宠移动速度 20%",
                   abs(p._speed() / base_speed - 1.20) < 1e-6,
                   "%.2f -> %.2f" % (base_speed, p._speed()))
    finally:
        try:
            sfx._backend = old_backend
        except Exception:
            pass
        close(p)


main()
sys.exit(finish())