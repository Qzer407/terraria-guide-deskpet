# -*- coding: utf-8 -*-
"""钓鱼 / 挖矿 / 昼夜与天气：三块新东西的常识检查。

这三块都是「菜单点的一次性动作 + 一点点世界状态」，所以测的重点一样：
  · 起手之后状态真的切过去了（mode / pad / 画布上的东西）
  · 收场之后画布干净、战利品进了账
  · 数值是原版的（素材尺寸、持续时间），不是随手填的
"""
from __future__ import annotations

import datetime
import time

from PIL import Image

# 先 import harness：它负责把项目根塞进 sys.path，之后才能 import deskpet.*
from harness import check, check_true, close, info, pet, pump, finish
from deskpet import timebase  # noqa: E402

import deskpet.art as pet_art
import deskpet.config as og
import deskpet.paths as paths
import deskpet.world as world
from deskpet.scenes import fishing, mining
from deskpet.sprite import CLIPS


# --------------------------------------------------------------------------- #
# 素材：都必须是原版尺寸
# --------------------------------------------------------------------------- #
def _png_size(path):
    from PIL import Image
    im = Image.open(path)
    return im.size


check_true("木钓竿素材存在 48x42", _png_size(paths.WOOD_FISHING_POLE) == (48, 42),
           str(_png_size(paths.WOOD_FISHING_POLE)))
check_true("铜镐素材存在 32x32", _png_size(paths.COPPER_PICKAXE) == (32, 32),
           str(_png_size(paths.COPPER_PICKAXE)))

# 原版 useStyle==1 的挥动几何（Player.cs ItemCheck_ApplyUseStyle）：
# rotation = (t-0.5)*(-dir)*3.5 - dir*0.3，t 从 1 走到 0，朝右时起手 -2.05rad、
# 收势 +1.45rad；位置按整图宽高分三段。钓竿持握是 holdStyle==1：原点在
# 身体中轴 +8*dir、帧本地 y=42（pos.Y+24+4），rotation=0。
_x1, _y1, _th1 = pet_art.use_swing_pose("axe", 1.0, 1)
_x0, _y0, _th0 = pet_art.use_swing_pose("axe", 0.0, 1)
check_true("斧起手在头顶后上方、收势劈到身前下方（原版公式）",
           abs(_th1 - (-2.05)) < 1e-6 and abs(_th0 - 1.45) < 1e-6
           and abs(_x1 - 10.0) < 1e-6 and abs(_y1 - 24.0) < 1e-6
           and abs(_x0 - 26.0) < 1e-6 and abs(_y0 - 38.0) < 1e-6,
           "t=1:(%.1f,%.1f,%.2f) t=0:(%.1f,%.1f,%.2f)" % (_x1, _y1, _th1, _x0, _y0, _th0))
_r1, _ry1, _rth1 = pet_art.use_swing_pose("rod", 1.0, 1)
_r0, _ry0, _rth0 = pet_art.use_swing_pose("rod", 0.0, 1)
check_true("钓竿甩竿起手/收势按 48 宽分档（原版公式）",
           abs(_r1 - 14.0) < 1e-6 and abs(_ry1 - 24.0) < 1e-6
           and abs(_r0 - 30.0) < 1e-6 and abs(_ry0 - 38.0) < 1e-6
           and abs(_rth1 - (-2.05)) < 1e-6 and abs(_rth0 - 1.45) < 1e-6,
           "t=1:(%.1f,%.1f,%.2f) t=0:(%.1f,%.1f,%.2f)" % (_r1, _ry1, _rth1, _r0, _ry0, _rth0))
for _d, _ex in ((1, 28.0), (-1, 12.0)):
    _hx, _hy, _hth = pet_art.use_hold_pose("rod", _d)
    check_true("钓竿持握位置 dir=%d 原版 holdStyle==1" % _d,
               abs(_hx - _ex) < 1e-6 and abs(_hy - 42.0) < 1e-6 and _hth == 0.0,
               "(%.1f,%.1f,%.2f)" % (_hx, _hy, _hth))
# 整张物品原图尺寸：钓竿补回 48x48（原版 heldItemFrame 是整张图，不是裁过的 42 高）
check_true("钓竿按原版整图 48x48 绘制", pet_art.full_tool_image("rod", 1.0).size == (48, 48),
           str(pet_art.full_tool_image("rod", 1.0).size))
# 朝左时整图镜像、原点在镜像图右下角；朝左右下角之和 = 图宽
_imr, _pr, _ = pet_art.tool_draw("rod", 1.0, 1, None)
_iml, _pl, _ = pet_art.tool_draw("rod", 1.0, -1, None)
check_true("钓竿朝左是整图镜像+镜像原点",
           abs((_pl + _pr) - _imr.width) < 1e-6
           and _iml.tobytes() == _imr.transpose(Image.FLIP_LEFT_RIGHT).tobytes(),
           "右原点=%.1f 左原点=%.1f 宽=%d" % (_pr, _pl, _imr.width))
