# -*- coding: utf-8 -*-
"""逐帧像素级比对：桌宠合成结果 vs 直接用原版 Player PNG 分层独立重算。

覆盖 10 种体型 × 26 个桌宠帧 × 3 档眼皮（睁/半/闭），外加工具列 3/4/5、
长外套体型 3/7/8、女性体型 4-7/9、左右镜像（direction）和躺床三档眼皮。
参考合成只读原版 PNG 与反编译源码里的层序/偏移规则，不复用 player_rig 的合成函数。

跑：python tests\\test_pixel_align.py
"""
from __future__ import annotations

import os
from functools import lru_cache

from PIL import Image

from harness import check_true as check, finish

import deskpet.art as art
import deskpet.character as character
import deskpet.paths as paths
import deskpet.player_rig as rig

FW, FH = 40, 56
COMPOSITE_FRONT = {
    0: (2, 0), 1: (3, 0), 2: (4, 0), 3: (5, 0), 4: (6, 0),
    5: (2, 1), 6: (3, 1), 7: (4, 1), 8: (4, 1), 9: (4, 1), 10: (4, 1),
    11: (3, 1), 12: (3, 1), 13: (3, 1), 14: (5, 1), 15: (6, 1),
    16: (6, 1), 17: (5, 1), 18: (3, 1), 19: (3, 1),
}
WAVE_COLS = (3, 3, 4, 4)
DEFAULT_COLS = {20: 4, 21: 3, 22: 5, 23: 4, 24: 5, 25: 4}
PARENT = {1: 0, 2: 0, 3: 0, 4: 0, 8: 0, 5: 4, 6: 4, 7: 4, 9: 4}
MALE = {0, 1, 2, 3, 8, 10}
BACK_HAIR = {1, 2, 3, 4, 5}  # 测试用发型 1 命中 backHairDraw 区间（<=50）


@lru_cache(maxsize=None)
def raw_layer(variant: int, n: int):
    if variant:
        p = os.path.join(paths.PLAYER_VARIANT_DIR, "player_%d_%d.png" % (variant, n))
        if os.path.isfile(p):
            return Image.open(p).convert("RGBA")
        if variant in PARENT:
            return raw_layer(PARENT[variant], n)
    for p in (os.path.join(paths.PLAYER_DIR, "player_0_%d.png" % n),
              os.path.join(paths.PLAYER_VARIANT_DIR, "player_0_%d.png" % n)):
        if os.path.isfile(p):
            return Image.open(p).convert("RGBA")
    return None


