# -*- coding: utf-8 -*-
"""原版《泰拉瑞亚》玩家的分层身体：默认工具姿态 + 可自定义角色外观。

有两套取图路径：
1. 内置皮肤未自定义（character.current().custom == False）：
   沿用上一轮做法——身体用 Player_0_* 分层 + 向导头，工具 21–24 走
   useStyle==1 的前臂 col3/4/5。
2. 角色外观编辑器保存过（custom == True）：
   完整按原版玩家分层合成：Player_0/变体 的 0头/1眼白/2瞳孔/3躯干皮肤/
   4内衬/6上衣/7手臂皮肤/8袖子/10腿皮肤/11裤子/12鞋 + Player_Hair_N 遮罩，
   颜色全部取 character.Character。

帧格依据（反编译源 11NU0/Terraria-1.4.5.8-decomp-recomp）：
    PlayerDrawSet.CreateCompositeData：9×4 合成帧格（躯干/手臂），
        前臂行 0/1，后臂行 2/3；步行 0..19 的帧号映射见 COMPOSITE_FRONT。
    PlayerDrawSet：hairFrontFrame.Y = bodyFrame.Y - 336（即步行行号-6），
        backHairDraw 的发型前发只画顶部 26px、后发整片垫在身体后面。
    PlayerDrawLayers.DrawPlayer_28_ArmOverItemComposite：前臂压在道具上层。
"""
from __future__ import annotations

import os
from functools import lru_cache

from PIL import Image, ImageChops

import deskpet.character as character
import deskpet.paths as paths

FW, FH = 40, 56
HEAD_ROWS = 28          # 向导头（发+脸，帧内 y8..27）占用的行数；躯干/手臂从第 26 行起

# 从向导立绘采样出的配色（RGB 乘数，原版遮罩是 0~255 灰度）
GUIDE_PALETTE = {
    "skin": (239, 132, 90),
    "shirt": (167, 166, 125),
    "under": (198, 196, 170),
    "pants": (127, 159, 213),
    "shoes": (78, 84, 92),
}

# 工具/持握姿态列（原版 9×4 帧格，见 PlayerDrawSet.CreateCompositeData）
POSE_UP = 3
POSE_MID = 4
POSE_DOWN = 5

# 21/22/23/24 四个采样帧对应的原版前臂列：
# t=0.875(>=2/3) 抬起、0.625 / 0.375(中段) 身前、0.125(<1/3) 收势向下
SWING_POSES = {21: POSE_UP, 22: POSE_MID, 23: POSE_MID, 24: POSE_DOWN}
# 没有动作旗标时（吃东西/捡东西/其它直接按帧号渲染）的默认列：
# 22 默认是站定持握（持弓/钓竿），挥工具时再由 art.action_pose 覆盖成 MIDS
DEFAULT_POSES = {21: POSE_UP, 22: POSE_DOWN, 23: POSE_MID, 24: POSE_DOWN}
HOLD_POSE = POSE_DOWN     # holdStyle==1：原版 bodyFrame 第 3 行 → 前臂 col5
BOW_POSE = POSE_DOWN      # 站定持弓：useStyle==5，默认 bodyFrame 第 3 行 → col5

# CreateCompositeData 里 bodyFrame.Y/56 = num → 前臂格 (x, y)；后臂 = (x, y+2)
COMPOSITE_FRONT = {
    0: (2, 0), 1: (3, 0), 2: (4, 0), 3: (5, 0), 4: (6, 0),
    5: (2, 1), 6: (3, 1), 7: (4, 1), 8: (4, 1), 9: (4, 1), 10: (4, 1),
    11: (3, 1), 12: (3, 1), 13: (3, 1), 14: (5, 1), 15: (6, 1),
    16: (6, 1), 17: (5, 1), 18: (3, 1), 19: (3, 1),
}

_BASE_LAYERS: dict[int, Image.Image] | None = None
_EXTRA_LAYERS: dict[tuple[int, int], Image.Image | None] = {}


def _base_layers() -> dict[int, Image.Image]:
    global _BASE_LAYERS
    if _BASE_LAYERS is not None:
        return _BASE_LAYERS
    out: dict[int, Image.Image] = {}
    # 原版玩家层 0..15 全量加载；基础目录没有的差异层回退到 variants/player_0_N
    for n in range(16):
        candidates = [
            os.path.join(paths.PLAYER_DIR, "player_0_%d.png" % n),
            os.path.join(paths.PLAYER_VARIANT_DIR, "player_0_%d.png" % n),
        ]
        for p in candidates:
            if os.path.isfile(p):
                try:
                    out[n] = Image.open(p).convert("RGBA")
                    break
                except Exception:
                    pass
    _BASE_LAYERS = out
    return out


# 原版 PlayerDataInitializer.CopyVariant 回退链：
# 1/2/3/4/8 复制 0 后覆盖自身差异层；5/6/7/9 复制 4 后覆盖自身差异层。
_VARIANT_PARENT = {1: 0, 2: 0, 3: 0, 4: 0, 8: 0,
                   5: 4, 6: 4, 7: 4, 9: 4}


