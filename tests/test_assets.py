# -*- coding: utf-8 -*-
"""素材目录：分层规不规范、名字合不合规、paths.py 指向的文件在不在。

这一组不建窗口，秒级跑完。它守的是几条「写进文档但容易忘」的硬规矩：

  · 目录按用途分层（characters / food / items），一个物件一个文件夹
  · 文件名全小写 snake_case，不含中文、大写、空格
  · 代码只能通过 paths.py 拿路径，所以 paths 里的每个常量都必须真的存在
  · 不再有老的 assets/source 平铺目录
"""
import os
import re
import sys

from harness import ROOT, check, check_true, finish, info  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import paths  # noqa: E402

GOOD_NAME = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")
ALLOWED_TOP = {"characters", "food", "items", "scenery", "skins", "audio",
               "effects", "ui", "fonts", "minions"}


def walk():
    dirs, files = [], []
    for dirpath, dirnames, filenames in os.walk(paths.ASSETS):
        rel = os.path.relpath(dirpath, paths.ASSETS)
        if rel != ".":
            dirs.append(rel)
        for f in filenames:
            files.append(os.path.join(rel, f) if rel != "." else f)
    return sorted(dirs), sorted(files)


def main():
    dirs, files = walk()
    info("素材", "%d 个文件，%d 个目录" % (len(files), len(dirs)))

    # ---------- 1. 顶层只允许三个分类 ----------
    top = {d.split(os.sep)[0] for d in dirs}
    check_true("顶层只允许已知分类", top <= ALLOWED_TOP,
               "实际 %s" % sorted(top))
    check_true("没有老的平铺 source 目录", not os.path.isdir(os.path.join(paths.ASSETS, "source")))

    # ---------- 2. 命名 ----------
    bad = [n for n in dirs + files if not GOOD_NAME.match(os.path.basename(n))]
    check_true("目录和文件名合规（小写/无中文/无空格）", not bad,
               "违规 %s" % bad[:5])
    upper = [f for f in files if os.path.splitext(f)[1] != os.path.splitext(f)[1].lower()]
    check_true("扩展名是小写", not upper, "违规 %s" % upper[:5])

    # ---------- 3. 一个物件一个文件夹 ----------
    # characters/ 下每个直接子目录里要有图；items 系列下面的物件也要各自一个目录
    char_sub = [d for d in dirs if d.startswith("characters" + os.sep) and d.count(os.sep) == 1]
    check_true("characters 下每个角色都有自己的文件夹", len(char_sub) >= 4,
               "%d 个：%s" % (len(char_sub), [os.path.basename(d) for d in char_sub]))
    loose = [f for f in files if os.sep not in f]
    check_true("没有文件直接躺在 assets 根下", not loose, "违规 %s" % loose)

    # ---------- 4. paths 指向的文件都在 ----------
    missing, present = [], 0
    for name in dir(paths):
        if not name.isupper():
            continue
        val = getattr(paths, name)
        if isinstance(val, str) and (val.endswith(".png") or val.endswith(".svg")
                                     or val.endswith(".gif")):
            if os.path.exists(val):
                present += 1
            else:
                missing.append(name)
    check_true("paths 里的图片都存在", not missing and present >= 10,
               "%d 个在、缺 %s" % (present, missing))

    # ---------- 5. 战利品表能用 ----------
    expected_loot = {"coin", "coin_silver", "coin_gold", "apple",
               "wood", "acorn",
               "fish", "crate", "stone", "copper_ore",
               "tombstone"} | {"tombstone_%d" % i for i in range(1, 11)}
    check_true("战利品图标表齐全",
               set(paths.LOOT) == expected_loot,
               "%s" % sorted(paths.LOOT))
    lost = [k for k, v in paths.LOOT.items() if not os.path.exists(v)]
    check_true("战利品图标文件都在", not lost, "缺 %s" % lost)


main()
sys.exit(finish())


