# -*- coding: utf-8 -*-
"""运行期异常落盘。

桌宠是 windowed 打包（没有控制台），Tk 的 after 回调里抛异常时既不会弹窗也不会
打印，只是那条循环悄悄断掉 —— 屏幕上的表现就是「怪不走、动作停在半截」。
这里统一把 traceback 追加到 %APPDATA%\\DeskPet\\crash.log，出问题能直接看。
"""
import os
import time
import traceback

from deskpet import paths

MAX_LOG_BYTES = 512 * 1024


def _rotate_log(path: str) -> None:
    """日志超过上限就轮转成 .1，避免常驻进程无限长胖。"""
    try:
        if os.path.exists(path) and os.path.getsize(path) > MAX_LOG_BYTES:
            os.replace(path, path + ".1")
    except OSError:
        # 轮转失败不能挡住写日志；本次继续追加。
        pass


def log_error(where: str, exc=None):
    """把一条异常写进日志。`exc` 为空时取当前正在处理的异常。"""
    try:
        os.makedirs(paths.CONFIG_DIR, exist_ok=True)
        if exc is None:
            body = traceback.format_exc()
        elif isinstance(exc, BaseException):
            body = "".join(traceback.format_exception(
                type(exc), exc, exc.__traceback__))
        else:
            # 允许记录非异常的错误信息（例如存档损坏的说明）
            body = str(exc)
        line = "\n===== %s  %s =====\n%s\n" % (
            time.strftime("%Y-%m-%d %H:%M:%S"), where, body)
        _rotate_log(paths.LOG_PATH)
        with open(paths.LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass