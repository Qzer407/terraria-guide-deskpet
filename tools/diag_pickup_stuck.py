# -*- coding: utf-8 -*-
"""拾取卡住时到底卡在哪：每 0.5 秒打一行现场。"""
import sys
import time

sys.path.insert(0, "tests")

from harness import ROOT, close, finish, pet, pump  # noqa: E402

p = pet()
p.x = 700.0
pump(p, 0.3)

b = p.battle
b.start()

t0 = time.perf_counter()
next_print = 0.0
while time.perf_counter() - t0 < 26.0:
    p.root.update()
    t = time.perf_counter()
    if t - t0 > next_print:
        next_print = t - t0 + 0.5
        cx = p.x + p._win_size()[0] / 2
        dots = ["(%.0f,%.0f,y=%.0f,本轮%.0f)" % (d.x + d.size / 2, d.base_y + d.size,
                                                abs((d.base_y + d.size) - p.stand_feet()),
                                                abs(d.x + d.size / 2 - cx))
                for d in p.loot]
        print("%5.1fs mode=%-8s loot=%d flying=%d battle=%s perch=%s follow=%s "
              "take=%s fighting=%s nla=%.1f  %s"
              % (t - t0, p.mode, len(p.loot), len(p._flying), b.active, p.perch is not None,
                 p.follow, p.takeover, (b.active or p.event.active),
                 p.next_loot_at - time.time(), " ".join(dots)))
    time.sleep(0.004)
close(p)
sys.exit(finish())
