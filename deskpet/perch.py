# -*- coding: utf-8 -*-
"""站到窗口标题栏 / Windows 任务栏上：能不能站、该站哪块、怎么上去、怎么下来。

从 DeskPet 里搬出来的第二块。这块全是 Win32 探测 + 一堆「什么情况下不能站」的筛子，
放在 2000 行的类里没人敢动，而它恰恰是最容易出玄学的地方（悬空、被压住、站到屏幕外）。

几条被踩过的坑，改之前先读：

* 用 DWM 扩展边框算顶边（win32.window_rect 已经处理），否则站上去悬空 8px。
* **任务栏**（Shell_TrayWnd）没有标题、贴着屏幕边，普通窗口那套筛子全不适用，
  得单独开一条路；它顶边上面是桌面不是窗口，所以「被别的窗口盖住」那条判定要跳过。
* 打完架不许把人从平台上赶下来：一开打就 `_hop_down()` 曾经让「战斗永远只发生在屏幕最底下」。
* 按 S 下来时脚正好贴着平台顶边，下一帧会被判成「又踩住了」—— 所以要记
  ignore_land（哪块、顶边多少、记多久）把它排除掉。
"""
from __future__ import annotations
from deskpet import timebase

import random
import time

from deskpet import win32


# 拖到窗口顶边松手时，脚底离顶边多近算「落在上面了」（屏幕像素，会乘 ui）
ATTACH_TOL = 64.0


