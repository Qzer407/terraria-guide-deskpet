# -*- coding: utf-8 -*-
"""真机抓一张「站在任务栏上」的图：确认脚踩在任务栏顶边，不是浮在空中。"""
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

box = (int(p.x) - 40, int(p.y) - 20, int(p.x) + w + 40, min(b, int(p.y) + h + 40))
shot = ImageGrab.grab(bbox=box).convert("RGB")
dst = os.path.join(OUT, "perch_taskbar.png")
shot.resize((shot.width * 2, shot.height * 2), Image.NEAREST).save(dst)
print("任务栏 rect=%s  小人 y=%.0f 脚=%.0f  ->  %s"
      % ((l, t, r, b), p.y, p.y + h, dst))
close(p)
