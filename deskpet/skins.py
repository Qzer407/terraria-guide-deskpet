# -*- coding: utf-8 -*-
"""自定义皮肤：往 `assets/skins/<名字>/` 里丢一张 `skin.png` 就能换人。

规则只有三条，都是为了「准备好素材就行」：

1. 一帧 **40x56**，工厂和向导立绘同一套尺寸（项目里所有挂点、床、
   手心坐标都是按这个尺寸标定的，换尺寸会把弓、斧、苹果全挂歪）。
2. 竖排拼图：26 帧就是完整动作表（走 2-13、抬手 22/23/24、张嘴 19）；
   也可以只放 1 帧（当静态立绘，所有动作都用这一帧）。
3. 可选的 `skin.json`：`{"label": "显示名"}`，不写就用文件夹名。

`scan()` 每次启动扫一遍，坏图直接跳过、不报错（桌宠不该因为一张图挂掉）。
"""
from __future__ import annotations

import json
import os

from PIL import Image

import deskpet.paths as paths

FRAME_W, FRAME_H = 40, 56
N_FRAMES = 26

_CACHE: dict[str, Image.Image] = {}


def _dirs():
    try:
        names = sorted(os.listdir(paths.SKINS))
    except Exception:
        return []
    out = []
    for n in names:
        d = os.path.join(paths.SKINS, n)
        if os.path.isdir(d) and os.path.isfile(os.path.join(d, "skin.png")):
            out.append((n, d))
    return out


def scan() -> dict[str, dict]:
    """{皮肤 id: {"label": 显示名, "path": skin.png 路径}}。坏的不进表。"""
    found: dict[str, dict] = {}
    for n, d in _dirs():
        png = os.path.join(d, "skin.png")
        label = n
        meta = os.path.join(d, "skin.json")
        if os.path.isfile(meta):
            try:
                with open(meta, encoding="utf-8") as f:
                    label = str(json.load(f).get("label") or n)
            except Exception:
                pass
        try:
            with Image.open(png) as im:
                w, h = im.size
        except Exception:
            continue
        if w % FRAME_W or h % FRAME_H or w != FRAME_W or h < FRAME_H:
            # 尺寸不合规就当没有：宁可少一个人，也别让挂点错位
            continue
        found["skin:" + n] = {"label": label, "path": png, "frames": h // FRAME_H}
    return found


def load(skin_id: str) -> Image.Image | None:
    """取一整张 26 帧竖排（不够的帧用第 0 帧补）。"""
    got = _CACHE.get(skin_id)
    if got is not None:
        return got
    path = None
    try:
        path = os.path.join(paths.SKINS, skin_id.split(":", 1)[1], "skin.png")
    except Exception:
        return None
    if not path or not os.path.isfile(path):
        return None
    try:
        src = Image.open(path).convert("RGBA")
    except Exception:
        return None
    n = max(1, src.height // FRAME_H)
    sheet = Image.new("RGBA", (FRAME_W, FRAME_H * N_FRAMES), (0, 0, 0, 0))
    for i in range(N_FRAMES):
        # 只有 1 帧 = 静态皮肤：所有动作都贴这一帧
        src_i = i if n > 1 else 0
        if src_i >= n:
            src_i = 0
        sheet.alpha_composite(src.crop((0, src_i * FRAME_H, FRAME_W,
                                        (src_i + 1) * FRAME_H)), (0, i * FRAME_H))
    _CACHE[skin_id] = sheet
    return sheet
