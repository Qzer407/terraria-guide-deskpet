# -*- coding: utf-8 -*-
"""向导桌宠 —— 启动入口。

真正的代码全在 `deskpet/` 包里，这个文件只负责把当前目录放进 sys.path
再转交过去，这样 `pythonw main.py`、`调试启动.bat`、`启动向导桌宠.vbs`
都不用改。

包里长这样：

    deskpet/
      app.py          桌宠本体（窗口、动画、状态机）
      config.py       原版数值（tick → 秒的换算都在这）
      paths.py        素材路径表，全项目只有这里知道文件在哪
      art.py          立绘绘制 / 弓 / 苹果 / 金币
      input_hook.py   接管操控的键盘钩子
      render/         全屏透明穿透层 + 粒子
      combat/         箭的飞行、向导的 AI
      mobs/           怪物：数值卡、运动、行为、名册
      scenes/         剧情：史莱姆上门、迷失女孩
"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from deskpet.app import DeskPet, enable_dpi_awareness, main  # noqa: E402,F401

if __name__ == "__main__":
    main()