def _load_layer(n: int, variant: int = 0) -> Image.Image | None:
    variant = int(variant)
    if variant:
        key = (variant, n)
        if key not in _EXTRA_LAYERS:
            p = os.path.join(paths.PLAYER_VARIANT_DIR,
                             "player_%d_%d.png" % (variant, n))
            im = None
            if os.path.isfile(p):
                try:
                    im = Image.open(p).convert("RGBA")
                except Exception:
                    im = None
            _EXTRA_LAYERS[key] = im
        got = _EXTRA_LAYERS[key]
        if got is not None:
            return got
        parent = _VARIANT_PARENT.get(variant)
        if parent is not None:
            return _load_layer(n, parent)
    return _base_layers().get(n)


def available() -> bool:
    base = _base_layers()
    return all(n in base for n in (3, 4, 6, 7, 8, 10, 11, 12))


def custom_available() -> bool:
    base = _base_layers()
    return available() and all(n in base for n in (0, 1, 2))


def _cell_raw(layer: int, col: int, row: int) -> Image.Image:
    im = _base_layers()[layer]
    return im.crop((col * FW, row * FH, col * FW + FW, row * FH + FH))


def _tint(im: Image.Image, rgb: tuple[int, int, int]) -> Image.Image:
    """逐通道乘以 Color（0~255 整数向下取整）：全图 C 层 multiply，
    40x56 帧比 split + 三次 point(lambda) 快约 8 倍，且像素结果逐位一致。"""
    rgb = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
    if rgb == (255, 255, 255):
        return im.copy()
    return ImageChops.multiply(im, Image.new("RGBA", im.size, rgb + (255,)))


@lru_cache(maxsize=512)
def _layer_source_variant(n: int, variant: int) -> int:
    """返回真正提供第 n 层贴图的变体号（无差异层时沿回退链归一）。

    10 个体型共用同一套头/眼/部分皮肤层；归一后 `_cell_t`/`_strip_t`
    的缓存可在不同体型缩略图之间复用，不必按 variant 重复染色合成。
    """
    v = int(variant)
    seen = set()
    while v:
        if v in seen:
            return 0
        seen.add(v)
        _load_layer(n, v)          # 触发读取并写入 _EXTRA_LAYERS
        if _EXTRA_LAYERS.get((v, n)) is not None:
            return v
        v = _VARIANT_PARENT.get(v, 0)
    return 0


@lru_cache(maxsize=1024)
def _cell_raw_src(n: int, col: int, row: int, src_variant: int) -> Image.Image:
    im = _load_layer(n, src_variant)
    if im is None:
        return Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
    return im.crop((col * FW, row * FH, col * FW + FW, row * FH + FH))


@lru_cache(maxsize=2048)
def _cell_t_src(n: int, col: int, row: int, rgb: tuple, src_variant: int) -> Image.Image:
    return _tint(_cell_raw_src(n, col, row, src_variant), rgb)


def _cell_t(n: int, col: int, row: int, rgb: tuple, variant: int = 0) -> Image.Image:
    return _cell_t_src(n, col, row, rgb, _layer_source_variant(n, variant))


@lru_cache(maxsize=1024)
def _strip_raw_src(n: int, row: int, src_variant: int) -> Image.Image:
    im = _load_layer(n, src_variant)
    if im is None:
        return Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
    y = row * FH
    got = im.crop((0, y, FW, y + FH))
    if got.width != FW or got.height != FH:
        fixed = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
        fixed.alpha_composite(got, (0, 0))
        got = fixed
    return got


@lru_cache(maxsize=2048)
def _strip_t_src(n: int, row: int, rgb: tuple, src_variant: int) -> Image.Image:
    return _tint(_strip_raw_src(n, row, src_variant), rgb)


def _strip_t(n: int, row: int, rgb: tuple, variant: int = 0) -> Image.Image:
    return _strip_t_src(n, row, rgb, _layer_source_variant(n, variant))


# --------------------------------------------------------------------------- #
# 发型
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1024)
def _hair_frame(style: int, row: int, alt: bool = False) -> Image.Image | None:
    """Player_Hair_N.png 是竖排 14 帧（40x784），行号 0..13 = 步行行号 - 6。

    alt=True 时优先读 Player_HairAlt_N.png（原版 hatHair 头饰发型）；
    缺文件回退普通 Player_Hair_N。
    """
    if style <= 0 or style > character.MAX_HAIR:
        return None
    candidates = []
    if alt:
        candidates.append(os.path.join(
            paths.PLAYER_HAIR_ALT_DIR, "player_hair_alt_%d.png" % int(style)))
    candidates.append(os.path.join(
        paths.PLAYER_HAIR_DIR, "player_hair_%d.png" % int(style)))
    p = next((x for x in candidates if os.path.isfile(x)), None)
    if p is None:
        return None
    try:
        im = Image.open(p).convert("RGBA")
    except Exception:
        return None
    row = max(0, min(13, int(row)))
    y = row * FH
    got = im.crop((0, y, FW, min(im.height, y + FH)))
    if got.width != FW or got.height != FH:
        fixed = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
        fixed.alpha_composite(got, (0, 0))
        got = fixed
    return got


