# -*- coding: utf-8 -*-
"""自定义皮肤：`assets/skins/<名字>/` 支持两种定义方式。

1. 原版玩家分层（推荐）：`skin.json` 写 `label` 和 `character`，字段与角色创建
   面板保存的 Character 完全一致（hair / skin_variant / colors 七色）。走原版
   Player_* 分层与 Player_Hair_N 合成，和面板创建的角色是同一套渲染链路。
2. 旧帧表：只有 `skin.png`（40x56 一帧，26 帧竖排或单帧静态）+ 可选 `label`。
   保留兼容；若同时存在 `character`，优先走原版玩家分层。

`scan()` 每次启动扫一遍，坏图 / 坏档案直接跳过、不报错（桌宠不该因为一张图挂掉）。
"""
from __future__ import annotations

import json
import os

from PIL import Image

import deskpet.character as character
import deskpet.paths as paths

FRAME_W, FRAME_H = 40, 56
N_FRAMES = 26

_CACHE: dict[str, Image.Image] = {}


def _read_meta(d: str) -> dict:
    meta = os.path.join(d, "skin.json")
    if not os.path.isfile(meta):
        return {}
    try:
        with open(meta, encoding="utf-8") as f:
            got = json.load(f)
        return got if isinstance(got, dict) else {}
    except Exception:
        return {}


def _dirs():
    try:
        names = sorted(os.listdir(paths.SKINS))
    except Exception:
        return []
    out = []
    for n in names:
        d = os.path.join(paths.SKINS, n)
        if not os.path.isdir(d):
            continue
        has_png = os.path.isfile(os.path.join(d, "skin.png"))
        meta = _read_meta(d)
        has_char = isinstance(meta.get("character"), dict)
        if has_png or has_char:
            out.append((n, d))
    return out


def scan() -> dict[str, dict]:
    """{皮肤 id: {"label", "path", "frames", "character"}}。坏的不进表。

    `character` 非空时走原版玩家分层（优先于 skin.png）；否则走旧帧表。
    """
    found: dict[str, dict] = {}
    for n, d in _dirs():
        png = os.path.join(d, "skin.png")
        meta = _read_meta(d)
        label = str(meta.get("label") or n)
        profile = None
        if isinstance(meta.get("character"), dict):
            try:
                profile = character.Character.from_dict(meta["character"])
                profile.custom = True
                profile.sanitize()
            except Exception:
                profile = None
        if profile is not None:
            found["skin:" + n] = {
                "label": label, "path": png if os.path.isfile(png) else None,
                "frames": 26, "character": profile,
            }
            continue
        if not os.path.isfile(png):
            continue
        try:
            with Image.open(png) as im:
                w, h = im.size
        except Exception:
            continue
        if w % FRAME_W or h % FRAME_H or w != FRAME_W or h < FRAME_H:
            # 尺寸不合规就当没有：宁可少一个人，也别让挂点错位
            continue
        found["skin:" + n] = {"label": label, "path": png,
                              "frames": h // FRAME_H, "character": None}
    return found


def profile(skin_id: str):
    """取文件夹皮肤的原版玩家角色档案（没有则 None）。"""
    got = scan().get(skin_id)
    return got.get("character") if got else None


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
