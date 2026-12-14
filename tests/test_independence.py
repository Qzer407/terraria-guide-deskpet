# -*- coding: utf-8 -*-
"""怪和向导是两套东西：人被抓起来搬走，怪该干嘛还干嘛。

以前两条路都是「人一进 drag / fall，整场戏解散」：
  · 史莱姆：先 stop()（连怪带箭一起没），后来改成暂停一帧（定格）
  · 迷失女孩：tick 里直接 stop() —— 一拖动她就消失
两条都违背「怪物和向导脱离」这条原则。这里钉住：
拖动期间怪继续自己的动作，向导不被 AI 拽走；松手两边都还在。
另外把「站在平台上捡东西」也钉一下（以前 `not self.perch` 把平台排除在外）。
"""
import sys
import time

from harness import ROOT, check_true, close, finish, info, pet, pump  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import win32 as win32mod  # noqa: E402

FAKE = 700101
PLAT = (150, 500, 900, 540)
REAL_WINDOW_RECT = win32mod.window_rect


def fake_platform(p):
    """给这只桌宠装一块假平台，并让它站上去。"""
    p.perch = {"hwnd": FAKE, "rect": PLAT, "until": time.time() + 600}
    p.x = 300.0
    p.y = float(PLAT[1] - p._win_size()[1])
    p.set_mode("idle")
    p._place()


