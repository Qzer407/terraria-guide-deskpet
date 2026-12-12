# -*- coding: utf-8 -*-
"""真机抓一张「硬币在手上、而且压在手上面」的图。

要验的：掉落物原来是独立 topmost 小窗口，用户点一下桌宠 / 拖一下它，
主窗口被激活就跑到小窗口上面，硬币立刻变成「压在手下」。
现在到手之后改画在主画布上，抓图时故意把主窗口 lift() 一次（模拟点击），
看硬币还在不在上面。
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
w, h = p._win_size()

p.next_loot_at = time.time() + 1e9          # 别自己乱走
cx = p.x + w / 2
dot = p.drop_loot(cx + 10 * p.ui, p.ground, "coin")

shot = None
t0 = time.perf_counter()
while time.perf_counter() - t0 < 6.0:
    p.root.update()
    time.sleep(0.004)
    if p._hand_item is not None:
        p.root.attributes("-topmost", True)
        p.root.lift()                       # 模拟用户点了桌宠：主窗口抢到最前
        time.sleep(0.06)
        p.root.update()
        print("窗口 rect", (p.root.winfo_rootx(), p.root.winfo_rooty(),
                            p.root.winfo_width(), p.root.winfo_height()),
              "state", p.root.state())
        order = list(p.canvas.find_all())
        hi = order.index(p._hand_item) if p._hand_item in order else -1
        si = order.index(p.sprite_item) if p.sprite_item in order else -1
        print("手里那件 z 序 hand@%d sprite@%d（越大越靠前）" % (hi, si))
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
    print("没抓到 stage2 那一帧")
close(p)