def hair_available(style: int) -> bool:
    if style <= 0:
        return True
    return os.path.isfile(os.path.join(paths.PLAYER_HAIR_DIR, "player_hair_%d.png" % int(style)))


def back_hair_draw(style: int) -> bool:
    """Player.GetHairSettings 的 backHairDraw 条件（1.4.5.8）。"""
    n = int(style)
    flag = (n > 50 and (n < 56 or n > 63) and (n < 74 or n > 77)
            and (n < 88 or n > 89) and n != 94 and n != 100
            and n != 104 and n != 112 and n < 116)
    if n in (133, 134, 146, 162, 6):
        flag = True
    return flag


def _hair_tinted(style: int, row: int, color: tuple, front: bool,
                 alt: bool = False) -> tuple[Image.Image, tuple[int, int]] | None:
    frame = _hair_frame(style, row, bool(alt))
    if frame is None:
        return None
    if back_hair_draw(style):
        h = 26 if front else 54
    else:
        if not front:
            return None
        h = 54
    got = frame.crop((0, 0, FW, h))
    dx = dy = 0
    if style == 163:
        dy = -2
    elif style == 164:
        dx = -2
    return _tint(got, color), (dx, dy)


# --------------------------------------------------------------------------- #
# 原版护甲贴图（角色创建「类型」页的套装预览）
# --------------------------------------------------------------------------- #
# 原版 Player.GetHairSettings（1.4.5.8）：
#   头 12（泳装墨镜）= fullHair：正常 Player_Hair + 墨镜压在头发上；
#   头 15/190/289（礼帽/头纱/神圣头冠）= hatHair：Player_HairAlt 在前、头饰压在头发上；
#   头 3（银盔）两个列表都不在：不画头发，只画头盔。
ARMOR_FULL_HAIR_HEADS = frozenset((12,))
ARMOR_HAT_HAIR_HEADS = frozenset((15, 190, 289))
# PlayerDrawSet.missingHand：身体贴图不含手臂的套装（正装女礼服/男泳裤），
# 原版在盔甲之后仍画皮肤手臂 + 手（layer 7/5 与 7/9）。
ARMOR_MISSING_HAND_BODIES = frozenset((191, 199))
_ARMOR_CACHE: dict[tuple[str, int], Image.Image | None] = {}


def _armor_image(kind: str, idx: int) -> Image.Image | None:
    """读取原版护甲贴图：kind = head(竖排 20 帧) / body(9x4 合成图集) / legs(竖排 20 帧)。"""
    idx = int(idx)
    if idx <= 0:
        return None
    key = (kind, idx)
    if key in _ARMOR_CACHE:
        return _ARMOR_CACHE[key]
    fname = {"head": "head/armor_head_%d.png",
             "body": "body/armor_body_%d.png",
             "legs": "legs/armor_legs_%d.png"}.get(kind)
    im = None
    if fname:
        p = os.path.join(paths.PLAYER_ARMOR_DIR, fname % idx)
        if os.path.isfile(p):
            try:
                im = Image.open(p).convert("RGBA")
            except Exception:
                im = None
    _ARMOR_CACHE[key] = im
    return im


def _armor_strip(kind: str, idx: int, row: int) -> Image.Image | None:
    """头/腿护甲竖排贴图取一帧（40x56，越界补透明；原版头部会裁掉底部 4px）。"""
    im = _armor_image(kind, idx)
    if im is None:
        return None
    row = max(0, min(19, int(row)))
    y = row * FH
    got = im.crop((0, y, min(FW, im.width), min(im.height, y + FH)))
    if got.width != FW or got.height != FH:
        fixed = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
        fixed.alpha_composite(got, (0, 0))
        got = fixed
    if kind == "head":
        # DrawPlayer_21_Head: bodyFrame5.Height -= 4
        clipped = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
        clipped.alpha_composite(got.crop((0, 0, FW, FH - 4)), (0, 0))
        return clipped
    return got


def _armor_cell(idx: int, col: int, row: int) -> Image.Image | None:
    """躯干合成图集 Armor_Body_N（9列x4行，每格 40x56）取一格。"""
    im = _armor_image("body", idx)
    if im is None:
        return None
    col = max(0, int(col))
    row = max(0, int(row))
    x0, y0 = col * FW, row * FH
    if x0 >= im.width or y0 >= im.height:
        return None
    got = im.crop((x0, y0, min(im.width, x0 + FW), min(im.height, y0 + FH)))
    if got.width != FW or got.height != FH:
        fixed = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
        fixed.alpha_composite(got, (0, 0))
        got = fixed
    return got


# --------------------------------------------------------------------------- #
# 自定义角色（完整玩家分层）
# --------------------------------------------------------------------------- #
# Main.OffsetsPlayerHeadgear 的 Y 值 [2,2,2,2,2,2,2,0,0,0,2,2,2,2,0,0,0,2,2,2]，
# 躯干/手臂/肩部绘制时统一加 (OffsetsPlayerHeadgear[row].Y - 2)：
# 步行行 7/8/9/14/15/16 整体上移 2px，与头部帧纹理自带的上抬同步，避免脖子空洞。
HEADGEAR_BODY_DY = frozenset((7, 8, 9, 14, 15, 16))


