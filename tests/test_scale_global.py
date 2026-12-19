# -*- coding: utf-8 -*-
"""全局缩放接口：档位系数必须贯穿粒子、墓碑气泡、掉落物浮动和自绘面板。"""
import random
import sys
import time
import tkinter.font as tkfont

from harness import ROOT, check_true, close, finish, info, pet  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import fx, loot, scaling  # noqa: E402
from deskpet.mobs import abilities  # noqa: E402
from deskpet.scenes import grave as grave_scene  # noqa: E402
from deskpet.scenes import nymph  # noqa: E402
from deskpet.ui import actions  # noqa: E402


class _Dot:
    def __init__(self):
        self.x = 0.0
        self.base_y = 100.0
        self.born = time.time()
        self.in_flight = False
        self.moved = []

    def move_to(self, x, y):
        self.x, self.y = float(x), float(y)
        self.moved.append(self.y)

    def destroy(self):
        pass


class _Particles:
    def __init__(self):
        self.rs = []

    def block(self, x, y, r, *a, **kw):
        self.rs.append(r)


class _Stage:
    vl = 0
    vt = 0


class _Listener(scaling.Scalable):
    def __init__(self):
        self.got = None

    def on_scale(self, scale):
        self.got = scale


def _fx_radii(p):
    out = {}
    for name, fn in (
        ("dust", lambda: fx.dust(p, 40)),
        ("hit_spark", lambda: fx.hit_spark(p, dx=1.0, n=40)),
        ("splash", lambda: fx.splash(p, 40.0, 40.0, n=40)),
        ("stone", lambda: fx.stone(p, n=40)),
    ):
        p.particles.clear()
        random.seed(7)
        fn()
        rs = [q["r"] for q in p.particles if "r" in q]
        p.particles.clear()
        out[name] = sum(rs) / float(len(rs)) if rs else 0.0
    return out


def _tooltip_sizes(p):
    scale = grave_scene.tooltip_scale(p)
    img = grave_scene.tooltip_image("死亡信息\n12月17日", scale)
    return scale, img.size


def _loot_bob(p):
    sys_loot = loot.LootSystem(p)
    sys_loot.tick_t = 0.0
    d = _Dot()
    sys_loot.dots = [d]
    sys_loot.tick_bob(1.0)
    return 100.0 - d.moved[-1] if d.moved else 0.0


def _nymph_radii(p):
    ev = object.__new__(nymph.NymphEvent)
    ev.pet = p
    ev.x = 100.0
    ev.ground = 200.0
    ev.stage = _Stage()
    ev.particles = _Particles()
    random.seed(3)
    ev._dust(60)
    return sum(ev.particles.rs) / float(len(ev.particles.rs))


def _blood_radius(p):
    random.seed(5)
    rs = [abilities.blood_debris_radius(p) for _ in range(80)]
    return sum(rs) / float(len(rs))


def _hotkey_metrics(p):
    p.popup_hotkey_panel()
    win = p.hotkey_panel
    win.update_idletasks()
    first = win.winfo_children()[0]
    size = tkfont.Font(root=p.root, font=first.cget("font")).cget("size")
    out = (win.winfo_reqwidth(), win.winfo_reqheight(), int(size))
    return out


def _spawn_metrics(p):
    win = p.open_spawn_panel(400, 300)
    win.update_idletasks()
    out = (win.winfo_reqwidth(), win.winfo_reqheight())
    p._close_spawn_panel()
    return out


