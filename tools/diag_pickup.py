# -*- coding: utf-8 -*-
"""逐帧记录一次拾取：什么时候进了 pickup 模式、那一刻手里有没有东西。

用来查「怪死后向导做吃东西的动作、手里却是空的」—— 空手的那几帧
要么是东西还没飞到（动作起太早），要么是东西已经被收掉（动作没收）。
"""
import sys
import time

sys.path.insert(0, "tests")

from harness import ROOT, close, pet, pump  # noqa: E402

sys.path.insert(0, ROOT)

import main  # noqa: E402
from deskpet import app as petapp  # noqa: E402

p = pet()
p.x = 700.0
pump(p, 0.3)
w = p._win_size()[0]
cx = p.x + w / 2
p.next_loot_at = time.time() + 1e9   # 不自己走，站着等吸附

dot = p.drop_loot(cx + 5, p.ground, "coin")
t0 = time.perf_counter()
last = None
rows = []
while time.perf_counter() - t0 < 1.2:
    p.root.update()
    time.sleep(1 / 60)
    t = time.perf_counter() - t0
    alive = dot in p.loot
    infl = getattr(dot, "in_flight", False)
    hx, hy = p._hand_at(petapp.PICKUP_CLIP[petapp.PICKUP_GRAB], dot.size, dot.size)
    state = (p.mode, alive, infl)
    if state != last or p.mode == "pickup":
        rows.append("t=%.3f mode=%-7s 在loot=%-5s 飞行=%-5s 东西=(%6.1f,%6.1f) 手=(%6.1f,%6.1f)"
                    % (t, p.mode, alive, infl, dot.x, dot.y, p.x + hx, p.y + hy))
        last = state
    if not alive and p.mode != "pickup" and t > 0.3:
        break

print("\n".join(rows))
print("--- 拿到金币 %d 枚 ---" % p.coins)
close(p)
