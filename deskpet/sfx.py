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
from deskpet import timebase

import array
import hashlib
import os
import random
import sys
import tempfile
import time
import wave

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
    "eat": 0.12,
    "voice_hurt": 0.08,
    "voice_death": 0.5,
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
    now = timebase.now()
    if now - _last.get(name, -1e9) < limit:
        return False
    _last[name] = now
    fn = _backend or _win_play
    return bool(fn(path))

# ---------------- 原版玩家语音（Player.PlayHurtSound / PlayDeathSound） ----------------
# 反编译 1.4.5.8：
#   num = 0.7; pitchOffset = Remap(voicePitchOffset, -1, 1, -0.7, 0.7)
#   voiceVariant 1 → LegacySoundPlayer case 1 → Player_Hit_0..2 随机
#   voiceVariant 2 → case 20 → Female_Hit_0..2 随机
#   voiceVariant 3 → SoundID.DefaultPlayerHurt（player_hit_default，音量 0.9 / 方差 0.2）
#   死亡固定 case 5 → Player_Killed，不吃 voiceVariant / pitch。
# 桌宠用纯 Python 重采样把原 wav 做成 2**pitchOffset 倍速临时文件，winsound 播放。
VOICE_PITCH_RANGE = 0.7


def voice_pitch_offset(voice_pitch: float) -> float:
    """原版 Utils.Remap(voicePitchOffset, -1, 1, -0.7, 0.7)。"""
    try:
        v = max(-1.0, min(1.0, float(voice_pitch)))
    except Exception:
        v = 0.0
    return v * VOICE_PITCH_RANGE


def _voice_cache_dir() -> str:
    d = os.path.join(tempfile.gettempdir(), "DeskPet_voice")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


def _resample_wav(src: str, factor: float) -> str | None:
    """把 src 按 factor 倍速重采样到临时 wav（factor>1 音高更高、时长更短）。"""
    try:
        with wave.open(src, "rb") as w:
            ch = w.getnchannels()
            sw = w.getsampwidth()
            sr = w.getframerate()
            n = w.getnframes()
            raw = w.readframes(n)
    except Exception:
        return None
    if sw != 2 or n <= 0:
        return None
    key = "%s|%d|%d|%.4f" % (os.path.basename(src), int(os.path.getmtime(src)), n, factor)
    out = os.path.join(_voice_cache_dir(), hashlib.md5(key.encode("utf-8")).hexdigest() + ".wav")
    if os.path.isfile(out):
        return out
    src_arr = array.array("h")
    src_arr.frombytes(raw)
    if sys.byteorder != "little":
        src_arr.byteswap()
    frames = n
    out_frames = max(1, int(round(frames / factor)))
    out_arr = array.array("h", [0]) * (out_frames * ch)
    last = frames - 1
    for i in range(out_frames):
        pos = i * factor
        i0 = int(pos)
        if i0 >= last:
            i0 = last
            i1 = last
            frac = 0.0
        else:
            i1 = i0 + 1
            frac = pos - i0
        b0 = i0 * ch
        b1 = i1 * ch
        ob = i * ch
        for c in range(ch):
            a = src_arr[b0 + c]
            b = src_arr[b1 + c]
            out_arr[ob + c] = int(round(a + (b - a) * frac))
    if sys.byteorder != "little":
        out_arr.byteswap()
    try:
        tmp = out + ".tmp"
        with wave.open(tmp, "wb") as w:
            w.setnchannels(ch)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(out_arr.tobytes())
        os.replace(tmp, out)
        return out
    except Exception:
        return None


def _voice_path_for(variant: int, rng=random) -> str | None:
    variant = int(variant)
    if variant == 2:
        choices = paths.VOICE_FILES["hurt_female"]
    elif variant == 3:
        d = paths.VOICE_FILES["hurt_default"]
        if os.path.isfile(d):
            return d
        # 原版第 3 类语音素材（player_hit_default）暂未从公开原版 wav 镜像拿到；
        # 留了 drop-in 路径，文件缺位时退回原版男声受伤素材，避免完全无声。
        choices = paths.VOICE_FILES["hurt_male"]
    else:
        choices = paths.VOICE_FILES["hurt_male"]
    choices = [p for p in choices if os.path.isfile(p)]
    if not choices:
        return None
    return choices[rng.randrange(len(choices))]


def play_voice_hurt(variant: int = 1, pitch: float = 0.0, rng=random,
                    bypass_throttle: bool = False) -> bool:
    """按原版 PlayHurtSound 播玩家受伤语音。"""
    if not _enabled:
        return False
    if not bypass_throttle:
        now = timebase.now()
        if now - _last.get("voice_hurt", -1e9) < THROTTLE["voice_hurt"]:
            return False
        _last["voice_hurt"] = now
    src = _voice_path_for(variant, rng=rng)
    if not src:
        return False
    off = voice_pitch_offset(pitch)
    path = src
    if abs(off) >= 0.005:
        factor = 2.0 ** off
        rendered = _resample_wav(src, factor)
        if rendered:
            path = rendered
    fn = _backend or _win_play
    return bool(fn(path))


def play_voice_death() -> bool:
    """按原版 PlayDeathSound 播死亡语音：固定 Player_Killed，无音高变化。"""
    if not _enabled:
        return False
    path = paths.VOICE_FILES["killed"]
    if not os.path.isfile(path):
        return False
    limit = THROTTLE.get("voice_death", 0.5)
    now = timebase.now()
    if now - _last.get("voice_death", -1e9) < limit:
        return False
    _last["voice_death"] = now
    fn = _backend or _win_play
    return bool(fn(path))
