# -*- coding: utf-8 -*-
"""只录「捡完一件之后的那几秒」，看有没有多余动作。

不打架：直接在脚边放一枚硬币，等它捡完，然后把之后 6 秒的
每一个动作切换（含当前显示帧）打出来。
"""
import sys
import time

sys.path.insert(0, "tests")

from harness import ROOT, close, finish, pet, pump  # noqa: E402

p = pet(hidden=False)
p.x = 700.0
pump(p, 0.4)

p.next_wander = time.time() + 1e9      # 别自己乱逛，只留拾取这一条线
p.next_loot_at = time.time()
w, _h = p._win_size()
cx = p.x + w / 2
if "battle" in sys.argv:
    p.battle.start()                   # 真打一场：怪、掉钱、捡、之后那几秒
    dot = None
else:
    dot = p.drop_loot(cx + 8 * p.ui, p.ground, "coin")

rec = []
t0 = time.perf_counter()
last_key = None
done_at = None

while time.perf_counter() - t0 < 20.0:
    p.root.update()
    t = time.perf_counter()
    key = (p.mode, str(p._frame_for(t)))
    if key != last_key:
        rec.append((t - t0, p.mode, p._frame_for(t), len(p.loot)))
        last_key = key
    if dot is not None and dot not in p.loot and done_at is None:
        done_at = t
    if dot is None and done_at is None and not p.loot and not p._flying \
            and not p.battle.active and t - t0 > 4.0:
        done_at = t                    # 战斗版：空手空场那一刻算「捡完」
    if done_at and t - done_at > 5.0:
        break
    time.sleep(0.004)

print("捡完用了 %.2fs，之后录了 %.1fs，共 %d 次切换"
      % ((done_at - t0) if done_at else -1, (t - done_at) if done_at else -1, len(rec)))
for dt, m, f, n in rec:
    mark = "  <-- 捡完" if done_at and abs(dt - (done_at - t0)) < 0.05 else ""
    print("%6.2fs  %-9s frame=%-3s loot=%d%s" % (dt, m, f, n, mark))
close(p)
sys.exit(finish())
