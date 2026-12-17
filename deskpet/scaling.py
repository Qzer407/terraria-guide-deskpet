# -*- coding: utf-8 -*-
"""全局缩放接口（GlobalScale）。

所有需要跟随「大小」档位的可视化 / 自绘界面，不再各自去乘 `pet.k` 或 `pet.ui`，
统一通过挂在桌宠上的 `pet.scale_api` 取缩放后的数值：

    sc = pet.scale_api           # 或 scaling.of(pet)
    sc.k                         # 世界系数 = 档位倍率 × 系统 DPI（1 游戏像素 -> 桌面像素）
    sc.factor                    # 仅档位倍率（小 1.0 / 中 3.75 / 大 4.95 或自定义系数）
    sc.px(14)                    # 14 基准像素 -> 按 k 换算后的整数桌面像素
    sc.pxf(14.0)                 # 同上，返回 float（坐标偏移用）
    sc.font(9, "bold")           # Tk 字体（正磅值已随系统 DPI，只乘档位倍率）

需要感知「换档」的对象可以直接实现 `Scalable.on_scale(scale)`，或者用可调用对象
注册到 `register()`；`DeskPet.set_scale()` 修改档位后统一调用 `notify()`，所有
已登记的对象会收到同一个缩放接口（例如打开中的面板自动收起、下次按新档位重建）。
"""
from __future__ import annotations

from typing import Callable

import deskpet.config as og


class Scalable:
    """可缩放对象接口：档位变化时收到同一个 GlobalScale。"""

    def on_scale(self, scale: "GlobalScale") -> None:  # pragma: no cover - 接口约定
        raise NotImplementedError


class GlobalScale:
    """挂在 DeskPet 上的全局缩放接口（`pet.scale_api`）。"""

    def __init__(self, pet):
        self.pet = pet
        self._listeners: list = []

    # ---------------- 数值换算 ---------------- #
    @property
    def k(self) -> float:
        """1 原版游戏像素 = 多少桌面像素（含档位倍率与系统 DPI）。"""
        return float(og.k(self.pet.zoom))

    @property
    def factor(self) -> float:
        """用户档位倍率（不含 DPI）：小 1.0 / 中 3.75 / 大 4.95 或自定义系数。"""
        getter = getattr(self.pet, "scale_factor", None)
        if getter is not None:
            try:
                return float(getter() if callable(getter) else getter)
            except Exception:
                pass
        if getattr(self.pet, "scale_name", "") == "自定义":
            return float(getattr(self.pet, "scale_custom", 1.0))
        return float(self.pet.SIZES.get(self.pet.scale_name, 1.0))

    @property
    def ui(self) -> float:
        """系统 DPI 系数（不动档位时不变）。"""
        return float(getattr(self.pet, "ui", 1.0) or 1.0)

    def pxf(self, value: float) -> float:
        """基准像素 -> 浮点桌面像素（偏移、速度、位置用）。"""
        return float(value) * self.k

    def px(self, value: float) -> int:
        """基准像素 -> 整数桌面像素（边距、圆角、半径、尺寸用）。"""
        return max(1, int(round(float(value) * self.k)))

    def font(self, pt: float, weight: str | None = None):
        """Tk 字体元组：正磅值本身已按系统 DPI 缩放，这里只乘档位倍率。"""
        size = max(6, int(round(float(pt) * self.factor)))
        if weight:
            return ("Microsoft YaHei UI", size, weight)
        return ("Microsoft YaHei UI", size)

    # ---------------- 换档通知 ---------------- #
    def register(self, target):
        """登记可缩放对象：`Scalable` 实例或 `callable(scale)`。

        返回 target 本身，方便调用方保存句柄并 `unregister()`。
        """
        if target not in self._listeners:
            self._listeners.append(target)
        return target

    def unregister(self, target) -> None:
        try:
            self._listeners.remove(target)
        except ValueError:
            pass

    def notify(self) -> None:
        """档位切换后统一广播；回调里抛错不影响其它对象和主流程。"""
        for target in list(self._listeners):
            try:
                if callable(target) and not hasattr(target, "on_scale"):
                    target(self)
                else:
                    target.on_scale(self)
            except Exception:
                pass


def of(pet) -> GlobalScale:
    """取桌宠的全局缩放接口；没有挂过的测试替身临时包一层兼容。"""
    api = getattr(pet, "scale_api", None)
    if isinstance(api, GlobalScale):
        return api
    return GlobalScale(pet)