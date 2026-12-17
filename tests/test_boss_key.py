# -*- coding: utf-8 -*-
"""老板键显隐接口（BossVisibility）回归测试。"""
from __future__ import annotations

import os
import sys
import time
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import pet, pump, check_true, finish, info, close  # noqa: E402

from deskpet import visibility  # noqa: E402
from deskpet.ui import actions  # noqa: E402


def main() -> int:
    # boss=False：本用例要验证初始未隐藏和显隐切换语义；
    # harness 已把 root/Toplevel 全部 alpha=0 + 屏外，不会在屏幕出现 UI。
    p = pet(hidden=True, boss=False)
    # 把 root 挪到屏幕外再测 deiconify，避免测试时在用户桌面闪一下
    try:
        p.root.geometry("+4000+4000")
        p.root.update_idletasks()
    except Exception:
        pass
    api = p.boss_api
    check_true("桌宠挂载老板键接口", isinstance(api, visibility.BossVisibility))
    check_true("visibility.of 同源", visibility.of(p) is api)
    check_true("初始未隐藏", api.hidden is False and p.boss_hidden is False)

    events = []
    api.add_listener(events.append)

    w1 = tk.Toplevel(p.root)
    w1.overrideredirect(True)
    w1.geometry("80x40+20+20")
    w1.update_idletasks()
    w1.deiconify()
    w1.update_idletasks()
    api.register_window(w1)

    w2 = tk.Toplevel(p.root)
    w2.overrideredirect(True)
    w2.withdraw()
    w2.update_idletasks()
    api.register_window(w2)

    check_true("登记窗口可见", w1.state() == "normal")
    check_true("本来收起的窗口不弄亮", w2.state() == "withdrawn")

    # 隐藏：root / 可见窗口都收起；本来就收起的保持收起
    ret = api.set_hidden(True)
    check_true("set_hidden(True) 返回 True", ret is True)
    check_true("hidden 状态 = True", api.hidden and p.boss_hidden)
    check_true("root 已 withdraw", p.root.state() == "withdrawn")
    check_true("可见窗口被收起", w1.state() == "withdrawn")
    check_true("原收起窗口保持收起", w2.state() == "withdrawn")
    check_true("监听者收到一次隐藏", events == [True])

    # 幂等：再次隐藏不重复通知
    api.set_hidden(True)
    check_true("重复隐藏不重复通知", events == [True])

    # 隐藏期间新建窗口：登记即收起，记下原可见状态
    w3 = tk.Toplevel(p.root)
    w3.overrideredirect(True)
    w3.geometry("70x30+30+30")
    w3.update_idletasks()
    w3.deiconify()
    w3.update_idletasks()
    api.register_window(w3)
    check_true("隐藏期间新建窗口登记即收起", w3.state() == "withdrawn")

    w4 = tk.Toplevel(p.root)
    w4.withdraw()
    api.register_window(w4)
    check_true("隐藏期间新建但本来就收起的保持收起", w4.state() == "withdrawn")

    # 恢复：按隐藏前快照还原
    api.set_hidden(False)
    check_true("hidden 状态 = False", api.hidden is False and p.boss_hidden is False)
    check_true("root 恢复", p.root.state() == "normal")
    check_true("隐藏前可见窗口恢复", w1.state() == "normal")
    check_true("隐藏前收起窗口仍收起", w2.state() == "withdrawn")
    check_true("隐藏期间新建可见窗口恢复", w3.state() == "normal")
    check_true("隐藏期间新建收起窗口仍收起", w4.state() == "withdrawn")
    check_true("监听者按顺序收到 隐藏/恢复", events == [True, False])
    p.root.withdraw()

    # 打开的菜单小面板在隐藏时应由 app 监听清理，恢复时不带回
    events.clear()
    p.open_spawn_panel(4000, 4000)
    p.root.update_idletasks()
    check_true("随机生成面板已打开", p.spawn_panel is not None)
    api.set_hidden(True)
    check_true("隐藏时收起菜单小面板", p.spawn_panel is None)
    check_true("隐藏监听再次触发", events == [True])
    check_true("其他窗口跟着收起", w1.state() == "withdrawn" and w3.state() == "withdrawn")
    api.set_hidden(False)
    check_true("恢复后旧面板不回来、场景窗口回来",
               p.spawn_panel is None and w1.state() == "normal" and w3.state() == "normal")
    p.root.withdraw()

    # unregister 后接口不再动该窗口
    w5 = tk.Toplevel(p.root)
    w5.overrideredirect(True)
    w5.geometry("60x30+40+40")
    w5.update_idletasks()
    w5.deiconify()
    w5.update_idletasks()
    api.register_window(w5)
    api.unregister_window(w5)
    api.set_hidden(True)
    check_true("unregister 后窗口不受隐藏影响", w5.state() == "normal")
    api.set_hidden(False)
    p.root.withdraw()

    # 监听者异常不能卡住接口
    def boom(_hidden):
        raise RuntimeError("boom")

    seen = []
    api.add_listener(boom)
    api.add_listener(lambda h: seen.append(h))
    before = list(events)
    api.remove_listener(events.append)
    api.toggle()
    check_true("监听者抛错不影响显隐与后续监听", api.hidden is True and seen == [True])
    ret = api.toggle()
    check_true("toggle 返回新状态且恢复", ret is False and seen == [True, False])
    check_true("remove_listener 生效", events == before)
    p.root.withdraw()

    # app 门面 toggle_boss 走同一接口
    state = p.toggle_boss()
    check_true("toggle_boss 走同一接口", state is True and api.hidden is True)
    p.toggle_boss()
    check_true("toggle_boss 再次切回", api.hidden is False)
    p.root.withdraw()

    # 场景层 arena.show 在隐藏期间不能把画布亮回桌面
    stage = p.battle.stage
    ok = stage.ensure()
    check_true("舞台窗口可创建", ok and stage.win is not None)
    api.set_hidden(True)
    shown = stage.show()
    check_true("隐藏期间 arena.show 被拦下", shown is False and stage.win.state() == "withdrawn")
    api.set_hidden(False)
    check_true("舞台是隐藏期间新建的（原状态 withdrawn），恢复后仍收起",
               stage.win.state() == "withdrawn")
    stage.destroy()
    p.root.withdraw()

    # 隐藏前已显示的 arena 窗口，恢复后应重新显示
    ok = stage.ensure()
    check_true("舞台重建", ok and stage.win is not None)
    stage.show()
    check_true("舞台显示", stage.win.state() == "normal")
    api.set_hidden(True)
    check_true("隐藏时舞台收起", stage.win.state() == "withdrawn")
    api.set_hidden(False)
    check_true("恢复时舞台重新显示", stage.win.state() == "normal")
    stage.hide()
    stage.destroy()
    p.root.withdraw()

    # 隐藏期间销毁窗口恢复不报错
    w6 = tk.Toplevel(p.root)
    w6.deiconify()
    w6.update_idletasks()
    api.register_window(w6)
    api.set_hidden(True)
    w6.destroy()
    api.set_hidden(False)
    check_true("隐藏期间销毁窗口恢复不报错", api.hidden is False)
    p.root.withdraw()

    # 掉落物小窗也登记在同一个接口上：隐藏/恢复一起走
    p.set_scale("小")
    p.loot_sys.next_at = time.time() + 1e9
    dot = p.loot_sys.drop(int(p.x + 40), int(p.ground - 10), "coin")
    check_true("掉落物窗口自动登记", dot is not None and dot.win in api.windows())
    api.set_hidden(True)
    check_true("老板键连掉落物小窗一起收起", dot.win.state() == "withdrawn")
    api.set_hidden(False)
    check_true("恢复后掉落物小窗回来", dot.win.state() == "normal")
    dot.destroy()
    p.loot_sys.dots.clear()
    p.root.withdraw()

    # 反复切换后主窗口必须仍在 normal 且 Win32 可见位为真
    import ctypes
    p.root.withdraw()
    for _ in range(12):
        api.set_hidden(True)
        api.set_hidden(False)
    p.root.update_idletasks()
    hwnd = p.root.winfo_id()
    parent = ctypes.windll.user32.GetParent(hwnd) or hwnd
    check_true("反复老板键切换后玩家窗口仍可见",
               p.root.state() == "normal"
               and bool(ctypes.windll.user32.IsWindowVisible(parent)))
    p.root.withdraw()

    # 总在最前：怪物舞台 / 掉落物 / 菜单等所有登记窗口必须跟随玩家主窗口
    def _tm(win):
        return bool(int(win.attributes("-topmost") or 0))

    p.topmost_var.set(False)
    actions.toggle_topmost(p)
    p.root.update_idletasks()
    ok = stage.ensure()
    stage.show()
    p.loot_sys.next_at = time.time() + 1e9
    dot2 = p.loot_sys.drop(int(p.x + 30), int(p.ground - 10), "coin")
    p.root.update_idletasks()
    check_true("主窗口关闭置顶", _tm(p.root) is False
               and p.state.get("topmost") is False)
    check_true("怪物舞台跟随关闭置顶", ok and _tm(stage.win) is False)
    check_true("掉落物跟随关闭置顶", dot2 is not None and _tm(dot2.win) is False)
    api.set_hidden(True)
    api.set_hidden(False)
    check_true("老板键恢复后舞台仍不置顶", _tm(stage.win) is False)
    p.topmost_var.set(True)
    actions.toggle_topmost(p)
    p.root.update_idletasks()
    check_true("主窗口打开置顶", _tm(p.root) is True
               and p.state.get("topmost") is True)
    check_true("怪物舞台 / 掉落物跟随打开置顶",
               _tm(stage.win) is True and _tm(dot2.win) is True)
    p.topmost_var.set(False)
    actions.toggle_topmost(p)
    p.root.update_idletasks()
    check_true("再次关闭置顶后全部窗口一起取消置顶",
               _tm(p.root) is False and _tm(stage.win) is False
               and _tm(dot2.win) is False)
    dot2.destroy()
    p.loot_sys.dots.clear()
    stage.hide()
    stage.destroy()
    p.root.withdraw()

    # 菜单打开老板键配置面板 / 录制期间，不能同时触发老板键显隐
    hk = p.popup_hotkey_panel()
    check_true("老板键配置面板打开时暂停热键", p._boss_hotkey_suspended is True)
    p._on_boss_hotkey()
    p.tick()
    check_true("配置面板打开时热键被拦截",
               p.boss_hidden is False and p.hotkey_panel is hk)
    hk.start_record()
    p._on_boss_hotkey()
    p.tick()
    check_true("录制老板键时旧热键不触发显隐",
               p.boss_hidden is False and p._hk_recording is True)
    p._close_hotkey_panel()
    check_true("关闭配置面板后恢复热键开关", p._boss_hotkey_suspended is False)
    p.root.withdraw()
    p._on_boss_hotkey()
    p.tick()
    check_true("关闭配置面板后老板键恢复触发", p.boss_hidden is True)
    api.set_hidden(False)
    p.root.withdraw()

    info("老板键", "显隐接口 / 窗口登记 / 幂等 / 监听 / 菜单清理")
    close(p)
    return finish()


if __name__ == "__main__":
    sys.exit(main())