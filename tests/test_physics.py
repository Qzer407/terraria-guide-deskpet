# -*- coding: utf-8 -*-
"""物理：向导跳跃、史莱姆抛物线、箭的初速/长度/下坠。

全部用「原版数值 × 换算」当期望值，实测来自真实主循环（30fps 的 after 循环），
所以容差按帧量化误差给（跳高 5%，滞空 10%）。
"""
import sys
import time

from harness import ROOT, check, check_true, close, finish, info, pet, pump  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import config as og  # noqa: E402
from deskpet import states  # noqa: E402


def main():
    p = pet()
    p.x = 600.0
    pump(p, 0.4)
    zoom = p.zoom
    info("zoom", "%.4f  k=%.2f" % (zoom, og.k(zoom)))

    # ---------- 1. 向导跳跃 ----------
    p.set_mode("idle")
    p._start_jump()
    apex = 0.0
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < 1.2:
        p.root.update()
        time.sleep(0.004)
        apex = max(apex, p.jz)
    expect = og.dist(og.JUMP_PEAK, zoom)
    check("向导跳高", expect, apex, expect * 0.05, "px")

    # ---------- 2. 史莱姆抛物线 ----------
    p.takeover = True              # 关掉自动射箭，免得箭把它推走
    b = p.battle
    b.start()
    s = b.slime
    ground = p.y + p._win_size()[1]
    expect_peak = og.dist(45.0, zoom)          # -6 起跳 / 重力 0.4 => 45 游戏像素
    expect_air = 2 * og.v(og.SLIME_JUMP_V, zoom) / og.acc(og.GRAVITY, zoom)
    expect_hor = og.v(og.SLIME_JUMP_VX, zoom) * expect_air
    info("史莱姆期望", "跳高 %.1f px  滞空 %.2f s  水平 %.1f px" % (
        expect_peak, expect_air, expect_hor))

    hops = []
    was_air = False
    air_t0 = 0.0
    x0 = 0.0
    peak = 0.0
    t0 = time.perf_counter()
    # 重构后史莱姆是 mobs.Mob（对象不是 dict）：feet_y / motion.air / x
    while time.perf_counter() - t0 < 9.0 and len(hops) < 3:
        p.root.update()
        time.sleep(0.004)
        air = s.motion.air
        hop_h = ground - s.feet_y
        if air and not was_air:
            air_t0 = time.perf_counter()
            x0 = s.x
            peak = 0.0
        if air:
            peak = max(peak, hop_h)
        if was_air and not air:
            hops.append((time.perf_counter() - air_t0, peak, abs(s.x - x0)))
        was_air = air

    if hops:
        durs, peaks, dxs = zip(*hops)
        # 第一跳可能被出场位置带偏，取中位数更稳
        durs, peaks, dxs = sorted(durs), sorted(peaks), sorted(dxs)
        mid = len(durs) // 2
        check("史莱姆跳高", expect_peak, peaks[mid], expect_peak * 0.08, "px",
              "(%d 跳)" % len(hops))
        check("史莱姆滞空", expect_air, durs[mid], expect_air * 0.12, "s")
        check("史莱姆每跳水平", expect_hor, dxs[mid], expect_hor * 0.15, "px")
    else:
        check_true("史莱姆起跳", False, "9 秒内没采到完整一跳")

    b.stop()
    p.takeover = False

    # ---------- 3. 箭 ----------
    b = p.battle
    hx, hy = p.hand_pos()
    b.shoot_at(hx, hy, hx + 900, hy)
    a = b.arrows[-1]
    bh = b.canvas.bbox(a["item"])
    check("箭长", og.dist(og.ARROW_DRAW, zoom), bh[2] - bh[0], 1.5, "px")
    # 逐帧差分取中位数：首帧和末帧的计时各差半帧，拿总位移除总时间会偏 5%~10%
    x0, y0 = a["x"], a["y"]
    trace = []
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < 0.30:
        p.root.update()
        time.sleep(0.002)
        if not trace or a["x"] != trace[-1][1]:
            trace.append((time.perf_counter(), a["x"]))
    t0 = trace[0][0]
    dt = trace[-1][0] - t0
    vel = sorted((b[1] - a_[1]) / max(1e-6, b[0] - a_[0])
                 for a_, b in zip(trace, trace[1:]))
    v = vel[len(vel) // 2]
    check("箭初速", og.v(og.ARROW_V_TOTAL, zoom), v, og.v(og.ARROW_V_TOTAL, zoom) * 0.08, "px/s")
    drop_expect = 0.5 * og.acc(og.ARROW_G, zoom) * dt * dt
    check("箭下坠", drop_expect, a["y"] - y0, max(2.0, drop_expect * 0.8), "px",
          "0.3s 内，很弱的弧线")

    # ---------- 4. 落地那一帧窗口就得挪到落点 ----------
    # 重构时把「掉落分支末尾无条件 _place()」写成了「还在空中才 _place()」：
    # 落地帧只改 y、不挪窗口，画面停在半空，要等 land 结束/站平台平滑/开始走路
    # 才补上 —— 看着就是「快落地时浮空顿一下，再掉到平台上」。
    # 先关掉 p 再建 q：两个 Tk root 同时活着时 ImageTk.PhotoImage 会挂到默认 root 上，
    # 画出来的图在另一个解释器里不存在（pyimageNN doesn't exist），跟被测逻辑无关。
    close(p)
    q = pet()
    q.x = 600.0
    q._perch_candidates = lambda: []      # 别让真实窗口插进来把落点抢走
    q.y = float(q._ground_y() - 1.0)
    q.vy = 400.0
    q.set_mode("fall")
    placed = []
    real_place = q._place

    def spy_place():
        placed.append((q.x, q.y))
        real_place()

    q._place = spy_place
    states.run(q, time.perf_counter(), 0.024, q._ground_y())
    check_true("掉落落地当帧窗口跟着落",
               q.mode == "land" and placed
               and abs(placed[-1][1] - float(q._ground_y())) < 0.01,
               "mode=%s placed=%s y=%.2f 应在 %.2f"
               % (q.mode, bool(placed), q.y, q._ground_y()))

    q.y = float(q._ground_y())
    q.jz = 1.0
    q.jv = -400.0
    q.set_mode("jump")
    placed.clear()
    states.run(q, time.perf_counter(), 0.024, q._ground_y())
    check_true("跳跃落地当帧窗口跟着落",
               bool(placed) and abs(placed[-1][1] - float(q._ground_y())) < 0.01,
               "placed=%s y=%.2f 应在 %.2f" % (bool(placed), q.y, q._ground_y()))
    close(q)


main()
sys.exit(finish())
