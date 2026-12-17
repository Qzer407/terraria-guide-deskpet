# -*- coding: utf-8 -*-
"""老板键显隐接口（BossVisibility）。

挂在桌宠上的统一入口 `pet.boss_api`（或 `visibility.of(pet)`），和
`scaling.GlobalScale` 一样，让所有自己开 Toplevel 的模块只依赖接口，不再各自
读/写 `pet.boss_hidden` 或自己维护一份老板键状态：

    vis = visibility.of(pet)
    vis.hidden                       # 当前是否被老板键藏起来
    vis.set_hidden(True / False)     # 幂等：重复设置同一个状态不会重复通知
    vis.toggle()                     # 等同 set_hidden(not hidden)
    vis.register_window(win)         # 把独立窗口交给接口管理（隐藏期间新建也安全）
    vis.unregister_window(win)
    vis.add_listener(fn)             # fn(hidden: bool)，显隐切换时回调

隐藏时接口会快照所有已登记窗口的 Tk state，再统一 withdraw；恢复时只
deiconify 隐藏前本来可见的窗口。隐藏期间新建的窗口在 `register_window()`
时会被立刻 withdraw，并记下它当时的可见状态，恢复时一并还原——这是旧
`toggle_boss()` 漏掉的最大一类场景。所有自建 Toplevel 的模块都必须登记。
"""
from __future__ import annotations