def main():
    p = pet(boss=True)
    api = p.scale_api
    check_true("桌宠挂载全局缩放接口",
               isinstance(api, scaling.GlobalScale) and scaling.of(p) is api)
    check_true("接口 k 与旧 pet.k 同源", abs(api.k - p.k) < 1e-9)
    check_true("小档基准 px/font",
               api.px(14) == max(1, int(round(14 * api.k)))
               and api.font(9) == ("Microsoft YaHei UI", 9),
               "px(14)=%d k=%.3f font(9)=%s" % (api.px(14), api.k, api.font(9)))

    # 换档监听接口：登记 / 广播 / 注销
    lis = _Listener()
    api.register(lis)
    api.notify()
    check_true("Scalable 监听者收到缩放接口", lis.got is api)
    api.unregister(lis)
    lis.got = None
    api.notify()
    check_true("注销后不再收到通知", lis.got is None)

    # ---- 芝麻档基准 ----
    small_k = p.k
    fx_small = _fx_radii(p)
    tip_small_scale, tip_small = _tooltip_sizes(p)
    bob_small = _loot_bob(p)
    nym_small = _nymph_radii(p)
    blood_small = _blood_radius(p)
    hk_small = _hotkey_metrics(p)
    p._close_hotkey_panel()
    spawn_small = _spawn_metrics(p)
    # 气泡缩放 = 档位×DPI（小档档位 1.0，但系统 DPI 125% 时 k=1.251）
    check_true("小档气泡缩放跟随当前 k",
               abs(tip_small_scale - small_k) < 1e-6,
               "scale=%.3f k=%.3f" % (tip_small_scale, small_k))

    # ---- 换到「大」档 ----
    actions.set_scale(p, "大")
    big_k = p.k
    info("缩放", "小 k=%.2f → 大 k=%.2f" % (small_k, big_k))
    check_true("换档后接口 k 乘以档位倍率",
               abs(big_k / small_k - p.SIZES["大"]) < 1e-6,
               "k=%.3f" % big_k)
    check_true("接口 px/font 跟随大档放大",
               api.px(14) >= int(14 * 4.9) and api.font(9)[1] >= int(9 * 4.9),
               "px(14)=%d font(9)=%s" % (api.px(14), api.font(9)))

    fx_big = _fx_radii(p)
    tip_big_scale, tip_big = _tooltip_sizes(p)
    bob_big = _loot_bob(p)
    nym_big = _nymph_radii(p)
    blood_big = _blood_radius(p)
    hk_big = _hotkey_metrics(p)
    p._close_hotkey_panel()
    spawn_big = _spawn_metrics(p)

    for name in ("dust", "hit_spark", "splash", "stone"):
        ratio = fx_big[name] / max(1e-6, fx_small[name])
        check_true("%s 粒子半径跟随档位" % name,
                   ratio > 3.5,
                   "avg %.2f -> %.2f (x%.2f)" % (
                       fx_small[name], fx_big[name], ratio))
    check_true("墓碑气泡缩放跟着 k",
               abs(tip_big_scale - big_k) < 1e-6,
               "%.3f vs k=%.3f" % (tip_big_scale, big_k))
    check_true("墓碑气泡图尺寸跟档位放大",
               tip_big[0] > tip_small[0] * 3.5
               and tip_big[1] > tip_small[1] * 3.5,
               "%s -> %s" % (tip_small, tip_big))
    bob_ratio = bob_big / max(1e-6, bob_small)
    check_true("掉落物上下浮动幅度跟随档位",
               bob_ratio > 4.0,
               "%.2f -> %.2f (x%.2f)" % (bob_small, bob_big, bob_ratio))
    nym_ratio = nym_big / max(1e-6, nym_small)
    check_true("宁芙扬灰碎屑半径跟随档位",
               nym_ratio > 3.5,
               "avg %.2f -> %.2f (x%.2f)" % (nym_small, nym_big, nym_ratio))
    blood_ratio = blood_big / max(1e-6, blood_small)
    check_true("怪物死亡血点碎屑半径跟随档位",
               blood_ratio > 3.5,
               "avg %.2f -> %.2f (x%.2f)" % (blood_small, blood_big, blood_ratio))

    check_true("老板键面板尺寸/字体固定，不跟大小档位变化",
               hk_big == hk_small,
               "小 %s / 大 %s" % (hk_small, hk_big))
    check_true("随机生成面板尺寸固定，不跟大小档位变化",
               spawn_big == spawn_small,
               "小 %s / 大 %s" % (spawn_small, spawn_big))

    # 弹出面板尺寸固定（只跟系统 DPI）：换档既不收面板，也不改面板尺寸/字体
    p.popup_hotkey_panel()
    win = p.hotkey_panel
    check_true("老板键面板已打开", p.hotkey_panel is win)
    actions.set_scale(p, "中")
    check_true("换档不收起已打开的老板键面板", p.hotkey_panel is win)
    win.update_idletasks()
    first = win.winfo_children()[0]
    mid_font = int(tkfont.Font(root=p.root, font=first.cget("font")).cget("size"))
    mid_m = (win.winfo_reqwidth(), win.winfo_reqheight(), mid_font)
    p._close_hotkey_panel()
    check_true("重新打开仍按固定尺寸排版",
               mid_m == hk_small,
               "小 %s / 中 %s / 大 %s" % (hk_small, mid_m, hk_big))

    close(p)
    return finish()


if __name__ == "__main__":
    sys.exit(main())