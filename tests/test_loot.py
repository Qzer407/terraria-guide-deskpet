# -*- coding: utf-8 -*-
"""拾取：走多近才吸、吸的过程中人是不是已经停下了。

之前是「离 187px 就吸」，人物还隔着两个多身位东西就飞起来，
飞行动画和走路动作对不上。现在改成「走到手边（0.55 个身位）才吸」。
"""
import sys
import time

from harness import ROOT, check, check_true, close, finish, info, pet, pump  # noqa: E402

sys.path.insert(0, ROOT)

import main  # noqa: E402
from deskpet import app as petapp  # noqa: E402


def main_():
    p = pet()
    p.x = 700.0
    pump(p, 0.3)
    w = p._win_size()[0]
    cx = p.x + w / 2
    reach = max(w * petapp.PICKUP_REACH, 38.0 * p.ui)
    info("窗口", "%d px，吸附半径 %.1f px（%.2f 身位）" % (w, reach, reach / w))

    # 别让它自己走过去捡，这里只测「什么时候吸」
    p.next_loot_at = time.time() + 1e9

    # --- 远处（2.6 个身位）不该吸 ---
    far = p.drop_loot(cx + 200, p.ground, "coin")
    pump(p, 0.6)
    check_true("远处不吸", not getattr(far, "in_flight", False),
               "距离 %.0f px，上限 %.0f" % (200, reach))
    check_true("远处也没消失", far in p.loot)

    # --- 挪进吸附半径就该吸 ---
    far.move_to(cx + reach * 0.6 - far.size / 2, far.base_y)
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < 0.3 and not getattr(far, "in_flight", False):
        p.root.update()
        time.sleep(0.004)
    check_true("走到手边才吸", getattr(far, "in_flight", False))

    # --- 吸完：进兜、从地上消失、总时长够短 ---
    coins0 = p.coins
    t1 = time.perf_counter()
    while far in p.loot and time.perf_counter() - t1 < 1.5:
        p.root.update()
        time.sleep(0.004)
    cost = time.perf_counter() - t1
    check_true("吸完从地上消失", far not in p.loot)
    check_true("落了袋", p.coins > coins0, "%d -> %d" % (coins0, p.coins))
    # 0.12 飞 + 0.10 攥 = 0.22；主循环 30fps 轮询，实际会多出两三帧
    check("吸附全程", 0.30, cost, 0.25, "s", "0.12 飞 + 0.1 攥 + 轮询误差")

    close(p)


main_()
sys.exit(finish())
