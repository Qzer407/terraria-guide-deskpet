# -*- coding: utf-8 -*-
"""兔子：原版小动物，上场 → 跳着走 → 人靠近就逃 → 待够了自己走掉。

跑：python tests\test_bunny.py
"""
from __future__ import annotations

import json
import time

from harness import check as check_n, check_true as check, finish, pet, pump

from deskpet import store
from deskpet.scenes import RULES
from deskpet.scenes import bunny as bunny_mod


def main():
    p = pet()
    k = p.k
    print("[info] 开始                       画布 %s，k=%.4f" % (p._win_size(), k))

    # ---- 1 默认开着、还没上场 ----
    check("默认允许刷兔子", p.bunny_on is True)
    check("一开始没有兔子", not p.bunny.active)
    rule = [r for r in RULES if r.key == "bunny"]
    check("规则表里有兔子", len(rule) == 1)
    check("规则挂在 bunny_on 上", bool(rule) and rule[0].enabled == "bunny_on")

    # ---- 2 素材是原版 30x28、7 帧 ----
    check_n("一帧 30x28", 30 / 28.0, bunny_mod.SRC_W / float(bunny_mod.SRC_H), 0.001)
    check("切成 7 帧", bunny_mod.N_FRAMES == 7, str(bunny_mod.N_FRAMES))

    # ---- 3 叫一只出来 ----
    p.summon_bunny()
    pump(p, 0.15)
    b = p.bunny
    check("兔子上场了", b.active and b.win is not None)
    check_n("窗口按 30x28 的比例", 30 / 28.0, b.w / float(b.h), 0.06, note="%dx%d" % (b.w, b.h))
    check_n("脚踩在人的落脚线上", 0.0, b.y + b.h - p.stand_feet(), 2.0,
            note="底边 %.1f / 落脚线 %.1f" % (b.y + b.h, p.stand_feet()))
    check("有 7 张正向帧", len(b.photos) == 7)
    check("有 7 张镜像帧", len(b.photos_flip) == 7)

    # ---- 3b 朝向：原版帧朝左，往右跳才镜像 ----
    # 证据不是「我觉得」：原版 Bunny 第 0 帧里眼睛（RGB 都 < 40 的暗像素）在 x=6~7，
    # 左边 10 列 184 个不透明像素、右边 10 列 84 个 —— 脸和耳朵都在左边。
    from PIL import Image       # noqa: E402
    sheet = Image.open(bunny_mod.paths.BUNNY_SHEET).convert("RGBA")
    f0 = sheet.crop((0, 0, bunny_mod.SRC_W, bunny_mod.SRC_H)).load()
    eye = [x for y in range(bunny_mod.SRC_H) for x in range(bunny_mod.SRC_W)
           if f0[x, y][3] > 0 and max(f0[x, y][:3]) < 40]
    check("原版眼睛在左半边", bool(eye) and max(eye) < bunny_mod.SRC_W / 2,
          "x=%s" % (sorted(set(eye)) if eye else None))

    # 往右跳：显示镜像帧（flip=True）；往左跳：显示原帧
    b.phase = "hop"
    b.hop_t0 = time.perf_counter()
    b.hop_from = b.hop_to = b.x
    b.deadline = time.perf_counter() + 30.0
    b.leaving = False
    b.dir = 1
    pump(p, 0.05)
    check("往右跳用镜像帧", getattr(b, "_cur", (0, None))[1] is True, str(b._cur))
    b.dir = -1
    b.hop_t0 = time.perf_counter()
    pump(p, 0.05)
    check("往左跳用原帧", getattr(b, "_cur", (0, None))[1] is False, str(b._cur))
    b.phase = "rest"

    # ---- 4 会跳着走 ----
    x0 = b.x
    pump(p, 1.6)
    check("跳着挪了位置", abs(b.x - x0) > 6.0 * k, "%.1f -> %.1f" % (x0, b.x))
    check("没跳出屏幕还在", b.active)

    # ---- 5 人一靠近就逃 ----
    b.phase = "rest"
    b.t_next = time.perf_counter()
    b.x = p.x + p._win_size()[0] * 0.5 - b.w * 0.5 - 8.0 * k   # 贴在人的左边
    b.dir = 1
    b.deadline = time.perf_counter() + 30.0
    b.leaving = False
    pump(p, 0.12)
    check("从人左边靠近就往左逃", b.dir == -1, "dir=%d" % b.dir)

    b.x = p.x + p._win_size()[0] * 0.5 + 8.0 * k               # 换到右边
    b.dir = -1
    b.phase = "rest"
    b.t_next = time.perf_counter()
    pump(p, 0.12)
    check("从人右边靠近就往右逃", b.dir == 1, "dir=%d" % b.dir)

    # ---- 6 待够了自己走掉 ----
    b.deadline = time.perf_counter() - 0.01
    b.phase = "rest"
    b.t_next = time.perf_counter()
    pump(p, 0.1)
    check("到点就进入离场", b.leaving)
    # 把它一路推出屏幕。固定 rest 相位并对齐 hop 端点：不然 hop 中段 tick 会用
    # 抛物线插值覆盖人为位移，出屏判定偶发不触发（测试推进口径问题，非产品退化）。
    for _ in range(40):
        b.phase = "rest"
        b.hop_from = b.hop_to = b.x = b.x + (b.w + 40) * b.dir
        pump(p, 0.02)
        if not b.active:
            break
    check("出屏就收场", not b.active and b.win is None)

    # ---- 7 开关与存档 ----
    p.bunny_var.set(False)
    p._toggle_bunny()
    check("勾掉就不再刷", p.bunny_on is False)
    p.bunny_var.set(True)
    p._toggle_bunny()
    check("勾回来又刷", p.bunny_on is True)

    store.save(p)
    payload = {}
    try:
        with open(store.CONFIG_PATH, encoding="utf-8") as f:
            payload = json.load(f)
    except Exception:
        pass
    check("存档里记了 bunny_on", payload.get("bunny_on") is True,
          str(payload.get("bunny_on")))

    # ---- 7.5 兔子在场上不占刷怪名额 ----
    check("兔子规则标了不挡别人",
          next(r for r in RULES if r.key == "bunny").blocking is False)
    p.bunny.start()
    pump(p, 0.1)
    p.battle_on = True
    p.next_scene["battle"] = 0.0        # 假装史莱姆早就到点了
    p.set_mode("idle")
    pump(p, 1.2)
    check("兔子在场时史莱姆照样刷出来", p.battle.active)
    p.battle.stop()
    p.bunny.stop()
    p.next_scene["battle"] = time.time() + 1e9

    # ---- 8 被拖着 / 掉下去时不上场 ----
    # 直接写 mode：主循环会把没人拽着的 drag 收掉，得在 _tick 之外判这条闸
    p.mode = "drag"
    check("被拖着时叫不出来", p.summon_bunny() is False)
    p.mode = "idle"
    check("放开就能叫出来", p.summon_bunny() is True)
    pump(p, 0.1)
    p.bunny.stop()

    # ---- 9 挨箭：一箭打死，掉一枚铜币 ----
    # 原版 Bunny 5 HP、木箭 5 伤 —— 桌面按「箭数」记血量，木箭口径就是 1 箭。
    p.bunny.start()
    pump(p, 0.1)
    b = p.bunny
    bcx = b.x + b.w * 0.5
    bcy = b.y + b.h * 0.5
    check("箭能打中兔子", b.hit_test(bcx, bcy))
    check("擦着角落不算打中", not b.hit_test(b.x + 1.0, b.y + 1.0))
    check("怪的箭不打兔子", not b.accepts("mob"))
    check("一箭就死", b.hp == 1, "hp=%d" % b.hp)

    # 走真实弹道：目标表故意给空的 —— 兔子是 Arrows.step() 自己补进去的，
    # 这样测的就是「注入」这条路，而不是测试替它把兔子塞进表里
    p.battle_on = True
    p.battle.start()
    pump(p, 0.1)
    arr = p.battle.arrows_sys
    coins_before = len(p.loot_sys.dots)
    arr.launch(bcx - 90.0, bcy, 900.0, 0.0, team="guide")
    for _ in range(60):
        arr.step(0.02, (), None)
        if b.dying or not b.active:
            break
    check("箭打中了兔子（step 自动补的目标）", b.dying, "dying=%s" % b.dying)
    check("命中后箭消失", not arr.arrows, "%d 支" % len(arr.arrows))

    # 闪白 → 消失（原版兔兔不掉钱，所以地上不该多出东西）
    for _ in range(40):
        b.tick(time.perf_counter())
        p.root.update()
        time.sleep(0.01)
        if not b.active:
            break
    check("死后收场、窗口关掉", not b.active and b.win is None)
    # 原版小动物被击杀是「噗」一下散开：白烟 + 肉色碎屑，不是静静消失
    check("死时冒了烟和碎屑", len(p.battle.particles.items) >= 8,
          "%d 颗" % len(p.battle.particles.items))
    check("粒子挂在战斗层画布上", p.battle.particles.items[0]["item"] is not None,
          str(p.battle.particles.items[0]["kind"]))
    check("不掉落物（原版兔兔不掉钱）", len(p.loot_sys.dots) == coins_before,
          "%d -> %d" % (coins_before, len(p.loot_sys.dots)))
    check("DROP_KIND 是空", bunny_mod.DROP_KIND is None, str(bunny_mod.DROP_KIND))
    p.battle.stop()
    p.next_scene["battle"] = time.time() + 1e9

    finish()


if __name__ == "__main__":
    main()
