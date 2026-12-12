# -*- coding: utf-8 -*-
"""真机抓「打赢庆祝」这套新动作：三帧竖着拼，确认全程闭嘴。

以前庆祝借的是摸头那套（14..19），最后一帧停在 19 —— 精灵表里唯一一张张嘴的，
看着就是「嘴里在嚼、手上却没东西」。
"""
import os
import sys
import time

sys.path.insert(0, "tests")

from PIL import Image, ImageGrab  # noqa: E402

from harness import ROOT, close, pet, pump  # noqa: E402

OUT = os.path.join(ROOT, "docs", "tools")
os.makedirs(OUT, exist_ok=True)

p = pet(hidden=False)
p.x = 600.0
p.y = 400.0
pump(p, 0.4)

p.set_mode("cheer", 0.75)
shots = []
t0 = time.perf_counter()
marks = (0.06, 0.20, 0.34)
i = 0
while time.perf_counter() - t0 < 0.6 and i < len(marks):
    p.root.update()
    if time.perf_counter() - t0 >= marks[i]:
        x, y = p.root.winfo_rootx(), p.root.winfo_rooty()
        w, h = p._win_size()
        shots.append(ImageGrab.grab(bbox=(x - 10, y - 10, x + w + 10, y + h + 10)).convert("RGB"))
        i += 1
    time.sleep(0.004)

print("抓到 %d 帧" % len(shots))
if shots:
    cw = max(s.width for s in shots)
    ch = sum(s.height for s in shots)
    canvas = Image.new("RGB", (cw, ch), (30, 30, 34))
    yy = 0
    for s in shots:
        canvas.paste(s, (0, yy))
        yy += s.height
    dst = os.path.join(OUT, "cheer_frames.png")
    canvas.save(dst)
    print("->", dst)
close(p)
