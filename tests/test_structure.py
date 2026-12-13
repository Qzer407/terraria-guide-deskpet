# -*- coding: utf-8 -*-
"""项目结构与扩展点：**不测手感，测「以后加东西会不会撞墙」**。

这一组守住几条约定，破了就说明有人又开始在根目录堆文件、
或者往某只怪的专用分支上写了：

    1. 根目录只允许 main.py 一个 .py（其余都在 deskpet/ 包里）
    2. 包的层级存在，且这几个目录都有 __init__.py
    3. 每只怪的 motion 名字都在 MOTIONS 里
    4. 每只怪的 behaviors 名字都在 BEHAVIORS 里
    5. 每个场景 Rule 的 attr / enabled 在桌宠实例上真的存在
    6. 场景之间互斥（同一时刻只能有一场 active）
"""
import os
import sys

from harness import ROOT, check_true, finish, info, pet, close  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import mobs, scenes  # noqa: E402
from deskpet import app as petapp  # noqa: E402


def main():
    # ---------- 1. 根目录干净 ----------
    stray = sorted(n for n in os.listdir(ROOT)
                   if n.endswith(".py") and n != "main.py")
    check_true("根目录只有 main.py", not stray, "多余的：%s" % (stray or "无"))

    for d in ("deskpet", "deskpet/render", "deskpet/combat",
              "deskpet/mobs", "deskpet/scenes", "deskpet/ui"):
        full = os.path.join(ROOT, d.replace("/", os.sep))
        check_true("%s 是包（有 __init__.py）" % d,
                   os.path.isfile(os.path.join(full, "__init__.py")))

    # 旧名字不该再出现在包根上（mobs 拆成子包了）
    check_true("mobs 是包不是单文件",
               os.path.isdir(os.path.join(ROOT, "deskpet", "mobs")))

    # ---------- 2. 名册里的名字都指向真的注册表 ----------
    bad_motion = [k for k, s in mobs.SPECS.items() if s.motion not in mobs.MOTIONS]
    check_true("每只怪的运动方式都已注册", not bad_motion, str(bad_motion))

    bad_behavior = []
    for k, s in mobs.SPECS.items():
        for b in s.behaviors:
            if b not in mobs.BEHAVIORS:
                bad_behavior.append("%s:%s" % (k, b))
    check_true("每只怪的行为都已注册", not bad_behavior, str(bad_behavior))

    # ---------- 3. 动作表规矩：张嘴帧只准吃东西用 ----------
    # 精灵表第 19 帧是唯一一张张嘴的。挥手 / 庆祝 / 摸头一旦停在这一帧，
    # 看着就是「嘴里在嚼、手上却没东西」——用户已经报过三次。
    mouth = petapp.DeskPet.MOUTH_FRAME
    bad_mouth = ["%s:%s" % (k, mouth) for k, (seq, _fps, _loop, _pose)
                 in petapp.DeskPet.CLIPS.items() if k != "eat" and mouth in seq]
    check_true("只有 eat 能用张嘴帧", not bad_mouth, str(bad_mouth))
    check_true("打赢之后不额外播动作",
               "cheer" not in petapp.DeskPet.CLIPS,
               "还有 %s" % [k for k in petapp.DeskPet.CLIPS if k == "cheer"])

    # ---------- 4. 场景表 ----------
    p = pet()
    bad_attr = [r.key for r in scenes.RULES if not hasattr(p, r.attr)]
    bad_flag = [r.key for r in scenes.RULES if not hasattr(p, r.enabled)]
    check_true("场景实例都挂在桌宠上", not bad_attr, str(bad_attr))
    check_true("场景开关都挂在桌宠上", not bad_flag, str(bad_flag))
    check_true("开场时间是按表初始化的",
               all(r.key in p.next_scene for r in scenes.RULES),
               str(sorted(p.next_scene)))

    # 互斥：手动叫一场，另一场必须开不起来
    for r in scenes.RULES:
        getattr(p, r.attr).stop()
    first = scenes.RULES[0]
    second = scenes.RULES[1]
    ok1 = getattr(p, first.attr).start()
    ok2 = getattr(p, second.attr).start()
    check_true("同一时刻只演一场", ok1 and not ok2,
               "第一场 %s、第二场 %s" % (ok1, ok2))
    getattr(p, first.attr).stop()

    # ---------- 5. 动作菜单的名字要短 ----------
    # 菜单长了两字以上就顶到屏幕边、扫一眼也慢。动作子菜单清一色两个字。
    labels = []
    for i in range(p.menu.index("end") + 1):
        if p.menu.type(i) != "cascade":
            continue
        if p.menu.entrycget(i, "label") != "动作":
            continue
        sub = p.menu.nametowidget(p.menu.entrycget(i, "menu"))
        for j in range(sub.index("end") + 1):
            if sub.type(j) != "separator":
                labels.append(sub.entrycget(j, "label"))
    long_names = [n for n in labels if len(n) > 2]
    check_true("动作菜单名不超过两个字", bool(labels) and not long_names,
               "共 %d 项，超标：%s" % (len(labels), long_names or "无"))

    # 事件子菜单：刷一只的项直接写怪名（史莱姆 / 僵尸 / 兔子 / 迷失女孩），
    # 刷一串的才带「随机」两个字。以前写成「叫一只史莱姆来」，菜单窄，一眼扫不完。
    evt = []
    for i in range(p.menu.index("end") + 1):
        if p.menu.type(i) != "cascade":
            continue
        if p.menu.entrycget(i, "label") != "事件":
            continue
        sub = p.menu.nametowidget(p.menu.entrycget(i, "menu"))
        for j in range(sub.index("end") + 1):
            if sub.type(j) == "separator":
                continue
            evt.append((sub.type(j), sub.entrycget(j, "label")))
    onces = [n for t, n in evt if t == "command"]
    toggles = [n for t, n in evt if t == "checkbutton"]
    check_true("刷一只的事件只写怪名", bool(onces)
               and all(len(n) <= 4 and "叫" not in n for n in onces),
               "共 %d 项：%s" % (len(onces), onces))
    check_true("有史莱姆也有僵尸（僵尸是加的，没顶掉史莱姆）",
               "史莱姆" in onces and "僵尸" in onces, "单只：%s" % onces)
    check_true("随机项才带「随机」", bool(toggles)
               and all(n.startswith("随机") for n in toggles),
               "开关：%s" % toggles)
    close(p)

    info("结构", "%d 只怪、%d 场戏、%d 种运动、%d 种行为"
         % (len(mobs.SPECS), len(scenes.RULES),
            len(mobs.MOTIONS), len(mobs.BEHAVIORS)))


main()
sys.exit(finish())