# 竿梢坐标朝右/朝左关于画布中线对称
_tip_r = pet_art.rod_tip(128, True, 0, 0)
_tip_l = pet_art.rod_tip(128, False, 0, 0)
check_true("竿梢坐标左右对称", abs((_tip_r[0] + _tip_l[0]) - 128.0) <= 2.0,
           "右=%.1f 左=%.1f" % (_tip_r[0], _tip_l[0]))
check_true("鲈鱼素材存在 34x34", _png_size(paths.BASS) == (34, 34),
           str(_png_size(paths.BASS)))
check_true("僵尸帧表是 34x46 的 3 帧", _png_size(paths.ZOMBIE_SHEET) == (34, 138),
           str(_png_size(paths.ZOMBIE_SHEET)))

check_true("CLIPS 里有 mine", "mine" in CLIPS)
check_true("CLIPS 里有 fish", "fish" in CLIPS)
check_true("钓鱼用帧 22（手横伸、脸和站立帧一致）",
           CLIPS["fish"][0] == [pet_art.ATTACK_FRAME])
check_true("挖矿借的是砍树那四帧手位",
           list(CLIPS["mine"][0]) == list(pet_art.CHOP_FRAMES))




# --------------------------------------------------------------------------- #
# 昼夜 / 天气
# --------------------------------------------------------------------------- #
check_true("中午是白天", not world.is_night(datetime.datetime(2026, 12, 13, 12, 0)))
check_true("凌晨 2 点是夜里", world.is_night(datetime.datetime(2026, 12, 13, 2, 0)))
check_true("04:00 还没天亮", world.is_night(datetime.datetime(2026, 12, 13, 4, 0)))
check_true("05:00 已经天亮", not world.is_night(datetime.datetime(2026, 12, 13, 5, 0)))
check_true("19:00 还算白天", not world.is_night(datetime.datetime(2026, 12, 13, 19, 0)))
check_true("20:00 天黑了", world.is_night(datetime.datetime(2026, 12, 13, 20, 0)))
check_true("同一个小时天气不会变",
           world.raining(datetime.datetime(2026, 12, 13, 9, 1))
           is world.raining(datetime.datetime(2026, 12, 13, 9, 59)))


# --------------------------------------------------------------------------- #
# 钓鱼
# --------------------------------------------------------------------------- #
p = pet()
k = p.k
p.go_fishing()
check_true("点了钓鱼就进 fish 状态", p.mode == "fish", p.mode)
pump(p, 0.15)
check("窗口按 FISH_PAD_X 撑开", fishing.FISH_PAD_X * k, p.pad, 2.0, "px")
# 竿梢和浮标都必须落在画布里：出界的话鱼线从窗口外面拉过来
art = p.art_size()
tip_x, tip_y = pet_art.rod_tip(art, True, p.pad, p.pad_top)
check_true("留边后竿梢在画布里",
           0 < tip_x < art + 2 * p.pad and 0 < tip_y < art + p.pad_top,
           "tip=(%.1f, %.1f)" % (tip_x, tip_y))
base_x = p.fishing._geom()[1][0]
check_true("浮标没被画布右边切掉", base_x + 3 * k <= art + 2 * p.pad,
           "base=%.1f / 画布宽 %d" % (base_x, art + 2 * p.pad))
check_true("鱼线画上了", p.fishing.line is not None)
check_true("浮标画上了", p.fishing.bob_top is not None and p.fishing.bob_bot is not None)

# 甩竿：浮标从竿梢飞出去，x 应该一路往右
bob0 = p.canvas.coords(p.fishing.bob_top)[0]
pump(p, 0.3)
bob1 = p.canvas.coords(p.fishing.bob_top)[0]
# 0.3s 里浮标本来就几乎飞到位，旧断言「必须多飞 4px」会随初始相位偶发失败
# （bob0 越靠右越难凑够 4px）。验的是「一路往右、最后落在落点上」，别卡死距离。
check_true("甩竿时浮标往前飞", bob1 >= bob0 and bob1 >= base_x - 2.05,
           "%.1f -> %.1f（落点 %.1f）" % (bob0, bob1, base_x))

# 缩短等待，一直泵到「咬钩」那一刻再看水花（固定泵 0.25s 会赶在甩竿没完时
# 就去看，偶尔一条水花都没溅出来 — 那是测试写死了时间，不是代码坏了）
p.fishing.wait_for = 0.05
p.fishing.t0 = timebase.now()
before = len(p.particles)
t_end = timebase.now() + 2.0
while timebase.now() < t_end and p.fishing.phase != "bite":
    pump(p, 0.05)
check_true("真走到咬钩那一拍", p.fishing.phase == "bite", p.fishing.phase)
check_true("咬钩时溅起水花", len(p.particles) > before)
check_true("咬钩时浮标往下沉", p.canvas.coords(p.fishing.bob_top)[1] > 0)

