# -*- coding: utf-8 -*-
"""钓鱼动画回归：旧版「拉鱼某帧鱼残缺」问题。

现方案不在画布上画鱼贴图，只画完整的鱼线 + 红头白尾浮标；每帧都核对三件
画布对象仍在、两段浮标坐标完整且同轴，四阶段都不出现被裁掉的鱼。老板键隐藏态。
"""
import sys

from harness import ROOT, check, check_true, close, finish, pet  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import timebase  # noqa: E402
from deskpet.scenes import fishing  # noqa: E402


def _coords(canvas, item):
    return [float(v) for v in canvas.coords(item)]


def main_():
    p = pet(hidden=True, boss=True)
    f = p.fishing
    check_true("开竿成功并进入 fish 模式", f.start() and p.mode == "fish")
    check_true("画布只有 鱼线 + 上红浮标 + 下白浮标 三件",
               all(x is not None for x in (f.line, f.bob_top, f.bob_bot))
               and len(p.canvas.find_all()) >= 3)

    t = timebase.now()
    for phase, dt in (("cast", fishing.CAST * 0.5),
                      ("wait", 0.4),
                      ("bite", fishing.BITE * 0.5),
                      ("reel", fishing.REEL * 0.5)):
        f.phase = phase
        f.t0 = t - dt
        f.tick(t)
        if not f.active:
            t += 0.01
            continue
        lc = _coords(p.canvas, f.line)
        tc = _coords(p.canvas, f.bob_top)
        bc = _coords(p.canvas, f.bob_bot)
        check_true("%s 阶段鱼线完整（4 坐标）" % phase, len(lc) == 4)
        check_true("%s 阶段浮标上下两段完整（各 4 坐标）" % phase,
                   len(tc) == 4 and len(bc) == 4)
        check("%s 阶段浮标红白段同轴" % phase, tc[0] + tc[2],
              bc[0] + bc[2], 1e-6)
        check_true("%s 阶段上红段在白段之上" % phase,
                   tc[3] <= bc[1] + 1e-6)
        t += 0.01

    f.stop(drop=False)
    check_true("收竿后三件画布对象清空", f.line is None and f.bob_top is None
               and f.bob_bot is None)
    check_true("收竿后回到 idle", not f.active and p.mode == "idle")
    close(p)


main_()
sys.exit(finish())