# -*- coding: utf-8 -*-
"""真机抓一张「站在任务栏上打史莱姆」的图。

要验的是：怪从人脚下那条线（任务栏顶边）刷出来，而不是屏幕最底下。
顺便打印 ground / stand_feet / 怪脚线，数字对不上就不用看图了。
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
pump(p, 0.5)

tb = ctypes.windll.user32.FindWindowW("Shell_TrayWnd", None)
got = p._perchable(tb) if tb else None
if not got:
    print("没找到任务栏，跳过")
    close(p)
    sys.exit(0)
_hwnd, (l, t, r, b) = got
w, h = p._win_size()
p.perch = {"hwnd": tb, "rect": (l, t, r, b), "until": time.time() + 60}
p.x = float(min(r - w - 40, 620))
p.y = float(t - h)
p._place()
pump(p, 0.6)

p.battle.start()
t0 = time.perf_counter()
while time.perf_counter() - t0 < 1.2:
    p.root.update()
    time.sleep(0.004)

mob = p.battle.mob
print("任务栏 rect=%s" % ((l, t, r, b),))
print("工作区地面 ground=%.0f   stand_feet=%.0f" % (p.ground, p.stand_feet()))
if mob is not None:
    print("怪：x=%.0f ground=%.0f  差 %+.0f px" % (mob.x, mob.ground, mob.ground - p.stand_feet()))

box = (0, max(0, t - 260), min(1920, int(p.x) + 700), min(b + 20, t + 80))
shot = ImageGrab.grab(bbox=box).convert("RGB")
dst = os.path.join(OUT, "platform_battle.png")
shot.save(dst)
print("->", dst)
close(p)
