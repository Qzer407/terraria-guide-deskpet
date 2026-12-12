# -*- coding: utf-8 -*-
"""精灵素材：帧表 / 单图，一套渲染管两家。

只管「一张图变成一个能镜像、能压扁、能闪白、能倾斜的 Image」，
不管它是谁、站在哪、还剩多少血 —— 那是 `mob.Mob` 的事。
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from PIL import Image

_SHEETS: dict[str, Image.Image] = {}
_FRAMES: dict[tuple, Image.Image] = {}


def sheet(path: str) -> Image.Image:
    """按路径读一张整图（缓存，同一张只读一次）。"""
    got = _SHEETS.get(path)
    if got is None:
        got = Image.open(path).convert("RGBA")
        _SHEETS[path] = got
    return got


@dataclass
class Sprite:
    """一个角色 / 怪的立绘来源。

    n = 1 当单图用（史莱姆那种一整张就是身体）；n > 1 当竖排帧表用。
    """

    path: str
    fw: int
    fh: int
    n: int = 1                                    # 1 = 单图
    foot_pad: int = 0                             # 脚底离帧下沿几像素
    eyes: tuple = ()                              # 原版那两只墨黑小眼睛：((x,y,w,h), ...)
    squash_spread: float = 0.45                   # 压扁时横向摊开多少，保持体积感
    # 素材本身朝哪边。泰拉瑞亚解出来的 NPC 立绘几乎全是朝左，所以默认 False。
    # 以前这里写死 flip = (dir < 0)，等于认定素材朝右，结果所有怪都背对着人走。
    face_right: bool = False

    def facing(self, dir_: int) -> bool:
        """按「我要朝 dir_」算出这一帧该不该镜像。dir_ > 0 朝右，< 0 朝左。"""
        return (dir_ > 0) if not self.face_right else (dir_ < 0)

    def frame(self, idx: int, k: float, flip: bool = False, squash: float = 1.0,
              flash: float = 0.0, lean: float = 0.0) -> Image.Image:
        """按 k（每个源像素画多大）渲染一帧，脚底在图片底部。"""
        idx = int(idx) % max(1, self.n)
        squash = round(max(0.55, min(1.35, squash)) * 30) / 30.0
        flash = round(max(0.0, min(1.0, flash)) * 10) / 10.0
        lean = round(lean, 1)
        key = (self.path, idx, round(k, 4), flip, squash, flash, lean)
        got = _FRAMES.get(key)
        if got is not None:
            return got

        if self.n <= 1:
            src = sheet(self.path)
        else:
            src = sheet(self.path).crop((0, idx * self.fh, self.fw, (idx + 1) * self.fh))
        if self.eyes:
            # 眼睛按源像素坐标补（先画再缩放，和原版那样是几个像素块，缩完不会糊）
            from PIL import ImageDraw
            src = src.copy()
            d = ImageDraw.Draw(src)
            for ex, ey, ew, eh in self.eyes:
                d.rectangle([ex, ey, ex + ew - 1, ey + eh - 1], fill=(8, 10, 22, 255))
        w = max(1, int(round(src.width * k)))
        h = max(1, int(round(src.height * k)))
        im = src.resize((w, h), Image.NEAREST)
        if squash != 1.0:
            im = im.resize((max(2, int(w * (1.0 + (1.0 - squash) * self.squash_spread))),
                            max(2, int(h * squash))), Image.NEAREST)
        if flip:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        if abs(lean) > 0.2:
            pad = int(abs(math.radians(lean)) * im.height * 0.6) + 2
            canvas = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
            canvas.alpha_composite(im, (pad, pad))
            im = canvas.rotate(-lean, resample=Image.NEAREST,
                               center=(canvas.width / 2, canvas.height - 1))
        if flash > 0:
            alpha = im.split()[3]
            white = Image.new("RGBA", im.size, (255, 255, 255, 255))
            white.putalpha(alpha.point(lambda a: int(a * min(0.55, flash))))
            im = Image.alpha_composite(im, white)

        _FRAMES[key] = im
        return im
