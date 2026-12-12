# -*- coding: utf-8 -*-
"""打一场史莱姆，逐帧记录 mode，看怪死之后到拾取之间插了哪些动作。

用户的反馈：拾取本身没问题，但「打完怪之后有另一个动作排在拾取前面」。
这里把 mode 变化连成时间轴，就能看出那个动作是谁、从哪来的。
"""
import sys
import time

sys.path.insert(0, "tests")

from harness import ROOT, close, pet, pump  # noqa: E402

sys.path.insert(0, ROOT)

import main  # noqa: E402

p = pet()
p.x = 700.0
pump(p, 0.4)
p.next_wander = time.time() + 1e9
p.summon_slime()

rows = []
last = None
t0 = time.perf_counter()
while time.perf_counter() - t0 < 16.0:
    p.root.update()
    time.sleep(1 / 60)
    t = time.perf_counter() - t0
    st = p.mode
    if st != last:
        rows.append("%6.2f  %s" % (t, st))
        last = st
    if not p.battle.active and not p.loot and t > 3.0:
        break

print("\n".join(rows))
print("--- 结束时 coins=%d 地上=%d ---" % (p.coins, len(p.loot)))
close(p)
