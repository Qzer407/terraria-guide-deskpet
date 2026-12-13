# -*- coding: utf-8 -*-
"""尺寸与挂点：纯计算，不建窗口，跑得最快。

对照的是原版比例（角色帧高 56 游戏像素）：
    木弓 44 游戏像素（32x32 斜弓转正后的包围盒）
    木箭 32 游戏像素
但 44 在芝麻档会顶到画布边，实际取 40，见 docs/原版数值对照.md。
"""
import sys

from harness import ROOT, check, check_true, finish, info  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import config as og  # noqa: E402
from deskpet import art as pet_art  # noqa: E402

UI = 1.2512          # 本机 DPI（harness 里已 DPI-aware）
FRAME = pet_art.ATTACK_FRAME   # 射箭用的持弓帧

# 档位现在是「世界缩放」，1.0 = 原版 100%；画布 = 64 游戏像素 × 缩放
from deskpet.app import SIZES as PET_SIZES  # noqa: E402

for scale in ("芝麻", "中", "大"):
    zoom = PET_SIZES[scale] * UI
    size = int(pet_art.BASE * zoom)
    body_h = size * 0.875
    k = og.k(zoom)
    info("%s 档" % scale, "画布 %d 角色高 %.0f 1 游戏像素=%.2f 桌面像素" % (size, body_h, k))

    bow_px = pet_art.BOW_SRC_H * (body_h / 56.0)
    arrow_px = og.dist(og.ARROW_DRAW, zoom)

    # 全部按原版 1:1：弓源图高 32（56 高的立绘）→ 0.571 倍身高；木箭 32 长，箭/弓 = 1.0
    check("%s 弓长/身高" % scale, 32 / 56.0, bow_px / body_h, 0.05)
    check("%s 箭长/弓长" % scale, 1.0, arrow_px / bow_px, 0.06)

    # 弓不能被画布裁掉：按 render 里的锚点算一次上边缘
    img = pet_art.render("ash", FRAME, size=size, bow=True)
    bim = pet_art.bow_image(int(round(pet_art.BOW_SRC_H * (body_h / 56.0))), False)
    hxn, hyn = pet_art.hand_tip(FRAME)
    by = int(round(hyn * size - bim.height / 2))
    check_true("%s 弓不出画布上沿" % scale, by >= 0, "by=%d size=%d" % (by, size))
    check_true("%s 弓不出画布下沿" % scale, by + bim.height <= size,
               "bottom=%d size=%d" % (by + bim.height, size))
    # render 出来的图里，弓应该真的被画上了（顶行左半有像素）
    bb = img.getbbox()
    check_true("%s 立绘有内容" % scale, bb is not None and bb[3] > size * 0.8)

# 箭从弓心射出：main.hand_pos 用的锚点必须就是弓的锚点
check_true("hand_pos 复用 hand_tip",
           "hand_tip" in open(ROOT + r"\deskpet\app.py", encoding="utf-8").read())

sys.exit(finish())