class BossVisibility:
    """桌宠老板键显隐状态机 + 窗口登记表。"""

    def __init__(self, pet):
        self.pet = pet
        self._hidden = False
        self._listeners: list = []
        self._windows: list = []
        #: 隐藏时快照：窗口 -> 隐藏前的 Tk state（只有非 withdrawn 的才需要恢复）
        self._saved: dict = {}

    # ---------------- 状态 ---------------- #
    @property
    def hidden(self) -> bool:
        return self._hidden

    @staticmethod
    def _win_topmost(win) -> bool:
        try:
            return bool(int(win.attributes("-topmost") or 0))
        except Exception:
            return False

    @staticmethod
    def _apply_topmost(win, flag: bool) -> None:
        flag = bool(flag)
        try:
            if BossVisibility._win_topmost(win) != flag:
                win.attributes("-topmost", flag)
        except Exception:
            pass

    @property
    def topmost(self) -> bool:
        """当前「总在最前」状态；以主窗口为准，所有可视窗口都跟随它。"""
        root = self._root()
        if root is not None:
            try:
                return bool(int(root.attributes("-topmost") or 0))
            except Exception:
                pass
        return True

    def set_topmost(self, flag) -> bool:
        """统一切换总在最前：主窗口（玩家）以及怪物/掉落物/墓碑等所有已登记窗口。"""
        flag = bool(flag)
        root = self._root()
        if root is not None:
            self._apply_topmost(root, flag)
        for win in self._all_windows():
            self._apply_topmost(win, flag)
        return flag

    def set_hidden(self, flag) -> bool:
        """设置显隐；返回设置后的状态。幂等，重复调用不触发监听。"""
        flag = bool(flag)
        if flag == self._hidden:
            return self._hidden
        if flag:
            self._hide()
        else:
            self._show()
        return self._hidden

    def toggle(self) -> bool:
        return self.set_hidden(not self._hidden)

    # ---------------- 监听 ---------------- #
    @staticmethod
    def _same(a, b) -> bool:
        if a is b:
            return True
        try:
            return bool(a == b)
        except Exception:
            return False

    def add_listener(self, listener):
        """登记显隐回调：`callable(hidden)`；返回 listener 方便保存句柄。"""
        if not any(self._same(x, listener) for x in self._listeners):
            self._listeners.append(listener)
        return listener

    def remove_listener(self, listener) -> None:
        self._listeners = [x for x in self._listeners
                           if not self._same(x, listener)]

    def _notify(self, hidden: bool) -> None:
        for fn in list(self._listeners):
            try:
                fn(hidden)
            except Exception:
                # 某一个监听者出错不能卡死老板键本身
                pass

    # ---------------- 窗口登记 ---------------- #
    @staticmethod
    def _alive(win) -> bool:
        try:
            return bool(win is not None and win.winfo_exists())
        except Exception:
            return False

    @staticmethod
    def _state(win):
        try:
            return str(win.state())
        except Exception:
            return None

    def _prune(self) -> None:
        self._windows = [w for w in self._windows if self._alive(w)]
        dead = [w for w in self._saved if not self._alive(w)]
        for w in dead:
            self._saved.pop(w, None)

    def windows(self):
        self._prune()
        return tuple(self._windows)

    def register_window(self, win):
        """登记一个独立顶层窗口；隐藏期间登记会立刻收起，并在恢复时还原。"""
        if win is None:
            return win
        self._prune()
        if not any(w is win for w in self._windows):
            self._windows.append(win)
        # 新窗口（怪物舞台 / 掉落物 / 墓碑 / 菜单面板等）一律跟随主窗口的
        # 「总在最前」设置，禁止各模块自己硬编码 topmost=True 把玩家甩在后面。
        self._apply_topmost(win, self.topmost)
        if self._hidden:
            state = self._state(win)
            if state is not None:
                self._saved[win] = state
            try:
                win.withdraw()
            except Exception:
                pass
        return win

    def unregister_window(self, win) -> None:
        if win is None:
            return
        self._windows = [w for w in self._windows if w is not win]
        self._saved.pop(win, None)

    def _root(self):
        return getattr(self.pet, "root", None)

    def _all_windows(self):
        """当前登记且仍存活的独立窗口。"""
        self._prune()
        return list(self._windows)

    # ---------------- 隐藏 / 恢复 ---------------- #
    def _hide(self) -> None:
        self._hidden = True
        # 先让业务方清理临时状态（手上掉落物、浮出的菜单小面板等），
        # 这样已经关掉的窗口不会被记进恢复快照。
        self._notify(True)
        self._saved = {}
        for win in self._all_windows():
            state = self._state(win)
            if state is None:
                continue
            self._saved[win] = state
            try:
                win.withdraw()
            except Exception:
                pass
        root = self._root()
        if root is not None:
            try:
                root.withdraw()
            except Exception:
                pass

    def _show(self) -> None:
        self._hidden = False
        root = self._root()
        topmost = self.topmost
        saved, self._saved = self._saved, {}
        for win, state in saved.items():
            if state == "withdrawn" or not self._alive(win):
                continue
            try:
                win.deiconify()
            except Exception:
                pass
            self._apply_topmost(win, topmost)
        # 主窗口最后恢复：此前先 deiconify 舞台/其它顶层，最后再亮主窗口，
        # 保证反复切换后玩家窗口不会被自己恢复的透明舞台压在下面或丢 Z 序。
        if root is not None:
            try:
                root.deiconify()
            except Exception:
                pass
            self._apply_topmost(root, topmost)
        # 隐藏期间新登记、但快照后立刻被关闭的窗口：清掉即可
        self._prune()
        if root is not None:
            try:
                root.update_idletasks()
            except Exception:
                pass
            try:
                from deskpet import win32
                if topmost:
                    # 重新声明置顶把主窗口抬回 topmost 带最上层（高于场景舞台）
                    root.attributes("-topmost", True)
                root.lift()
                # Windows 层兜底：deiconify 后如果仍被系统隐藏（Win+D / 全屏退出 /
                # 连续老板键切换偶发丢可见位），SW_SHOWNOACTIVATE 拉回来。
                win32.ensure_shown(root.winfo_id(), topmost)
            except Exception:
                pass
        self._notify(False)


def of(pet) -> BossVisibility:
    """取桌宠的老板键接口；没有挂过的测试替身临时包一层兼容。"""
    api = getattr(pet, "boss_api", None)
    if isinstance(api, BossVisibility):
        return api
    return BossVisibility(pet)