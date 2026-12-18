# -*- coding: utf-8 -*-
"""动作优先级：玩家动作 > 打怪 > 挖墓碑 > 拾取 > 自发动作。

用户提的原话：「向导的 AI 所有动作都要有优先级别，玩家选择的动作 ＞ 和怪物相关
互动的 AI 行为 ＞ 挖掘墓碑 ＞ 拾取」。这里验两件事：闸门本身按这四级裁决，
以及真实链路上（砍树时刷怪、挖碑时被抢）确实按这个顺序让路。
"""
import sys
import time

from harness import ROOT, check_true, finish, info, pet, pump  # noqa: E402
from deskpet import timebase  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import action_priority as ap  # noqa: E402


def main():
    p = pet()
    g = p.gate
    p.x = 600.0
    pump(p, 0.3)

    # ---- 1. 闸门本身：四级裁决 ----
    info("空场最高级", ap.LABEL[g.top()[0]])
    check_true("没人动手时是自发级", g.top()[0] == ap.IDLE)
    check_true("空场谁都能动", g.allows("player") and g.allows("combat")
               and g.allows("grave") and g.allows("loot_walk"))

    g.hold("player", 5.0)
    check_true("玩家动作压住打怪", not g.allows("combat"),
               "最高级 %s" % ap.LABEL[g.top()[0]])
    check_true("玩家动作压住挖碑", not g.allows("grave"))
    check_true("玩家动作自己也还能动", g.allows("player"))

    g.release("player")
    g.hold("combat", 5.0)
    check_true("打怪压住挖碑", not g.allows("grave"))
    check_true("打怪压住拾取", not g.allows("loot_walk"))

    g.release("combat")
    g.hold("grave", 5.0)
    check_true("挖碑压住拾取", not g.allows("loot_walk"))
    check_true("挖碑自己能动", g.allows("grave"))

    g.release("grave")
    g.hold("loot_walk", 5.0)
    check_true("拾取压住自发动作", not g.allows("idle"))
    check_true("拾取自己能动", g.allows("loot_walk"))

    # ---- 2. 租约到期会自己松开（中途被打断也不会把闸门卡死）----
    g.release("loot_walk")
    g.hold("combat", 0.3)
    t0 = timebase.now()
    while timebase.now() - t0 < 0.5:
        pump(p, 0.05)
    check_true("租约到期自动让位", g.top()[0] == ap.IDLE,
               "过期后最高级 %s" % ap.LABEL[g.top()[0]])

    # ---- 3. 真实链路：玩家砍树时刷怪，AI 不许抢人 ----
    p.chop_tree()
    pump(p, 0.3)
    p.battle.start("zombie")
    pump(p, 0.5)
    check_true("砍树占住最高级", g.who() == "player", "占用者 %s" % g.who())
    check_true("砍树时射箭 AI 不出手", not p.battle.ai.can_act,
               "can_act=%s" % p.battle.ai.can_act)
    check_true("砍树时怪也占不到打怪级",
               g.allows("combat") is False, "占用者 %s" % g.top()[1])

    # ---- 4. 真实链路：挖碑遇上打怪要先让路 ----
    p.battle.stop()
    p.die_demo()
    pump(p, 0.3)
    p.revive_at = timebase.now() - 0.01      # 立刻复活，让挖碑排上
    pump(p, 0.4)
    check_true("挖碑任务已排上",
               p.grave_dig.active or p.grave_dig.grave is not None,
               "state=%s" % p.grave_dig.state)
    g.hold("combat", 1.0)
    x_before = p.x
    mode_before = p.mode
    pump(p, 0.5)
    check_true("打怪占着时挖碑不推进", p.grave_dig.state == "walk",
               "state=%s" % p.grave_dig.state)

    # 怪走了（租约过期）就接着挖
    t0 = timebase.now()
    dug = False
    while timebase.now() - t0 < 30:
        p.root.update()
        time.sleep(0.004)
        if not p.grave.alive() and p.grave_dig.state == "idle":
            dug = True
            break
    check_true("打怪结束后接着把碑挖掉", dug, "碑还在 %s" % p.grave.alive())

    finish()


main()