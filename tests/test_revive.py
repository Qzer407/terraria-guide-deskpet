# -*- coding: utf-8 -*-
"""死亡后事件收场与复活重刷：回归「被迷失女孩杀死后复活召唤不出来」。

复现链路：女孩伪装态（spawn/wait/transform，mob 仍为 None）时向导死亡，
以前只对 mob 调 leave()，场景卡在 wait 一直 active，复活后 start() 被互斥挡掉。
现在伪装态由 force_leave() 切 leave 淡出收场，active 翻 False，复活后可再刷。
"""
import sys
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from harness import pet, pump, close, check_true, info, finish  # noqa: E402
from deskpet import timebase  # noqa: E402


def main():
    p = pet()
    pump(p, 0.2)

    ok1 = p.event.start()
    check_true("首次刷出迷失女孩", ok1 and p.event.active,
               "active=%s state=%s" % (p.event.active, p.event.state))
    pump(p, 0.3)

    # 模拟向导死亡：伪装态女孩也要跟着收场
    p._die()
    check_true("死亡瞬间事件进入离场", not p.event.active or p.event.state == "leave",
               "active=%s state=%s" % (p.event.active, p.event.state))

    # 推事件状态机直到收场（leave 淡出 0.6s 后 stop）
    t0 = timebase.now()
    while timebase.now() - t0 < 3.0:
        p.root.update()
        p.event.tick(timebase.now(), 0.016)
        if not p.event.active:
            break
    check_true("死亡后事件收场 active=False", not p.event.active,
               "state=%s" % p.event.state)

    # 复活后应能重新刷出；新复活规则是屏幕正中掉落/睡觉点落地，先等落地
    p._revive()
    pump(p, 1.6)
    ok2 = p.event.start()
    check_true("复活后重新刷出迷失女孩", ok2 and p.event.active,
               "active=%s state=%s" % (p.event.active, p.event.state))

    close(p)


main()
sys.exit(finish())