class PerchSystem:
    """perch 字段本身留在 pet 上（它是姿势的一部分，几何计算到处要用），这里只放逻辑。"""

    def __init__(self, pet):
        self.pet = pet
        self.ignore_land = None      # (hwnd, 顶边, 截止时间)：刚按 S 下来的那块平台
        self.reason = ""             # 上次没站上去的原因（菜单里要告诉人）
        self._enum_cb = None         # 枚举回调得留引用，不然被 gc 掉了枚举会中断
        self.fg_before_menu = None   # 菜单弹出前的那个前台窗口（菜单会抢焦点）

    # ---------------- 什么样的窗口能站 ---------------- #
    def own_hwnds(self):
        """自己和掉落物、战斗层的窗口句柄，判断前台窗口时要排掉。"""
        pet = self.pet
        own = set()
        try:
            own.add(int(pet.root.winfo_id()))
            own.add(int(pet.root.frame(), 16))
        except Exception:
            pass
        for dot in pet.loot:
            try:
                own.add(dot.win.winfo_id())
            except Exception:
                pass
        try:
            if getattr(pet.battle, "win", None) is not None:
                own.add(pet.battle.win.winfo_id())
        except Exception:
            pass
        try:
            if getattr(pet.event, "win", None) is not None:
                own.add(pet.event.win.winfo_id())
        except Exception:
            pass
        return own

    def body_h(self):
        """角色本体（不含头顶那块留白）在屏幕上的高度，判断「顶边上方放不放得下」。"""
        return self.pet._body_h()

    def covered_at(self, hwnd, x, y):
        """屏幕点 (x, y) 上最上层的窗口是不是别人（自己家的窗口不算遮挡）。

        用 WindowFromPoint 取命中窗口再归一化到顶层：点击穿透的透明像素会自动落到下面那层，
        所以「窗口被另一个窗口盖住」这件事能直接问出来。自己进程的窗口（桌宠本体、菜单、
        掉落物、战斗层、弹窗）一律不算遮挡，否则右键菜单一压在目标标题栏上就全废了。
        """
        try:
            hit = win32.top_window_at(x, y)
            if not hit:
                return False
            if hit == hwnd:
                return False
            if hit in self.own_hwnds():
                return False
            return not win32.owns_window(hit)
        except Exception:
            return False

    def perchable(self, hwnd):
        """这个窗口能不能站：可见、没最小化、有标题、够大、顶边在屏幕上、标题栏没被盖住。

        例外是 Windows 任务栏（Shell_TrayWnd）：它没有标题、贴在屏幕边上，
        普通窗口那几条筛子都不适用，但它顶上那条边正好能站人。
        """
        if not hwnd:
            return None
        try:
            if hwnd in self.own_hwnds():
                return None
            if not win32.is_visible(hwnd) or win32.is_iconic(hwnd):
                return None
            if win32.root_of(hwnd) != hwnd:
                return None
            cls = win32.window_class(hwnd)
            rect = win32.window_rect(hwnd)
            if rect is None:
                return None
            l, t, r, b = rect
            if cls == "Shell_TrayWnd":
                # 任务栏：横着的一条，够长就算；顶边在屏幕中部以下才有地方站
                if r - l < 320 or b - t < 20:
                    return None
                vl, vt, vr, vb = win32.virtual_screen()
                if t - self.body_h() < vt + 2:
                    return None          # 任务栏贴在屏幕上沿，站不下整只人
                return hwnd, rect
            if cls in ("Progman", "WorkerW", "Windows.UI.Core.CoreWindow"):
                return None
            if win32.text_length(hwnd) <= 0:
                return None
            if r - l < 320 or b - t < 160:
                return None
            vl, vt, vr, vb = win32.virtual_screen()
            # 顶边上方要放得下整只角色：放不下就别选它，否则一站上去人就压在标题栏上、
            # 脑袋还顶出屏幕（以前只挡了 40px，矮窗口照样被选中）
            if t - self.body_h() < vt + 2:
                return None
            if t > vb - 120:
                return None
            # 标题栏得要露在外面：被别的窗口压住的不能当平台
            # 走 pet 上的门面：测试会用一块假平台把它换掉
            if self.pet._covered_at(hwnd, (l + r) / 2, t + 4):
                return None
            return hwnd, rect
        except Exception:
            return None

    def z_order_windows(self):
        """屏幕上从最前到最后的顶层窗口句柄。"""
        out, cb = win32.enum_windows()
        if cb is not None:
            self._enum_cb = cb
        return out

    def candidate_hwnds(self):
        """候选窗口句柄，按可信度排：当前前台 → 菜单弹出前记下的 → 鼠标底下 → 从最上层往下扫。"""
        cands = []
        fg = win32.foreground_window()
        if fg:
            cands.append(fg[0])
        if self.fg_before_menu:
            cands.append(self.fg_before_menu[0])
        hit = win32.window_under_cursor()
        if hit:
            cands.append(hit[0])
        cands.extend(self.z_order_windows())
        return cands

    def candidates(self):
        """按上面的顺序，筛出所有「能站」的窗口（同一个句柄只留一次）。"""
        out, seen = [], set()
        for hwnd in self.candidate_hwnds():
            if not hwnd or hwnd in seen:
                continue
            seen.add(hwnd)
            got = self.perchable(hwnd)
            if got:
                out.append(got)
        return out

    def target(self):
        """要站哪个窗口。

        前台、菜单弹出前记下的、鼠标底下那个先试；都不行就从最上层往下扫一遍，
        挑第一个能站的。右键菜单会把前台抢到自己身上，而那些全屏 / 最大化的窗口
        顶边在屏幕外根本站不住——所以这里只认「能站的」，不认「当前前台的」。
        """
        for got in self.candidates():
            return got
        return None

    def is_taskbar(self, hwnd):
        """这个句柄是不是 Windows 任务栏。"""
        return win32.window_class(hwnd) == "Shell_TrayWnd"

    # ---------------- 上上下下 ---------------- #
    def attach_under_feet(self, feet):
        """松手时脚底正好落在某条窗口顶边附近，就吸附上去。

        拖动只能改 x/y，本来不会改 perch，所以以前从桌面拎到窗口上一松手就掉回地面。
        这里补上「落到哪条顶边上就站哪条」，容差按 ui 缩放，手感才一致。
        """
        pet = self.pet
        w, h = pet._win_size()
        cx = pet.x + w / 2
        tol = ATTACH_TOL * pet.ui
        for hwnd, (l, t, r, b) in self.candidates():
            if abs(feet - t) > tol:
                continue
            if not (l - 40 <= cx <= r + 40):
                continue
            pet.perch = {"hwnd": hwnd, "rect": (l, t, r, b),
                         "until": timebase.now() + random.uniform(25, 55)}
            pet.y = float(t - h)
            pet._place()
            return True
        return False

    def perch_on_window(self, announce=False):
        """挑前台窗口的顶边跳上去；够不着或者窗口太小就放弃，并把原因记在 reason。"""
        pet = self.pet
        self.reason = ""
        if pet.mode in ("drag", "fall", "eat", "roll", "curl", "turn", "attack"):
            self.reason = "它这会儿正忙（在拖 / 在跳 / 在吃 / 在打滚），等它站稳再试。"
            return False
        if pet.perch or pet._hop:
            self.reason = "它已经站在窗口上了。"
            return False
        info = self.target()
        if not info:
            self.reason = ("没找到能站的窗口。\n"
                           "最大化的窗口顶边在屏幕外，站不住；窗口小于 320×160 也会被跳过。\n"
                           "把目标窗口还原成小窗口、露在最前面，再点一次「上窗」。")
            return False
        hwnd, (l, t, r, b) = info
        if hwnd in self.own_hwnds():
            self.reason = "找到的是它自己的窗口，换个窗口试试。"
            return False
        # 站到窗口顶边的中段，但尽量别离现在站的地方太远
        w, h = pet._win_size()
        tx = max(l + 12, min(pet.x, r - w - 12))
        pet.perch = {"hwnd": hwnd, "rect": (l, t, r, b),
                     "until": timebase.now() + random.uniform(25, 55)}
        pet._hop = {"t0": timebase.now(), "dur": 0.5,
                    "x0": pet.x, "x1": tx,
                    "y0": pet.y, "y1": t - h}
        pet.dir = 1 if tx >= pet.x else -1
        pet.set_mode("jump")
        pet.battle.stop()
        return True

    def hop_down(self):
        pet = self.pet
        if pet.perch is not None:
            rect = win32.window_rect(pet.perch["hwnd"])
            top = float(rect[1]) if rect else float(pet.y + pet._win_size()[1])
            # 记一下「刚离开哪块平台」：下一帧开始下落时脚正好贴在它顶边上，
            # 不排除掉就会立刻又被判成「踩住了」
            self.ignore_land = (pet.perch["hwnd"], top, timebase.now() + 0.8)
        pet.perch = None
        pet._hop = None
        if pet.mode not in ("drag", "fall"):
            pet.vy = 0.0
            pet.set_mode("fall")

    def tick_hop(self, t):
        pet = self.pet
        hop = pet._hop
        p = min(1.0, (t - hop["t0"]) / hop["dur"])
        e = 1.0 - (1.0 - p) ** 3           # 起跳快、落地稳
        pet.x = hop["x0"] + (hop["x1"] - hop["x0"]) * e
        pet.y = hop["y0"] + (hop["y1"] - hop["y0"]) * e
        pet._place()
        if p >= 1.0:
            pet._hop = None
            pet.set_mode("idle")

    def try_land_platform(self, prev_feet, feet):
        """这一帧下落有没有跨过某条能站的顶边（窗口标题栏 / 任务栏）。

        以前只有「当前 perch」和「地面」两条落脚线：从任务栏往上一跳，
        会直接穿过下面的窗口掉回桌面 —— 明明那块标题栏是可以站的。
        跨过就踩上去，返回 True。
        """
        pet = self.pet
        cx = pet.x + pet._win_size()[0] / 2.0
        # 刚从这块平台上按 S 下来：脚正好贴着它的顶边，不排除掉的话
        # 下一帧就会被判成「又踩住了」，人原地不动、只在原地冒灰
        skip = None
        ig = self.ignore_land
        if ig is not None:
            if timebase.now() > ig[2]:
                self.ignore_land = None
            elif prev_feet <= ig[1] + 2.0:
                skip = ig[0]
            else:
                self.ignore_land = None
        best = None
        # 走 pet 上的门面而不是直接 self.candidates()：测试会把这个方法换成一串假窗口
        for hwnd, (l, tt, r, b) in self.pet._perch_candidates():
            if pet.perch and hwnd == pet.perch["hwnd"]:
                continue
            if hwnd == skip:
                continue
            if not (l <= cx <= r):
                continue
            if prev_feet - 1.0 <= tt <= feet:
                if best is None or tt < best[1]:
                    best = (hwnd, tt, (l, tt, r, b))
        if best is None:
            return False
        hwnd, tt, rect = best
        h = pet._win_size()[1]
        self.ignore_land = None             # 踩到别处了，刚离开的那块不用再记
        pet.perch = {"hwnd": hwnd, "rect": rect,
                     "until": timebase.now() + random.uniform(25, 55)}
        pet.y = float(tt - h)
        pet.vy = 0.0
        pet.jz = 0.0
        pet.jv = 0.0
        pet.jump_hold = 0.0
        pet._place()
        pet.spawn_dust(3)
        return True

    def tick(self, t, dt):
        """站在窗口顶边：窗口上下动就跟着动，窗口没了就掉下去。"""
        pet = self.pet
        # 打着架的时候不许把人从平台上赶下来 —— 以前这里无条件 hop_down()，
        # 于是「一开打就落回地面」，看着就像怪和战斗永远只能发生在屏幕最底下。
        # 战斗中只做最基本的有效性检查（窗口还在、人还在它顶上），到点也不赶人。
        if pet.battle.active or pet.event.active:
            if pet.perch is None:
                return
            rect = win32.window_rect(pet.perch["hwnd"])
            if rect is None:
                self.hop_down()
                return
            l, top, r, b = rect
            w, h = pet._win_size()
            if r - l < 120 or not (l <= pet.x + w / 2 <= r):
                self.hop_down()
                return
            pet.y += (float(top - h) - pet.y) * min(1.0, dt * 14)
            pet._place()
            pet.perch["rect"] = rect
            return
        if pet.dragging or pet.mode in ("jump", "fall", "land", "drag"):
            return
        if timebase.now() > pet.perch["until"]:
            self.hop_down()
            return
        rect = win32.window_rect(pet.perch["hwnd"])
        if rect is None:
            self.hop_down()
            return
        l, top, r, b = rect
        taskbar = self.is_taskbar(pet.perch["hwnd"])
        w, h = pet._win_size()
        if r - l < (120 if not taskbar else 200):
            self.hop_down()
            return
        # 角色中心一走出窗口的水平范围就立刻掉：以前留了 40px 容差，那一段就是悬空
        if not (l <= pet.x + w / 2 <= r):
            self.hop_down()
            return
        # 窗口被挪到贴屏幕上沿、顶上站不下整只人了，也别硬站
        vl, vt, vr, vb = win32.virtual_screen()
        if top - self.body_h() < vt + 2:
            self.hop_down()
            return
        # 站着的那块标题栏被别的窗口盖住了就下来，不能踩着别人的窗口悬浮。
        # 任务栏例外：它顶边上面本来就是桌面，用「该点最上层窗口」判会误判成被盖住。
        if not taskbar and pet._covered_at(pet.perch["hwnd"], pet.x + w / 2, top + 4):
            self.hop_down()
            return
        target_y = float(top - h)
        pet.y += (target_y - pet.y) * min(1.0, dt * 14)
        pet._place()
        pet.perch["rect"] = rect
