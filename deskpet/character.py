# -*- coding: utf-8 -*-
"""角色外观数据：发型 / 肤色 / 衣服颜色 / 衣服体型（对应原版创建角色面板）。

数据口径照《泰拉瑞亚》1.4.5.8 反编译源：
    * 默认颜色：Player.cs 2554~2566（hair/skin/eye/shirt/undershirt/pants/shoe）。
    * 创建角色可选发型：HairstyleUnlocksHelper.RebuildList() 在
      `_isAtCharacterCreation` 分支里的顺序（0 是光头，无贴图）。
    * 衣服体型（Cloth style）：UICharacterCreation._validClothStyles。
    * 颜色选择用缩放 HSL：ScaledHslToRgb = Main.hslToRgb(h, s, l*0.85+0.15)，
      RgbToScaledHsl 反向还原。
"""
from __future__ import annotations

import colorsys
from dataclasses import dataclass, field

# 原版默认颜色（Player.cs 2554~2566）
ORIGINAL_COLORS = {
    "hair_color": (215, 90, 55),
    "eye_color": (105, 90, 75),
    "skin_color": (255, 125, 90),
    "shirt_color": (175, 165, 140),
    "under_shirt_color": (160, 180, 215),
    "pants_color": (255, 230, 175),
    "shoe_color": (160, 105, 60),
}

COLOR_KEYS = tuple(ORIGINAL_COLORS.keys())
COLOR_LABELS = {
    "hair_color": "头发",
    "eye_color": "眼睛",
    "skin_color": "肤色",
    "shirt_color": "上衣",
    "under_shirt_color": "内衬",
    "pants_color": "裤子",
    "shoe_color": "鞋子",
}

# 向导皮肤的三套预设色（沿用上一轮 GUIDE_PALETTE 的向导色）
GUIDE_COLORS = {
    "hair_color": (215, 90, 55),
    "eye_color": (105, 90, 75),
    "skin_color": (239, 132, 90),
    "shirt_color": (167, 166, 125),
    "under_shirt_color": (198, 196, 170),
    "pants_color": (127, 159, 213),
    "shoe_color": (78, 84, 92),
}


def _shift_rgb(rgb, dh=0, ds=1.0, dv=1.0):
    """和 art._recolor 同样的 HSV 位移（PIL 的 H 是 0..255 字节）。"""
    r, g, b = (max(0, min(255, int(round(c)))) for c in rgb)
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    h = (h + dh / 255.0) % 1.0
    s = min(1.0, max(0.0, s * ds))
    v = min(1.0, max(0.0, v * dv))
    rr, gg, bb = colorsys.hsv_to_rgb(h, s, v)
    return (int(round(rr * 255)), int(round(gg * 255)), int(round(bb * 255)))


def preset_colors(form: str) -> dict:
    """内置皮肤对应的配色预设（与 art.RECOLOR 三个位移一致）。"""
    base = dict(GUIDE_COLORS)
    if form == "snow":
        return {k: _shift_rgb(v, 0, 0.20, 1.10) for k, v in base.items()}
    if form == "peach":
        return {k: _shift_rgb(v, -8, 0.85, 1.12) for k, v in base.items()}
    return base


# 创建角色时可选发型（原版 HairstyleUnlocksHelper：_isAtCharacterCreation=true）
def available_hair_styles() -> list:
    out = list(range(0, 51))
    out += [136, 137, 138, 139, 140, 141, 142, 143, 144,
            147, 148, 149, 150, 151, 154, 155, 157, 158, 161]
    out += list(range(51, 123))
    out += [134, 135, 146, 152, 153, 156, 159, 165, 160]
    out += list(range(166, 228))
    return out


# UICharacterCreation._validClothStyles（皮肤变体/衣服体型）
CLOTH_STYLES = (0, 2, 1, 3, 8, 9, 7, 5, 6, 4)
MAX_HAIR = 227