def main():
    win32mod.window_rect = lambda hwnd: PLAT if hwnd == FAKE else None

    # ---------------- 一、拖动：史莱姆照常动 ----------------
    p = pet()
    p._perch_candidates = lambda: [(FAKE, PLAT)]
    p._covered_at = lambda *a: False
    p.x = 700.0
    p.root.update()

    b = p.battle
    b.start("slime")          # 点明要史莱姆：不传的话晚上会刷成僵尸，这条就测不着「弹跳」
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < 0.5:
        p.root.update()
        time.sleep(0.004)
    before = b.mob.x if b.mob is not None else None
    now0 = b.mob._now if b.mob is not None else 0.0
    check_true("史莱姆开场", b.active and before is not None)

    # 模拟「鼠标按住并开始拖」：dragging + 模式 drag
    p.dragging = True
    p.drag_moved = True
    p.set_mode("idle")                 # 故意先不设 drag，看主循环会不会自己纠正
    y0 = p.y
    t_d = time.perf_counter()
    while time.perf_counter() - t_d < 0.25:
        p.root.update()
        time.sleep(0.01)
    check_true("拖动时主循环强制 drag", p.mode == "drag", "mode=%s" % p.mode)
    for _ in range(40):                # 史莱姆是「跳一下歇一会儿」，给足 1.2 秒
        p.y = y0                      # 鼠标没动：位置就是不动
        p.root.update()
        time.sleep(0.03)
    check_true("拖动时人不会被拽回地面", abs(p.y - y0) < 1.5,
               "y=%.1f 期望 %.1f" % (p.y, y0))
    moved = abs(b.mob.x - before) if b.mob is not None else 0.0
    stepped = (b.mob._now - now0) if b.mob is not None else 0.0
    check_true("拖动时史莱姆没定格", b.active and b.mob is not None
               and stepped > 0.6 and moved > 0.5,
               "推进 %.2fs，位移 %.1f px，active=%s" % (stepped, moved, b.active))

    p.dragging = False
    p.set_mode("fall")
    p.y = y0
    pump(p, 0.6)
    check_true("松手后史莱姆还在", b.active and b.mob is not None,
               "active=%s mob=%s" % (b.active, b.mob is not None))
    b.stop()

    # ---------------- 二、拖动：迷失女孩不消失 ----------------
    # 上一段留了 set_mode("fall")：落地的动画没跑完的话，迷失女孩 start() 会
    # 直接拒收（mode 还在 fall），等它落地站稳再叫，别赌帧数
    t_land = time.perf_counter()
    while p.mode in ("fall", "drag") and time.perf_counter() - t_land < 3.0:
        p.root.update()
        time.sleep(0.004)
    ok = p.event.start()
    check_true("迷失女孩出场", ok and p.event.active)
    t1 = time.perf_counter()
    while p.event.state != "wait" and time.perf_counter() - t1 < 3.0:
        p.root.update()
        time.sleep(0.004)
    state0 = p.event.state
    p.dragging = True
    p.drag_moved = True
    p.set_mode("idle")
    for _ in range(20):
        p.root.update()
        time.sleep(0.03)
    check_true("拖动时迷失女孩不消失", p.event.active,
               "state %s -> %s" % (state0, p.event.state))
    p.dragging = False
    p.set_mode("idle")
    pump(p, 0.4)
    check_true("松手后迷失女孩还在", p.event.active, "state=%s" % p.event.state)
    p.event.stop()

    # ---------------- 三、同一平台上掉的东西会自己捡 ----------------
    p.perch = None
    p.set_mode("idle")
    p.y = float(p._ground_y())
    pump(p, 0.2)
    fake_platform(p)
    w, h = p._win_size()
    p.next_loot_at = time.time()
    dot = p.drop_loot(p.x + w / 2, float(PLAT[1]), "coin")
    t2 = time.perf_counter()
    got = False
    while time.perf_counter() - t2 < 6.0:
        p.root.update()
        time.sleep(0.004)
        if dot not in p.loot:
            got = True
            break
    check_true("平台上会自己捡东西", got,
               "loot 还剩 %d 件，coins=%d" % (len(p.loot), p.coins))

    # ---------------- 四、别的层掉的东西不伸手 ----------------
    p.perch = None
    p.set_mode("idle")
    p.y = float(p._ground_y())
    pump(p, 0.2)
    for d in list(p.loot):
        try:
            d.destroy()
        except Exception:
            pass
    p.loot.clear()
    fake_platform(p)
    before_coins = p.coins
    p.next_loot_at = time.time()
    low = p.drop_loot(p.x + w / 2, p.ground, "coin")   # 掉在下面地面上
    t3 = time.perf_counter()
    while time.perf_counter() - t3 < 2.5:
        p.root.update()
        time.sleep(0.004)
    check_true("别层的东西不伸手", low in p.loot and p.coins == before_coins,
               "还剩 %d 件，coins %d -> %d" % (len(p.loot), before_coins, p.coins))

    # ---------------- 五、单击不算拖：不能卡在被拎起来那个姿势 ----------------
    # 现场反馈：点一下（按下就抬）人会被切成 drag，松手又走不到 fall，卡在被拎着的姿势，
    # 得再拖一次才放得下。规矩是「挪过鼠标才算拖」。
    from deskpet.app import DRAG_START_PX    # noqa: E402
    p.set_mode("idle")
    pump(p, 0.2)
    p.on_press(type("E", (), {"x_root": p.x + 20, "y_root": p.y + 40})())
    pump(p, 0.25)
    check_true("按着没动不切 drag", p.mode != "drag", "mode=%s" % p.mode)
    p.on_release(type("E", (), {"x_root": p.x + 20, "y_root": p.y + 40})())
    pump(p, 0.35)
    check_true("单击后没卡在 drag", p.mode != "drag", "mode=%s" % p.mode)

    # 真的拖起来还是要有被拎起来的姿势（松手往下掉）
    p.on_press(type("E", (), {"x_root": p.x + 20, "y_root": p.y + 40})())
    p.on_drag(type("E", (), {"x_root": p.x + 60, "y_root": p.y + 70})())
    pump(p, 0.2)
    check_true("真拖起来有 drag 姿势", p.mode == "drag", "mode=%s" % p.mode)
    p.on_release(type("E", (), {"x_root": p.x + 60, "y_root": p.y + 70})())
    pump(p, 0.1)
    check_true("松手就离开 drag", p.mode != "drag", "mode=%s" % p.mode)

    # 阈值之内的小抖动一个像素都不该搬窗口 —— 现场反馈「点一下就把人拖起来了」，
    # 根子就在这里：以前 on_drag 无条件写 self.x/self.y，手抖 1px 窗口就跟一下。
    # 门槛取 app.DRAG_START_PX（按 ui 缩放），测试跟着常量走，别写死数字。
    from deskpet.app import DRAG_START_PX        # noqa: E402
    p.set_mode("idle")
    pump(p, 0.2)
    x0, y0 = p.x, p.y
    ex, ey = p.x + 20, p.y + 40
    lim = DRAG_START_PX * p.ui
    p.on_press(type("E", (), {"x_root": ex, "y_root": ey})())
    p.on_drag(type("E", (), {"x_root": ex + 2, "y_root": ey + 2})())
    check_true("阈值之内不搬窗口", (p.x, p.y) == (x0, y0),
               "%s -> %s" % ((x0, y0), (p.x, p.y)))
    check_true("阈值之内不切 drag", p.mode != "drag" and not p.drag_moved,
               "mode=%s moved=%s" % (p.mode, p.drag_moved))
    # 手抖到门槛边上（0.9 倍）也不算拖
    p.on_drag(type("E", (), {"x_root": ex + lim * 0.9, "y_root": ey})())
    check_true("门槛边上的抖动还是点击", p.mode != "drag" and not p.drag_moved,
               "mode=%s moved=%s" % (p.mode, p.drag_moved))
    # 刚越过阈值：进入拖状态，但窗口不瞬移（基准重新锚在当前位置）
    p.on_drag(type("E", (), {"x_root": ex + lim + 4, "y_root": ey + lim + 6})())
    check_true("越过阈值才进 drag", p.drag_moved and p.mode == "drag",
               "mode=%s moved=%s" % (p.mode, p.drag_moved))
    check_true("刚过阈值不瞬移", (p.x, p.y) == (x0, y0),
               "%s -> %s" % ((x0, y0), (p.x, p.y)))
    p.on_drag(type("E", (), {"x_root": ex + 60, "y_root": ey + 70})())
    check_true("真拖起来才跟手", (p.x, p.y) != (x0, y0),
               "%s -> %s" % ((x0, y0), (p.x, p.y)))
    p.on_release(type("E", (), {"x_root": ex + 60, "y_root": ey + 70})())

    win32mod.window_rect = REAL_WINDOW_RECT
    close(p)


main()
sys.exit(finish())
