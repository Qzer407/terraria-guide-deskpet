# -*- coding: utf-8 -*-
"""真机抓帧看拾取：手里到底有没有东西。

不是离屏渲染，是把窗口真的显示出来，用 ImageGrab 按时间点截屏，
拼成一条 —— 能看出「手抬起来的那几帧，东西在不在手上」。
产物在 docs/tools/，已 ignore。
"""
import os
import sys
import time

sys.path.insert(0, "tests")

from PIL import Image, ImageGrab  # noqa: E402

from harness import ROOT, close, pet, pump  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import app as petapp  # noqa: E402

OUT = os.path.join(ROOT, "docs", "tools")
os.makedirs(OUT, exist_ok=True)

p = pet(hidden=False)
p.x = 500.0
p.y = 520.0
pump(p, 0.6)

w, h = p._win_size()
cx = p.x + w / 2
dot = p.drop_loot(cx + 4, p.y + h - 18, "coin")   # 掉在窗口底边，近距离

# 抓这几个时刻（从掉落算起）：吸到手边 / 刚要抬手 / 抬手 / 到手 / 定格
marks = [0.10, 0.26, 0.34, 0.42, 0.52]
shots = []
t0 = time.perf_counter()
while len(shots) < len(marks) and time.perf_counter() - t0 < 2.0:
    p.root.update()
    time.sleep(0.004)
    t = time.perf_counter() - t0
    if t >= marks[len(shots)]:
        # 往窗口下面多抓一截，能看到东西从地上吸上来的轨迹
        box = (int(p.x) - 6, int(p.y) - 6,
               int(p.x) + w + 6, int(p.y) + h + 150)
        shots.append((t, ImageGrab.grab(bbox=box)))
        print("抓 t=%.3f  mode=%s  在loot=%s  dot=(%.0f,%.0f) 窗口=(%.0f,%.0f,%.0f,%.0f) 尺寸=%d"
              % (t, p.mode, dot in p.loot, dot.x, dot.y, box[0], box[1], box[2], box[3], dot.size))

gap = 4
sw = max(s.width for _t, s in shots)
sh = max(s.height for _t, s in shots)
canvas = Image.new("RGB", (sw * len(shots) + gap * (len(shots) - 1), sh), (20, 20, 24))
for i, (_t, s) in enumerate(shots):
    canvas.paste(s.convert("RGB"), (i * (sw + gap), 0))
dst = os.path.join(OUT, "pickup_live.png")
canvas = canvas.resize((canvas.width * 3, canvas.height * 3), Image.NEAREST)
canvas.save(dst)
print("->", dst, "| 帧:", [round(t, 3) for t, _s in shots])
print("mode 结束 %s，还剩 %d 件在地上" % (p.mode, len(p.loot)))
close(p)
