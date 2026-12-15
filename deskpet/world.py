# -*- coding: utf-8 -*-
"""世界的钟表和天气：桌宠不看日历，只看「此刻该是白天还是夜里」。

原版的日程（wiki《Day and night cycle》）：

    04:30 天亮，19:30 天黑 —— 白天 15 分钟、夜晚 9 分钟（1.4 版以后）。

桌宠没有自己的游戏时钟，也没必要造一个：**直接读系统时间**。现在几点，
桌上就是几点 —— 半夜打开电脑，来的就是僵尸；白天来的是史莱姆。

天气同样是「读一次就有答案」：按「日期 + 小时」掷一次骰子（同一小时里
答案固定，不会一会儿下一会儿停），下雨概率取锁定值 18.2%。
"""
from __future__ import annotations

import datetime
import random

# 原版天亮 / 天黑（小时，含半点）
DAWN = 4.5
DUSK = 19.5

# 下雨概率：原版一个游戏日 17.4%~23.5%，世界生成后锁定 18.2%（ronlab Rain / 中文 wiki《雨》）。
# 桌宠按小时掷骰，取锁定值 0.182。
RAIN_CHANCE = 0.182


def _now(now=None) -> datetime.datetime:
    if now is None:
        return datetime.datetime.now()
    if isinstance(now, datetime.time):
        return datetime.datetime.combine(datetime.date.today(), now)
    return now


def hour(now=None) -> float:
    """当前是几点（带小数，比如 19.5 = 19:30）。"""
    t = _now(now)
    return t.hour + t.minute / 60.0


def is_night(now=None) -> bool:
    """天黑了没有。04:30~19:30 之外都算夜里。"""
    h = hour(now)
    return not (DAWN <= h < DUSK)


def phase(now=None) -> str:
    """给状态面板看的两个字：白天 / 夜晚。"""
    return "夜晚" if is_night(now) else "白天"


def raining(now=None) -> bool:
    """这一刻下不下雨。

    同一个小时里答案不变 —— 否则每帧掷骰子会变成「雨丝闪一下就没了」。
    骰子按「年月日 + 小时」做种子，跨天、跨小时各掷各的。
    """
    t = _now(now)
    seed = "%04d%02d%02d%02d" % (t.year, t.month, t.day, t.hour)
    return random.Random(seed).random() < RAIN_CHANCE


def weather(now=None) -> str:
    """状态面板上的天气。"""
    return "下雨" if raining(now) else "晴"
