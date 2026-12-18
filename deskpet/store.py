# -*- coding: utf-8 -*-
"""存档：读写 %APPDATA%\\DeskPet\\state.json。

存档是「下回开还能接着玩」的全部依据：位置、大小档、配色、跟随、总在最前、
饱食 / 心情 / 亲密、两场戏的开关和金币。字段名改动等于让老存档失效，加字段记得给默认值。

健壮性约定：
  * 读取到损坏文件 / 非对象 JSON 时不崩，尝试读取 .bak 备份，再退回空存档；
  * 写入走「临时文件 -> fsync -> 备份旧档 -> os.replace」原子替换，断电不截断；
  * 写失败只记 crash.log，不弹窗。
"""
from __future__ import annotations
from deskpet import timebase

import json
import os
import shutil
import time

import deskpet.hotkey as hotkey
from deskpet import crash
from deskpet.paths import CONFIG_DIR, CONFIG_PATH


def _backup_path() -> str:
    return CONFIG_PATH + ".bak"


def _read_dict(path: str):
    """读一个 JSON 文件，必须是顶层 dict；否则返回 None。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except FileNotFoundError:
        return None
    except Exception:
        return None


def load():
    """读取存档。

    正常返回 dict；主档损坏时尝试 .bak；都不可用返回空 dict。
    读到非对象/坏 JSON 会写一条 crash.log，方便事后排查。
    """
    primary_exists = os.path.exists(CONFIG_PATH)
    data = _read_dict(CONFIG_PATH)
    if data is not None:
        return data
    if primary_exists:
        crash.log_error("存档损坏", "state.json 不是有效的 JSON 对象，尝试读取备份")
    backup = _read_dict(_backup_path())
    if backup is not None:
        crash.log_error("存档恢复", "已从 state.json.bak 恢复上一次可用存档")
        return backup
    if primary_exists:
        crash.log_error("存档不可用", "没有可用备份，本次按空存档启动")
    return {}


def save(pet):
    """原子写入存档，并保留一份上一版备份。返回是否成功。"""
    try:
        flush = getattr(pet, "_flush_appearance_playtime", None)
        if callable(flush):
            flush()
    except Exception:
        pass
    try:
        from deskpet.timebase import now as _now
        pet.last_save = _now()
    except Exception:
        pet.last_save = timebase.now()
    data = {
        "x": int(pet.x), "y": int(pet.y),
        "scale_name": pet.scale_name,
        "scale_custom": round(float(getattr(pet, "scale_custom", 1.0)), 2),
        "scale_version": 2,
        "form": pet.form,
        "character": (pet.character.to_dict()
                      if getattr(pet, "character", None) is not None else None),
        "follow": bool(pet.follow),
        "topmost": bool(pet.root.attributes("-topmost")),
        "hunger": round(float(pet.hunger), 1),
        "mood": round(float(pet.mood), 1),
        "intimacy": pet.intimacy,
        "battle_on": bool(pet.battle_on),
        "event_on": bool(pet.event_on),
        "bunny_on": bool(pet.bunny_on),
        # 「事件 → 随机生成」勾上的生物清单（老存档没有这个字段，读的时候按上面三个开关反推）
        "spawn_pool": sorted(getattr(pet, "spawn_pool", ())),
        "coins": int(pet.coins),
        "apples": int(getattr(pet, "apples", 0)),
        "fish": int(getattr(pet, "fish", 0)),
        "crates": int(getattr(pet, "crates", 0)),
        "stones": int(getattr(pet, "stones", 0)),
        "ores": int(getattr(pet, "ores", 0)),
        "tombstones": int(getattr(pet, "tombstones", 0)),
        "sound_on": bool(getattr(pet, "sound_on", True)),
        "hotkey": hotkey.normalize(getattr(pet, "hotkey", hotkey.DEFAULT_HOTKEY)),
        # 雀杖一次性补发标记；雀宝宝本体不存档（原版重进也是按 Buff 重新召）
        "finch_staff_granted": bool(getattr(pet, "_finch_granted", False)),
        # 复活点（上次睡觉位置）；None = 没睡过，复活时屏幕正中掉落
        "sleep_spawn": getattr(pet, "sleep_spawn", None),
    }
    # 背包完整槽位（10×5 + 钱币/弹药/垃圾桶）；旧计数仍写一份给旧版回退读
    inv = getattr(pet, "inventory", None)
    if inv is not None:
        try:
            data["inventory"] = inv.to_state()
        except Exception:
            pass
    buffs = getattr(pet, "buffs", None)
    if buffs is not None:
        try:
            data["buffs"] = buffs.to_state()
        except Exception:
            pass
    bestiary = getattr(pet, "bestiary", None)
    if bestiary is not None:
        try:
            data["bestiary"] = bestiary.to_state()
        except Exception:
            pass
    # 多外观档案（皮肤 → 我的外观）：characters 列表 + 当前激活 / 下一个 id
    store_app = getattr(pet, "appearances", None)
    if store_app is not None:
        try:
            data["characters"] = store_app.to_state()
            data["active_character_id"] = store_app.active_id
            data["next_character_id"] = int(store_app.next_id)
        except Exception:
            pass
    tmp_path = CONFIG_PATH + ".tmp"
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        # 先备份上一份可用存档，再原子替换主档。
        if os.path.exists(CONFIG_PATH):
            try:
                shutil.copy2(CONFIG_PATH, _backup_path())
            except OSError:
                pass
        os.replace(tmp_path, CONFIG_PATH)
        return True
    except Exception as exc:
        crash.log_error("保存存档", exc)
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        return False