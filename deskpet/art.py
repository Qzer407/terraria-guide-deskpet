# -*- coding: utf-8 -*-
"""桌宠角色：底层是《泰拉瑞亚》玩家，向导只是其中一款皮肤。

内置皮肤（向导 / 霜色 / 赤岩）平时用 40x56、竖排 26 帧的皮肤帧表：
    0-1    站立
    2-13   行走循环（左右跑就用这套）
    14-19  挥手
    20-25  伸手/动作（其中 21-24 的工具动作改由玩家分层骨架合成）

挥斧/挖矿/持钓竿/持弓这些动作走 `player_rig` 的原版玩家分层与手臂姿势，
不再借向导 NPC 的抬手帧；AI 与数值仍按玩家口径。
另外两套内置配色由原表在 HSV 空间派生，自定义皮肤放在 assets/skins 下。
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

import deskpet.appearances as appearances
import deskpet.character as character
import deskpet.paths as paths
import deskpet.player_rig as player_rig
import deskpet.skins as skins

BASE = 64.0             # 画布基准（**游戏像素**）：56/0.875 = 64，一帧角色高 56 格像素
MEASURE = 240           # 量手心/嘴用的放大画布（坐标最后都除以它归一化，跟密度无关）
SS = 3

SHEET_PATH = paths.GUIDE_SHEET
BOW_PATH = paths.WOODEN_BOW
APPLE_PATH = paths.APPLE
BED_PATH = paths.BED
LOOT_PATHS = paths.LOOT

FW, FH = 40, 56
N_FRAMES = 26
# 射箭用的持弓帧。原版向导没有射箭动作，只能借「递东西」那几帧：
#   17 手掌张开横伸（不像握弓）、21 手举到脸侧且**嘴是张开的**（和站立帧差 406 像素，
#   一射箭就换表情）、22 握拳在胸前、23 拳头到腰侧、24 更低。
# 取 22：握着拳、位置在胸口不高、脸和站立帧逐像素一致。
ATTACK_FRAME = 22

# 弓按原版 1:1：源图 16x32，和 56 高的立绘同一把尺子（0.571 倍身高）。
# 以前缩到 28 是怕顶到画布边，那时画布还是 240 的老尺子；现在画布 64 游戏像素，不需要。
# 箭长在 config.ARROW_DRAW（游戏像素），projectile 直接用它。
BOW_SRC_H = 32          # 弓长（源图像素）

# 持弓锚点的手工标定（归一化，按立绘正方形边长）。不填就用 hand_tip 自动找。
# 帧 22 自动找到的拳头在 (0.259, 0.495)，和脸的下沿一样高（脸在画布上 y34-44），
# 拿它当弓心等于把弓举到下巴；手工压到 0.56，弓就落在胸口偏下，
# x 留在 0.262 不动 —— 再往右弓弧会切到脸，往左就成了「弓飘在身体外面」。
# 原版玩家分层 col5（持握姿态）前臂最靠外的手端在 40x56 帧的
# (31.5, 35.0)px → 在 64px 画布里（身体 x=12, y=10）是 (43.5, 45)px；
# 归一化时 y 先扣掉 render 后面单独加的那 2px 脚底偏移。
HAND_OVERRIDE = {ATTACK_FRAME: (43.5 / 64.0, 43.0 / 64.0)}

# --------------------------------------------------------------------------- #
# 砍树：铜斧 + 森林树
# --------------------------------------------------------------------------- #
AXE_PATH = paths.COPPER_AXE

AXE_SRC_H = 28          # 铜斧整张原图 32x28，和 56 高的立绘同一把尺子（1:1）
# 原版挥工具（ItemCheck_ApplyUseStyle 的 useStyle==1）不靠手位贴点，
# 而是按「玩家 40x56 帧本地坐标 + 整张物品原图左下角为原点 + 旋转公式」摆：
#   itemRotation = (itemAnimation/itemAnimationMax - 0.5) * (-dir) * 3.5 - dir * 0.3
# 手位表（21→24）只负责身体/手臂姿势；道具位置和角度完全走原版公式。
# 原版整张物品图尺寸（heldItemFrame.Width/Height），位置分档全靠这几个数。
CHOP_FRAMES = (21, 22, 23, 24)
# 四帧采样在原版挥动进度里的位置（itemAnimation/itemAnimationMax，从 1 走到 0）。
# 8fps 四帧对应斧子 30 tick（0.5s）挥动的 4 个采样窗中心：0.875、0.625、0.375、0.125。
SWING_T = {21: 0.875, 22: 0.625, 23: 0.375, 24: 0.125}

FORMS = {
    "ash": dict(name="玩家", label="玩家"),
    "snow": dict(name="霜色", label="霜色"),
    "peach": dict(name="赤岩", label="赤岩"),
}
FORM_ORDER = ("ash", "snow", "peach")
LEGACY_FORMS = {"light": "ash", "dark": "ash", "demon": "snow"}

RECOLOR = {
    "ash": dict(dh=0, ds=1.0, dv=1.0),
    "snow": dict(dh=0, ds=0.20, dv=1.10),
    "peach": dict(dh=-8, ds=0.85, dv=1.12),
}

OUTLINE = (150, 106, 58, 255)

_SHEETS: dict[str, Image.Image] = {}


def _recolor(im: Image.Image, dh=0, ds=1.0, dv=1.0) -> Image.Image:
    alpha = im.split()[3]
    hsv = im.convert("HSV")
    px = hsv.load()
    w, h = hsv.size
    for y in range(h):
        for x in range(w):
            hh, ss, vv = px[x, y]
            px[x, y] = ((hh + dh) % 256, min(255, int(ss * ds)),
                        min(255, int(vv * dv)))
    out = hsv.convert("RGBA")
    out.putalpha(alpha)
    return out


_SKIN_FORMS: dict[str, dict] | None = None


def skin_forms() -> dict[str, dict]:
    """assets/skins 下扫出来的皮肤（启动扫一次就够，加皮肤要重启）。"""
    global _SKIN_FORMS
    if _SKIN_FORMS is None:
        _SKIN_FORMS = skins.scan()
    return _SKIN_FORMS


def all_forms() -> list:
    """皮肤菜单的全部选项：三个内置皮肤 + 自定义皮肤，顺序稳定。"""
    out = [(k, FORMS[k]["label"]) for k in FORM_ORDER]
    for k, v in skin_forms().items():
        out.append((k, v["label"]))
    return out


def form_ok(key: str) -> bool:
    return (key in FORMS or key in skin_forms()
            or appearances.has_form(key))


def sheet(form: str = "ash") -> Image.Image:
    if appearances.is_form(form):
        # 「我的外观」档案：和文件夹分层皮肤共用原版 26 帧预合成表
        prof = appearances.character_for_form(form)
        if prof is not None and player_rig.custom_available():
            if form not in _SHEETS:
                out = Image.new("RGBA", (FW, FH * N_FRAMES), (0, 0, 0, 0))
                for i in range(N_FRAMES):
                    im = player_rig.character_frame(prof, i, eye_frame=0)
                    if im is not None:
                        out.alpha_composite(im, (0, i * FH))
                _SHEETS[form] = out
            return _SHEETS[form]
        form = "ash"
    if form not in FORMS:
        # 原版玩家分层档案的文件夹皮肤：按 26 帧预合成一张兼容旧接口的帧表
        prof = skins.profile(form)
        if prof is not None and player_rig.custom_available():
            if form not in _SHEETS:
                out = Image.new("RGBA", (FW, FH * N_FRAMES), (0, 0, 0, 0))
                for i in range(N_FRAMES):
                    im = player_rig.character_frame(prof, i, eye_frame=0)
                    if im is not None:
                        out.alpha_composite(im, (0, i * FH))
                _SHEETS[form] = out
            return _SHEETS[form]
        # 旧帧表皮肤：直接用它自己的图，不做调色
        got = skins.load(form)
        if got is not None:
            _SHEETS[form] = got
            return got
        form = "ash"
    if form not in _SHEETS:
        base = Image.open(SHEET_PATH).convert("RGBA")
        kwargs = RECOLOR[form]
        _SHEETS[form] = base if form == "ash" else _recolor(base, **kwargs)
    return _SHEETS[form]


def _appearance_for(form: str = "ash"):
    """当前皮肤对应的原版玩家档案：自定义外观档案 / 玩家皮肤 / 文件夹分层皮肤。"""
    if appearances.is_form(form):
        return appearances.character_for_form(form)
    if form == "ash":
        return character.current()
    if form in FORMS:
        return None
    return skins.profile(form)


def _custom_active(form: str = "ash") -> bool:
    # 「我的外观」char:<id>：注册表里有档案就启用原版玩家分层。
    # 「玩家」皮肤：旧低层入口/兼容逻辑用 current().custom；霜色/赤岩是独立旧配色。
    # 文件夹皮肤：skin.json 带 character 档案则走同一套原版玩家分层。
    if not player_rig.custom_available():
        return False
    if appearances.is_form(form):
        return appearances.character_for_form(form) is not None
    if form == "ash":
        return bool(getattr(character.current(), "custom", False))
    if form in FORMS:
        return False
    return _appearance_for(form) is not None


def _appearance_tag(form: str = "ash"):
    ap = _appearance_for(form)
    if ap is None:
        return None
    return (int(ap.hair), int(ap.skin_variant), bool(ap.male),
            tuple(tuple(ap.colors[k]) for k in character.COLOR_KEYS))


def invalidate_appearance() -> None:
    """换角色外观后清掉所有外观相关缓存。

    `_RIGS/_RIG_LAYERS` 的 key 已带外观 tag，这里一并清掉更稳；
    睡觉帧、拳头/嘴部锚点历史上是全局单例缓存，不清会沿用上一版外观。
    """
    _RIGS.clear()
    _RIG_LAYERS.clear()
    _EAT_LAYERS.clear()
    _SLEEP_FRAMES.clear()
    _HANDS.clear()
    _MOUTHS.clear()
    for k in [k for k in _SHEETS if appearances.is_form(k)]:
        _SHEETS.pop(k, None)


def invalidate_skins() -> None:
    """重新扫描 assets/skins（测试或运行时加皮肤后调用）。"""
    global _SKIN_FORMS
    _SKIN_FORMS = None
    try:
        skins.invalidate_cache()
    except Exception:
        pass
    invalidate_appearance()


def _frame_source(index: int, form: str = "ash", eye_frame: int = 0):
    """返回 (原图, 素材是否原本朝右)。

    向导皮肤帧表来自 NPC 立绘，原生朝左；
    保存过自定义外观的 Player_0 分层、以及默认 21–24 帧的玩家骨架
    都来自原版 Player_0 贴图（PlayerDrawSet：direction=1 不翻转），原生朝右。
    render() 必须按这个基准决定是否镜像，不能一律当作朝左。
    """
    index = max(0, min(N_FRAMES - 1, int(index)))
    # 保存过「角色外观」：整身走原版玩家分层（含发型/肤色/衣服颜色/体型）
    if _custom_active(form):
        got = player_rig.character_frame(_appearance_for(form), index, eye_frame=eye_frame)
        if got is not None:
            return got, True
    # 21–24 是工具/持弓/吃东西等动作帧：内置皮肤改用原版玩家分层骨架，
    # 不再用向导 NPC 的抬手帧；取不到分层素材时退回原图。
    pose = player_rig.DEFAULT_POSES.get(index)
    if pose is not None:
        got = rig_frame(pose, form, eye_frame=eye_frame)
        if got is not None:
            return got, True
    return sheet(form).crop((0, index * FH, FW, (index + 1) * FH)), False


def frame(index: int, form: str = "ash", eye_frame: int = 0) -> Image.Image:
    return _frame_source(index, form, eye_frame)[0]


_RIGS: dict[tuple, Image.Image] = {}
_RIG_LAYERS: dict[tuple, tuple[Image.Image, Image.Image]] = {}
_EAT_LAYERS: dict[tuple, tuple[Image.Image, Image.Image]] = {}


def rig_layers(pose_col: int, form: str = "ash", eye_frame: int = 0):
    """(身体+头(+前发), 前臂) 两层原版玩家分层。"""
    custom = _custom_active(form)
    if form not in FORMS and not custom:
        return None
    eye_frame = int(eye_frame) if custom else 0
    key = (int(pose_col), form, _appearance_tag(form) if custom else None, eye_frame)
    got = _RIG_LAYERS.get(key)
    if got is not None:
        return got
    # custom=False（霜色/赤岩/旧帧表皮肤）必须显式禁止 base_layers 回读面板自定义
    # 外观，否则换到霜色后工具姿态仍会被玩家外观覆盖。
    pair = player_rig.base_layers(
        int(pose_col),
        appearance=_appearance_for(form) if custom else None,
        eye_frame=eye_frame,
        use_current=custom)
    if pair is None:
        return None
    back, arm = pair
    if form in FORMS and form != "ash" and not custom:
        kw = RECOLOR[form]
        back = _recolor(back, **kw)
        arm = _recolor(arm, **kw)
    _RIG_LAYERS[key] = (back, arm)
    return _RIG_LAYERS[key]


def eat_rig_layers(eat_row: int, form: str = "ash", eye_frame: int = 0):
    """原版 useStyle==2 吃东西的两层（身体+后臂, 前臂），40x56 原生朝右。"""
    custom = _custom_active(form)
    if form not in FORMS and not custom:
        return None
    eye_frame = int(eye_frame) if custom else 0
    er = max(0, min(3, int(eat_row)))
    key = (er, form, _appearance_tag(form) if custom else None, eye_frame)
    got = _EAT_LAYERS.get(key)
    if got is not None:
        return got
    pair = player_rig.eat_layers(
        er,
        appearance=_appearance_for(form) if custom else None,
        eye_frame=eye_frame,
        use_current=custom)
    if pair is None:
        return None
    back, arm = pair
    if form in FORMS and form != "ash" and not custom:
        kw = RECOLOR[form]
        back = _recolor(back, **kw)
        arm = _recolor(arm, **kw)
    _EAT_LAYERS[key] = (back, arm)
    return _EAT_LAYERS[key]


def rig_frame(pose_col: int, form: str = "ash", eye_frame: int = 0) -> Image.Image | None:
    """原版玩家分层合成的工具/持弓姿态帧（40x56）。

    内置皮肤与带 character 档案的文件夹皮肤走原版玩家分层；只有旧 skin.png
    帧表皮肤返回 None，让调用方退回它自己的帧表。朝左/朝右由 render 统一镜像。
    """
    custom = _custom_active(form)
    if form not in FORMS and not custom:
        return None
    eye_frame = int(eye_frame) if custom else 0
    key = (int(pose_col), form, _appearance_tag(form) if custom else None, eye_frame)
    got = _RIGS.get(key)
    if got is not None:
        return got
    pair = rig_layers(int(pose_col), form, eye_frame=eye_frame)
    if pair is None:
        return None
    back, arm = pair
    base = back.copy()
    base.alpha_composite(arm)
    _RIGS[key] = base
    return base


def action_pose(frame_index: int, axe: bool = False, pick: bool = False,
                rod: bool = False, bow: bool = False,
                staff: bool = False) -> int | None:
    """工具/持弓/挥杖动作该用哪一列原版玩家手臂；None=不是这类动作。"""
    if bow:
        return player_rig.BOW_POSE
    if rod:
        return player_rig.HOLD_POSE
    if axe or pick or staff:
        return player_rig.SWING_POSES.get(int(frame_index))
    return None


_BOWS: dict[tuple, Image.Image] = {}


def bow_image(h: int, flip: bool) -> Image.Image:
    """原版木弓（16x32）。原图弓身凸向右、弦在左，也就是箭朝右射；
    所以角色朝左时要把弓反过来，朝右时用原图。"""
    h = max(6, int(h))
    key = (h, flip)
    got = _BOWS.get(key)
    if got is not None:
        return got
    im = Image.open(BOW_PATH).convert("RGBA")
    k = h / float(im.height)
    im = im.resize((max(3, int(im.width * k)), h), Image.NEAREST)
    if not flip:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    _BOWS[key] = im
    return im


# --------------------------------------------------------------------------- #
# 原版玩家持工具 / 挥工具（useStyle == 1）几何
# --------------------------------------------------------------------------- #
# 整张物品原图尺寸 = 原版 heldItemFrame.Width/Height。原版的分档公式拿这两个数
# 去判断位置；本地钓竿图是 48x48 裁掉上 4 行、下 2 行透明边的 48x42，
# 摆之前补回 48x48，原点和分档才能和原版对上。
TOOL_FRAME = {"axe": (32, 28), "pick": (32, 32), "rod": (48, 48),
              "staff": (38, 38)}
TOOL_PATH = {"axe": paths.COPPER_AXE, "pick": paths.COPPER_PICKAXE,
             "rod": paths.WOOD_FISHING_POLE, "staff": paths.FINCH_STAFF}
_FULL_TOOLS: dict[tuple, Image.Image] = {}


def full_tool_image(kind: str, k: float) -> Image.Image:
    """整张原版物品图缩到 k 倍（k=1 时就是像素原尺寸，含透明留边）。"""
    key = (kind, round(k, 4))
    got = _FULL_TOOLS.get(key)
    if got is not None:
        return got
    im = Image.open(TOOL_PATH[kind]).convert("RGBA")
    if kind == "rod" and im.size == (48, 42):
        full = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
        full.paste(im, (0, 4))
        im = full
    w = max(3, int(round(im.width * k)))
    h = max(3, int(round(im.height * k)))
    if im.size != (w, h):
        im = im.resize((w, h), Image.NEAREST)
    _FULL_TOOLS[key] = im
    return im


def use_swing_pose(kind: str, t: float, d: int) -> tuple[float, float, float]:
    """原版 ItemCheck_ApplyUseStyle 的 useStyle==1 分支。

    返回 (帧本地 itemLocation.X, itemLocation.Y, itemRotation 弧度)。
    帧本地坐标 = 玩家 40x56 帧左上角为原点；玩家碰撞箱宽 20、高 42，
    position 对应帧本地 (10, 14)，Center.X = 20。
    原版 t = itemAnimation/itemAnimationMax，从 1（起手）走到 0（收势）。
    d = +1 朝右 / -1 朝左。itemRotation 正值在屏幕坐标里是顺时针。
    """
    w, h = TOOL_FRAME[kind]
    if t >= 2.0 / 3.0:                       # 起手：itemAnimation >= max*2/3
        num6 = 6.0
        if w > 32:
            num6 = 14.0
        if w >= 48:
            num6 = 18.0
        if w >= 52:
            num6 = 24.0
        if w >= 64:
            num6 = 28.0
        if w >= 92:
            num6 = 38.0
        x = 20.0 - (w * 0.5 - num6) * d
        ny = 10.0
        if h > 52:
            ny = 12.0
        if h > 64:
            ny = 14.0
        y = 14.0 + ny
    elif t >= 1.0 / 3.0:                     # 中段
        num5 = 10.0
        if w > 32:
            num5 = 18.0
        if w >= 52:
            num5 = 24.0
        if w >= 64:
            num5 = 28.0
        if w >= 92:
            num5 = 38.0
        x = 20.0 + (w * 0.5 - num5) * d
        ny = 10.0
        if h > 32:
            ny = 8.0
        if h > 52:
            ny = 12.0
        if h > 64:
            ny = 14.0
        y = 14.0 + ny
    else:                                     # 收势：punch down
        num4 = 10.0
        if w > 32:
            num4 = 14.0
        if w >= 52:
            num4 = 24.0
        if w >= 64:
            num4 = 28.0
        if w >= 92:
            num4 = 38.0
        x = 20.0 + (w * 0.5 - num4) * d
        y = 14.0 + 24.0
    theta = (t - 0.5) * (-d) * 3.5 - d * 0.3
    return x, y, theta


def use_hold_pose(kind: str, d: int) -> tuple[float, float, float]:
    """原版 ItemCheck_ApplyHoldStyle 的 holdStyle==1（木钓竿）持握：
    X = Center.X + int(宽度*0.18)*dir（48 宽 → ±8），Y = pos.Y+24+4
    → 帧本地 y = 14+24+4 = 42；itemRotation = 0。"""
    return 20.0 + 8.0 * d, 42.0, 0.0


def tool_draw(kind: str, k: float, d: int,
              t: float | None) -> tuple[Image.Image, float, float]:
    """按原版几何摆好一件工具，返回 (旋转后的整图, 图内 itemLocation 像素坐标)。

    t=None 表示空闲持握（当前只有钓竿有 holdStyle=1）；否则 t 是原版
    itemAnimation/itemAnimationMax（1→0）。
    """
    im = full_tool_image(kind, k)
    w, h = im.size
    if d > 0:                                # 朝右：原图，原点 = 整图左下角
        px, py = 0.0, float(h)
    else:                                    # 朝左：整图水平镜像，原点 = 镜像图右下角
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
        px, py = float(w), float(h)
    if t is None:
        _, _, theta = use_hold_pose(kind, d)
    else:
        _, _, theta = use_swing_pose(kind, t, d)
    if abs(theta) < 1e-4:
        return im, px, py
    pil_angle = -math.degrees(theta)         # SpriteBatch 正值顺时针，PIL 正值逆时针
    rot = im.rotate(pil_angle, resample=Image.NEAREST, expand=True)
    cx, cy = w / 2.0, h / 2.0
    dx, dy = px - cx, py - cy
    a = math.radians(pil_angle)
    nx = dx * math.cos(a) + dy * math.sin(a) + rot.width / 2.0
    ny = -dx * math.sin(a) + dy * math.cos(a) + rot.height / 2.0
    return rot, nx, ny


# --------------------------------------------------------------------------- #
# 钓鱼 / 挖矿：木钓竿 + 铜镐
# --------------------------------------------------------------------------- #
ROD_PATH = paths.WOOD_FISHING_POLE
PICK_PATH = paths.COPPER_PICKAXE

# 两件道具都是「原版物品图、和 56 高的立绘同一把尺子」：竿 42 高、镐 32 高。
ROD_SRC_H = 42
PICK_SRC_H = 32

# 原版木钓竿竿尖：整张 48x48 原图的 (47, 11)（裁剪版 48x42 的 (47, 7)）。
# 鱼线从这端牵出去，不是从顶上那团绿叶。
ROD_TIP_FULL = (47.0, 11.0)


def rod_tip(size: int, flip: bool, pad_x: int = 0, pad_top: int = 0,
            frame_index: int = 22) -> tuple:
    """竿梢在**这张立绘图**里的坐标（原点 = 立绘图左上角）。

    和 render 放钓竿用同一套原版 holdStyle==1 几何（帧本地 pivot
    = (20+8*dir, 42)，整张 48x48 原图左下角为原点，rotation=0），
    所以线头永远落在竿尖上。
    """
    size = int(max(24, size))
    d = 1 if flip else -1
    body_h = size * 0.875
    k = body_h / FH
    iw = max(1, int(round(FW * k)))
    ih = max(1, int(round(FH * k)))
    foot = int(round(2.0 * size / BASE))
    body_x = (size - iw) // 2
    body_y = size - ih + foot
    fx, fy, _ = use_hold_pose("rod", d)
    # 原点落在 (body_x + fx*k, body_y + fy*k)；竿尖相对原点：x = dir*47*k，y = (11-48)*k
    tx = body_x + fx * k + d * ROD_TIP_FULL[0] * k + pad_x
    ty = body_y + fy * k + (ROD_TIP_FULL[1] - TOOL_FRAME["rod"][1]) * k + pad_top
    return (tx, ty)


_TREES: dict[tuple, Image.Image] = {}

# 原版森林树是三段拼出来的（跟游戏里渲染树的办法一模一样）：
#   树冠 tree_top.png  82x82，底部自带一小节树干（x=32..47）
#   树干 tree_trunk.png 14x16，一节一节往上摞
#   树枝 tree_branch.png 84x42，中间穿过树干、两边各伸一根带叶的枝
TREE_W = 84                     # 树枝最宽，画布就按它定
TREE_TOP_H = 82                 # 树冠高
TREE_TRUNK_TOP = 76             # 树冠里树干从 y=76 往下伸
TREE_TRUNK_X = (34, 48)         # 树干在图里的横向范围（14 宽，居中对齐树冠那节）
# 树枝挂在哪几层（y，从树冠底往下）：原版高树就是零星两三根，不是一层一层对称
TREE_BRANCH_YS = (104, 166)
# 斧头咬在树干上的高度（离树根多少游戏像素）。
# 原版砍树是把准星放在**树干最底下那一格**：wiki 明说「砍在最底下那层中央的
# 图格上会摧毁整棵树」，攻略也让人「left-click on the BASE of a tree」。
TREE_HIT_UP = 32
# 裂纹表 TileCracks.png：4 行 x 6 列、每帧 18x18，行号越大裂纹越密；
# 砍树 13 击按 1/4/7/10 斧推进到第 0/1/2/3 行的现成裂纹帧上
# （不挖树干像素、不画裂痕线）。挖矿 3 镐同样直接用这 4 档。
CRACK_FRAME = 18
CRACK_ROW = (0, 1, 2, 3)


def _tall_tree(game_h: int) -> Image.Image:
    """按原版规则拼一棵森林树，`game_h` 是想要的游戏像素高度（16 格 = 256）。

    跟游戏渲染树的顺序一样：先把树干一节一节摞到底，再挂树枝，最后把树冠
    盖在顶端（树冠底部自带一截树干，正好接上）。树干底格左右各贴一片官方
    斜根帧，就是原版树落地处向两侧伸出去的短根。树宽 84、树冠 82，比例原版。
    """
    h = max(TREE_TOP_H, int(game_h))
    trunk = Image.open(paths.TREE_TRUNK).convert("RGBA")
    branch = Image.open(paths.TREE_BRANCH).convert("RGBA")
    root_l = Image.open(paths.TREE_ROOT_L).convert("RGBA")
    root_r = Image.open(paths.TREE_ROOT_R).convert("RGBA")
    top = Image.open(paths.TREE_TOP).convert("RGBA")
    if top.width != 82:
        top = top.resize((82, 82), Image.NEAREST)

    out = Image.new("RGBA", (TREE_W, h), (0, 0, 0, 0))
    # 1. 树干：从树冠里那一节一直铺到最底
    y = TREE_TRUNK_TOP
    while y < h:
        out.alpha_composite(trunk, (TREE_TRUNK_X[0], y))
        y += trunk.height
    # 2. 根部：底格左右各贴一片官方斜根帧（现成 tile，不镜像、不画形）
    out.alpha_composite(root_l, (TREE_TRUNK_X[0] - 16, h - root_l.height))
    out.alpha_composite(root_r, (TREE_TRUNK_X[1], h - root_r.height))
    # 3. 树枝：原版是左右不对称的零星几根 —— 相邻两根一正一反
    for i, by in enumerate(TREE_BRANCH_YS):
        if by + branch.height > h:
            continue
        part = branch if i % 2 == 0 else branch.transpose(Image.FLIP_LEFT_RIGHT)
        out.alpha_composite(part, (0, by))
    # 4. 树冠压在最上面（居中 1px）
    out.alpha_composite(top, ((TREE_W - top.width) // 2, 0))
    return out


_MINE_TILES: dict[tuple, Image.Image] = {}


def mine_tile(kind: str, k: float = 1.0, crack: int = 0) -> Image.Image:
    """原版矿块图块（16x16 游戏像素）+ 原版 TileCracks 裂纹，按 k 最近邻放大。

    kind: "stone" 对应 Tiles_1 左上角 16x16 实心石块；
          "copper_ore" 对应 Tiles_7 左上角 16x16 铜矿块。
    crack: 0 无裂纹，1~4 取 TileCracks 对应行。两行都是原版现成贴图，
    不画任何程序图形。
    """
    kind = "copper_ore" if kind == "copper_ore" else "stone"
    crack = max(0, min(int(crack), len(CRACK_ROW)))
    key = (kind, crack)
    im = _MINE_TILES.get(key)
    if im is None:
        path = paths.COPPER_ORE_TILE if kind == "copper_ore" else paths.STONE_TILE
        im = Image.open(path).convert("RGBA")
        if im.size != (16, 16):
            im = im.crop((0, 0, 16, 16))
        if crack > 0:
            frame = _crack_frame(crack).crop((1, 1, 17, 17))
            im = im.copy()
            im.alpha_composite(frame)
        _MINE_TILES[key] = im
    if abs(k - 1.0) < 1e-6:
        return im
    edge = max(6, int(round(16 * k)))
    return im.resize((edge, edge), Image.NEAREST)


_CRACK_FRAMES: dict[int, Image.Image] = {}


def _crack_frame(damage: int) -> Image.Image:
    """裂纹表里对应强度那一档的现成帧（18x18），按 damage 缓存。"""
    row = CRACK_ROW[min(max(damage, 1), len(CRACK_ROW)) - 1]
    got = _CRACK_FRAMES.get(row)
    if got is not None:
        return got
    sheet = Image.open(paths.CRACK_SHEET).convert("RGBA")
    got = sheet.crop((0, row * CRACK_FRAME, CRACK_FRAME, row * CRACK_FRAME + CRACK_FRAME))
    _CRACK_FRAMES[row] = got
    return got


def _apply_cracks(im: Image.Image, damage: int) -> Image.Image:
    """在被砍树干格上叠加原版现成裂纹帧。

    原版被砍时方块和树表面是叠一层裂纹贴图（1.3 更新日志：「There are now
    visible cracks shown on solid blocks and trees when they have been hit」），
    树干本身保持完整 —— 这里只做叠加，不挖树干像素、也不用代码画裂痕线。
    """
    if damage <= 0:
        return im
    out = im.copy()
    frame = _crack_frame(damage)
    x = (TREE_TRUNK_X[0] + TREE_TRUNK_X[1]) // 2 - CRACK_FRAME // 2
    y = im.height - TREE_HIT_UP - CRACK_FRAME // 2
    out.alpha_composite(frame, (x, y))
    return out


def tree_art(game_h: int, k: float = 1.0, damage: int = 0) -> Image.Image:
    """原版树，按游戏像素 1:1 画：`game_h` 是想要的游戏像素高度（16 格 = 256）。

    先按游戏像素接好、叠裂纹，最后一次性按 k 最近邻放大到桌面像素 ——
    顺序换过来（先放大再叠裂纹）裂纹边缘就会糊。
    """
    game_h = max(TREE_TOP_H // 2, int(game_h))
    key = (game_h, int(damage))
    got = _TREES.get(key)
    if got is not None:
        im = got
    else:
        im = _apply_cracks(_tall_tree(game_h), int(damage))
        _TREES[key] = im
    if abs(k - 1.0) < 1e-6:
        return im
    size = (max(6, int(round(im.width * k))), max(8, int(round(im.height * k))))
    return im.resize(size, Image.NEAREST)


def tree_image(h: int) -> Image.Image:
    """老接口：按桌面像素高度直接给图（不带裂纹），留着给测试和预览用。"""
    h = max(24, int(h))
    got = _TREES.get(("h", h))
    if got is not None:
        return got
    im = _tall_tree(h)
    _TREES[("h", h)] = im
    return im


def render(
    form: str = "ash",
    frame_index: int = 0,
    size: int = int(BASE),
    flip: bool = False,
    squash: float = 1.0,
    lean: float = 0.0,
    legs: float = 0.0,
    curl: float = 0.0,
    roll: float = 0.0,
    sx_mul: float = 1.0,
    hold: bool = False,
    bow: bool = False,
    axe: bool = False,
    rod: bool = False,
    pick: bool = False,
    staff: bool = False,
    pad_x: int = 0,
    pad_top: int = 0,
    pad_bottom: int = 0,
    eye_frame: int = 0,
    eat_row: int | None = None,
    **legacy,
) -> Image.Image:
    """把某一帧画成 size x size 的透明立绘（脚底对齐）。

    pad_x / pad_top 是给挥斧多留的画布（像素）：立绘那 64x64 的一格里塞不下
    28 像素长的原版斧子，绕握把一抡就出格。砍树时窗口临时加宽这么些像素，
    身体位置不变，斧子才有地方甩。
    """
    size = int(max(24, size))
    pad_x = max(0, int(pad_x))
    pad_top = max(0, int(pad_top))
    pad_bottom = max(0, int(pad_bottom))
    # 工具/持弓姿态：用原版玩家分层骨架合成的手臂，不再借向导 NPC
    # 的 21–24 帧“抬手/指手”。其它动作仍走当前皮肤的 26 帧表。
    eat_pair = None
    pose = action_pose(frame_index, axe=axe, pick=pick, rod=rod, bow=bow,
                       staff=staff)
    src = None
    if eat_row is not None:
        eat_pair = eat_rig_layers(int(eat_row), form, eye_frame=eye_frame)
        if eat_pair is not None:
            src = eat_pair[0]
            native_right = True
    if src is None:
        src = rig_frame(pose, form, eye_frame=eye_frame) if pose is not None else None
    if src is not None:
        native_right = True          # 玩家骨架 / Player_0 分层默认朝右（direction=1 不翻转）
    else:
        src, native_right = _frame_source(frame_index, form, eye_frame)

    # flip 表示「最终希望朝右」（不是字面镜像开关）：朝左时 flip=False。
    # 朝右素材（玩家分层/自定义外观）要朝左才镜像；朝左素材（向导帧表）要朝右才镜像。
    mirror = (not flip) if native_right else bool(flip)

    body_h = size * 0.875          # 人物高度占比（窗口上方留气泡空间）
    sy = (1.10 if hold else squash) * (1.0 - 0.26 * curl)
    sy = max(0.55, min(1.35, sy))
    k = body_h / FH * sy

    w = max(1, int(round(FW * k * sx_mul * (1.0 + 0.14 * curl))))
    h = max(1, int(round(FH * k)))
    img = src.resize((w, h), Image.NEAREST)

    if mirror:
        img = img.transpose(Image.FLIP_LEFT_RIGHT)

    # 前臂要压在道具上层（原版 DrawPlayer_28_ArmOverItemComposite）：
    # 先在道具绘制前把前臂单独留出来，最后再盖上去，手才真正握着柄。
    front_src = None
    front_pair = eat_pair if eat_pair is not None else (
        rig_layers(pose, form, eye_frame=eye_frame) if pose is not None else None)
    if front_pair is not None:
        front_src = front_pair[1].resize((w, h), Image.NEAREST)
        if mirror:
            front_src = front_src.transpose(Image.FLIP_LEFT_RIGHT)

    if abs(roll) > 0.2:
        sw, sh = max(1, int(w * 0.75)), max(1, int(h * 0.75))
        body = img.resize((sw, sh), Image.BOX).rotate(roll, resample=Image.NEAREST)
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        canvas.alpha_composite(body, ((size - body.width) // 2,
                                      size - body.height - int(1.07 * size / BASE)))
        return canvas

    ang = -(lean * 0.9)
    if abs(ang) > 0.2:
        img = img.rotate(ang, resample=Image.NEAREST, center=(w / 2, h - 1))

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    x = (size - img.width) // 2
    # 原版 56 高的帧里，脚只画到第 54 行、底部 2 行是空的。照这张图往画布上一贴，
    # 脚下就会空出 2 游戏像素（缩放越大越明显，k=4.95 时正好 10 桌面像素，看着像浮空）。
    # 把身体整体下移这 2 像素：空行掉到画布外被裁掉，脚底正落在 size 底边 = 落脚线。
    foot = int(round(2.0 * size / BASE))
    y = size - img.height - int(abs(legs) * 2.4 * size / BASE) + foot
    canvas.alpha_composite(img, (x, y))

    if eat_pair is not None:
        # 原版 useStyle==2 吃东西：Player.ItemCheck_ApplyUseStyle 按 itemAnimation
        # 分 4 档设 num15=8/6/4/2，itemLocation = MountedCenter +
        # ((num15+10-heldW/2)*direction, heldH/2-4)，原点 (0/heldW, heldH)。
        # 帧内 MountedCenter=(20,31)；苹果素材 24x26（宽=heldW 高=heldH）。
        er = max(0, min(3, int(eat_row)))
        num15 = (8, 6, 4, 2)[er]
        k_t = h / float(FH)
        aim = apple_image(max(6, int(round(26 * k_t))))
        loc_y = 31 + (26 / 2 - 4)          # 40
        if mirror:
            loc_x = 20 - (num15 + 10 - 24 / 2)   # 22 - num15
            ax = int(round(x + loc_x * k_t)) - aim.width
            aim = aim.transpose(Image.FLIP_LEFT_RIGHT)
        else:
            loc_x = 20 + (num15 + 10 - 24 / 2)   # 18 + num15
            ax = int(round(x + loc_x * k_t))
        ay = int(round(y + loc_y * k_t)) - aim.height
        canvas.alpha_composite(aim, (ax, ay))

    if bow:
        # 原版做法：道具和角色用同一个像素密度（弓源图 16x32，身高三帧高 56），
        # 锚点是手心 —— 弓的中心压在拳头上，而不是按固定偏移挂在腰侧。
        bh = max(8, int(round(BOW_SRC_H * (img.height / float(FH)))))
        bim = bow_image(bh, flip)
        hxn, hyn = hand_tip(frame_index, form)
        if mirror:
            hxn = 1.0 - hxn
        bx = int(round(hxn * size - bim.width / 2))
        by = int(round(hyn * size - bim.height / 2)) + foot
        bx = max(0, min(bx, size - bim.width))
        by = max(0, min(by, size - bim.height + foot))
        canvas.alpha_composite(bim, (bx, by))

    if pad_x or pad_top or pad_bottom:
        # 只在挥道具时铺：身体留在原处（左右各加 pad_x、顶上多 pad_top、
        # 脚底下面多 pad_bottom —— 那一条是给镐头挥到地面线以下用的）
        big = Image.new("RGBA", (size + 2 * pad_x, size + pad_top + pad_bottom),
                        (0, 0, 0, 0))
        big.alpha_composite(canvas, (pad_x, pad_top))
        canvas = big

    # 手上的道具：严格照原版 useStyle==1 / holdStyle==1 的坐标和旋转公式摆，
    # 不再按「标定的拳头像素」挂（手位帧只决定身体/手臂的姿势）。
    kind = ("axe" if axe else ("pick" if pick else ("rod" if rod
                                                     else ("staff" if staff else None))))
    if kind is not None:
        d = 1 if flip else -1
        k_tool = img.height / float(FH)
        if kind == "rod":
            t = None
            fx, fy, _theta = use_hold_pose(kind, d)
        else:
            t = SWING_T.get(frame_index, 0.0)
            fx, fy, _theta = use_swing_pose(kind, t, d)
        tim, pvx, pvy = tool_draw(kind, k_tool, d, t)
        # 原版 itemLocation 是原点落点：帧本地 (x,y) 映射到立绘画布上就是
        # 身体帧左上角 (x, y) + 帧本地坐标*k；再减去原图内原点位置得到贴图左上角。
        ax = int(round(x + fx * k_tool + pad_x - pvx))
        ay = int(round(y + fy * k_tool + pad_top - pvy))
        m = max(tim.width, tim.height)
        layer = Image.new("RGBA", (canvas.width + 2 * m, canvas.height + 2 * m), (0, 0, 0, 0))
        layer.alpha_composite(canvas, (m, m))
        layer.alpha_composite(tim, (m + ax, m + ay))
        canvas = layer.crop((m, m, m + canvas.width, m + canvas.height))

    if front_src is not None:
        canvas.alpha_composite(front_src, (x + pad_x, y + pad_top))

    return canvas


# --------------------------------------------------------------------------- #
# 睡觉：原版的床 + 躺上去的人
# --------------------------------------------------------------------------- #
# 床的原版贴图是 64x32（4x2 格）：原图床头板在右（x58-63 一整条），枕头在右上，
# 被面从 y=10 起，底下的木架从 y=20 起；render_lie 里镜像到床头朝左。
# 躺下的人背要落在被面上（y≈11）。
BED_SURFACE_Y = 11

_BEDS: dict[int, Image.Image] = {}


def bed_image(width: int) -> Image.Image:
    """原版「已放置的床」按最近邻放大到指定宽度。"""
    width = max(24, int(width))
    got = _BEDS.get(width)
    if got is not None:
        return got
    im = Image.open(BED_PATH).convert("RGBA")
    k = width / float(im.width)
    im = im.resize((width, max(8, int(round(im.height * k)))), Image.NEAREST)
    _BEDS[width] = im
    return im


def lie_metrics(size: int = int(BASE)) -> dict:
    """躺姿的几何量（都按画布像素）：床宽高、被面高度、人长、人厚、1 游戏像素多大。

    **人躺下和站着一样大**：站立时 1 帧像素 = `size*0.875/56`（render 里的 body_h/FH），
    躺下就用同一个 `unit`，不再按床宽反推 —— 之前取 `bed_w/64` 把床钉在 68% 画布宽，
    人只能跟着缩到站立的 0.68 倍，看着就是「一睡觉就变小了一个号」。

    代价是床必须跟着长：原版床 64x32，按同一个 unit 就是 64*unit 宽 = **一整个画布宽**。
    这是原版的真实比例（床只比人长一点），要人不变小，床就没有更小的余地。
    可见身体只占帧里的 46x26（帧 40x56 四周有透明边），躺下来就是 46/64 床宽长、
    26/64 厚，不是把内容拉满整帧。
    """
    size = int(max(24, size))
    unit = size * 0.875 / FH          # 和站立同一个缩放（render 的 k）
    bed_w = max(24, int(round(64 * unit)))
    bed_h = max(8, int(round(32 * unit)))
    surface = bed_h * ((32 - BED_SURFACE_Y) / 32.0)
    src = frame(0, "ash")
    cbox = src.getbbox() or (0, 0, FW, FH)
    return dict(bed_w=bed_w, bed_h=bed_h, surface=surface, unit=unit,
                body_len=(cbox[3] - cbox[1]) * unit,
                body_t=(cbox[2] - cbox[0]) * unit,
                head_pad=cbox[1] * unit,
                head_len=HEAD_LEN * unit)


# 头的可见长度（游戏像素）：帧里 y 8..20 是帽子+脸，转过来就是床头的这一截。
HEAD_LEN = 12

# 躺下时整体再往下压多少（游戏像素）。只把「头的最低点」贴到被面时，头是个圆弧，
# 后脑那一片还悬着 2~3 个像素的空气，看着就是整个人浮在床上；压 2 像素正好让后脑
# 压到枕头，代价是躯干往被子里陷 3 个多像素（原版睡着的人本来也是陷在被子里的）。
# 5.6 是现场手调后定下来的值，直接固化为默认，不再提供微调入口。
LIE_SINK_DEFAULT = 5.6
LIE_SINK = LIE_SINK_DEFAULT

_SLEEP_FRAMES: dict[tuple, Image.Image] = {}


# 眼白竖条在帧里的固定位置（x0, y0, x1, y1）。三配色共用同一张帧表，眼位一致。
EYE_BOX = (18, 20, 19, 23)


def sleeping_frame(form: str = "ash", closed: bool = True,
                   eye_frame: int | None = None) -> Image.Image:
    """睡觉躺着用的那一帧。原版 PlayerEyeHelper.InBed：睁眼 0 / 半闭 1 / 闭眼 2。

    自定义玩家走原版 Player_*_15 眼皮层对应行；旧向导帧表没有眼皮层，
    仍在固定眼框盒填肤色并压一条深色眼缝（只有闭眼档）。
    """
    custom = _custom_active(form)
    if eye_frame is None:
        eye_frame = 2 if closed else 0
    eye_frame = max(0, min(2, int(eye_frame)))
    closed = eye_frame == 2
    key = (form, eye_frame, _appearance_tag(form) if custom else None)
    got = _SLEEP_FRAMES.get(key)
    if got is not None:
        return got
    im = frame(0, form).copy()
    if custom:
        ap = _appearance_for(form)
        if eye_frame in (1, 2) and ap is not None:
            lid = player_rig.eyelid_frame(ap.skin_variant, eye_frame,
                                          tuple(ap.colors["skin_color"]))
            if lid is not None:
                im.alpha_composite(lid)
        # 自定义外观的 Player_0 分层原生朝右；render_lie 的旋转按朝左素材写，先翻成朝左。
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    elif closed:
        px = im.load()
        w, h = im.size
        x0, y0, x1, y1 = EYE_BOX
        # 肤色取头区亮色众数；眼眶深色取眼框周边暗部众数，都取不到再回退默认色
        face = [px[x, y] for y in range(0, 28) for x in range(w)
                if px[x, y][3] > 200 and sum(px[x, y][:3]) > 330]
        skin = max(set(face), key=face.count) if face else (239, 132, 90, 255)
        darks = [px[x, y] for x in range(max(0, x0 - 2), min(w, x1 + 3))
                 for y in range(max(0, y0 - 2), min(h, y1 + 3))
                 if px[x, y][3] > 200 and sum(px[x, y][:3]) < 330]
        lid = max(set(darks), key=darks.count) if darks else OUTLINE
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                px[x, y] = skin
        for x in range(x0, x1 + 1):
            px[x, y1] = lid
    _SLEEP_FRAMES[key] = im
    return im


def _lowest_row_upto(im: Image.Image, x_end: int) -> int:
    """图里 x < x_end 这一截最下面那个不透明像素的 y（没有就退回图高）。"""
    px = im.load()
    w, h = im.size
    lowest = 0
    for x in range(0, max(1, min(w, x_end))):
        for y in range(h - 1, -1, -1):
            if px[x, y][3] > 40:
                lowest = max(lowest, y)
                break
    return lowest if lowest else h


def render_lie(form: str = "ash", size: int = int(BASE), breath: float = 0.0,
               with_bed: bool = True, closed: bool = True,
               eye_frame: int | None = None) -> Image.Image:
    """躺着睡：床贴底，床头（枕头）朝左，人物头朝左、脸朝上压在被面上。

    位置照原版：帧的头端对齐床头，帧顶那 8 像素透明边保下来，
    可见的脑袋就正好落在枕头上（不是顶到床头板）；脚端同样留出帧底的 2 像素
    加床尾余量，脚不碰床尾。**头下沿压到被面上 1 像素**——原帧里头的背沿比躯干
    背沿靠里 4 个像素，按整体贴被面会让人头悬空，所以对齐基准取「头」而不是「全身」，
    代价是躯干往被子里陷 2 个像素，看着像陷进枕头里。

    `with_bed=False` 只出人（测试要量人的位置和长短，床铺在底下会把 bbox 撑满）。
    """
    size = int(max(24, size))
    m = lie_metrics(size)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bed_x = (size - m["bed_w"]) // 2
    if with_bed:
        # 原版贴图床头板和枕头都在右边，这里镜像到左边
        bed = bed_image(m["bed_w"]).transpose(Image.FLIP_LEFT_RIGHT)
        canvas.alpha_composite(bed, (bed_x, size - bed.height))

    src = sleeping_frame(form, closed=closed, eye_frame=eye_frame)
    k = m["unit"]          # 床上 1 像素 = 帧里 1 像素，整帧等比，不单拉内容
    body = src.resize((max(1, int(round(FW * k))), max(1, int(round(FH * k)))),
                      Image.NEAREST)
    # 先顺时针转（头朝右、鼻子朝上），再水平镜像成头朝左、鼻子仍朝上。
    # 直接逆时针转会把鼻尖转进枕头里（正面立绘的鼻子在脸偏左，转了 90° 就朝下）。
    body = body.rotate(-90, expand=True, resample=Image.NEAREST)
    body = body.transpose(Image.FLIP_LEFT_RIGHT)
    box = body.getbbox()
    if box:
        body = body.crop(box)

    # 被面离画布底有多高；按「头这一截的底沿」对齐，让脑袋压在枕头上
    surface_y = size - m["surface"]
    head_bottom = _lowest_row_upto(body, int(round(m["head_len"])))
    gap = body.height - head_bottom          # 头底沿到图片底边的距离
    bottom = int(round(surface_y - 1 + gap + m["unit"] * LIE_SINK + breath))
    # 帧的头端贴床头：可见脑袋从帧顶那 8 像素透明边之后开始
    x = bed_x + int(round(m["head_pad"]))
    canvas.alpha_composite(body, (x, bottom - body.height))
    return canvas


_APPLES: dict[int, Image.Image] = {}


def apple_image(size: int = 26) -> Image.Image:
    """投喂用的苹果：原版图标 assets/food/apple/apple.png（24x26）。
    size 是画出来的**高度**（游戏像素），原版 1:1 就是 26。
    按最近邻缩放，跟角色立绘一个路数，不做插值以免糊掉像素边。"""
    size = max(6, int(size))
    got = _APPLES.get(size)
    if got is not None:
        return got
    im = Image.open(APPLE_PATH).convert("RGBA")
    k = size / float(im.height)
    w = max(2, int(round(im.width * k)))
    im = im.resize((w, size), Image.NEAREST)
    _APPLES[size] = im
    return im


_LOOT: dict[tuple[str, int], Image.Image] = {}


def loot_image(kind: str, size: int) -> Image.Image:
    """掉落物图标：钱币 / 苹果 / 鱼 / 木匣 / 石头 / 铜矿 / 墓碑物品，原版素材最近邻缩放。"""
    size = max(8, int(size))
    key = (kind, size)
    got = _LOOT.get(key)
    if got is not None:
        return got
    im = Image.open(LOOT_PATHS.get(kind, LOOT_PATHS["coin"])).convert("RGBA")
    k = size / float(max(im.width, im.height))
    w = max(2, int(round(im.width * k)))
    h = max(2, int(round(im.height * k)))
    im = im.resize((w, h), Image.NEAREST)
    _LOOT[key] = im
    return im


_HANDS: dict[tuple, tuple[float, float]] = {}


def _rig_hand_canvas(pose_col: int) -> tuple[float, float] | None:
    """把玩家前臂层的手端本地坐标换算成立绘正方形归一化坐标。"""
    hp = player_rig.hand_pixel(int(pose_col))
    if hp is None:
        return None
    size = MEASURE
    body_h = size * 0.875
    k = body_h / FH
    w = FW * k
    x0 = (size - w) // 2
    h = FH * k
    foot = int(round(2.0 * size / BASE))
    y_top = size - h + foot
    return ((x0 + hp[0] * FW * k) / size, (y_top + hp[1] * FH * k) / size)


def hand_tip(frame: int, form: str = "ash") -> tuple[float, float]:
    """拳头位置（归一化 0-1，按立绘正方形边长算）。

    自定义玩家（含带 character 档案的文件夹皮肤）优先取原版前臂层手端；
    旧向导皮肤没有分层手位，再按肤色像素质心找。
    """
    custom = _custom_active(form)
    if not custom and frame in HAND_OVERRIDE:
        return HAND_OVERRIDE[frame]
    tag = _appearance_tag(form) if custom else None
    key = (int(frame), form, tag)
    if key in _HANDS:
        return _HANDS[key]

    if custom:
        rig_hand = _rig_hand_canvas(player_rig.BOW_POSE)
        if rig_hand is not None:
            _HANDS[key] = rig_hand
            return rig_hand

    im = render(form, frame, size=MEASURE).convert("RGBA")
    px = im.load()

    def skin(p):
        r, g, b = p[0], p[1], p[2]
        return p[3] > 200 and r > 190 and 90 < g < 170 and 50 < b < 120

    top = int(MEASURE * 0.36)
    pts = [(x, y) for y in range(top, MEASURE) for x in range(MEASURE) if skin(px[x, y])]
    if not pts:
        _HANDS[key] = (0.27, 0.62)
        return _HANDS[key]
    pts.sort()
    x0, y0 = pts[0]
    blob = [(x, y) for x, y in pts if abs(x - x0) < 26 and abs(y - y0) < 26]
    cx = sum(p[0] for p in blob) / len(blob)
    cy = sum(p[1] for p in blob) / len(blob)
    _HANDS[key] = (cx / float(MEASURE), cy / float(MEASURE))
    return _HANDS[key]


_MOUTHS: dict[tuple, tuple[float, float]] = {}


def _rig_point_canvas(px: float, py: float) -> tuple[float, float]:
    """40x56 帧内像素坐标 → 立绘画布归一化坐标（原生朝右、未镜像）。"""
    size = MEASURE
    body_h = size * 0.875
    k = body_h / FH
    w = FW * k
    x0 = (size - w) // 2
    h = FH * k
    foot = int(round(2.0 * size / BASE))
    y_top = size - h + foot
    return ((x0 + px * k) / size, (y_top + py * k) / size)


def mouth_point(form: str = "ash") -> tuple[float, float]:
    """嘴的位置（归一化 0-1，按立绘正方形边长算，坐标系朝左）。

    自定义玩家（含带 character 档案的文件夹皮肤）没有原版嘴层：用原版站立
    头层的固定面部几何（眼位/脸前突）直接换算锚点，不再做帧 0/19 差分——
    那会把手部像素混进来。旧向导皮肤表才保留帧 0/19 差分。
    """
    custom = _custom_active(form)
    key = (form, _appearance_tag(form)) if custom else (form, None)
    if key in _MOUTHS:
        return _MOUTHS[key]
    if custom:
        px, py = player_rig.mouth_pixel()
        nx, ny = _rig_point_canvas(px, py)
        # mouth_point 的约定是「朝左立绘」坐标；原生玩家素材朝右，x 镜像回来。
        _MOUTHS[key] = (1.0 - nx, ny)
        return _MOUTHS[key]
    closed = render(form, 0, size=MEASURE).convert("RGB")
    opened = render(form, 19, size=MEASURE).convert("RGB")
    pc, po = closed.load(), opened.load()
    xs, ys = [], []
    for y in range(MEASURE):
        for x in range(MEASURE):
            c, o = pc[x, y], po[x, y]
            if abs(c[0] - o[0]) + abs(c[1] - o[1]) + abs(c[2] - o[2]) > 36:
                xs.append(x)
                ys.append(y)
    if xs:
        _MOUTHS[key] = (sum(xs) / len(xs) / float(MEASURE),
                        sum(ys) / len(ys) / float(MEASURE))
    else:
        _MOUTHS[key] = (0.435, 0.548)
    return _MOUTHS[key]



def render_spark(size: int = 22, color=(255, 226, 140, 255)) -> Image.Image:
    """切换配色时的光点。"""
    px = size * SS
    k = px / 100.0
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    star = []
    for i in range(8):
        ang = i * math.pi / 4
        rr = 48 if i % 2 == 0 else 14
        star.append((50 + rr * math.cos(ang), 50 + rr * math.sin(ang)))
    d.polygon([(x * k, y * k) for x, y in star], fill=color)
    return img.resize((size, size), Image.LANCZOS)


# ---------------- 原版粒子贴图（Dust.png / Rain.png） ---------------- #
# Dust.png：1000x120。图集按 10x10 的格子摆，格子里只有左上 8x8 是内容，
# 右边和下边各留 2px 间隔 —— 也就是说 **每格就是一颗 dust，没有逐帧动画**。
# 原版活动是「sprite 缩小 + 渐隐 + 漂移」，不是播帧；播不同格子会把颜色播花。
DUST_CW, DUST_CH = 8, 8          # 单颗 dust 的内容尺寸
DUST_CELL = 10                   # 图集里的格子步长
DUST_COLS = 100                  # 每行 100 颗，12 行共 1200 颗
# 行 0 里的两种棕色：Dirt（0）与木材那一路（7）—— 砍树碎屑用它们
DUST_WOOD = (0, 7)

_DUST_SRC = None
_DUST_IMGS: dict = {}


def dust_sprite(type_id: int, k: float = 1.0) -> Image.Image:
    """Dust.png 的第 `type_id` 颗（0..1199），返回按 k 放大的 PIL 图。"""
    global _DUST_SRC
    key = (int(type_id), round(float(k), 3))
    got = _DUST_IMGS.get(key)
    if got is not None:
        return got
    if _DUST_SRC is None:
        _DUST_SRC = Image.open(paths.DUST_SHEET).convert("RGBA")
    row, col = divmod(int(type_id), DUST_COLS)
    x0 = col * DUST_CELL + 1
    y0 = row * DUST_CELL + 1
    cell = _DUST_SRC.crop((x0, y0, x0 + DUST_CW, y0 + DUST_CH))
    w = max(1, int(round(DUST_CW * k)))
    h = max(1, int(round(DUST_CH * k)))
    im = cell.resize((w, h), Image.NEAREST)
    _DUST_IMGS[key] = im
    return im


# Rain.png：168x42，42 根雨丝并排，每根 2x42 的格子、间隔 2px。
# 排法是「每 3 根一组、同一种颜色」—— 实测组内三根的实际长度是 20 / 30 / 40
# 行，正好对应原版降雨的三档强弱（小雨 / 常规 / 暴雨，wiki：三档只是画面差别）。
# 组与组之间换的是颜色：1.4 起「雨取所在群落水的颜色」，所以 14 组 = 14 种水色，
# 第 0 组是森林水色（普通蓝雨）。**不裁不压**，长度直接用原版的 20/30/40。
RAIN_CW, RAIN_CH, RAIN_PITCH = 2, 42, 4
RAIN_SPRITES = 42
RAIN_LENS = (20, 30, 40)         # 组内三档：小雨 / 常规 / 暴雨
RAIN_BLUE = (0, 1)               # 第 0 组 = 森林水色，只取「小雨 20 / 常规 30」两根
                                 # （40 那根是暴雨档，桌宠 64×90 的窗里顶到脸上了）
_RAIN_SRC = None
_RAIN_IMGS: dict = {}


def rain_sprite(index: int, k: float = 1.0) -> Image.Image:
    """Rain.png 的第 `index` 根雨丝（0..41）原样取出，按 k 放大。

    长度不重压：原版就是 20/30/40 三种，桌宠窗口里 20 那根最轻。
    """
    global _RAIN_SRC
    idx = int(index) % RAIN_SPRITES
    key = (idx, round(float(k), 3))
    got = _RAIN_IMGS.get(key)
    if got is not None:
        return got
    if _RAIN_SRC is None:
        _RAIN_SRC = Image.open(paths.RAIN_SHEET).convert("RGBA")
    x0 = idx * RAIN_PITCH
    # 组内第 0/1/2 根分别是 20/30/40 行，尾巴是透明的，按实际长度裁掉
    body = RAIN_LENS[idx % 3]
    cell = _RAIN_SRC.crop((x0, 0, x0 + RAIN_CW, body))
    w = max(1, int(round(RAIN_CW * k)))
    h = max(1, int(round(body * k)))
    im = cell.resize((w, h), Image.NEAREST)
    _RAIN_IMGS[key] = im
    return im






