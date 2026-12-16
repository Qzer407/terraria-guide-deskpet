# -*- coding: utf-8 -*-
"""原版《泰拉瑞亚》玩家的分层身体（用于工具/攻击姿态）。

以前角色动作直接借向导 NPC 的 21–24 帧（抬手、指手），那不是玩家的挥臂。
这里改成按原版玩家贴图的分层与帧格合成：

    assets/characters/player/Player_0_*.png  原版玩家 0 号肤色的灰度遮罩
        Player_0_3   躯干皮肤          Player_0_4   内衬/背心
        Player_0_6   上衣              Player_0_7   手臂皮肤
        Player_0_8   袖子              Player_0_10  腿皮肤
        Player_0_11  裤子              Player_0_12  鞋

每个遮罩乘上当前皮肤配色（皮肤/上衣/裤子/鞋），再按原版
`PlayerDrawSet.CreateCompositeData` 的 9×4 帧格取格子：

    (col, row=0)  前臂：col 3 抬起 / col 4 中段 / col 5 落下（持握）
    (col, row=2)  后臂：与当前身体姿势同一列

原版玩家挥工具（useStyle==1）时 `bodyFrame.Y` 按 itemAnimation 分三段：
    >= 2/3 → 第 1 行 → 前臂 col3（举手过头）
    >= 1/3 → 第 2 行 → 前臂 col4（挥到身前）
    <  1/3 → 第 3 行 → 前臂 col5（收势向下）
持握（holdStyle==1 / 站定持弓）则固定第 3 行 → 前臂 col5。

头部直接沿用「向导皮肤」自己的头（从 guide_sheet 第 0 帧裁 y<20 的
头发+脸），身体和手臂是原版玩家分层：这样向导只是外观皮肤，动作
由玩家骨架驱动，走路/站立仍然无缝衔接。
"""
from __future__ import annotations

import os

from PIL import Image

import deskpet.paths as paths

FW, FH = 40, 56
HEAD_ROWS = 20          # 向导头（头发+脸）占用的行数；躯干/手臂从第 20 行往下

# 从向导立绘采样出的配色（RGB 乘数，原版遮罩是 0~255 灰度）
GUIDE_PALETTE = {
    "skin": (239, 132, 90),
    "shirt": (167, 166, 125),
    "under": (198, 196, 170),
    "pants": (127, 159, 213),
    "shoes": (78, 84, 92),
}

# 工具/持握姿态列（原版 9×4 帧格，见 PlayerDrawSet.CreateCompositeData）
POSE_UP = 3
POSE_MID = 4
POSE_DOWN = 5

# 21/22/23/24 四个采样帧对应的原版前臂列：
# t=0.875(>=2/3) 抬起、0.625 / 0.375(中段) 身前、0.125(<1/3) 收势向下
SWING_POSES = {21: POSE_UP, 22: POSE_MID, 23: POSE_MID, 24: POSE_DOWN}
# 没有动作旗标时（吃东西/捡东西/其它直接按帧号渲染）的默认列：
# 22 默认是站定持握（持弓/钓竿），挥工具时再由 art.action_pose 覆盖成 MIDS
DEFAULT_POSES = {21: POSE_UP, 22: POSE_DOWN, 23: POSE_MID, 24: POSE_DOWN}
HOLD_POSE = POSE_DOWN     # holdStyle==1：原版 bodyFrame 第 3 行 → 前臂 col5
BOW_POSE = POSE_DOWN      # 站定持弓：useStyle==5，默认 bodyFrame 第 3 行 → col5

_LAYERS: dict[int, Image.Image] | None = None


def _load_layers() -> dict[int, Image.Image]:
    global _LAYERS
    if _LAYERS is not None:
        return _LAYERS
    out: dict[int, Image.Image] = {}
    for n in (3, 4, 6, 7, 8, 10, 11, 12):
        p = os.path.join(paths.PLAYER_DIR, "player_0_%d.png" % n)
        if os.path.isfile(p):
            try:
                out[n] = Image.open(p).convert("RGBA")
            except Exception:
                pass
    _LAYERS = out
    return out


