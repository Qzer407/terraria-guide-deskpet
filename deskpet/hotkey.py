# -*- coding: utf-8 -*-
"""老板键（全局隐藏 / 显示桌宠）的快捷键配置与匹配。

配置就存一个 dict，方便直接写进 state.json：
    {"vk": 0x50, "ctrl": True, "alt": True, "shift": False}

`vk` 是 Win32 虚拟键码；ctrl / alt / shift 是要不要同时按住。
模块只管「按键名 → 显示文本」「按下的键 → 是否命中配置」，
不碰钩子安装、不碰窗口显隐 —— 那两件在 app.py。
"""
from __future__ import annotations

import ctypes

# 默认老板键：Ctrl+Alt+P（P = Pet）。不和常见的 Ctrl+C/V/Q 撞。
DEFAULT_HOTKEY = {"vk": 0x50, "ctrl": True, "alt": True, "shift": False}

VK_CONTROL = 0x11
VK_MENU = 0x12      # Alt
VK_SHIFT = 0x10
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_BACK = 0x08
VK_TAB = 0x09
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B
VK_SPACE = 0x20
VK_INSERT = 0x2D
VK_DELETE = 0x2E
VK_HOME = 0x24
VK_END = 0x23
VK_LEFT = 0x25
VK_UP = 0x26
VK_RIGHT = 0x27
VK_DOWN = 0x28

# 这些是修饰键本身，不能当老板键的主键
MODIFIER_VKS = {VK_CONTROL, VK_MENU, VK_SHIFT, VK_LWIN, VK_RWIN}

# 主键显示名（非字母数字的常用键）
_NAMED = {
    VK_BACK: "Backspace", VK_TAB: "Tab", VK_RETURN: "Enter",
    VK_SHIFT: "Shift", VK_CONTROL: "Ctrl", VK_MENU: "Alt",
    VK_ESCAPE: "Esc", VK_SPACE: "Space", VK_INSERT: "Insert",
    VK_DELETE: "Delete", VK_HOME: "Home", VK_END: "End",
    VK_LEFT: "←", VK_UP: "↑", VK_RIGHT: "→", VK_DOWN: "↓",
}


def key_name(vk: int) -> str:
    """虚拟键码 → 单个可读按键名（不含修饰）。"""
    if vk in _NAMED:
        return _NAMED[vk]
    if 0x30 <= vk <= 0x39:                       # 0-9
        return chr(vk)
    if 0x41 <= vk <= 0x5A:                       # A-Z
        return chr(vk)
    if 0x70 <= vk <= 0x7B:                       # F1-F12
        return "F%d" % (vk - 0x6F)
    if 0x60 <= vk <= 0x69:                       # 小键盘 0-9
        return "Num%d" % (vk - 0x60)
    return "0x%02X" % vk


def pretty(hotkey: dict) -> str:
    """配置 → 展示用文本，如「Ctrl+Alt+P」。空配置显示「未设置」。"""
    if not hotkey or not hotkey.get("vk"):
        return "未设置"
    parts = []
    if hotkey.get("ctrl"):
        parts.append("Ctrl")
    if hotkey.get("alt"):
        parts.append("Alt")
    if hotkey.get("shift"):
        parts.append("Shift")
    parts.append(key_name(int(hotkey["vk"])))
    return "+".join(parts)


def mods_pressed() -> dict:
    """当前修饰键按住状态（GetKeyState 高位为 1 即按下）。"""
    u = ctypes.windll.user32
    down = lambda vk: bool(u.GetKeyState(vk) & 0x8000)
    return {"ctrl": down(VK_CONTROL), "alt": down(VK_MENU),
            "shift": down(VK_SHIFT)}


def matches(hotkey: dict, vk: int) -> bool:
    """按下 vk 这一下是否命中老板键配置（修饰键现读系统状态）。"""
    if not hotkey or not hotkey.get("vk"):
        return False
    if int(vk) != int(hotkey["vk"]):
        return False
    mods = mods_pressed()
    return (bool(hotkey.get("ctrl")) == mods["ctrl"]
            and bool(hotkey.get("alt")) == mods["alt"]
            and bool(hotkey.get("shift")) == mods["shift"])


def is_modifier(vk: int) -> bool:
    """这个键是不是修饰键（录制时不能当主键）。"""
    try:
        return int(vk) in MODIFIER_VKS
    except (TypeError, ValueError):
        return False


def _as_bool(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def normalize(hotkey: dict) -> dict:
    """清洗一份配置：去掉坏值、保证字段齐全；坏了就回默认。"""
    if not isinstance(hotkey, dict):
        return dict(DEFAULT_HOTKEY)
    try:
        vk = int(hotkey["vk"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return dict(DEFAULT_HOTKEY)
    if not (1 <= vk <= 0xFE) or vk in MODIFIER_VKS:
        return dict(DEFAULT_HOTKEY)
    out = {
        "vk": vk,
        "ctrl": _as_bool(hotkey.get("ctrl", False)),
        "alt": _as_bool(hotkey.get("alt", False)),
        "shift": _as_bool(hotkey.get("shift", False)),
    }
    # 不带修饰键的单键注册成全局热键会把对应按键从所有程序里吞掉，不接受。
    if not (out["ctrl"] or out["alt"] or out["shift"]):
        return dict(DEFAULT_HOTKEY)
    return out
