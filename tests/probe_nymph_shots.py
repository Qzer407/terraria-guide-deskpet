# -*- coding: utf-8 -*-
"""手动诊断（截图版）：把宁芙事件真机跑一遍，隔一段抓一张，拼成大图看动作。

    python tests\probe_nymph_shots.py

产物：docs/live-nymph-1.png / -2.png ...（每张 4 个时刻）。
这个也不进 run_all，它要开可见窗口跑将近 10 秒。
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import ROOT, pet, close  # noqa: E402

sys.path.insert(0, ROOT)

from PIL import Image, ImageGrab  # noqa: E402

SHOT_DIR = os.path.join(ROOT, "docs", "live")
W, H = 640, 300            # 每格抓多大
PER_SHEET = 6
GAP = 0.05                 # 采样间隔：要看清走路，得比动画一帧（1/15 秒）密一点
LIMIT = 36                 # 最多抓几张


def grab(cx, cy):
    l, t = int(cx - W / 2), int(cy - H + 60)
    im = ImageGrab.grab(bbox=(l, t, l + W, t + H), all_screens=True)
    return im.convert("RGB")


def main():
    os.makedirs(SHOT_DIR, exist_ok=True)
    p = pet(hidden=False, scale="小")
    ev = p.event
    if not ev.start():
        print("事件没起来")
        close(p)
        return
    ev.x = min(p.x + 620, ev.stage.vl + ev.stage.vw - 80)
    ev.dir = -1
    ev._set_state("wait")

    t0 = time.perf_counter()
    last = -1.0
    shots = []
    marks = []
    while time.perf_counter() - t0 < 9.0:
        p.root.update()
        time.sleep(0.004)
        age = time.perf_counter() - t0
        if age - last < GAP:
            continue
        last = age
        cx = ev.x if ev.mob is None else ev.mob.x
        # 以向导为基准，右半边留给走过来的女孩 / 宁芙
        cx = p.x + 180.0
        try:
            shots.append(grab(cx, ev.ground))
        except Exception as e:      # 抓屏失败就跳过这一帧
            print("抓屏失败", e)
            continue
        marks.append((age, ev.state))
        if not ev.active or len(shots) >= LIMIT:
            break

    close(p)

    # 每 4 张拼一排，存一张图
    for s in range(0, len(shots), PER_SHEET):
        group = shots[s:s + PER_SHEET]
        cols = len(group)
        board = Image.new("RGB", (W * cols + 6 * (cols - 1), H + 24), (30, 30, 34))
        for i, im in enumerate(group):
            board.paste(im, (i * (W + 6), 24))
        tag = ", ".join("%.2fs %s" % m for m in marks[s:s + PER_SHEET])
        out = os.path.join(SHOT_DIR, "nymph-%d.png" % (s // PER_SHEET + 1))
        board.save(out)
        print("%s   %s" % (os.path.basename(out), tag))

    print("\n共 %d 张，在 %s" % (len(shots), SHOT_DIR))


main()