def available() -> bool:
    return len(_load_layers()) == 8


def _cell(layer: int, col: int, row: int) -> Image.Image:
    im = _load_layers()[layer]
    return im.crop((col * FW, row * FH, col * FW + FW, row * FH + FH))


def _tint(im: Image.Image, rgb: tuple[int, int, int]) -> Image.Image:
    r, g, b, a = im.split()
    r = r.point(lambda v: v * rgb[0] // 255)
    g = g.point(lambda v: v * rgb[1] // 255)
    b = b.point(lambda v: v * rgb[2] // 255)
    return Image.merge("RGBA", (r, g, b, a))


def _head() -> Image.Image | None:
    try:
        sheet = Image.open(paths.GUIDE_SHEET).convert("RGBA")
        return sheet.crop((0, 0, FW, HEAD_ROWS))
    except Exception:
        return None


def base_layers(pose_col: int) -> tuple[Image.Image, Image.Image] | None:
    """返回 (身体+头, 前臂) 两层 40x56。

    原版 `DrawPlayer_28_ArmOverItemComposite` 是「前臂压在道具上面」：
    工具/钓竿/弓要夹在身体与这条前臂之间，手才会握住柄而不是被柄盖住。
    """
    if not available():
        return None
    c = GUIDE_PALETTE
    back = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
    # 后臂（原版帧格 row=2，与当前姿势同列）
    back.alpha_composite(_tint(_cell(7, pose_col, 2), c["skin"]))
    back.alpha_composite(_tint(_cell(8, pose_col, 2), c["under"]))
    # 躯干皮肤 + 内衬 + 上衣
    back.alpha_composite(_tint(_cell(3, 0, 0), c["skin"]))
    back.alpha_composite(_tint(_cell(4, 0, 0), c["under"]))
    back.alpha_composite(_tint(_cell(6, 0, 0), c["shirt"]))
    # 腿 + 裤子 + 鞋
    back.alpha_composite(_tint(_cell(10, 0, 0), c["skin"]))
    back.alpha_composite(_tint(_cell(11, 0, 0), c["pants"]))
    back.alpha_composite(_tint(_cell(12, 0, 0), c["shoes"]))
    # 向导皮肤的头（头发+脸）
    head = _head()
    if head is not None:
        back.alpha_composite(head, (0, 0))
    # 前臂皮肤 + 袖子（原版帧格 row=0）
    arm = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
    arm.alpha_composite(_tint(_cell(7, pose_col, 0), c["skin"]))
    arm.alpha_composite(_tint(_cell(8, pose_col, 0), c["under"]))
    return back, arm


def base_frame(pose_col: int) -> Image.Image | None:
    """用向导配色 + 原版玩家分层合成一帧 40x56（未经过其它皮肤调色）。

    pose_col：3 抬手 / 4 身前 / 5 落下（持握）。
    """
    got = base_layers(pose_col)
    if got is None:
        return None
    back, arm = got
    out = back.copy()
    out.alpha_composite(arm)
    return out


def hand_pixel(pose_col: int) -> tuple[float, float] | None:
    """前臂 col 对应的手（拳头）在 40x56 帧里的像素中心，0~1 归一化。

    取该姿态前臂图层最靠前（朝右看是 x 最大）的一撮不透明像素的中心。
    给弓/箭挂点当参考，不靠肉眼猜。
    """
    if not available():
        return None
    arm = _cell(7, pose_col, 0)
    bb = arm.getbbox()
    if not bb:
        return None
    x0, y0, x1, y1 = bb
    # 最靠右的一列不透明像素（前臂伸出去的手端）
    px = arm.load()
    best_x = x0
    ys = []
    for x in range(x1 - 1, x0 - 1, -1):
        col = [y for y in range(y0, y1) if px[x, y][3] > 128]
        if col:
            best_x = x
            ys = col
            break
    cy = sum(ys) / float(len(ys)) if ys else (y0 + y1) / 2.0
    return ((best_x + 0.5) / FW, (cy + 0.5) / FH)