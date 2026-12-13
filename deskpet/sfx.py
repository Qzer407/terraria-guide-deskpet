# -*- coding: utf-8 -*-
"""音效：原版的「一下」声，用 Windows 自带的 winsound 放。

素材来源：全部是 wiki 上的原版 wav，按用途挑，音量统一压到 45%、截到
0.45 秒以内（桌面宠物不该炸耳朵，也不该拖着一长串尾音）：

    chop.wav   ← Dig_2.wav         砍树/劈柴
    dig.wav    ← Dig_1.wav         挖矿
    hit.wav    ← Tink_1.wav        箭打中怪
    hurt.wav   ← Player_Hit_1.wav  向导挨撞
    pickup.wav ← Item_1.wav        捡东西到手
    jump.wav   ← Jump_1.wav        起跳
    splash.wav ← Splash_1.wav      浮标咬钩

两个必须知道的限制：
* **winsound 只有一路**：后一声会把前一声掐掉，所以每个名字都带节流
  （THROTTLE），一秒最多响几次是写死的，不然三斧子连响会变成噪音。
* **windows only**：别的平台直接静音，不报错 —— 桌宠本来也只跑 Windows。

开关：右键「设置 → 音效」，存在存档的 `sound_on`。
"""
from __future__ import annotations

import sys
import time

from deskpet import paths

# 每个名字的节流（秒）：同一个名字在这个时间内不会再响
THROTTLE = {
    "hit": 0.08,
    "chop": 0.10,
    "dig": 0.10,
    "pickup": 0.08,
    "hurt": 0.18,
    "jump": 0.15,
    "splash": 0.12,
}

_enabled = True
_last: dict[str, float] = {}
_backend = None          # 测试里替换成假的，别在测试机上真响


def set_enabled(on: bool):
    global _enabled
    _enabled = bool(on)


def is_enabled() -> bool:
    return _enabled


def _win_play(path: str) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winsound
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC
                           | winsound.SND_NODEFAULT)
        return True
    except Exception:
        return False


def play(name: str) -> bool:
    """响一声。返回「这次真的发出去了没有」（关掉了 / 节流中 / 没素材都是 False）。"""
    if not _enabled:
        return False
    path = paths.SFX.get(name)
    if not path:
        return False
    limit = THROTTLE.get(name, 0.10)
    now = time.perf_counter()
    if now - _last.get(name, -1e9) < limit:
        return False
    _last[name] = now
    fn = _backend or _win_play
    return bool(fn(path))