def _put_shift(dst: Image.Image, src: Image.Image, dy: int = 0):
    """把 40x56 图层按垂直偏移 dy 叠到 dst 上（越界裁掉，支持负偏移）。"""
    if dy == 0:
        dst.alpha_composite(src)
        return
    x0 = 0
    y0 = max(0, dy)
    y1 = min(FH, FH + dy)
    if y1 <= y0:
        return
    piece = src.crop((0, y0 - dy, FW, y1 - dy))
    dst.alpha_composite(piece, (0, y0))


# 原版 useStyle==2（吃东西，1.4.5.8 Item.DefaultToFood → 苹果 4009）：
# Player.ItemCheck_ApplyUseStyle 把前后臂设为 composite arm，旋转 -π/2·direction，
# 伸缩档位随 itemAnimation 走 4 档（Full/ThreeQuarters/Quarter/None），
# PlayerDrawSet.UpdateCompositeArm 用 col7(前臂)/col8(后臂) 的 0..3 行。
# 旋转中心见 PlayerDrawLayers.GetCompositeOffset_*：前臂 (15,28)、后臂 (26,30)。
EAT_ARM_PIVOT_FRONT = (15.0, 28.0)
EAT_ARM_PIVOT_BACK = (26.0, 30.0)


def _rot_eat_cell(layer: int, col: int, row: int, rgb, variant: int,
                  pivot: tuple[float, float]) -> Image.Image:
    cell = _cell_t(layer, col, row, rgb, variant)
    # 原生朝右（direction=1）：原版 rotation = -π/2，在屏幕 y 向下坐标里
    # 是把下垂手臂抬向右侧，对应 Pillow 的逆时针 +90°。
    return cell.rotate(90, resample=Image.NEAREST, center=pivot)


