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
from deskpet import art, paths  # noqa: E402
from deskpet.ui import actions  # noqa: E402
from PIL import Image  # noqa: E402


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

    # ---------- 6. 睡觉要有床：原版贴图 + 人躺在上面 ----------
    bed_src = Image.open(paths.BED).convert("RGBA")
    check_true("床是原版 64x32 的放置贴图", bed_src.size == (64, 32),
               "实际 %s" % (bed_src.size,))

    lie = art.render_lie(size=78)
    px = lie.load()
    w, h = lie.size
    # 床底那一排木头（棕色）、被面（偏蓝）、上半部分的人，缺一样都不算「睡在床上」
    wood = sum(1 for x in range(w)
               if (lambda p: p[3] > 200 and p[0] > p[2] + 20)(px[x, h - 3]))
    blue = sum(1 for y in range(h - 18, h - 8) for x in range(w)
               if (lambda p: p[3] > 200 and p[2] > p[0] + 12)(px[x, y]))
    body = sum(1 for y in range(0, h - 20) for x in range(w) if px[x, y][3] > 200)
    check_true("床上铺满木头和被子", wood > w * 0.6 and blue > 40,
               "木头 %d/%d，被子 %d 像素" % (wood, w, blue))
    check_true("被子里躺着人", body > 150, "上身像素 %d" % body)

    # 原版比例：床 64 宽、玩家帧 40x56，躺下是整帧转 90°，床上 1 像素 = 帧里 1 像素。
    # 可见身体在帧里只有 26x46，所以躺在床上的身子长 46/64 床宽、厚 26/64 床宽，
    # 头顶留 8 像素透明边落在枕头上，脚端留 2 像素、不碰床尾。
    m = art.lie_metrics(78)
    unit = m["bed_w"] / 64.0
    bed_x = (w - m["bed_w"]) / 2.0
    cols = [x for y in range(0, h - 26) for x in range(w) if px[x, y][3] > 200]
    rows = [y for y in range(0, h) for x in range(w) if px[x, y][3] > 200]
    body_w = (max(cols) - min(cols) + 1) if cols else 0
    want_w = round(46 / 64.0 * m["bed_w"])
    check_true("人长按原版占床宽 46/64", abs(body_w - want_w) <= 2,
               "人长 %d，应为 %d" % (body_w, want_w))
    check_true("头枕在枕头上（床头留出帧顶 8 像素透明边）",
               abs(min(cols) - (bed_x + 8 * unit)) <= 2,
               "头沿 x=%d，应在 %.0f" % (min(cols), bed_x + 8 * unit))
    check_true("脚不顶床尾（帧底 2 像素 + 床尾余量）",
               max(cols) < bed_x + 58 * unit,
               "脚沿 x=%d，床尾 %.0f" % (max(cols), bed_x + 58 * unit))
    check_true("背贴在被面上，不悬空", max(rows) >= h - m["surface"],
               "身体最低 y=%d，被面 %.0f" % (max(rows), h - m["surface"]))

    # 三种配色都能躺，不能只有 ash 有床
    forms_ok = all(art.render_lie(form=f, size=78).getbbox() is not None
                   for f in art.FORM_ORDER)
    check_true("三种配色都躺得上床", forms_ok)

    # ---------- 7. 原版 Zzz 图标挂在枕头那一侧（床头朝左），醒来收掉 ----------
    from deskpet import fx
    icon = Image.open(paths.SLEEP_ICON)
    check_true("睡觉图标是原版 32x18", icon.size == (32, 18), "实际 %s" % (icon.size,))

    p.sleep()
    made = []
    real_img = p.canvas.create_image
    p.canvas.create_image = lambda x, y, **kw: made.append((x, y)) or real_img(x, y, **kw)
    fx.zzz(p)
    p.canvas.create_image = real_img
    check_true("Zzz 在枕头那一侧（左边）", made and made[0][0] < w * 0.5,
               "Zzz 位置 %s" % (made[:1],))
    icon_items = [q["item"] for q in p.particles if q.get("sleep_icon")]
    check_true("睡着时头顶挂着图标", len(icon_items) == 1, "图标 %d 个" % len(icon_items))
    check_true("重复调用不会叠出第二个", (fx.zzz(p) or True) and
               len([q for q in p.particles if q.get("sleep_icon")]) == 1)

    p.wake()
    pump(p, 0.2)
    check_true("醒来图标就收掉",
               not [q for q in p.particles if q.get("sleep_icon")])

    info("睡觉", "窗口 %.0f~%.0f 秒，犯困骰子 %.0f~%.0f 秒一次"
         % (actions.SLEEP_TIME[0], actions.SLEEP_TIME[1],
            states.DOZE_GAP[0], states.DOZE_GAP[1]))
    close(p)


main()
sys.exit(finish())
