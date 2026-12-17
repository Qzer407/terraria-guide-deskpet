# -*- coding: utf-8 -*-
"""单位与密度：宽度/高度概念必须是泰拉瑞亚原版那套。

原版的尺子只有一把：1 格 = 16 游戏像素，角色帧 56 游戏像素高。
桌宠以前把「画布 240」当世界基准（k = 3.75*zoom），一屏只放得下 32 格，
物理观感被放大 3.4 倍。现在：

    DENSITY = 1.0     1 游戏像素 = 1 桌面像素 @ zoom=1（不乘 DPI）
    k(zoom)  = zoom   所有长度都按游戏像素写，乘 k 换成桌面像素
    档位 1.0 = 原版 100%

这组用例守住三条：密度常量、画布基准、档位到像素的换算。
"""
import sys

from harness import ROOT, check, check_true, finish, info  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import app as pet_a       # noqa: E402
from deskpet import art as pet_art     # noqa: E402
from deskpet import config as og       # noqa: E402

UI = 1.2512

# ---------- 1. 常量本身 ----------
check_true("1 格是 16 游戏像素", og.TILE == 16.0, "TILE=%s" % og.TILE)
check_true("角色帧 56 游戏像素", og.FRAME_H == 56.0, "FRAME_H=%s" % og.FRAME_H)
check_true("密度默认是原版 100%（1 游戏像素 = 1 桌面像素）",
           og.DENSITY == 1.0, "DENSITY=%s" % og.DENSITY)
check_true("k(1.0) == DENSITY", abs(og.k(1.0) - og.DENSITY) < 1e-12,
           "k(1.0)=%.4f" % og.k(1.0))
check_true("k 是线性的", abs(og.k(2.5) - 2.5 * og.k(1.0)) < 1e-12)
check_true("画布基准 = 帧高/0.875 = 64 游戏像素",
           abs(pet_art.BASE - og.FRAME_H / 0.875) < 1e-9,
           "BASE=%.2f" % pet_art.BASE)
check_true("app 的画布基准和 art 同源",
           abs(pet_a.PET_BASE - pet_art.BASE) < 1e-9,
           "PET_BASE=%s art.BASE=%s" % (pet_a.PET_BASE, pet_art.BASE))

# ---------- 2. 档位 = 世界缩放，1.0 就是原版 ----------
check_true("最小档就是 1.0（原版密度）", pet_a.SIZES["小"] == 1.0,
           "小=%s" % pet_a.SIZES["小"])
check_true("菜单只保留 小 / 中 / 大 三档且单调递增",
           list(pet_a.SIZES.keys()) == ["小", "中", "大"]
           and all(pet_a.SIZES[a] < pet_a.SIZES[b]
                   for a, b in zip(("小", "中"), ("中", "大"))),
           str(pet_a.SIZES))
check_true("中/大沿用原来中等/大的倍率",
           pet_a.SIZES["中"] == 3.75 and pet_a.SIZES["大"] == 4.95,
           str(pet_a.SIZES))

# 原版档（1.0，不乘 DPI）：窗口就是 64x(64+26.667)，角色 56 像素高，一格 16 像素
w = pet_a.PET_BASE * og.k(1.0)
h = (pet_a.PET_BASE + pet_a.HEADROOM) * og.k(1.0)
body = pet_a.PET_BASE * og.k(1.0) * 0.875
check_true("1.0 档窗口宽 = 64 桌面像素", abs(w - 64) < 0.01, "w=%.2f" % w)
check_true("1.0 档角色 56 桌面像素高", abs(body - 56) < 0.01, "body=%.2f" % body)
check_true("1.0 档一格 16 桌面像素", abs(og.TILE * og.k(1.0) - 16) < 1e-9)

# ---------- 3. 换算纯函数：tick→秒、格→像素 ----------
# v: px/tick -> 桌面 px/s（×60×k）；acc: px/tick² -> px/s²（×3600×k）
check_true("v(3.0) = 180 px/s", abs(og.v(3.0, 1.0) - 3.0 * 60.0) < 1e-9,
           "v=%.1f" % og.v(3.0, 1.0))
check_true("acc(0.4) = 1440 px/s²", abs(og.acc(0.4, 1.0) - 0.4 * 3600.0) < 1e-9,
           "acc=%.1f" % og.acc(0.4, 1.0))
check_true("tiles(1) = 16 游戏像素", abs(og.tiles(1.0, 1.0) - og.TILE) < 1e-9)
check_true("dist(9) = 9 游戏像素", abs(og.dist(9.0, 1.0) - 9.0) < 1e-9)
# 速度换算与重力一致：0.4 px/tick² = 1440 px/s²
check_true("重力 0.4 px/tick² = 1440 px/s²",
           abs(og.acc(og.GRAVITY, 1.0) - 1440.0) < 1e-9)
check_true("1.0 档 1920 宽的屏放下 120 格",
           abs(1920 / (og.TILE * og.k(1.0)) - 120) < 1e-9,
           "%.1f 格" % (1920 / (og.TILE * og.k(1.0))))

# ---------- 3. 各档的窗口 = 老公式（像素大小没变，只是换了尺子） ----------
OLD = {"小": 0.26, "中": 1.0, "大": 1.32}
for name, old in OLD.items():
    zoom = pet_a.SIZES[name] * UI
    new_w = int(pet_a.PET_BASE * og.k(zoom))
    old_w = int(240 * old * UI)
    # 小=原最小档（从 0.975 校正到 1.0，允许 +3% 的差）；中/大必须一模一样
    tol = 3 if name == "小" else 1
    check_true("%s 档和老对应档的窗口宽一致" % name, abs(new_w - old_w) <= tol,
               "新 %d / 旧 %d" % (new_w, old_w))

info("密度", "1 格 = 16 游戏像素 = 16 x %.2f 桌面像素 @1.0 档（DPI %.2f）"
     % (og.k(1.0), UI))
finish()
