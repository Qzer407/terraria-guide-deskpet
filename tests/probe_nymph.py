# -*- coding: utf-8 -*-
"""手动诊断：宁芙/迷失女孩到底有没有在播动画、朝向对不对。

不进 run_all（要开可见窗口、跑十几秒）。用法：

    python tests\probe_nymph.py

会打印每 0.1 秒的采样：(时间, 阶段, 角色x, 朝向, 帧号, anim)。
判读方法：
  · 帧号在 0..13 之间来回变 = 有走路动画；一直卡在同一个数 = 平移
  · 朝向：宁芙往左走时 dir 应该是 -1（素材原生朝左，不镜像）
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import ROOT, pet, pump, close  # noqa: E402

sys.path.insert(0, ROOT)

import time as _t  # noqa: E402


def main():
    p = pet(hidden=False, scale="小")
    ev = p.event
    if not ev.start():
        print("事件没起来：battle 在打？", p.battle.active)
        close(p)
        return

    # 放到向导右边 520px：先让向导自己走过去（这段就是用户说的「走过去」）
    ev.x = min(p.x + 520, ev.stage.vl + ev.stage.vw - 60)
    ev.dir = -1
    ev._set_state("wait")

    t0 = time.perf_counter()
    last = 0.0
    rows = 0
    while _t.perf_counter() - t0 < 14.0:
        p.root.update()
        _t.sleep(0.004)
        age = _t.perf_counter() - t0
        if age - last < 0.10:
            continue
        last = age
        mob = ev.mob
        if mob is None:
            print("t=%5.2f  %-9s  女孩 x=%7.1f dir=%+d  向导 x=%7.1f" %
                  (age, ev.state, ev.x, ev.dir, p.x))
        else:
            v = mob.motion.visual()
            print("t=%5.2f  %-9s  宁芙 x=%7.1f dir=%+d  帧=%2d  anim=%.2f  向导 x=%7.1f mode=%s"
                  % (age, ev.state, mob.x, mob.dir, v.get("idx", 0),
                     getattr(mob.motion, "anim", 0.0), p.x, p.mode))
        rows += 1
        if not ev.active:
            break

    print("\n共 %d 个采样" % rows)
    print("向导当前：x=%.1f dir=%+d mode=%s target_x=%s"
          % (p.x, p.dir, p.mode, getattr(p, "target_x", None)))
    close(p)


main()
