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
    dur_seen = None
    while time.perf_counter() - t0 < 0.3 and not getattr(far, "in_flight", False):
        p.root.update()
        time.sleep(0.004)
        if far.in_flight and p._flying and dur_seen is None:
            dur_seen = p._flying[0]["dur"]
    check_true("走到手边才吸", getattr(far, "in_flight", False))
    if dur_seen is None and p._flying:
        dur_seen = p._flying[0]["dur"]

    # --- 吸完：进兜、从地上消失、总时长够短 ---
    coins0 = p.coins
    t1 = time.perf_counter()
    while far in p.loot and time.perf_counter() - t1 < 1.5:
        p.root.update()
        time.sleep(0.004)
    cost = time.perf_counter() - t1
    check_true("吸完从地上消失", far not in p.loot)
    check_true("落了袋", p.coins > coins0, "%d -> %d" % (coins0, p.coins))
    # 飞行 = PICKUP_GRAB/PICKUP_FPS = 0.222 s（东西到手），
    # 之后手举着东西定格到动作末 + PICKUP_TAKE = 3/9 + 0.10 = 0.433 s 才收掉。
    check("吸附全程", 0.43, cost, 0.18, "s", "0.22 飞 + 定格到动作末 + 轮询误差")

    # --- 时序契约：飞多久由「第几帧抓到手」倒推，不能另有各算各的时长 ---
    check("飞行与抓取帧同刻", petapp.PICKUP_GRAB / petapp.PICKUP_FPS, dur_seen or -1,
          0.01, "s", "dur 必须 == PICKUP_GRAB / PICKUP_FPS")

    # --- 掉两枚：一次抬手只抓一件，剩下的排队（不再一起飞） ---
    c1 = p.drop_loot(cx + 8, p.ground, "coin")
    c2 = p.drop_loot(cx + 16, p.ground, "coin")
    flying_max = 0
    t2 = time.perf_counter()
    while time.perf_counter() - t2 < 2.5 and (c1 in p.loot or c2 in p.loot):
        p.root.update()
        time.sleep(0.004)
        flying_max = max(flying_max, sum(1 for d in p.loot if d.in_flight))
    check("一次只抓一件", 1, flying_max, 0, "件", "两枚金币串行，不并发")
    check_true("两枚都收了", c1 not in p.loot and c2 not in p.loot)

    close(p)


main_()
sys.exit(finish())