# 原版 PlayerVariantID.Sets.Male（0/1/2/3/8/10 男，其余为女）与
# AltGenderReference（0↔4、1↔5、2↔6、3↔7、8↔9、10↔11）。
MALE_VARIANTS = frozenset({0, 1, 2, 3, 8, 10})
ALT_GENDER = {
    0: 4, 4: 0, 1: 5, 5: 1, 2: 6, 6: 2,
    3: 7, 7: 3, 8: 9, 9: 8, 10: 11, 11: 10,
}


def is_male_variant(variant) -> bool:
    """Player.Male 的 getter：由 skinVariant 派生（PlayerVariantID.Sets.Male）。"""
    try:
        return int(variant) in MALE_VARIANTS
    except Exception:
        return True


def alt_gender(variant) -> int:
    """Player.Male setter 用的 AltGenderReference：性别不符时翻转变体。"""
    try:
        return ALT_GENDER.get(int(variant), int(variant))
    except Exception:
        return 0


def _clamp_color(c):
    try:
        r, g, b = (max(0, min(255, int(round(float(x))))) for x in c[:3])
        return (r, g, b)
    except Exception:
        return (255, 255, 255)


@dataclass
class Character:
    hair: int = 1
    skin_variant: int = 0
    male: bool = True
    colors: dict = field(default_factory=lambda: dict(GUIDE_COLORS))
    # 用户点过「保存」后才切到玩家全身建模，老存档/未自定义时保持原皮肤帧表
    custom: bool = False
    # 原版角色名（UIVirtualKeyboard / Click_Naming）：最多 20 字符，保存时 trim
    name: str = ""
    # 原版 PlayerVoiceID.VariantOrder 与音调；桌宠音效暂未消费，先随角色存档
    voice_variant: int = 1
    voice_pitch: float = 0.0

    @classmethod
    def default(cls, form: str = "ash", custom: bool = False) -> "Character":
        hair = 1 if form != "ash" else 0
        return cls(hair=hair, skin_variant=0, male=True,
                   colors=preset_colors(form), custom=custom)

    def copy(self) -> "Character":
        return Character(self.hair, self.skin_variant, self.male,
                         dict(self.colors), self.custom, self.name,
                         self.voice_variant, self.voice_pitch)

    def sanitize(self) -> "Character":
        try:
            self.hair = max(0, min(MAX_HAIR, int(self.hair)))
        except Exception:
            self.hair = 0
        try:
            self.skin_variant = int(self.skin_variant)
        except Exception:
            self.skin_variant = 0
        if self.skin_variant not in CLOTH_STYLES:
            self.skin_variant = 0
        self.male = self.male is True or str(self.male).strip().lower() in ("1", "true", "yes")
        cols = self.colors if isinstance(self.colors, dict) else {}
        fixed = {}
        for k in COLOR_KEYS:
            fixed[k] = _clamp_color(cols.get(k, GUIDE_COLORS[k]))
        self.colors = fixed
        if isinstance(self.custom, str):
            self.custom = self.custom.strip().lower() in ("1", "true", "yes")
        else:
            self.custom = bool(self.custom)
        self.name = str(getattr(self, "name", "") or "").strip()[:20]
        try:
            self.voice_variant = int(self.voice_variant)
        except Exception:
            self.voice_variant = 1
        if self.voice_variant not in (1, 2, 3):
            self.voice_variant = 1
        try:
            self.voice_pitch = max(-1.0, min(1.0, float(self.voice_pitch)))
        except Exception:
            self.voice_pitch = 0.0
        if self.voice_pitch != self.voice_pitch:  # NaN
            self.voice_pitch = 0.0
        return self

    def to_dict(self) -> dict:
        return {
            "hair": int(self.hair),
            "skin_variant": int(self.skin_variant),
            "male": bool(self.male),
            "colors": {k: [int(x) for x in self.colors[k]] for k in COLOR_KEYS},
            "custom": bool(self.custom),
            "name": str(self.name),
            "voice_variant": int(self.voice_variant),
            "voice_pitch": float(self.voice_pitch),
        }

    @classmethod
    def from_dict(cls, data) -> "Character":
        ch = cls.default()
        if not isinstance(data, dict):
            return ch
        ch.hair = data.get("hair", ch.hair)
        ch.skin_variant = data.get("skin_variant", ch.skin_variant)
        ch.male = data.get("male", True)
        cols = data.get("colors")
        if not isinstance(cols, dict):
            cols = {}
        for k in COLOR_KEYS:
            v = cols.get(k, ch.colors[k])
            try:
                ch.colors[k] = _clamp_color(v)
            except Exception:
                ch.colors[k] = GUIDE_COLORS[k]
        ch.custom = data.get("custom", False)
        try:
            ch.name = str(data.get("name", "") or "")
        except Exception:
            ch.name = ""
        # 坏字段（例如 "x" / null / list）一律回退默认，绝不能把启动搞崩。
        try:
            ch.voice_variant = int(data.get("voice_variant", 1))
        except (TypeError, ValueError, OverflowError):
            ch.voice_variant = 1
        try:
            ch.voice_pitch = float(data.get("voice_pitch", 0.0))
        except (TypeError, ValueError, OverflowError):
            ch.voice_pitch = 0.0
        ch = ch.sanitize()
        # 原版没有独立性别存档：Male 由 skinVariant 派生
        ch.male = is_male_variant(ch.skin_variant)
        return ch


