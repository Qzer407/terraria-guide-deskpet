# -*- coding: utf-8 -*-
"""多外观档案：玩家在「皮肤 → 我的外观」里保存/切换的角色列表。

对应原版《泰拉瑞亚》的角色列表（UICharacterSelect / UICharacterListItem）：
每个外观是一条独立档案（发型、肤色、衣服、名字、收藏、游玩时间），
内部皮肤 key 用 `char:<id>`，同一时间只激活一个外观或一个内置皮肤。

`art` 只通过模块级 registry 查询 `char:<id>` 的外观数据，不反向依赖 app；
app 创建/修改 AppearanceStore 后调用 `sync_registry()` 即可。
"""
from __future__ import annotations

from deskpet import timebase

import deskpet.character as character

FORM_PREFIX = "char:"
MAX_ID = 999999
MAX_PLAY_SECONDS = 10 ** 8


def form_for(pid) -> str:
    return f"{FORM_PREFIX}{int(pid)}"


def is_form(form) -> bool:
    return isinstance(form, str) and form.startswith(FORM_PREFIX)


def id_from_form(form):
    """`char:12` → `12`（字符串）；非法返回 None。"""
    if not is_form(form):
        return None
    tail = form[len(FORM_PREFIX):]
    if not tail.isdigit() or len(tail) > 9:
        return None
    try:
        n = int(tail)
    except (TypeError, ValueError, OverflowError):
        return None
    if n <= 0 or n > MAX_ID:
        return None
    return str(n)