@lru_cache(maxsize=512)
def _compose_custom_impl(hair: int, variant: int, male: bool,
                         hair_color: tuple, eye_color: tuple, skin_color: tuple,
                         shirt_color: tuple, under_color: tuple,
                         pants_color: tuple, shoes_color: tuple,
                         body_row: int, leg_row: int, hair_row: int,
                         front_col: int, front_row: int,
                         back_col: int, back_row: int,
                         torso_col: int, torso_row: int, eye_frame: int = 0,
                         armor_head: int = 0, armor_body: int = 0,
                         armor_legs: int = 0, eat_row: int = -1):
    back = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
    ah, ab, al = int(armor_head), int(armor_body), int(armor_legs)
    # 原版 Player.GetHairSettings：按头盔类型决定头发怎么画
    armor_hat_hair = ah in ARMOR_HAT_HAIR_HEADS       # Player_HairAlt
    armor_full_hair = ah in ARMOR_FULL_HAIR_HEADS     # 正常头发 + 墨镜
    armor_hides_hair = bool(ah) and not (armor_hat_hair or armor_full_hair)  # 银盔：不画发
    use_alt_hair = armor_hat_hair
    # 1. 后发垫底（DrawPlayer_01_BackHair）
    if not armor_hides_hair:
        bh = _hair_tinted(hair, hair_row, hair_color, front=False,
                          alt=use_alt_hair)
        if bh is not None:
            im, off = bh
            back.alpha_composite(im, off)

    female = not male
    dy = -2 if int(body_row) in HEADGEAR_BODY_DY else 0
    fem_dy = 2 if female else 0
    base_torso_row = int(torso_row) - fem_dy
    sh_col, sh_row = 0, base_torso_row + 1 + fem_dy
    bsh_col, bsh_row = 1, base_torso_row + 1 + fem_dy
    missing_hand = bool(ab) and ab in ARMOR_MISSING_HAND_BODIES

    # 2. 躯干皮肤 3（DrawPlayer_12_Skin_Composite，随头部摆动上移；护甲下仍画）
    _put_shift(back, _cell_t(3, torso_col, torso_row, skin_color, variant), dy)
    # 3. 腿：皮肤 10 始终垫底；DrawPlayer_13_Leggings 有护甲腿只画 ArmorLeg，
    #    否则再画裤子 11 → 鞋 12
    back.alpha_composite(_strip_t(10, leg_row, skin_color, variant))
    if al > 0:
        leg_a = _armor_strip("legs", al, leg_row)
        if leg_a is not None:
            back.alpha_composite(leg_a)
    else:
        back.alpha_composite(_strip_t(11, leg_row, pants_color, variant))
        back.alpha_composite(_strip_t(12, leg_row, shoes_color, variant))
    # 4. 后臂（DrawPlayer_12_SkinComposite_BackArmShirt）：
    #    有身体护甲时先垫皮肤 7/5（原版 missingArm 分支），不再画内衬袖 8 / 上衣袖 13，
    #    再按合成图集在背肩格/后臂格画护甲（DrawCompositeArmorPiece）
    if int(eat_row) >= 0:
        # 原版吃东西：后臂 composite 帧 col8 / 行=伸缩档位，绕 (26,30) 抬起
        er = int(eat_row)
        for n, rgb in ((7, skin_color), (5, skin_color),
                       (8, under_color), (13, shirt_color)):
            back.alpha_composite(_rot_eat_cell(
                n, 8, er, rgb, variant, EAT_ARM_PIVOT_BACK))
    elif ab > 0:
        for n, rgb in ((7, skin_color), (5, skin_color)):
            _put_shift(back, _cell_t(n, back_col, back_row, rgb, variant), dy)
        bsh = _armor_cell(ab, bsh_col, bsh_row)
        if bsh is not None:
            _put_shift(back, bsh, dy)
        barm = _armor_cell(ab, back_col, back_row)
        if barm is not None:
            _put_shift(back, barm, dy)
    else:
        for n, rgb in ((7, skin_color), (5, skin_color),
                       (8, under_color), (13, shirt_color)):
            _put_shift(back, _cell_t(n, back_col, back_row, rgb, variant), dy)
    # 5. 长外套下摆 14：仅 skinVariant 3/8/7，legFrame 行、上衣色（DrawPlayer_15_SkinLongCoat）
    if int(variant) in (3, 7, 8):
        back.alpha_composite(_strip_t(14, leg_row, shirt_color, variant))
    # 6. 躯干复合（DrawPlayer_17_TorsoComposite）：有护甲只画护甲躯干格，
    #    无护甲才画背肩 4/6 → 躯干 4/6
    if ab > 0:
        torso_a = _armor_cell(ab, torso_col, torso_row)
        if torso_a is not None:
            _put_shift(back, torso_a, dy)
    else:
        for n, rgb in ((4, under_color), (6, shirt_color)):
            _put_shift(back, _cell_t(n, bsh_col, bsh_row, rgb, variant), dy)
        for n, rgb in ((4, under_color), (6, shirt_color)):
            _put_shift(back, _cell_t(n, torso_col, torso_row, rgb, variant), dy)
    # 7. 头：皮肤 0 → 眼白 1（原版 Color.White）→ 瞳孔 2
    back.alpha_composite(_strip_t(0, body_row, skin_color, variant))
    back.alpha_composite(_strip_t(1, body_row, (255, 255, 255), variant))
    back.alpha_composite(_strip_t(2, body_row, eye_color, variant))
    # 7.1 原版 Player_*_15 眼皮层（PlayerDrawLayers.DrawPlayer_21_Head_TheFace_Eyelid）：
    # 睁眼 0 不画，半闭 1 / 闭眼 2 画对应行；按头部同等的 headgear 偏移（步行上抬行 -2）。
    if int(eye_frame) in (1, 2):
        lid = _load_layer(15, variant)
        if lid is not None:
            lid = lid.crop((0, int(eye_frame) * FH, FW, (int(eye_frame) + 1) * FH))
            _put_shift(back, _tint(lid, skin_color), dy)
    # 8. 前发（长后发只画顶部 26px，其余已在体后）；hatHair 用 PlayerHairAlt
    if not armor_hides_hair:
        fh = _hair_tinted(hair, hair_row, hair_color, front=True,
                          alt=use_alt_hair)
        if fh is not None:
            im, off = fh
            back.alpha_composite(im, off)
    # 8.1 头盔/头饰压在头发上方（DrawPlayer_21_Head 标准分支 4460/4542）
    if ah > 0:
        head_a = _armor_strip("head", ah, body_row)
        if head_a is not None:
            back.alpha_composite(head_a)

    # 9. 前肩 + 前臂单独一层（DrawPlayer_28_ArmOverItemComposite；工具夹在身体和前臂间）
    arm = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
    if int(eat_row) >= 0:
        er = int(eat_row)
        # 前肩仍是普通合成帧（body row3 → pt2=(0,1)），前臂 col7 / 行=伸缩档位
        for n, rgb in ((7, skin_color), (8, under_color),
                       (13, shirt_color), (6, shirt_color)):
            _put_shift(arm, _cell_t(n, sh_col, sh_row, rgb, variant), dy)
        for n, rgb in ((7, skin_color), (8, under_color),
                       (13, shirt_color), (6, shirt_color)):
            arm.alpha_composite(_rot_eat_cell(
                n, 7, er, rgb, variant, EAT_ARM_PIVOT_FRONT))
    elif ab > 0:
        # 原版 row0/6..19：compShoulderOverFrontArm=true →
        # 皮肤前臂 7 →（missingHand 手 9）→ 前臂护甲 → 前肩护甲
        _put_shift(arm, _cell_t(7, front_col, front_row, skin_color, variant), dy)
        if missing_hand:
            _put_shift(arm, _cell_t(9, front_col, front_row, skin_color, variant), dy)
        farm = _armor_cell(ab, front_col, front_row)
        if farm is not None:
            _put_shift(arm, farm, dy)
        fsh = _armor_cell(ab, sh_col, sh_row)
        if fsh is not None:
            _put_shift(arm, fsh, dy)
    else:
        # compShoulderOverFrontArm=true（步行 6..19 帧）：先前肩 7/8/13/6
        for n, rgb in ((7, skin_color), (8, under_color),
                       (13, shirt_color), (6, shirt_color)):
            _put_shift(arm, _cell_t(n, sh_col, sh_row, rgb, variant), dy)
        # 再前臂 7 → 8 → 13 → 6（正常无缺手时不画 9）
        for n, rgb in ((7, skin_color), (8, under_color),
                       (13, shirt_color), (6, shirt_color)):
            _put_shift(arm, _cell_t(n, front_col, front_row, rgb, variant), dy)
    return back, arm