# --------------------------------------------------------------------------- #
# 原版缩放 HSL（UICharacterCreation.ScaledHslToRgb / RgbToScaledHsl）
# --------------------------------------------------------------------------- #
def hsl_to_rgb(h, s, l):
    h = float(h) % 1.0
    s = min(1.0, max(0.0, float(s)))
    l = min(1.0, max(0.0, float(l)))
    if s == 0.0:
        v = int(round(l * 255.0))
        return (v, v, v)

    def hue2rgb(c, t1, t2):
        if c < 0.0:
            c += 1.0
        if c > 1.0:
            c -= 1.0
        if 6.0 * c < 1.0:
            return t1 + (t2 - t1) * 6.0 * c
        if 2.0 * c < 1.0:
            return t2
        if 3.0 * c < 2.0:
            return t1 + (t2 - t1) * (2.0 / 3.0 - c) * 6.0
        return t1

    t2 = (l + s - l * s) if l >= 0.5 else (l * (1.0 + s))
    t1 = 2.0 * l - t2
    r = hue2rgb(h + 1.0 / 3.0, t1, t2)
    g = hue2rgb(h, t1, t2)
    b = hue2rgb(h - 1.0 / 3.0, t1, t2)
    return (int(round(r * 255.0)), int(round(g * 255.0)), int(round(b * 255.0)))


def scaled_hsl_to_rgb(h, s, l):
    return hsl_to_rgb(h, s, l * 0.85 + 0.15)


def rgb_to_hsl(rgb):
    r, g, b = (c / 255.0 for c in rgb[:3])
    mx = max(r, g, b)
    mn = min(r, g, b)
    h = 0.0
    l = (mx + mn) / 2.0
    if mx == mn:
        h = s = 0.0
    else:
        d = mx - mn
        s = d / (2.0 - mx - mn) if l > 0.5 else d / (mx + mn)
        if mx == r:
            h = (g - b) / d + (6.0 if g < b else 0.0)
        elif mx == g:
            h = (b - r) / d + 2.0
        else:
            h = (r - g) / d + 4.0
        h /= 6.0
    return (h, s, l)


def rgb_to_scaled_hsl(rgb):
    h, s, l = rgb_to_hsl(rgb)
    l = (l - 0.15) / 0.85
    return (min(1.0, max(0.0, h)), min(1.0, max(0.0, s)), min(1.0, max(0.0, l)))


def rgb_hex(rgb) -> str:
    return "%02X%02X%02X" % tuple(rgb[:3])


def parse_hex(text: str):
    s = str(text or "").strip().lstrip("#")
    if len(s) != 6:
        return None
    try:
        v = int(s, 16)
    except ValueError:
        return None
    return ((v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF)


# 当前生效的外观（art / player_rig 渲染时读取；由 app 在启动和保存时同步）
_ACTIVE = Character.default()


def current() -> Character:
    return _ACTIVE


def set_current(ch: Character):
    global _ACTIVE
    _ACTIVE = ch.sanitize() if isinstance(ch, Character) else Character.default()
    return _ACTIVE