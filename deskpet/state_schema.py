# -*- coding: utf-8 -*-
"""存档字段校验与清洗。

启动时把 state.json 的任意 JSON 值收成程序期望的类型/范围：
坏字段回退默认值而不是在 `DeskPet.__init__` 里抛异常让桌宠静默退出。
"""
from __future__ import annotations

import math

import deskpet.hotkey as hotkey

_BOOL_TRUE = {"1", "true", "yes", "on"}

# 会长期存在的整数计数
_INT_KEYS = ("coins", "apples", "fish", "crates", "stones", "ores", "tombstones")
_BOOL_KEYS = ("follow", "topmost", "sound_on", "battle_on", "event_on", "bunny_on")
_SPAWN_KEYS = ("slime", "zombie", "lost_girl", "bunny")


def safe_bool(value, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in _BOOL_TRUE
    return bool(default)


def safe_int(value, default: int = 0, lo: int | None = None,
             hi: int | None = None) -> int:
    try:
        if isinstance(value, bool):
            n = int(value)
        else:
            n = int(value)
    except (TypeError, ValueError, OverflowError):
        n = default
    if lo is not None:
        n = max(lo, n)
    if hi is not None:
        n = min(hi, n)
    return n


def safe_float(value, default: float = 0.0, lo: float | None = None,
               hi: float | None = None) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        v = float(default)
    if not math.isfinite(v):
        v = float(default)
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def sanitize_state(raw) -> dict:
    """返回清洗后的新 dict；错误类型回退默认，未知字段原样保留。"""
    if not isinstance(raw, dict):
        return {}
    out = dict(raw)

    # 位置：坏值 -> None（由 DeskPet 决定默认出生点）
    for key in ("x", "y"):
        if key in out:
            try:
                v = float(out[key])
                out[key] = v if math.isfinite(v) else None
            except (TypeError, ValueError, OverflowError):
                out[key] = None

    for key in _BOOL_KEYS:
        if key in out:
            out[key] = safe_bool(out[key], True if key != "follow" else False)

    for key in _INT_KEYS:
        if key in out:
            out[key] = safe_int(out[key], 0, lo=0)

    if "intimacy" in out:
        out["intimacy"] = safe_float(out["intimacy"], 0.0)
    if "hunger" in out:
        out["hunger"] = safe_float(out["hunger"], 80.0, 0.0, 100.0)
    if "mood" in out:
        out["mood"] = safe_float(out["mood"], 82.0, 0.0, 100.0)

    if "spawn_pool" in out and not isinstance(out["spawn_pool"], (list, tuple)):
        out["spawn_pool"] = None
    if isinstance(out.get("spawn_pool"), (list, tuple)):
        out["spawn_pool"] = [k for k in out["spawn_pool"]
                             if isinstance(k, str) and k in _SPAWN_KEYS]

    if "form" in out and not isinstance(out["form"], str):
        out["form"] = "ash"
    if "scale_name" in out and not isinstance(out["scale_name"], str):
        out["scale_name"] = "小"
    if "character" in out and not isinstance(out["character"], dict):
        out["character"] = None
    # 多外观档案：坏类型清成 None（AppearanceStore 会回退老 character 迁移）
    if "characters" in out:
        if isinstance(out["characters"], (list, tuple)):
            out["characters"] = [x for x in out["characters"]
                                 if isinstance(x, dict)]
        else:
            out["characters"] = None
    if "active_character_id" in out:
        v = out["active_character_id"]
        if isinstance(v, bool) or not isinstance(v, (str, int)):
            out["active_character_id"] = None
        else:
            s = str(v).strip()
            out["active_character_id"] = s if s.isdigit() else None
    if "next_character_id" in out:
        out["next_character_id"] = safe_int(out["next_character_id"], 1,
                                            lo=1, hi=999999)

    if "hotkey" in out:
        out["hotkey"] = hotkey.normalize(out.get("hotkey"))

    raw_spawn = out.get("sleep_spawn")
    if raw_spawn is not None:
        if isinstance(raw_spawn, dict):
            sx = safe_float(raw_spawn.get("x"), float("nan"))
            sy = safe_float(raw_spawn.get("y"), float("nan"))
            if math.isfinite(sx) and math.isfinite(sy):
                out["sleep_spawn"] = {"x": sx, "y": sy}
            else:
                out["sleep_spawn"] = None
        else:
            out["sleep_spawn"] = None

    return out