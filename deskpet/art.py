# -*- coding: utf-8 -*-
"""桌宠角色：《泰拉瑞亚》向导（The Guide）。

素材是游戏原版精灵表 assets/characters/guide/guide_sheet.png —— 40x56 一帧、竖排 26 帧：
    0-1    站立
    2-13   行走循环（左右跑就用这套）
    14-19  挥手
    20-25  伸手/动作
所以移动时是真正的"泰拉瑞亚式"迈步动画，而不是整张图平移。

另外三套配色由原表在 HSV 空间派生。
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

import deskpet.paths as paths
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
HAND_OVERRIDE = {ATTACK_FRAME: (0.262, 0.560)}

# --------------------------------------------------------------------------- #
# 砍树：铜斧 + 森林树
# --------------------------------------------------------------------------- #
AXE_PATH = paths.COPPER_AXE

AXE_SRC_H = 28          # 铜斧源图 32x28，和 56 高的立绘同一把尺子（1:1）
# 斧子握在柄尾：图里斧柄从左下 (2,26) 斜到右上 (17,9)，刃在右上。
# 拳头抓在柄的最后 8% 处，也就是 (0.16, 0.80) —— 比原来抓在柄中间那版
# 少露半截柄在拳头外面，挥起来才像「人手一支斧」，而不是「斧子插在胸上」。
AXE_GRIP = (0.16, 0.80)

# 玩家挥斧：四帧，手位 21 → 22 → 23 → 24 一路往下走（0.379 → 0.560 → 0.625 → 0.692），
# 斧头同时绕握把往下扫 145°，是一条连续的弧，不再是「举—劈—收」那种来回摆。
# 帧位来自角色表本身，所以换任何皮肤（同一套 40x56x26 帧）挥出来都是同一套动作。
CHOP_FRAMES = (21, 22, 23, 24)
# 每帧斧子的旋转角（度，正 = 斧刃往身前压）。
# 抬手那帧斧刃立在头顶前上方，落斧两帧扫过胸前，收势压到膝下。
CHOP_AXE = {
    21: -5.0,
    22: 50.0,
    23: 100.0,
    24: 140.0,
}

FORMS = {
    "ash": dict(name="向导", label="向导"),
    "snow": dict(name="霜色向导", label="霜色向导"),
    "peach": dict(name="赤岩向导", label="赤岩向导"),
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
    """配色菜单的全部选项：三个内置配色 + 自定义皮肤，顺序稳定。"""
    out = [(k, FORMS[k]["label"]) for k in FORM_ORDER]
    for k, v in skin_forms().items():
        out.append((k, v["label"]))
    return out


def form_ok(key: str) -> bool:
    return key in FORMS or key in skin_forms()


def sheet(form: str = "ash") -> Image.Image:
    if form not in FORMS:
        # 自定义皮肤：直接用它自己的图，不做调色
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


def frame(index: int, form: str = "ash") -> Image.Image:
    index = max(0, min(N_FRAMES - 1, int(index)))
    return sheet(form).crop((0, index * FH, FW, (index + 1) * FH))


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


_AXES: dict[tuple, tuple] = {}


def axe_image(h: int, flip: bool, angle: float = 0.0) -> tuple[Image.Image, tuple]:
    """原版铜斧（32x28）绕握把旋转，返回 (斧图, 斧图里握把的像素坐标)。

    斧刃在右上、柄往左下。角色朝左（flip=False）时镜像，让斧刃朝前。
    旋转必须绕握把而不是绕图心 —— 原来绕图心再按 bbox 比例挂到拳头上，
    一转 40° 握把就从拳头上滑走半截柄，「斧子飘在胸口」就是这么来的。
    """
    h = max(6, int(h))
    key = (h, flip, round(angle, 1))
    got = _AXES.get(key)
    if got is not None:
        return got
    im = Image.open(AXE_PATH).convert("RGBA")
    k = h / float(im.height)
    im = im.resize((max(3, int(round(im.width * k))), h), Image.NEAREST)
    if not flip:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    px, py = AXE_GRIP[0] * im.width, AXE_GRIP[1] * im.height
    cx, cy = im.width / 2.0, im.height / 2.0
    if abs(angle) > 0.5:
        im = im.rotate(angle, resample=Image.NEAREST, expand=True)
    a = math.radians(angle)
    dx, dy = px - cx, py - cy
    grip = (dx * math.cos(a) + dy * math.sin(a) + im.width / 2.0,
            -dx * math.sin(a) + dy * math.cos(a) + im.height / 2.0)
    _AXES[key] = (im, grip)
    return _AXES[key]


# --------------------------------------------------------------------------- #
# 钓鱼 / 挖矿：木钓竿 + 铜镐
# --------------------------------------------------------------------------- #
ROD_PATH = paths.WOOD_FISHING_POLE
PICK_PATH = paths.COPPER_PICKAXE

# 两件道具都是「原版物品图、和 56 高的立绘同一把尺子」：竿 42 高、镐 32 高。
ROD_SRC_H = 42
PICK_SRC_H = 32

# 握把位置（归一化）：钓竿握把在图的左下角，镐子柄尾也在左下。
# 钓竿的竿梢在图的左上角 —— 鱼线就是从那一点垂下去的。
ROD_GRIP = (0.03, 0.94)
ROD_TIP = (0.42, 0.03)
PICK_GRIP = (0.06, 0.93)

# 三镐的角度：起手举到脑后、落镐啃到脚前、收势压到最低。
# 四帧手位 21→24 一路往下（和砍树同一套帧），角度也一路往下扫。
PICK_ANGLES = {21: -38.0, 22: 22.0, 23: 82.0, 24: 122.0}

_TOOLS: dict[tuple, tuple] = {}


def _tool_image(path: str, src_h: float, grip: tuple, h: int, flip: bool,
                angle: float = 0.0) -> tuple:
    """把一件道具缩到 h 高、按朝向镜像、绕**握把**转 angle，返回 (图, 握把像素坐标)。

    绕图心转会把手里的东西甩出去（砍树第一版就是这么把斧子扔出去的），
    所以旋转中心必须取握把：grip 是归一化坐标，旋转后再用同样的解析式子
    算它在旋转后图里的位置。
    """
    h = max(6, int(h))
    key = (path, h, flip, round(angle, 1))
    got = _TOOLS.get(key)
    if got is not None:
        return got
    im = Image.open(path).convert("RGBA")
    k = h / float(im.height)
    im = im.resize((max(3, int(round(im.width * k))), h), Image.NEAREST)
    if not flip:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    px, py = grip[0] * im.width, grip[1] * im.height
    cx, cy = im.width / 2.0, im.height / 2.0
    if abs(angle) > 0.5:
        im = im.rotate(angle, resample=Image.NEAREST, expand=True)
    a = math.radians(angle)
    dx, dy = px - cx, py - cy
    pos = (dx * math.cos(a) + dy * math.sin(a) + im.width / 2.0,
           -dx * math.sin(a) + dy * math.cos(a) + im.height / 2.0)
    _TOOLS[key] = (im, pos)
    return _TOOLS[key]


def rod_image(h: int, flip: bool) -> tuple:
    """原版木钓竿（48x42），不转 —— 竿子本来就是斜着拿的。"""
    return _tool_image(ROD_PATH, ROD_SRC_H, ROD_GRIP, h, flip, 0.0)


def pick_image(h: int, flip: bool, angle: float = 0.0) -> tuple:
    """原版铜镐（32x32）绕柄尾旋转，返回 (镐图, 柄尾像素坐标)。"""
    return _tool_image(PICK_PATH, PICK_SRC_H, PICK_GRIP, h, flip, angle)


def rod_tip(size: int, flip: bool, pad_x: int = 0, pad_top: int = 0,
            frame_index: int = 22) -> tuple:
    """竿梢在**这张立绘图**里的坐标（原点 = 立绘图左上角）。

    钓鱼要在画布上从竿梢拉一条鱼线，所以得和 render 里放竿子的算法
    一字不差地算同一遍 —— 别处另写一套偏移，线头就会离开竿梢。
    """
    size = int(max(24, size))
    body = int(round(size * 0.875))
    rod_h = max(8, int(round(ROD_SRC_H * (body / float(FH)))))
    im, (gx, gy) = rod_image(rod_h, flip)
    hxn, hyn = hand_tip(frame_index)
    if flip:
        hxn = 1.0 - hxn
    left = hxn * size - gx + int(pad_x)
    # 和 render 一样要补脚底那 2 像素（身体整体下移，握把位置跟着下移）
    top = hyn * size - gy + int(pad_top) + int(round(2.0 * size / BASE))
    tx = ROD_TIP[0] if flip else 1.0 - ROD_TIP[0]
    return (left + tx * im.width, top + ROD_TIP[1] * im.height)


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
# 砍 1/2/3 斧分别叠加到第 0/1/2 行的现成裂纹帧上（不挖树干像素、不画裂痕线）。
CRACK_FRAME = 18
CRACK_ROW = (0, 1, 2)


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
    pad_x: int = 0,
    pad_top: int = 0,
    pad_bottom: int = 0,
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
    src = frame(frame_index, form)

    body_h = size * 0.875          # 人物高度占比（窗口上方留气泡空间）
    sy = (1.10 if hold else squash) * (1.0 - 0.26 * curl)
    sy = max(0.55, min(1.35, sy))
    k = body_h / FH * sy

    w = max(1, int(round(FW * k * sx_mul * (1.0 + 0.14 * curl))))
    h = max(1, int(round(FH * k)))
    img = src.resize((w, h), Image.NEAREST)

    if flip:
        img = img.transpose(Image.FLIP_LEFT_RIGHT)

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

    if bow:
        # 原版做法：道具和角色用同一个像素密度（弓源图 16x32，身高三帧高 56），
        # 锚点是手心 —— 弓的中心压在拳头上，而不是按固定偏移挂在腰侧。
        bh = max(8, int(round(BOW_SRC_H * (img.height / float(FH)))))
        bim = bow_image(bh, flip)
        hxn, hyn = hand_tip(frame_index)
        if flip:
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

    # 手上的道具：斧 / 镐 / 钓竿，都是同一套「缩到原版高度、绕握把转、压在拳头上」。
    # 三件互斥（一个人手上只拿得了一样），按参数挑一件贴上去。
    tool = None
    if axe:
        # 铜斧同样是「道具和角色同一把像素尺子」：源图 32x28，56 高的立绘 ⇒ 28 高
        ah = max(8, int(round(AXE_SRC_H * (img.height / float(FH)))))
        ang = CHOP_AXE.get(frame_index, 0.0)
        if flip:
            ang = -ang
        tool = axe_image(ah, flip, ang)
    elif pick:
        # 铜镐 32x32：起手到收势扫 160°，镐头一路砸到脚前
        ah = max(8, int(round(PICK_SRC_H * (img.height / float(FH)))))
        ang = PICK_ANGLES.get(frame_index, 0.0)
        if flip:
            ang = -ang
        tool = pick_image(ah, flip, ang)
    elif rod:
        # 木钓竿 48x42，不转：原版拿竿本来就是斜的，竿梢朝前上方就是甩竿的姿态
        ah = max(8, int(round(ROD_SRC_H * (img.height / float(FH)))))
        tool = rod_image(ah, flip)

    if tool is not None:
        tim, grip = tool
        hxn, hyn = hand_tip(frame_index)
        if flip:
            hxn = 1.0 - hxn
        ax = int(round(hxn * size - grip[0])) + pad_x
        ay = int(round(hyn * size - grip[1])) + pad_top + foot
        # 道具可能伸出画布（留边之后不该再伸出去；万一伸了也不许夹坐标 ——
        # 一夹就从拳头上滑走，那才是「斧子飘在胸口」的根源），照原坐标贴，裁掉就裁掉。
        m = max(tim.width, tim.height)
        layer = Image.new("RGBA", (canvas.width + 2 * m, canvas.height + 2 * m), (0, 0, 0, 0))
        layer.alpha_composite(canvas, (m, m))
        layer.alpha_composite(tim, (m + ax, m + ay))
        canvas = layer.crop((m, m, m + canvas.width, m + canvas.height))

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


def sleeping_frame(form: str = "ash", closed: bool = True) -> Image.Image:
    """睡觉躺着用的那一帧。`closed=False` 就是睁着眼（刚躺下、还没睡着）。

    原版睡觉时眼睛是闭着的（wiki《床》：入睡由眼睛闭上表明），但向导精灵表
    26 帧里没有闭眼帧，所以就地改一只：把固定眼框盒填成脸部肤色，底行压一条
    眼眶深色，缩到桌宠尺寸就是一条闭上的眼缝。

    眼框位置写死、不按「亮白像素」动态扩框：霜色配色被提亮去饱和后，浅色皮肤
    也会满足亮白阈值，动态框会从 8 像素扩成 80 多像素、把整片脸填成灰方块。
    """
    got = _SLEEP_FRAMES.get((form, bool(closed)))
    if got is not None:
        return got
    im = frame(0, form).copy()
    if closed:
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
    _SLEEP_FRAMES[(form, bool(closed))] = im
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
               with_bed: bool = True, closed: bool = True) -> Image.Image:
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

    src = sleeping_frame(form, closed=closed)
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


_HANDS: dict[int, tuple[float, float]] = {}


def hand_tip(frame: int) -> tuple[float, float]:
    """拳头位置（归一化 0-1，按立绘正方形边长算）。

    按肤色像素找：头发、衣服、袖子都不是肤色，脸是（所以把 y < 0.36 的头
    截掉），剩下的最靠外的肤色团就是伸出手的那只拳头。
    伸手帧 24/23/22 分别停在腰侧、胸口、下巴边，正好是一路抬到嘴前。

    注意：自动找的是「最靠外的肤色团」，那是拳头没错，但有时它已经贴到身体
    外缘（帧 22 就是），拿它当弓心会让弓弧切到脸 —— 这类帧在 HAND_OVERRIDE 里手工标。
    """
    if frame in HAND_OVERRIDE:
        return HAND_OVERRIDE[frame]
    if frame in _HANDS:
        return _HANDS[frame]
    im = render("ash", frame, size=MEASURE).convert("RGBA")
    px = im.load()

    def skin(p):
        r, g, b = p[0], p[1], p[2]
        return p[3] > 200 and r > 190 and 90 < g < 170 and 50 < b < 120

    top = int(MEASURE * 0.36)
    pts = [(x, y) for y in range(top, MEASURE) for x in range(MEASURE) if skin(px[x, y])]
    if not pts:
        _HANDS[frame] = (0.27, 0.62)
        return _HANDS[frame]
    pts.sort()
    x0, y0 = pts[0]
    blob = [(x, y) for x, y in pts if abs(x - x0) < 26 and abs(y - y0) < 26]
    cx = sum(p[0] for p in blob) / len(blob)
    cy = sum(p[1] for p in blob) / len(blob)
    _HANDS[frame] = (cx / float(MEASURE), cy / float(MEASURE))
    return _HANDS[frame]


_MOUTH: tuple[float, float] | None = None

def mouth_point() -> tuple[float, float]:
    """嘴的位置（归一化 0-1，按立绘正方形边长算）。

    张嘴帧 19 与闭嘴帧 0 只差嘴巴那一小块，把两张图做差分取变化像素的质心，
    就是嘴。不用「暗红像素质心」——那会把帽檐、围巾一起算进去，偏到眼睛上。
    """
    global _MOUTH
    if _MOUTH is None:
        closed = render("ash", 0, size=MEASURE).convert("RGB")
        opened = render("ash", 19, size=MEASURE).convert("RGB")
        pc, po = closed.load(), opened.load()
        xs, ys = [], []
        for y in range(MEASURE):
            for x in range(MEASURE):
                c, o = pc[x, y], po[x, y]
                if abs(c[0] - o[0]) + abs(c[1] - o[1]) + abs(c[2] - o[2]) > 36:
                    xs.append(x)
                    ys.append(y)
        if xs:
            _MOUTH = (sum(xs) / len(xs) / float(MEASURE), sum(ys) / len(ys) / float(MEASURE))
        else:
            _MOUTH = (0.435, 0.548)
    return _MOUTH



def render_heart(size: int = 26, color=(255, 122, 138, 255)) -> Image.Image:
    """平滑的心形：参数方程取轮廓，避免多边形拼出来的硬角。"""
    px = max(12, size * 4)
    k = px / 100.0

    def shape(scale):
        pts = []
        for i in range(96):
            t = 2 * math.pi * i / 96
            hx = 16 * math.sin(t) ** 3
            hy = (13 * math.cos(t) - 5 * math.cos(2 * t)
                  - 2 * math.cos(3 * t) - math.cos(4 * t))
            pts.append(((50 + hx * 2.3 * scale) * k,
                        (54 - hy * 2.3 * scale) * k))
        return pts

    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    dark = (max(0, color[0] - 70), max(0, color[1] - 66), max(0, color[2] - 58), 255)
    d.polygon(shape(1.0), fill=dark)
    d.polygon(shape(0.84), fill=color)
    d.ellipse([37 * k, 35 * k, 47 * k, 45 * k], fill=(255, 206, 212, 255))
    return img.resize((size, size), Image.LANCZOS)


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






