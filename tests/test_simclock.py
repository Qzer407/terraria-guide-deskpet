# -*- coding: utf-8 -*-
"""统一 60Hz 模拟时钟：固定 1/60 步长、无漂移、单帧上限 6、暂停恢复清零。"""
import sys

from harness import ROOT, check, check_true, finish  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import config as og  # noqa: E402
from deskpet.simclock import SimClock, FIXED_DT  # noqa: E402


def main_():
    check_true("FIXED_DT == 原版 TICK(1/60)", abs(FIXED_DT - og.TICK) < 1e-12)

    c = SimClock()
    total = 0
    # 模拟 24ms 一帧跑 5 秒：应累计接近 300 tick（固定步长无漂移）
    for _ in range(208):
        total += c.advance(0.024)
    check_true("5s 帧流累计 60Hz tick 数约 299-300",
               298 <= total <= 301, "total=%d acc=%.4f" % (total, c.acc))

    # 1 秒 12ms 高帧率：应恰好 60 tick
    c2 = SimClock()
    got = sum(c2.advance(0.012) for _ in range(84))
    check_true("12ms×84 帧 ≈ 60 tick", 59 <= got <= 61, "got=%d" % got)

    # 单帧大卡顿：最多补 6 tick，不猛跳
    c3 = SimClock()
    n = c3.advance(2.0)
    check_true("卡顿 2s 单帧只补 6 tick", n == 6, "n=%d" % n)

    # dt=0 / 负数不推进
    check_true("dt<=0 不推进", c3.advance(0.0) == 0 and c3.advance(-0.5) == 0)

    # reset 清累积
    c4 = SimClock()
    c4.advance(0.01)
    acc_before = c4.acc
    c4.reset()
    check_true("reset 清空累积", acc_before > 0 and c4.acc == 0.0)
    finish()


main_()
sys.exit(finish())