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
    fly_seen = None
    while time.perf_counter() - t0 < 0.3 and not getattr(far, "in_flight", False):
        p.root.update()
        time.sleep(0.004)
        if far.in_flight and p._flying and fly_seen is None:
            fly_seen = p._flying[0]["fly"]
    check_true("走到手边才吸", getattr(far, "in_flight", False))
    if fly_seen is None and p._flying:
        fly_seen = p._flying[0]["fly"]

    # --- 吸完：进兜、从地上消失、总时长对得上 ---
    coins0 = p.coins
    t1 = time.perf_counter()
    # 顺手盯住两段的分界：① 东西还在飞的时候**不许**抬手（不然就是空手举起来）
    saw_stage1 = saw_stage2 = False
    lay_bad = ""
    while far in p.loot and time.perf_counter() - t1 < 2.5:
        p.root.update()
        time.sleep(0.004)
        f = next((x for x in p._flying if x["dot"] is far), None)
        if f is None:
            continue
        if f["stage"] == 1:
            saw_stage1 = True
            if p.mode == "pickup" and not lay_bad:
                lay_bad = "东西还在半路，人已经抬手了"
        else:
            saw_stage2 = True
            if p.mode != "pickup" and not lay_bad:
                lay_bad = "东西到手了，动作却没开始"
    cost = time.perf_counter() - t1
    check_true("吸完从地上消失", far not in p.loot)
    check_true("落了袋", p.coins > coins0, "%d -> %d" % (coins0, p.coins))
    # 0.22 吸到手边 + 3/9 抬手抓 + 0.10 定格 = 0.653，再加轮询误差
    check("吸附全程", 0.65, cost, 0.20, "s", "0.22 吸 + 0.333 抬手 + 0.10 定格")

    # --- 先后顺序契约：先吸到手边，再抬手；不能一边吸一边已经举着 ---
    check_true("先吸到手边再抬手", saw_stage1 and saw_stage2 and not lay_bad,
               lay_bad or "stage1 时 idle、stage2 时才 pickup")
    check("吸的时长", petapp.PICKUP_FLY, fly_seen or -1, 0.01, "s",
          "fly 必须 == PICKUP_FLY")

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
