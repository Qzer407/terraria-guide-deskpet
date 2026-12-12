# -*- coding: utf-8 -*-
"""真机抓一张「站在任务栏上把脚边的硬币捡起来」的图。

验的是第 6 条：站在平台上时同一层的掉落物也要自己去捡
（以前 `not self.perch` 把平台上的人整个排除在外，赢了钱就躺脚边没人要）。
"""
import ctypes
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

tb = ctypes.windll.user32.FindWindowW("Shell_TrayWnd", None)
got = p._perchable(tb) if tb else None
if not got:
    print("没找到任务栏，跳过")
    close(p)
    sys.exit(0)
_hwnd, (l, t, r, b) = got
w, h = p._win_size()
p.perch = {"hwnd": tb, "rect": (l, t, r, b), "until": time.time() + 120}
p.x = float(min(r - w - 40, 700))
p.y = float(t - h)
p._place()
pump(p, 0.5)

p.next_loot_at = time.time()
dot = p.drop_loot(p.x + w / 2 + 70 * p.ui, float(t), "coin")
t0 = time.perf_counter()
shots = []
while time.perf_counter() - t0 < 12.0:
    p.root.update()
    time.sleep(0.004)
    if p.mode == "pickup" and len(shots) < 2:
        time.sleep(0.12)
        box = (int(p.x) - 90, int(p.y) - 40, int(p.x) + w + 90, int(b))
        shots.append(ImageGrab.grab(bbox=box).convert("RGB"))
print("捡到没有：", dot not in p.loot, " coins=", p.coins, " feet=%.0f 任务栏顶边=%d"
      % (p.y + h, t))
if shots:
    dst = os.path.join(OUT, "platform_pickup.png")
    if len(shots) == 2:
        cw = max(s.width for s in shots)
        canvas = Image.new("RGB", (cw, sum(s.height for s in shots)), (30, 30, 30))
        yy = 0
        for s in shots:
            canvas.paste(s, (0, yy))
            yy += s.height
        canvas.save(dst)
    else:
        shots[0].save(dst)
    print("->", dst)
close(p)