def compose_custom_layers(appearance, body_row: int = 6, leg_row: int | None = None,
                          hair_row: int | None = None,
                          front_col: int | None = None, front_row: int = 0,
                          back_col: int | None = None, back_row: int | None = None,
                          torso_cell: tuple[int, int] | None = None,
                          eye_frame: int = 0, armor=None, eat_row: int = -1):
    """按 Character 合成任意一帧，返回 (身体+头+前发, 前臂) 两层 40x56。

    armor=(head, body, legs) 为原版护甲/头饰槽位号（0 表示空），仅角色创建预览传。
    """
    if appearance is None:
        appearance = character.current()
    if not custom_available():
        return None
    ap = appearance.sanitize() if hasattr(appearance, "sanitize") else appearance
    if leg_row is None:
        leg_row = body_row
    if hair_row is None:
        hair_row = max(0, body_row - 6)
    # 帧格：不指定手臂时按步行帧号查原版 COMPOSITE_FRONT
    if front_col is None:
        fc = COMPOSITE_FRONT.get(int(body_row), (3, 1))
        front_col, front_row = fc
        if back_col is None:
            back_col, back_row = front_col, front_row + 2
    if back_col is None:
        back_col = front_col
    if back_row is None:
        back_row = 2
    if torso_cell is None:
        torso_cell = (1, 0) if body_row == 5 else (0, 0)
    torso_col, torso_row = torso_cell
    # 原版 Player.Male 由 skinVariant 派生（不是独立字段）
    variant = int(ap.skin_variant)
    male = character.is_male_variant(variant)
    if not male:
        torso_row = min(3, torso_row + 2)
    c = ap.colors
    ah, ab, al = (0, 0, 0) if armor is None else tuple(int(x) for x in armor)
    return _compose_custom_impl(
        int(ap.hair), variant, bool(male),
        tuple(c["hair_color"]), tuple(c["eye_color"]), tuple(c["skin_color"]),
        tuple(c["shirt_color"]), tuple(c["under_shirt_color"]),
        tuple(c["pants_color"]), tuple(c["shoe_color"]),
        int(body_row), int(leg_row), int(hair_row),
        int(front_col), int(front_row), int(back_col), int(back_row),
        int(torso_col), int(torso_row), int(eye_frame),
        int(ah), int(ab), int(al), int(eat_row))


def compose_custom_frame(appearance, body_row: int = 6, leg_row: int | None = None,
                         hair_row: int | None = None,
                         front_col: int | None = None, front_row: int = 0,
                         back_col: int | None = None, back_row: int | None = None,
                         torso_cell: tuple[int, int] | None = None,
                         eye_frame: int = 0, armor=None) -> Image.Image | None:
    got = compose_custom_layers(appearance, body_row, leg_row, hair_row,
                                front_col, front_row, back_col, back_row, torso_cell,
                                eye_frame, armor)
    if got is None:
        return None
    back, arm = got
    # 一次 C 层 alpha_composite 合成，省掉 back.copy() 的整帧复制
    return Image.alpha_composite(back, arm)


# 宠物 26 帧 → 玩家分层参数
# 0-1 站立（原版 Player.cs：站定 bodyFrame.Y = 0、legFrame.Y = 0，不是行走行 6）、
# 2-13 行走（行 7..18）、14-19 挥手（站立 + 举手手臂）、
# 20-25 伸手/动作（沿用工具段默认前臂列）
IDLE_BODY_ROW = 0
WAVE_POSE_COLS = (3, 3, 4, 4)
DEFAULT_POSE_COLS = {20: 4, 21: 3, 22: 5, 23: 4, 24: 5, 25: 4}


def character_frame(appearance, frame_index: int, eye_frame: int = 0) -> Image.Image | None:
    """自定义外观的 26 帧整身帧（40x56）。eye_frame=原版 PlayerEyeHelper 选出的眼皮行。"""
    if appearance is None or not custom_available():
        return None
    idx = max(0, min(25, int(frame_index)))
    if idx <= 1:
        return compose_custom_frame(appearance, body_row=IDLE_BODY_ROW,
                                    eye_frame=eye_frame)
    if idx <= 13:
        row = 7 + (idx - 2) % 12
        return compose_custom_frame(appearance, body_row=row, eye_frame=eye_frame)
    if idx <= 19:
        col = WAVE_POSE_COLS[(idx - 14) % len(WAVE_POSE_COLS)]
        return compose_custom_frame(appearance, body_row=6,
                                    front_col=col, front_row=0,
                                    back_col=col, back_row=2,
                                    eye_frame=eye_frame)
    col = DEFAULT_POSE_COLS.get(idx, 4)
    return compose_custom_frame(appearance, body_row=6,
                                front_col=col, front_row=0,
                                back_col=col, back_row=2,
                                eye_frame=eye_frame)


