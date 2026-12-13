# -*- coding: utf-8 -*-
"""睡觉：自己会犯困、会自然醒、被怪吵醒。

以前 `sleep()` 只 set_mode 不给时长，只有点击 / 拖动才醒：
  · 勾着跟随的时候他睡着 = 永久罢工，跟谁都不动
  · 睡着还能开场，戏在外面空转，他一步不演（E2E 里量到 3 秒全是 sleep）
现在三件事都钉住。
"""
import sys
import time

from harness import ROOT, check_true, close, finish, info, pet, pump  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import states  # noqa: E402
from deskpet.ui import actions  # noqa: E402


def main():
    p = pet()
    p.x = 600.0
    pump(p, 0.2)

    # ---------- 1. 睡下去就有自然醒的窗口 ----------
    p.next_wander = time.time() + 1e9
    p.next_loot_at = time.time() + 1e9
    p.sleep()
    now = time.perf_counter()
    left = p.mode_until - now
    check_true("睡着时在睡", p.mode == "sleep", "mode=%s" % p.mode)
    check_true("睡觉有时间上限（会自然醒）",
               actions.SLEEP_TIME[0] - 2 <= left <= actions.SLEEP_TIME[1] + 2,
               "还剩 %.1f 秒，窗口 %s" % (left, actions.SLEEP_TIME))

    # ---------- 2. 到点自己醒 ----------
    p.mode_until = time.perf_counter() - 0.01
    pump(p, 0.25)
    check_true("到点自然醒", p.mode != "sleep", "mode=%s" % p.mode)

    # ---------- 3. 闲着会自己犯困 ----------
    # 骰子固定成必中，计时器拨到 0：idle 一帧就该睡下去
    real_chance = states.DOZE_CHANCE
    states.DOZE_CHANCE = 1.0
    p.set_mode("idle")
    p.next_doze = 0.0
    pump(p, 0.2)
    check_true("闲着自己会犯困", p.mode == "sleep", "mode=%s" % p.mode)
    check_true("犯困之后计时器往后推了", p.next_doze > time.time(),
               "next_doze 差 %.0f 秒" % (p.next_doze - time.time()))
    states.DOZE_CHANCE = real_chance

    # ---------- 4. 怪刷出来就把他叫醒 ----------
    p.sleep()
    before = p.mode
    p.battle_on = True
    started = p.battle.start()
    check_true("睡着也能刷怪", started and p.battle.active,
               "start=%s active=%s" % (started, p.battle.active))
    check_true("怪一出来人就醒", p.mode != "sleep",
               "%s → %s" % (before, p.mode))
    p.battle.stop()

    # ---------- 5. 睡着的时长不是永久的（跟随不会因此永久失灵） ----------
    p.sleep()
    p.mode_until = time.perf_counter() - 0.01
    pump(p, 0.2)
    check_true("睡完能回到自己的事上", p.mode in ("idle", "walk", "run"),
               "mode=%s" % p.mode)

    info("睡觉", "窗口 %.0f~%.0f 秒，犯困骰子 %.0f~%.0f 秒一次"
         % (actions.SLEEP_TIME[0], actions.SLEEP_TIME[1],
            states.DOZE_GAP[0], states.DOZE_GAP[1]))
    close(p)


main()
sys.exit(finish())