def _valid_id(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        value = str(value)
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value.isdigit() or len(value) > 9:
        return None
    try:
        n = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if n <= 0 or n > MAX_ID:
        return None
    return str(n)


def _safe_float(value, default=0.0, lo=0.0, hi=1e12):
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    if v != v or v in (float("inf"), float("-inf")):
        return default
    return max(lo, min(hi, v))


def default_profile_name(pid) -> str:
    return f"外观 {pid}"


class AppearanceStore:
    """本地多外观档案表（JSON 持久化到 state.json 的 characters 字段）。"""

    def __init__(self, profiles=None, active_id=None, next_id=1):
        self.profiles: list[dict] = list(profiles or [])
        self.active_id = _valid_id(active_id) if active_id is not None else None
        self.next_id = max(1, int(next_id or 1))
        self.legacy_migrated_id = None
        if self.active_id is not None and not self.has(self.active_id):
            self.active_id = None
        self._ensure_next_id()

    # ---------------- 构造 / 存档 ---------------- #
    @classmethod
    def from_state(cls, state) -> "AppearanceStore":
        """读存档：优先 characters 列表；老存档把 custom 角色迁移成第 1 个外观。"""
        if not isinstance(state, dict):
            state = {}
        raw_chars = state.get("characters")
        profiles: list[dict] = []
        used: set[str] = set()
        migrated_id = None
        max_seen = 0

        if isinstance(raw_chars, list):
            next_guess = 1
            for item in raw_chars:
                if not isinstance(item, dict):
                    continue
                ch_raw = item.get("character")
                if not isinstance(ch_raw, dict):
                    continue
                ch = character.Character.from_dict(ch_raw)
                ch.custom = True
                pid = _valid_id(item.get("id"))
                if pid is None or pid in used:
                    while _valid_id(str(next_guess)) in used:
                        next_guess += 1
                    pid = str(next_guess)
                    next_guess += 1
                used.add(pid)
                try:
                    max_seen = max(max_seen, int(pid))
                except ValueError:
                    pass
                if not ch.name:
                    ch.name = default_profile_name(pid)
                prof = {
                    "id": pid,
                    "character": ch,
                    "favorite": bool(item.get("favorite", False)),
                    "last_played": _safe_float(item.get("last_played"), 0.0,
                                               0.0, 1e14),
                    "play_seconds": _safe_float(item.get("play_seconds"), 0.0,
                                                0.0, MAX_PLAY_SECONDS),
                }
                profiles.append(prof)

            raw_active = _valid_id(state.get("active_character_id"))
            active_id = raw_active if raw_active in used else None
            nxt = state.get("next_character_id")
            try:
                next_id = int(nxt)
            except (TypeError, ValueError, OverflowError):
                next_id = 1
            next_id = max(1, next_id, max_seen + 1)
        else:
            # 老存档没有 characters：把旧 character（custom=True）无损迁成外观 1
            legacy = state.get("character")
            if isinstance(legacy, dict):
                ch = character.Character.from_dict(legacy)
                if ch.custom:
                    pid = "1"
                    ch.custom = True
                    if not ch.name:
                        ch.name = default_profile_name(pid)
                    prof = {
                        "id": pid,
                        "character": ch,
                        "favorite": False,
                        "last_played": 0.0,
                        "play_seconds": 0.0,
                    }
                    profiles.append(prof)
                    used.add(pid)
                    migrated_id = pid
                    # 旧版保存角色后固定回到 ash；只有当时停在 ash 才把它当作当前外观
                    active_id = pid if state.get("form", "ash") == "ash" else None
                else:
                    active_id = None
            else:
                active_id = None
            next_id = 2 if profiles else 1

        store = cls(profiles, active_id, next_id)
        store.legacy_migrated_id = migrated_id
        return store

    def to_state(self) -> list:
        out = []
        for prof in self.profiles:
            ch = prof["character"].copy().sanitize()
            ch.custom = True
            out.append({
                "id": str(prof["id"]),
                "character": ch.to_dict(),
                "favorite": bool(prof.get("favorite", False)),
                "last_played": round(float(prof.get("last_played", 0.0)), 3),
                "play_seconds": round(
                    max(0.0, min(MAX_PLAY_SECONDS,
                                 float(prof.get("play_seconds", 0.0)))), 3),
            })
        return out

    def _ensure_next_id(self):
        for prof in self.profiles:
            try:
                self.next_id = max(self.next_id, int(prof["id"]) + 1)
            except (KeyError, TypeError, ValueError):
                continue
        self.next_id = max(1, min(MAX_ID, int(self.next_id)))

    # ---------------- 查询 ---------------- #
    def __len__(self) -> int:
        return len(self.profiles)

    def has(self, pid) -> bool:
        pid = _valid_id(pid)
        return any(str(p["id"]) == pid for p in self.profiles)

    def get(self, pid):
        pid = _valid_id(pid)
        for p in self.profiles:
            if str(p["id"]) == pid:
                return p
        return None

    def profiles_sorted(self) -> list[dict]:
        """原版 UICharacterSelect 排序：收藏优先 → 最近游玩 → 名字 → id。"""
        return sorted(
            self.profiles,
            key=lambda p: (
                0 if p.get("favorite") else 1,
                -float(p.get("last_played", 0.0)),
                str(p["character"].name or "").casefold(),
                str(p["id"]),
            ))

    # ---------------- 修改 ---------------- #
    def create(self, ch, name=None, favorite=False, last_played=None) -> dict:
        ch = ch.copy().sanitize()
        ch.custom = True
        if name is not None:
            ch.name = str(name).strip()[:20]
        if not ch.name:
            # 保证 id 先定，再按原版默认显示名兜底
            ch.name = ""
        # 跳过已被占用的 id
        while self.has(str(self.next_id)) and self.next_id < MAX_ID:
            self.next_id += 1
        pid = str(self.next_id)
        self.next_id = min(MAX_ID, self.next_id + 1)
        if not ch.name:
            ch.name = default_profile_name(pid)
        prof = {
            "id": pid,
            "character": ch,
            "favorite": bool(favorite),
            "last_played": _safe_float(
                timebase.now() if last_played is None else last_played, 0.0, 0.0, 1e14),
            "play_seconds": 0.0,
        }
        self.profiles.append(prof)
        return prof

    def update_character(self, pid, ch) -> bool:
        prof = self.get(pid)
        if prof is None:
            return False
        ch = ch.copy().sanitize()
        ch.custom = True
        if not ch.name:
            # 保留旧名字，避免编辑角色时清空
            ch.name = prof["character"].name or default_profile_name(prof["id"])
        prof["character"] = ch
        return True

    def rename(self, pid, name) -> bool:
        prof = self.get(pid)
        if prof is None:
            return False
        new_name = str(name or "").strip()[:20]
        # 原版命名键盘 allowEmpty=True；桌宠允许空输入但落盘/重载都要有稳定显示名，
        # 统一回退成「外观 N」，避免空名刷新后突然变成默认名。
        prof["character"].name = new_name or default_profile_name(pid)
        return True

    def toggle_favorite(self, pid):
        prof = self.get(pid)
        if prof is None:
            return None
        prof["favorite"] = not bool(prof.get("favorite", False))
        return prof["favorite"]

    def delete(self, pid) -> bool:
        pid = _valid_id(pid)
        before = len(self.profiles)
        self.profiles = [p for p in self.profiles if str(p["id"]) != pid]
        if self.active_id == pid:
            self.active_id = None
        return len(self.profiles) != before

    def touch_play(self, pid, now=None) -> bool:
        prof = self.get(pid)
        if prof is None:
            return False
        prof["last_played"] = max(0.0, float(timebase.now() if now is None else now))
        return True

    def add_play_seconds(self, pid, seconds) -> bool:
        prof = self.get(pid)
        if prof is None:
            return False
        try:
            dt = float(seconds)
        except (TypeError, ValueError, OverflowError):
            return False
        if dt != dt or dt <= 0.0:
            return False
        prof["play_seconds"] = min(
            MAX_PLAY_SECONDS, float(prof.get("play_seconds", 0.0)) + dt)
        return True

    def sync_registry(self) -> None:
        sync_registry(self)


# --------------------------------------------------------------------------- #
# 渲染层 registry（art._appearance_for 查询 char:<id>）
# --------------------------------------------------------------------------- #
_REGISTRY: dict[str, character.Character] = {}


def sync_registry(store_or_map) -> None:
    global _REGISTRY
    mapping: dict[str, character.Character] = {}
    if isinstance(store_or_map, AppearanceStore):
        for prof in store_or_map.profiles:
            mapping[str(prof["id"])] = prof["character"]
    elif isinstance(store_or_map, dict):
        for k, v in store_or_map.items():
            pid = _valid_id(k)
            if pid is not None and isinstance(v, character.Character):
                mapping[pid] = v
    _REGISTRY = mapping


def reset_registry() -> None:
    global _REGISTRY
    _REGISTRY = {}


def has_form(form) -> bool:
    pid = id_from_form(form)
    return pid is not None and pid in _REGISTRY


def character_for_form(form):
    pid = id_from_form(form)
    if pid is None:
        return None
    return _REGISTRY.get(pid)


def registry_snapshot() -> dict:
    return dict(_REGISTRY)