def preview_row(appearance, row: int, armor=None) -> Image.Image | None:
    """角色创建预览：原版 UICharacter 按 6..19 行逐帧走（行-6 = 发型帧）。"""
    return compose_custom_frame(appearance, body_row=int(row), armor=armor)


# --------------------------------------------------------------------------- #
# 旧内置皮肤（未自定义）的玩家骨架：工具姿态仍用向导头 + 向导配色
# --------------------------------------------------------------------------- #
def _guide_head() -> Image.Image | None:
    """向导皮肤的头（帧内 y8..27 发+脸，原生朝左），Player_0 身体原生朝右。

    以前只裁 y<20（只有头发没有脸/下巴）导致内置皮肤的工具姿态头身分离；
    这里裁 y0..28 保留完整头部并水平翻成朝右，按原帧坐标贴回身体。
    """
    try:
        sheet = Image.open(paths.GUIDE_SHEET).convert("RGBA")
        head = sheet.crop((0, 0, FW, HEAD_ROWS))
        return head.transpose(Image.FLIP_LEFT_RIGHT)
    except Exception:
        return None


def _base_layers_guide(pose_col: int) -> tuple[Image.Image, Image.Image]:
    c = GUIDE_PALETTE
    back = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
    # 后臂（原版帧格 row=2，与当前姿势同列）
    back.alpha_composite(_tint(_cell_raw(7, pose_col, 2), c["skin"]))
    back.alpha_composite(_tint(_cell_raw(8, pose_col, 2), c["under"]))
    # 躯干皮肤 + 内衬 + 上衣
    back.alpha_composite(_tint(_cell_raw(3, 0, 0), c["skin"]))
    back.alpha_composite(_tint(_cell_raw(4, 0, 0), c["under"]))
    back.alpha_composite(_tint(_cell_raw(6, 0, 0), c["shirt"]))
    # 腿 + 裤子 + 鞋
    back.alpha_composite(_tint(_cell_raw(10, 0, 0), c["skin"]))
    back.alpha_composite(_tint(_cell_raw(11, 0, 0), c["pants"]))
    back.alpha_composite(_tint(_cell_raw(12, 0, 0), c["shoes"]))
    # 向导皮肤的头（头发+脸）
    head = _guide_head()
    if head is not None:
        back.alpha_composite(head, (0, 0))
    # 前臂皮肤 + 袖子（原版帧格 row=0）
    arm = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
    arm.alpha_composite(_tint(_cell_raw(7, pose_col, 0), c["skin"]))
    arm.alpha_composite(_tint(_cell_raw(8, pose_col, 0), c["under"]))
    return back, arm


def base_layers(pose_col: int, appearance=None, eye_frame: int = 0,
                use_current: bool = True) -> tuple[Image.Image, Image.Image] | None:
    """返回 (身体+头+前发, 前臂) 两层 40x56。

    原版 `DrawPlayer_28_ArmOverItemComposite` 是「前臂压在道具上面」：
    工具/钓竿/弓要夹在身体与这条前臂之间，手才会握住柄而不是被柄盖住。
    appearance 为空时看 character.current()：保存过自定义外观就按完整玩家
    分层（含发型/换色），否则走旧内置皮肤（向导头）。
    """
    if not available():
        return None
    if appearance is None and use_current:
        cur = character.current()
        if getattr(cur, "custom", False):
            appearance = cur
    if appearance is not None:
        got = compose_custom_layers(appearance, body_row=6,
                                    front_col=pose_col, front_row=0,
                                    back_col=pose_col, back_row=2,
                                    eye_frame=eye_frame)
        if got is not None:
            return got
    return _base_layers_guide(pose_col)


def _eat_layers_guide(eat_row: int) -> tuple[Image.Image, Image.Image]:
    """内置向导皮肤的原版吃东西姿态：躯干/头保持站立 + col7/col8 旋转臂。"""
    c = GUIDE_PALETTE
    er = max(0, min(3, int(eat_row)))
    back = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
    back.alpha_composite(_rot_eat_cell(7, 8, er, c["skin"], 0, EAT_ARM_PIVOT_BACK))
    back.alpha_composite(_rot_eat_cell(8, 8, er, c["under"], 0, EAT_ARM_PIVOT_BACK))
    back.alpha_composite(_tint(_cell_raw(3, 0, 0), c["skin"]))
    back.alpha_composite(_tint(_cell_raw(4, 0, 0), c["under"]))
    back.alpha_composite(_tint(_cell_raw(6, 0, 0), c["shirt"]))
    back.alpha_composite(_tint(_cell_raw(10, 0, 0), c["skin"]))
    back.alpha_composite(_tint(_cell_raw(11, 0, 0), c["pants"]))
    back.alpha_composite(_tint(_cell_raw(12, 0, 0), c["shoes"]))
    head = _guide_head()
    if head is not None:
        back.alpha_composite(head, (0, 0))
    arm = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
    arm.alpha_composite(_rot_eat_cell(7, 7, er, c["skin"], 0, EAT_ARM_PIVOT_FRONT))
    arm.alpha_composite(_rot_eat_cell(8, 7, er, c["under"], 0, EAT_ARM_PIVOT_FRONT))
    return back, arm