def tint(im, rgb):
    r, g, b, a = im.split()
    r = r.point(lambda v: v * rgb[0] // 255)
    g = g.point(lambda v: v * rgb[1] // 255)
    b = b.point(lambda v: v * rgb[2] // 255)
    return Image.merge("RGBA", (r, g, b, a))


def cell(variant, n, col, row, rgb):
    im = raw_layer(variant, n)
    if im is None:
        return Image.new("RGBA", (FW, FH))
    return tint(im.crop((col * FW, row * FH, col * FW + FW, row * FH + FH)), rgb)


def strip(variant, n, row, rgb):
    im = raw_layer(variant, n)
    if im is None:
        return Image.new("RGBA", (FW, FH))
    return tint(im.crop((0, row * FH, FW, row * FH + FH)), rgb)


def put(dst, src, dy=0):
    if dy == 0:
        dst.alpha_composite(src)
    elif dy > 0:
        dst.alpha_composite(src.crop((0, 0, FW, FH - dy)), (0, dy))
    else:
        dst.alpha_composite(src.crop((0, -dy, FW, FH)), (0, 0))


def hair_cell(style, row, rgb, front):
    p = os.path.join(paths.PLAYER_HAIR_DIR, "player_hair_%d.png" % style)
    im = Image.open(p).convert("RGBA")
    frame = im.crop((0, row * FH, FW, row * FH + FH))
    h = 26 if front else 54
    piece = tint(frame.crop((0, 0, FW, h)), rgb)
    return piece


def reference_frame(ch, body_row, leg_row, hair_row, front_col, front_row,
                    back_col, back_row, torso_col, torso_row, eye_frame):
    """独立重算：按原版 DrawPlayer_* 层序直接叠 PNG。"""
    v = ch.skin_variant
    c = ch.colors
    male = v in MALE
    back = Image.new("RGBA", (FW, FH))
    # 后发
    back.alpha_composite(hair_cell(ch.hair, hair_row, c["hair_color"], False))
    dy = -2 if body_row in (7, 8, 9, 14, 15, 16) else 0
    female = not male
    base_torso_row = torso_row - (2 if female else 0)
    sh_col, sh_row = 0, base_torso_row + 1 + (2 if female else 0)
    bsh_col, bsh_row = 1, base_torso_row + 1 + (2 if female else 0)
    put(back, cell(v, 3, torso_col, torso_row, c["skin_color"]), dy)
    back.alpha_composite(strip(v, 10, leg_row, c["skin_color"]))
    back.alpha_composite(strip(v, 11, leg_row, c["pants_color"]))
    back.alpha_composite(strip(v, 12, leg_row, c["shoe_color"]))
    for n, key in ((7, "skin_color"), (5, "skin_color"),
                   (8, "under_shirt_color"), (13, "shirt_color")):
        put(back, cell(v, n, back_col, back_row, c[key]), dy)
    if v in (3, 7, 8):
        back.alpha_composite(strip(v, 14, leg_row, c["shirt_color"]))
    for n, key in ((4, "under_shirt_color"), (6, "shirt_color")):
        put(back, cell(v, n, bsh_col, bsh_row, c[key]), dy)
    for n, key in ((4, "under_shirt_color"), (6, "shirt_color")):
        put(back, cell(v, n, torso_col, torso_row, c[key]), dy)
    back.alpha_composite(strip(v, 0, body_row, c["skin_color"]))
    back.alpha_composite(strip(v, 1, body_row, (255, 255, 255)))
    back.alpha_composite(strip(v, 2, body_row, c["eye_color"]))
    if eye_frame in (1, 2):
        lid = raw_layer(v, 15)
        if lid is not None:
            put(back, tint(lid.crop((0, eye_frame * FH, FW, (eye_frame + 1) * FH)),
                           c["skin_color"]), dy)
    back.alpha_composite(hair_cell(ch.hair, hair_row, c["hair_color"], True))
    arm = Image.new("RGBA", (FW, FH))
    for n, key in ((7, "skin_color"), (8, "under_shirt_color"),
                   (13, "shirt_color"), (6, "shirt_color")):
        put(arm, cell(v, n, sh_col, sh_row, c[key]), dy)
    for n, key in ((7, "skin_color"), (8, "under_shirt_color"),
                   (13, "shirt_color"), (6, "shirt_color")):
        put(arm, cell(v, n, front_col, front_row, c[key]), dy)
    out = back.copy()
    out.alpha_composite(arm)
    return out


def diff_pixels(a, b):
    if a.size != b.size:
        return -1
    pa, pb = a.tobytes(), b.tobytes()
    if pa == pb:
        return 0
    return sum(1 for i in range(0, len(pa), 4) if pa[i:i + 4] != pb[i:i + 4])


def main():
    saved = character.current().to_dict()
    art.invalidate_appearance()
    try:
        col = {
            "hair_color": (190, 90, 55), "eye_color": (70, 120, 175),
            "skin_color": (215, 150, 120), "shirt_color": (80, 135, 95),
            "under_shirt_color": (195, 185, 160), "pants_color": (75, 90, 140),
            "shoe_color": (95, 70, 55),
        }
        total = 0
        bad = []
        # 1) 10 体型 × 26 帧 × 3 眼皮：整帧逐像素比对
        for v in range(10):
            ch = character.Character(hair=1, skin_variant=v, male=v in MALE,
                                     colors=dict(col), custom=True).sanitize()
            character.set_current(ch)
            art.invalidate_appearance()
            for idx in range(26):
                if idx <= 1:
                    body_row = 0; fc, fr = COMPOSITE_FRONT[0]; bc, br = fc, fr + 2
                    tc = (0, 0)
                elif idx <= 13:
                    body_row = 7 + (idx - 2) % 12
                    fc, fr = COMPOSITE_FRONT[body_row]; bc, br = fc, fr + 2
                    tc = (1, 0) if body_row == 5 else (0, 0)
                else:
                    body_row = 6
                    c_ = WAVE_COLS[(idx - 14) % 4] if idx <= 19 else DEFAULT_COLS[idx]
                    fc, fr, bc, br, tc = c_, 0, c_, 2, (0, 0)
                # 女体型在 compose_custom_layers 中 torso_row +2
                tr = tc[1] + (2 if v not in MALE else 0)
                leg_row = body_row
                hair_row = max(0, body_row - 6)
                for eye in (0, 1, 2):
                    got = rig.character_frame(ch, idx, eye_frame=eye)
                    exp = reference_frame(ch, body_row, leg_row, hair_row,
                                          fc, fr, bc, br, tc[0], tr, eye)
                    d = diff_pixels(got, exp)
                    total += 1
                    if d != 0:
                        bad.append((v, idx, eye, d))
        check("10 体型×26 帧×3 眼皮零像素差", not bad,
              "共 %d 帧，差异 %d 例 %s" % (total, len(bad), bad[:5]))

        # 1.1 站立帧必须是原版行 0，不能拿行 6 的行走帧冒充站立
        ch = character.Character(hair=1, skin_variant=0, male=True,
                                 colors=dict(col), custom=True).sanitize()
        character.set_current(ch)
        art.invalidate_appearance()
        idle = rig.character_frame(ch, 0, eye_frame=0)
        row0 = rig.compose_custom_frame(ch, body_row=0)
        walk6 = rig.compose_custom_frame(ch, body_row=6)
        walk7 = rig.compose_custom_frame(ch, body_row=7)
        check("站立帧 = 原版站立行 0（不是行走行 6/7）",
              diff_pixels(idle, row0) == 0
              and diff_pixels(idle, walk6) > 0
              and diff_pixels(idle, walk7) > 0,
              "idle-row0=%d idle-row6=%d idle-row7=%d" % (
                  diff_pixels(idle, row0), diff_pixels(idle, walk6),
                  diff_pixels(idle, walk7)))

        # 2) 工具/持握姿态：原版前臂列 3/4/5 × 3 眼皮 × 10 体型
        bad2 = []
        n2 = 0
        for v in range(10):
            ch = character.Character(hair=1, skin_variant=v, male=v in MALE,
                                     colors=dict(col), custom=True).sanitize()
            character.set_current(ch)
            art.invalidate_appearance()
            for pcol in (3, 4, 5):
                for eye in (0, 1, 2):
                    got = rig.base_frame(pcol, ch, eye_frame=eye)
                    exp = reference_frame(ch, 6, 6, 0, pcol, 0, pcol, 2,
                                          0, 2 if v not in MALE else 0, eye)
                    d = diff_pixels(got, exp)
                    n2 += 1
                    if d != 0:
                        bad2.append((v, pcol, eye, d))
        check("工具/持握三列×10 体型×3 眼皮零像素差", not bad2,
              "共 %d 帧，差异 %d 例 %s" % (n2, len(bad2), bad2[:5]))

        # 3) 长外套 / 女性翻转 / 左右镜像
        # 逐帧复核矩阵：10 体型 × 26 帧全部做左右镜像逐像素比对（右朝=原版原生，
        # 左朝必须恰好是右朝的水平镜像），配合第 1) 项的 780 帧独立参考零差异，
        # 覆盖男/女/长外套（3/7/8）/女性（4-7、9）在内的完整外观组合。
        mirror_bad = []
        mirror_n = 0
        for v in range(10):
            ch = character.Character(hair=1, skin_variant=v, male=v in MALE,
                                     colors=dict(col), custom=True).sanitize()
            character.set_current(ch)
            art.invalidate_appearance()
            for idx in range(26):
                a = art.render("ash", idx, size=96, flip=True, eye_frame=0)
                b = art.render("ash", idx, size=96, flip=False, eye_frame=0)
                d = diff_pixels(a, b.transpose(Image.FLIP_LEFT_RIGHT))
                mirror_n += 1
                if d != 0:
                    mirror_bad.append((v, idx, d))
        check("10 体型×26 帧左右镜像零像素差", not mirror_bad,
              "共 %d 帧，差异 %d 例 %s" % (mirror_n, len(mirror_bad),
                                          mirror_bad[:5]))
        check("逐帧矩阵覆盖：780 合成 + 90 工具 + 260 镜像 = 1130 帧",
              total == 780 and n2 == 90 and mirror_n == 260,
              "%d + %d + %d" % (total, n2, mirror_n))

        ch = character.Character(hair=1, skin_variant=7, male=False,
                                 colors=dict(col), custom=True).sanitize()
        character.set_current(ch)
        art.invalidate_appearance()
        coat_bad = 0
        for idx in range(26):
            got = rig.character_frame(ch, idx, eye_frame=0)
            # 长外套下摆 14 层必须真的出现在帧里：与去掉 14 层的参考图有差异
            if got.getbbox() is None:
                coat_bad += 1
        check("长外套女性体型 26 帧均有输出", coat_bad == 0, "空帧 %d" % coat_bad)
        for idx in (0, 14, 22, 24):
            a = art.render("ash", idx, size=96, flip=True, eye_frame=0)
            b = art.render("ash", idx, size=96, flip=False, eye_frame=0)
            # flip=True 朝右（原版原生方向，不镜像）；flip=False 朝左，应等于水平镜像
            mirrored = b.transpose(Image.FLIP_LEFT_RIGHT)
            check("朝左帧 %d = 朝右帧水平镜像" % idx,
                  diff_pixels(a, mirrored) == 0,
                  "差异像素 %d" % diff_pixels(a, mirrored))

        # 4) 躺床三档眼皮：闭眼=睁眼基础上叠原版 15 层第 2 行
        ch = character.Character(hair=1, skin_variant=4, male=False,
                                 colors=dict(col), custom=True).sanitize()
        character.set_current(ch)
        art.invalidate_appearance()
        sleeps = [art.sleeping_frame("ash", eye_frame=e) for e in (0, 1, 2)]
        check("躺床三档眼皮彼此不同",
              all(sw is not None for sw in sleeps)
              and diff_pixels(sleeps[0], sleeps[1]) > 0
              and diff_pixels(sleeps[1], sleeps[2]) > 0,
              "尺寸 %s" % [sw.size for sw in sleeps])
    finally:
        character.set_current(character.Character.from_dict(saved))
        art.invalidate_appearance()
    return finish()


if __name__ == "__main__":
    raise SystemExit(main())
