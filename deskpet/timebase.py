# -*- coding: utf-8 -*-
"""单调时钟：用于所有「持续时长 / 到点触发」逻辑。

直接使用 `time.time()` 做计时会被 NTP 校时或用户改系统时间影响（时间回拨会让
计时器卡住，前跳会让计时器提前触发）。`perf_counter()` 单调但数值从开机算起，
和存档/测试脚本里按 `time.time()` 写下的时间点不在一个量级。

这里取一个两全方案：进程启动时把 `perf_counter()` 对齐到当时的墙钟，之后只走
单调的 `perf_counter()`。数值上接近 `time.time()`，但不会跟着系统时间跳变。
"""
from __future__ import annotations

import time

# 进程生命周期内只算一次；之后即使系统墙钟被调整，这个基准也不动。
_EPOCH_OFFSET = time.time() - time.perf_counter()


def now() -> float:
    """单调、与启动时墙钟同量级的当前时间（秒）。"""
    return time.perf_counter() + _EPOCH_OFFSET