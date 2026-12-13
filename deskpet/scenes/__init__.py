# -*- coding: utf-8 -*-
"""场景（剧本）层：**什么时候、让谁出场、演完怎么收场**。

一个场景文件只写剧本，打起来的事全在别处：

    slime.py    蓝史莱姆上门         怪在 mobs.SPECS["slime"]
    nymph.py    迷失女孩 → 宁芙      怪在 mobs.SPECS["nymph"]，中间那段变身是本文件独有的

`RULES` 是「随机刷新」的总开关表。主循环只做一件事：按这张表逐个问
「到你了吗 → 还没到就跳过 / 到了就 start() → 成了就把下次时间往后推」。
同一时刻只演一场（谁 active 就全家让路）。

**加第三场戏**：
    1. 写 `xxx.py`，仿 slime.py 暴露 `active / start / stop / shoot_at / win`
    2. 下面 `RULES` 加一条 `Rule(...)`
    3. `app.py` 里建一个实例挂到 self 上，菜单加一行勾选

以前这两场戏是 `main.py` 里两段并列的 if，加第三场就得再抄一段，
而且「互斥」这个规则要每段各写一遍，很容易漏。
"""
from __future__ import annotations

from dataclasses import dataclass

from .bunny import Bunny
from .fishing import Fishing
from .mining import Mining
from .nymph import NymphEvent
from .slime import BattleScene


@dataclass(frozen=True)
class Rule:
    """一场戏的刷新规则。

    key     存档 / 计时器里的键（别改，改了老存档的开关就对不上）
    label   菜单上显示的文字
    attr    `pet` 上挂这个场景实例的属性名
    enabled `pet` 上这个场景的开关属性名（菜单勾选框写的也是它）
    first   第一次出现的时间窗（秒）
    gap     之后每次出现的时间窗（秒）
    blocking 这一场在演的时候，别的场要不要让路。默认要（一场戏占住桌面）；
            兔子这类「活的背景」设 False —— 它不打架也不掉东西，没必要把
            史莱姆和迷失女孩的刷新往后压 20~40 秒。
    """

    key: str
    label: str
    attr: str
    enabled: str
    first: tuple
    gap: tuple
    blocking: bool = True


RULES: tuple[Rule, ...] = (
    # 史莱姆来得早、来得勤：它是「常规敌人」
    # 白天来史莱姆、夜里来僵尸 —— 挑谁来由 scenes/slime.py 读系统时钟决定
    Rule(key="battle", label="随机刷怪", attr="battle", enabled="battle_on",
         first=(10.0, 25.0), gap=(40.0, 100.0)),
    # 迷失女孩是「稀有事件」：一场下来有金币，间隔拉长
    Rule(key="event", label="随机刷新迷失女孩", attr="event", enabled="event_on",
         first=(90.0, 180.0), gap=(180.0, 420.0)),
    # 兔子是「活的背景」：不打架、不掉东西，拿来溜达一圈就走
    Rule(key="bunny", label="随机刷新兔子", attr="bunny", enabled="bunny_on",
         first=(30.0, 80.0), gap=(80.0, 170.0), blocking=False),
)

__all__ = ["Rule", "RULES", "BattleScene", "NymphEvent", "Bunny",
           "Fishing", "Mining"]
