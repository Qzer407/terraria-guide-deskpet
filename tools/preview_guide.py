# -*- coding: utf-8 -*-
"""原版帧动作/尺寸对照图。"""
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from deskpet import art as pet_art  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BG = (32, 33, 38, 255)

rows = [
    ("站立", [dict(frame_index=0), dict(frame_index=1)]),
    ("走路", [dict(frame_index=i) for i in range(2, 6)]),
    ("走路", [dict(frame_index=i) for i in range(6, 14)]),
    ("向右", [dict(frame_index=i, flip=True) for i in range(2, 6)]),
    ("挥手", [dict(frame_index=i) for i in range(14, 20)]),
    ("伸手", [dict(frame_index=i) for i in range(20, 26)]),
    ("缩起来", [dict(frame_index=0, curl=1.0, squash=0.9)]),
    ("打滚", [dict(frame_index=0, roll=360 * i / 6) for i in range(6)]),
]

CELL_W, CELL_H = 110, 150
cols = max(len(p) for _, p in rows)
sheet = Image.new("RGBA", (cols * CELL_W + 80, len(rows) * CELL_H + 16), BG)
d = ImageDraw.Draw(sheet)

for r, (name, poses) in enumerate(rows):
    y0 = 8 + r * CELL_H
    d.text((6, y0 + CELL_H // 2), name, fill=(225, 225, 225, 255))
    for c, pose in enumerate(poses):
        img = pet_art.render(size=CELL_H - 20, **pose)
        x = 80 + c * CELL_W + (CELL_W - img.width) // 2
        sheet.alpha_composite(img, (x, y0))

OUT = os.path.join(ROOT, "docs", "tools")
os.makedirs(OUT, exist_ok=True)
sheet.convert("RGB").save(os.path.join(OUT, "guide_actions.png"))

sizes = [("芝麻", 62), ("袖珍", 100), ("迷你", 134), ("小", 172), ("中", 240)]
sc = Image.new("RGBA", (sum(s + 40 for _, s in sizes), 300), BG)
x = 20
for nm, s in sizes:
    img = pet_art.render(size=s, frame_index=0)
    sc.alpha_composite(img, (x, 290 - img.height))
    x += s + 40
sc.convert("RGB").save(os.path.join(OUT, "guide_sizes.png"))
print("ok")
