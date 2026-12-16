# -*- coding: utf-8 -*-
"""持弓几何：弓画在哪儿、箭从哪儿出、弓会不会压到脸。

这一组专治「看着别扭但数值都对」的问题：
  · 箭口和弓心错位（hand_pos 乘错高度，箭比弓高出 20px，像从脸上射出去）
  · 弓挂太高，弓弧切过脸颊
做法是把「实际画上弓的那块像素」和「脸的那块像素」都量出来比，不靠肉眼。
"""
import sys

from harness import ROOT, check, check_true, close, finish, info, pet, pump  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import art as pet_art  # noqa: E402
from PIL import ImageChops  # noqa: E402

FRAME = pet_art.ATTACK_FRAME


def skin(p):
    r, g, b = p[0], p[1], p[2]
    return p[3] > 200 and r > 190 and 90 < g < 170 and 50 < b < 120


def face_bbox(img):
    """最大的一块肤色 = 脸（帧 0 的头就那一块是肤色）。"""
    px = img.convert("RGBA").load()
    w, h = img.size
    seen = set()
    best = None
    for y in range(h):
        for x in range(w):
            if (x, y) in seen or not skin(px[x, y]):
                continue
            stack = [(x, y)]
            seen.add((x, y))
            pts = []
            while stack:
                cx, cy = stack.pop()
                pts.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen and skin(px[nx, ny]):
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            if best is None or len(pts) > len(best):
                best = pts
    xs = [p[0] for p in best]
    ys = [p[1] for p in best]
    return min(xs), min(ys), max(xs), max(ys)


def bow_bbox(size, flip):
    """实际被弓覆盖的像素：把「画弓」和「不画弓」两张图做差。"""
    a = pet_art.render("ash", FRAME, size=size, bow=True, flip=flip)
    b = pet_art.render("ash", FRAME, size=size, bow=False, flip=flip)
    return ImageChops.difference(a.convert("RGBA"), b.convert("RGBA")).getbbox()


def overlap(a, b):
    """两个 bbox 的交集面积。"""
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(b[2], b[3])
    if x1 <= x0 or y1 <= y0:
        return 0
    return (x1 - x0) * (y1 - y0)


def main():
    p = pet()
    p.x = 500.0
    p.set_mode("attack")
    pump(p, 0.25)

    w, h = p._win_size()
    size = w
    top = h - w                     # 立绘顶边在窗口内的 y
    info("窗口/立绘", "%dx%d，立绘 %d 方形，顶边偏移 %d" % (w, h, size, top))

    face = face_bbox(pet_art.render("ash", 0, size=size))
    info("脸 bbox", "%s" % (face,))

    for d in (1, -1):
        p.dir = d
        flip = d > 0
        bb = bow_bbox(size, flip)
        check_true("dir=%+d 弓被画出来了" % d, bb is not None)
        hx, hy = p.hand_pos()
        cx, cy = cx0 = (hx - p.x, hy - p.y - top)
        info("dir=%+d 弓 bbox" % d, "%s 手心算到 (%.1f, %.1f)" % (bb, cx, cy))
        check("dir=%+d 箭口=弓心 y" % d, (bb[1] + bb[3]) / 2, cy, 2.0, "px")
        # 弓的一部分可能压在完整的头和前臂后面（差值 bbox 只剩露出的弧），
        # 所以 x 不拿可见 bbox 中心硬比；检查锚点落在可见弓弧范围内，
        # 且左右必须在正确一侧（朝右弓心在右半，朝左在左半）。
        check_true("dir=%+d 弓心落在弓的可见范围内" % d,
                   bb[0] <= cx <= bb[2] + 4, "bbox=%s cx=%.1f" % (bb, cx))
        check_true("dir=%+d 弓心在朝向一侧" % d,
                   (cx > size / 2) if d > 0 else (cx < size / 2),
                   "cx=%.1f size=%d" % (cx, size))

        # 弓的面积里有多少压在脸上：超过 6 平方像素就是明显挡脸
        ov = overlap(bb, face)
        check_true("dir=%+d 弓不压脸" % d, ov <= 6, "重叠 %d px²" % ov)
        # 也不能被画布裁掉
        check_true("dir=%+d 弓在画布内" % d,
                   bb[0] >= 0 and bb[1] >= 0 and bb[2] <= size and bb[3] <= size, "%s" % (bb,))

    close(p)


main()
sys.exit(finish())
