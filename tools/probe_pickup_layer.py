# -*- coding: utf-8 -*-
"""真机抓一张「原版 GrabItems 拾取瞬间」的图。

原版拾取不经手：掉落物与玩家 hitbox 相交即结算消失（无独立手部画布图层）。
本脚本在桌宠旁掉一枚硬币，等它被 GrabItems 收走，抓一张主窗口周围截图。
"""
import os
import sys
import time

sys.path.insert(0, "tests")

from PIL import ImageGrab  # noqa: E402

from harness import ROOT, close, pet, pump  # noqa: E402

OUT = os.path.join(ROOT, "docs", "tools")
os.makedirs(OUT, exist_ok=True)

p = pet(hidden=False)
p.x = 600.0
p.y = 400.0
pump(p, 0.4)
w, h = p._win_size()

p.next_loot_at = time.perf_counter() + 1e9          # 别自己乱走
cx = p.x + w / 2
dot = p.drop_loot(cx + 10 * p.ui, p.ground, "coin")

shot = None
t0 = time.perf_counter()
while time.perf_counter() - t0 < 6.0:
    p.root.update()
    time.sleep(0.004)
    if dot not in p.loot:
        p.root.attributes("-topmost", True)
        p.root.lift()
        time.sleep(0.06)
        p.root.update()
        box = (int(p.root.winfo_rootx()) - 40, int(p.root.winfo_rooty()) - 30,
               int(p.root.winfo_rootx()) + w + 40,
               int(p.root.winfo_rooty()) + h + 30)
        shot = ImageGrab.grab(bbox=box).convert("RGB")
        break

print("捡到没有：", dot not in p.loot, " mode=", p.mode)
if shot is not None:
    dst = os.path.join(OUT, "pickup_layer.png")
    shot.save(dst)
    print("->", dst)
else:
    print("没抓到拾取瞬间")
close(p)