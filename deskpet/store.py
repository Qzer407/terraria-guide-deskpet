# -*- coding: utf-8 -*-
"""存档：读写 %APPDATA%\\DeskPet\\state.json。

存档是「下回开还能接着玩」的全部依据：位置、大小档、配色、跟随、总在最前、
饱食 / 心情 / 亲密、两场戏的开关和金币。字段名改动等于让老存档失效，加字段记得给默认值。

读失败一律当空存档（第一次跑、文件被改坏都不该挡着启动）；
写失败只是这次没存上，**不弹窗**——桌宠是常驻窗口，存档出问题不该盖住桌面。
"""
from __future__ import annotations

import json
import os
import time

import deskpet.art as pet_art
from deskpet.paths import CONFIG_DIR, CONFIG_PATH


def load():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save(pet):
    pet.last_save = time.time()
    data = {
        "x": int(pet.x), "y": int(pet.y),
        "scale_name": pet.scale_name,
        "form": pet.form,
        "follow": pet.follow,
        "topmost": bool(pet.root.attributes("-topmost")),
        "hunger": round(pet.hunger, 1),
        "mood": round(pet.mood, 1),
        "intimacy": pet.intimacy,
        "battle_on": bool(pet.battle_on),
        "event_on": bool(pet.event_on),
        "bunny_on": bool(pet.bunny_on),
        "coins": int(pet.coins),
        "apples": int(getattr(pet, "apples", 0)),
        "fish": int(getattr(pet, "fish", 0)),
        "crates": int(getattr(pet, "crates", 0)),
        "stones": int(getattr(pet, "stones", 0)),
        "ores": int(getattr(pet, "ores", 0)),
        "sound_on": bool(getattr(pet, "sound_on", True)),
        "lie_sink": round(float(getattr(pet_art, "LIE_SINK", 3.2)), 2),
        "zzz_dx": round(float(pet.state.get("zzz_dx", 0.0)), 2),
    }
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

