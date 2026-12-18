# -*- coding: utf-8 -*-
"""统一 60Hz 模拟时钟（与泰拉瑞亚原版 Main.Update 的 1/60s 固定步长一致）。

主循环 GUI 帧率会随模式在 12ms/24ms 间变化，不能把“一帧”当“一 tick”。
所有按 tick 计数的模拟（眨眼 PlayerEyeHelper、buffTime、掉落物 WorldItem/GrabItems）
都从这里取同一条固定步长流，避免不同模块各自累积出现漂移。
"""
from deskpet import config as og

FIXED_DT = float(og.TICK)          # 1/60 s
MAX_STEPS_PER_ADVANCE = 6          # 单次主循环最多补 6 tick（0.1s），防卡顿后猛跳


class SimClock:
    """把可变帧 dt 切成固定 1/60s tick 的累积器。"""

    def __init__(self, fixed_dt=FIXED_DT, max_steps=MAX_STEPS_PER_ADVANCE):
        self.fixed_dt = float(fixed_dt)
        self.max_steps = int(max_steps)
        self._acc = 0.0
        self.total_steps = 0

    @property
    def acc(self):
        return self._acc

    def advance(self, dt):
        """喂入一帧真实 dt，返回本帧应执行的模拟 tick 数。"""
        try:
            dt = float(dt)
        except (TypeError, ValueError):
            dt = 0.0
        if dt <= 0.0:
            return 0
        self._acc += min(dt, self.fixed_dt * self.max_steps)
        steps = int(self._acc / self.fixed_dt + 1e-9)
        if steps > self.max_steps:
            steps = self.max_steps
            self._acc = 0.0
        else:
            self._acc -= steps * self.fixed_dt
            if self._acc < 0.0:
                self._acc = 0.0
        self.total_steps += steps
        return steps

    def reset(self):
        """暂停/恢复时清掉残余累积，避免恢复瞬间补 tick。"""
        self._acc = 0.0