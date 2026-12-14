# -*- coding: utf-8 -*-
"""兔子被打死后，白烟是不是「当场」就冒（不是等闪白结束才冒）。

之前 _puff 放在消失那一步：命中 → 白闪 0.22 秒 → 才冒烟，看着像卡了一下。
现在挪到 _die()，命中那一帧就该有粒子。这里用一个假粒子系统数调用次数，
不去碰真实战斗画布，也不会动鼠标。
"""
from __future__ import annotations

import sys
from types import SimpleNamespace

from harness import check_true, close, pet, pump, finish


class FakeParticles:
    """够 _puff 用的最小假身：stage.canvas 非空，数 block / flash 次数。"""

    def __init__(self):
        self.stage = SimpleNamespace(canvas=object(), vl=0, vt=0)
        self.blocks = 0
        self.flashes = 0

    def block(self, *a, **kw):
        self.blocks += 1

    def flash(self, *a, **kw):
        self.flashes += 1


def main():
    p = pet()
    b = p.bunny
    ok = b.start()
    check_true("兔子出场", ok)
    fx = FakeParticles()
    b.fx = fx

    cx, cy = b.x + b.w * 0.5, b.y + b.h * 0.5
    b.on_hit(cx, cy)

    # 命中那一帧：烟（≥10 粒）+ 一下白闪，本体还在
    check_true("命中当场就有粒子", fx.blocks >= 10, "block=%d" % fx.blocks)
    check_true("命中当场有一记白闪", fx.flashes == 1, "flash=%d" % fx.flashes)
    check_true("当场没消失（先白闪一下）", b.active and b.dying)
    first = fx.blocks

    # 0.15 秒后才关窗，且关窗时不再补喷一次
    pump(p, 0.05)
    check_true("0.05s 时本体还在", b.active)
    pump(p, 0.15)
    check_true("0.2s 后本体消失", not b.active)
    check_true("关窗没有再喷一遍", fx.blocks == first,
               "block 仍为 %d，累计 %d" % (first, fx.blocks))

    p.tweak_panel = None
    close(p)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
