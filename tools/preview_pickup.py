# -*- coding: utf-8 -*-
"""把 pickup 动作的 5 帧和每一帧的手心锚点画在一起。

目的是肉眼检查「东西跟着手走」会不会乱跳：如果 5 个红点位置差很多，
东西吸到手里之后就会一格一格地瞬移。产物在 docs/tools/，已 ignore。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PIL import Image, ImageDraw  # noqa: E402

from deskpet import app as petapp  # noqa: E402
from deskpet import art as pet_art  # noqa: E402
from harness import close, pet  # noqa: E402

OUT = os.path.join(ROOT, "docs", "tools")
os.makedirs(OUT, exist_ok=True)

dot = 16           # 假装手里拿着的东西边长
p = pet()
w, h = p._win_size()
size = int(petapp.PET_BASE * p.zoom)

rows = []
for i, f in enumerate(petapp.PICKUP_CLIP):
    img = p._to_photo(pet_art.render(form=p.form, frame_index=f, size=size,
                                     flip=False)).convert("RGBA")
    hx, hy = p._hand_at(f, dot, dot)
    d = ImageDraw.Draw(img)
    d.rectangle([hx - dot / 2, hy - dot / 2, hx + dot / 2, hy + dot / 2],
                outline=(255, 40, 40, 255), width=2)
    d.text((2, 2), "f%d%s" % (f, " <-grab" if i == petapp.PICKUP_GRAB else ""),
           fill=(255, 255, 0, 255))
    rows.append(img)
    print("帧 %-3d 手位 (%6.1f, %6.1f)" % (f, hx, hy))

# 并排拼成一条
gap = 6
canvas = Image.new("RGBA", (w * len(rows) + gap * (len(rows) - 1), h), (24, 24, 28, 255))
for i, img in enumerate(rows):
    canvas.alpha_composite(img, (i * (w + gap), 0))
dst = os.path.join(OUT, "pickup_frames.png")
canvas.save(dst)
print("->", dst)
close(p)