pump(p, 1.4)                       # 咬钩 + 收线
# 落地就在脚边，捡东西会立刻接手 —— idle / 走过去捡（walk）
# / 跑过去捡（run，落点 >220 游戏像素时原版寻路用 run）/ 抬手捡 都算「钓鱼演完了」
check_true("钓完不再握竿", p.mode in ("idle", "pickup", "walk", "run"), p.mode)
check_true("鱼线上收干净了", p.fishing.line is None)
check_true("钓上来一件东西", len(p.loot) == 1, "%d 件" % len(p.loot))
check_true("钓上来的只能是鱼或木匣",
           p.loot[0].kind in ("fish", "crate"), p.loot[0].kind)

# 掉落图标按原版 34x34 画
dot = p.loot[0]
check("鲈鱼图标 34 格像素", 34.0 * k, float(dot.size), 2.0, "px")
close(p)


# --------------------------------------------------------------------------- #
# 挖矿
# --------------------------------------------------------------------------- #
p = pet()
p.stones = 0
p.ores = 0
dropped = []
_orig_drop = p.loot_sys.drop


def _spy_drop(*a, **kw):
    d = _orig_drop(*a, **kw)
    if d is not None:
        dropped.append((d.kind, float(d.size)))
    return d


p.loot_sys.drop = _spy_drop
p.mine()
check_true("点了挖矿就进 mine 状态", p.mode == "mine", p.mode)
pump(p, 0.2)
check("窗口按 MINE_PAD_X 撑开", mining.MINE_PAD_X * p.k, p.pad, 2.0, "px")
check_true("挖矿不另开窗口", p.mining.active and getattr(p, "loot", None) is not None)
# 原版矿块 UI：脚前摆两块 16x16 原版图块（石头 + 铜矿），素材尺寸按原版
check("脚前两块原版矿块", 2.0, float(len([x for x in p.mining._items if x is not None])), 0.0, "块")
check_true("石块/铜矿图块素材 16x16",
           _png_size(paths.STONE_TILE) == (16, 16)
           and _png_size(paths.COPPER_ORE_TILE) == (16, 16),
           "%s / %s" % (_png_size(paths.STONE_TILE), _png_size(paths.COPPER_ORE_TILE)))
tile0 = p.mining._items[0]
img_before = p.canvas.itemcget(tile0, "image")
before = len(p.particles)
pump(p, mining.SWING + 0.05)      # 第 1 镐命中（HIT_AT=0.40 已在 0.2 + 0.45 内）
check_true("第一镐后矿块叠上原版裂纹帧",
           p.canvas.itemcget(tile0, "image") != img_before,
           "%s -> %s" % (img_before, p.canvas.itemcget(tile0, "image")))
check_true("每镐都崩石头", len(p.particles) > before)
check_true("铜镐按原版 3 镐破一块（共 6 镐）",
           float(mining.HITS) == 6.0 and float(mining.HITS_PER_TILE) == 3.0,
           "HITS=%s" % mining.HITS)
# 每块图格 HP100、铜镐 pick=35 → 3 镐破；石/铜各掉 1 件
pump(p, mining.HITS * mining.SWING + 0.4)
check("6 镐全部挖完", 6.0, float(p.mining.hits), 0.0, "镐")
check_true("挖完不再抡镐", p.mode in ("idle", "walk", "run"), p.mode)
check("挖完掉两件（每块图格 1 件）", 2.0, float(len(dropped)), 0.0, "件")
kinds = sorted(k for k, _ in dropped)
check_true("掉的是石块×1 和铜矿×1", kinds == ["copper_ore", "stone"], str(kinds))
check("石块图标 16 格像素", 16.0 * p.k, dropped[0][1], 2.0, "px")

# 结算：原版 GrabItems 在挖矿过程中就已经把两件吸进兜（不需要收镐再捡）
pump(p, 2.0)
check("石头进账一块", 1.0, float(p.stones), 0.0, "块")
check("铜矿进账一块", 1.0, float(p.ores), 0.0, "块")
close(p)


# --------------------------------------------------------------------------- #
# 夜里刷的是僵尸
# --------------------------------------------------------------------------- #
p = pet()
ok = p.battle.start("zombie")
check_true("僵尸能出场", ok and p.battle.mob is not None)
if p.battle.mob is not None:
    check_true("刷出来的确实是僵尸规格", p.battle.mob.spec.key == "zombie")
    # 僵尸 46 高、34 宽：和 56 高的立绘同一把尺子
    check("僵尸高度 46/56 身高", 46.0 / 56.0,
          p.battle.mob.h / (pet_art.BASE * p.k * 0.875), 0.06)
p.battle.stop()
close(p)

info("钓鱼等待窗", "%s 秒" % (fishing.WAIT,))
info("一镐", "%.2f 秒" % mining.SWING)
raise SystemExit(finish())