def eat_layers(eat_row: int, appearance=None, eye_frame: int = 0,
               use_current: bool = True) -> tuple[Image.Image, Image.Image] | None:
    """原版 useStyle==2 吃东西：返回 (身体+后臂, 前臂) 两层 40x56，原生朝右。

    eat_row 0..3 对应原版 CompositeArmStretchAmount.Full/ThreeQuarters/Quarter/None
    （PlayerDrawSet.UpdateCompositeArm 用 col7 前臂 / col8 后臂对应行）。
    """
    if not available():
        return None
    if appearance is None and use_current:
        cur = character.current()
        if getattr(cur, "custom", False):
            appearance = cur
    if appearance is not None:
        ap = appearance.sanitize() if hasattr(appearance, "sanitize") else appearance
        variant = int(ap.skin_variant)
        male = character.is_male_variant(variant)
        c = ap.colors
        torso_row = 0 if male else 2
        got = _compose_custom_impl(
            int(ap.hair), variant, bool(male),
            tuple(c["hair_color"]), tuple(c["eye_color"]), tuple(c["skin_color"]),
            tuple(c["shirt_color"]), tuple(c["under_shirt_color"]),
            tuple(c["pants_color"]), tuple(c["shoe_color"]),
            IDLE_BODY_ROW, IDLE_BODY_ROW, IDLE_BODY_ROW,
            0, 0, 0, 2, 0, torso_row, int(eye_frame), 0, 0, 0,
            max(0, min(3, int(eat_row))))
        if got is not None:
            return got
    return _eat_layers_guide(eat_row)


def base_frame(pose_col: int, appearance=None, eye_frame: int = 0) -> Image.Image | None:
    """合成一帧 40x56（未经过其它皮肤调色）。pose_col：3 抬手 / 4 身前 / 5 落下。"""
    got = base_layers(pose_col, appearance, eye_frame)
    if got is None:
        return None
    back, arm = got
    out = back.copy()
    out.alpha_composite(arm)
    return out


def eyelid_frame(variant: int = 0, frame: int = 2,
                 skin_rgb: tuple[int, int, int] | None = None) -> Image.Image | None:
    """原版 Player_*_15 眼皮层（1 列 3 行，40x56）。

    PlayerDrawLayers.DrawPlayer_21_Head_TheFace_Eyelid 用 EyeFrameToShow 选行；
    0 为空、1 是半眨、2 是闭眼。睡觉闭眼取第 2 行，颜色按原版 colorHead 叠肤色。
    """
    im = _load_layer(15, variant)
    if im is None:
        return None
    frame = max(0, min(2, int(frame)))
    got = im.crop((0, frame * FH, FW, (frame + 1) * FH))
    if skin_rgb is not None:
        got = _tint(got, skin_rgb)
    return got


def hand_pixel(pose_col: int) -> tuple[float, float] | None:
    """前臂 col 对应的手（拳头）在 40x56 帧里的像素中心，0~1 归一化。

    取该姿态前臂图层最靠前（朝右看是 x 最大）的一撮不透明像素的中心。
    给弓/箭挂点当参考，不靠肉眼猜。
    """
    if not available():
        return None
    arm = _cell_raw(7, pose_col, 0)
    bb = arm.getbbox()
    if not bb:
        return None
    x0, y0, x1, y1 = bb
    # 最靠右的一列不透明像素（前臂伸出去的手端）
    px = arm.load()
    best_x = x0
    ys = []
    for x in range(x1 - 1, x0 - 1, -1):
        col = [y for y in range(y0, y1) if px[x, y][3] > 128]
        if col:
            best_x = x
            ys = col
            break
    cy = sum(ys) / float(len(ys)) if ys else (y0 + y1) / 2.0
    return ((best_x + 0.5) / FW, (cy + 0.5) / FH)

# 原版 Player.MouthPosition（Terraria/Player.cs L4243-4265）：
#   spinningpoint = (direction * 8, gravDir * -4)
#   MouthPosition = RotatedRelativePoint(MountedCenter) + spinningpoint.RotatedBy(fullRotation)
# 站立（gravDir=1, fullRotation=0）时：
#   MountedCenter 在 40x56 帧坐标 = (20, 31)（hitbox 20x42 居中）
#   朝右 dir=+1 → (28, 27)；朝左镜像为 (12, 27)。
# 食物粒子（Player.ItemCheck_EmitFoodParticles L48408）与手持物位置都直接吃
# 这个 MouthPosition，不再用帧 0/19 差分或自算脸部像素。
MOUTH_FRAME_CENTER = (20.0, 31.0)


def mouth_pixel(direction: int = 1) -> tuple[float, float]:
    """原版 MouthPosition 在 40x56 帧内的像素坐标（站立朝上）。"""
    cx, cy = MOUTH_FRAME_CENTER
    return (round(cx + 8.0 * (1 if direction >= 0 else -1), 6), round(cy - 4.0, 6))


MOUTH_PIXEL = mouth_pixel(1)  # (28.0, 27.0)，保留名字兼容旧测试
