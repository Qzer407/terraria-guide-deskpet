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
TREE_PATH = paths.TREE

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
    top = hyn * size - gy + int(pad_top)
    tx = ROD_TIP[0] if flip else 1.0 - ROD_TIP[0]
    return (left + tx * im.width, top + ROD_TIP[1] * im.height)


_TREES: dict[tuple, Image.Image] = {}

# 树干能安全往上接的那一段（原生图 76x142 里 y=64..71 只有树干、没有枝和根）
TREE_REPEAT_Y = (64, 72)
# 树干在原生图里是 1 格宽：x=30..45
TREE_TRUNK_X = (30, 46)
# 原生图的高度（游戏像素）
TREE_NATIVE_H = 142
# 斧头咬在树干上的高度（离树根多少游戏像素）
TREE_HIT_UP = 45
# 每一斧咬进去多深（占树干宽度的比例），越砍越深
TREE_BITE = (0.0, 0.34, 0.58, 0.82)
TREE_CRACK = (74, 52, 34, 255)      # 裂口/裂缝的暗褐色


def _tall_tree(game_h: int) -> Image.Image:
    """把原版小树（76x142，约 8.9 格）接成任意高度的原版树。

    原版图里 y=64..71 这 8 行只有树干（x=30..45）、既没枝也没根，所以往上
    重复这一段就够了 —— 游戏里高树本来就是这么长的：树冠不变、树干一节一节
    往上摞。宽度不变（76），树冠大小不动，只是树干变长，这才像原版的高树。
    """
    src = Image.open(TREE_PATH).convert("RGBA")
    if src.height != TREE_NATIVE_H:
        src = src.resize((76, TREE_NATIVE_H), Image.NEAREST)
    extra = max(0, int(game_h) - TREE_NATIVE_H)
    if extra <= 0:
        return src.crop((0, 0, 76, int(game_h)))

    # 顺序：树冠 → 短树干 → 那两根小枝 → 接长的树干 → 树干下半截+根。
    # 接长的这一段插在**小枝下面**：原版高树就是枝在上半截、下面一长条干净树干，
    # 斧头正好砍在干净树干上，不会砍到枝。
    head = src.crop((0, 0, 76, 112))        # 树冠 + 短树干 + 小枝
    tail = src.crop((0, 112, 76, TREE_NATIVE_H))
    rep = src.crop((0, TREE_REPEAT_Y[0], 76, TREE_REPEAT_Y[1]))
    band = Image.new("RGBA", (76, extra), (0, 0, 0, 0))
    y = 0
    while y < extra:
        band.alpha_composite(rep, (0, y))
        y += rep.height
    out = Image.new("RGBA", (76, TREE_NATIVE_H + extra), (0, 0, 0, 0))
    out.alpha_composite(head, (0, 0))
    out.alpha_composite(band, (0, head.height))
    out.alpha_composite(tail, (0, head.height + extra))
    return out


def _bite(im: Image.Image, damage: int) -> Image.Image:
    """在树干上开口子：第 1/2/3 斧越咬越深，再往上崩几道裂缝。

    口子是从**左边**咬进去的三角形（斧头从人的方向抡过来），挖掉像素；
    裂缝是从口子尖端往树干里钻的 1 像素锯齿线，越砍越长。
    """
    depth_ratio = TREE_BITE[min(damage, len(TREE_BITE) - 1)]
    if depth_ratio <= 0.0:
        return im
    out = im.copy()
    px = out.load()
    w, h = out.size
    y_hit = max(6, h - TREE_HIT_UP)
    x0, x1 = TREE_TRUNK_X
    x0, x1 = max(0, x0), min(w, x1)
    tw = max(4, x1 - x0)
    depth = int(round(tw * depth_ratio))
    half = 5 + damage                       # 口子高度：10 / 12 / 14 像素的一半
    for dy in range(-half, half + 1):
        y = y_hit + dy
        if not (0 <= y < h):
            continue
        # 每一行都从**这一行树干的真左缘**下口：树皮有描边、还带一点弧度，
        # 写死 x0 会在树皮外圈留下一根毛刺（看起来像树被挖穿了但边还在）
        xl = None
        for x in range(max(0, x0 - 6), x1):
            if px[x, y][3] > 0:
                xl = x
                break
        if xl is None:
            continue
        frac = 1.0 - abs(dy) / float(half + 1)
        cut = int(round(depth * frac))
        for x in range(xl, min(w, xl + cut)):
            px[x, y] = (0, 0, 0, 0)
    # 裂缝：从口子最深处往上劈，1 像素锯齿线，越砍越长（只走树干，不划到枝上）
    crack_len = 4 + damage * 5
    x = min(x1 - 1, x0 + depth)
    y = y_hit
    for i in range(crack_len):
        y -= 1
        if i % 3 == 1:
            x += 1
        elif i % 5 == 3:
            x -= 1
        x = max(x0, min(x1 - 1, x))
        if not (0 <= y < h and px[x, y][3] > 0):
            break
        px[x, y] = TREE_CRACK
        if i % 4 == 1 and y - 1 >= 0 and px[x, y - 1][3] > 0:
            px[x, y - 1] = TREE_CRACK
    return out


def tree_art(game_h: int, k: float = 1.0, damage: int = 0) -> Image.Image:
    """原版树，按游戏像素 1:1 画：`game_h` 是想要的游戏像素高度（16 格 = 256）。

    先按游戏像素接好、开口子，最后一次性按 k 最近邻放大到桌面像素 ——
    顺序换过来（先放大再开口子）裂口边缘就会糊。
    """
    game_h = max(TREE_NATIVE_H // 2, int(game_h))
    key = (game_h, int(damage))
    got = _TREES.get(key)
    if got is not None:
        im = got
    else:
        im = _bite(_tall_tree(game_h), int(damage))
        _TREES[key] = im
    if abs(k - 1.0) < 1e-6:
        return im
    size = (max(6, int(round(im.width * k))), max(8, int(round(im.height * k))))
    return im.resize(size, Image.NEAREST)


def tree_image(h: int) -> Image.Image:
    """老接口：按桌面像素高度直接给图（不带开口子），留着给测试和预览用。"""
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
    y = size - img.height - int(abs(legs) * 2.4 * size / BASE)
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
        by = int(round(hyn * size - bim.height / 2))
        bx = max(0, min(bx, size - bim.width))
        by = max(0, min(by, size - bim.height))
        canvas.alpha_composite(bim, (bx, by))

    if pad_x or pad_top:
        # 只在挥斧时铺：身体留在原处（左右各加 pad_x、顶上多 pad_top）
        big = Image.new("RGBA", (size + 2 * pad_x, size + pad_top), (0, 0, 0, 0))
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
        ay = int(round(hyn * size - grip[1])) + pad_top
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
LIE_SINK_DEFAULT = 3.2
LIE_SINK = LIE_SINK_DEFAULT

_SLEEP_FRAMES: dict[tuple, Image.Image] = {}


def sleeping_frame(form: str = "ash", closed: bool = True) -> Image.Image:
    """睡觉躺着用的那一帧。`closed=False` 就是睁着眼（刚躺下、还没睡着）。

    原版睡觉时眼睛是闭着的（wiki《床》：入睡由眼睛闭上表明），但向导精灵表
    26 帧里没有闭眼帧，所以就地改一只：帧 (18..19, 20..23) 那块 247 白就是眼白，
    填成左邻的肤色，再在底行画一条眼框的深色，缩到桌宠尺寸就是一条闭上的眼缝。
    """
    got = _SLEEP_FRAMES.get((form, bool(closed)))
    if got is not None:
        return got
    im = frame(0, form).copy()
    if closed:
        px = im.load()
        w, h = im.size
        whites = [(x, y) for y in range(0, 28) for x in range(w)
                  if px[x, y][3] > 200 and px[x, y][0] > 200
                  and px[x, y][1] > 200 and px[x, y][2] > 185]
        if whites:
            x0 = min(p[0] for p in whites)
            x1 = max(p[0] for p in whites)
            y0 = min(p[1] for p in whites)
            y1 = max(p[1] for p in whites)
            # 眼白外面一圈是深色眼眶，再外面才是肤色，所以不能直接取隔壁那一格
            # （第一次就踩了这个坑：取到 (16,20) 的深色，整只眼糊成一团黑痣）。
            ring = [px[x, y] for x in range(max(0, x0 - 2), min(w, x1 + 3))
                    for y in range(max(0, y0 - 2), min(h, y1 + 3))
                    if px[x, y][3] > 200 and not (x0 <= x <= x1 and y0 <= y <= y1)]
            lights = [c for c in ring if sum(c[:3]) > 330]
            darks = [c for c in ring if sum(c[:3]) < 330]
            skin = max(set(lights), key=lights.count) if lights else (239, 132, 90, 255)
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
    """掉落物图标：铜币 / 凝胶，都是原版素材，最近邻缩放。"""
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






