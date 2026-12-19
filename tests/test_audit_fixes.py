# -*- coding: utf-8 -*-
"""本轮审计修复的回归测试：稳定性 / 热键 / 多屏 / 缓存 / 输入清洗。"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from types import SimpleNamespace

from harness import check_true, close, finish, pet
from deskpet import (boss_hotkey, character, crash, hotkey, paths, skins, store,
                     state_schema, timebase, win32)
import deskpet.app as appmod
from deskpet.ui import actions


def test_timebase():
    a = timebase.now()
    time.sleep(0.02)
    b = timebase.now()
    check_true("timebase 单调递增", b > a, "%.4f -> %.4f" % (a, b))
    check_true("timebase 与墙钟同量级", abs(timebase.now() - time.time()) < 5.0)


def test_hotkey_normalize():
    bad_inputs = [None, {}, {"vk": 0}, {"vk": 999, "ctrl": True},
                  {"vk": 0x50}, {"vk": hotkey.VK_CONTROL, "ctrl": True},
                  {"vk": 0x50, "ctrl": "x"}]
    for raw in bad_inputs:
        got = hotkey.normalize(raw)
        check_true("hotkey 非法回退默认 %r" % (raw,),
                   got.get("vk") == hotkey.DEFAULT_HOTKEY["vk"] and got.get("ctrl")
                   and got.get("alt"))
    good = {"vk": 0x71, "ctrl": True, "alt": False, "shift": True}
    got = hotkey.normalize(dict(good))
    check_true("hotkey 合法组合保留",
               got["vk"] == 0x71 and got["ctrl"] and not got["alt"]
               and got["shift"])


def test_state_schema():
    check_true("空/非对象存档回退空 dict",
               state_schema.sanitize_state(None) == {}
               and state_schema.sanitize_state([1, 2]) == {})
    raw = {
        "x": "bad", "y": float("nan"), "coins": "abc", "apples": -5,
        "hunger": "nan", "mood": 999, "follow": "yes", "battle_on": "no",
        "spawn_pool": ["slime", "bad", 5], "form": 123,
        "character": [1], "hotkey": {"vk": 0},
        "sleep_spawn": {"x": "bad", "y": 1},
    }
    s = state_schema.sanitize_state(raw)
    check_true("state_schema 位置坏值清空", s["x"] is None and s["y"] is None)
    check_true("state_schema 计数/数值夹取",
               s["coins"] == 0 and s["apples"] == 0
               and 0.0 <= s["hunger"] <= 100.0 and s["mood"] == 100.0)
    check_true("state_schema 布尔/枚举清洗",
               s["follow"] is True and s["battle_on"] is False
               and s["form"] == "ash" and s["character"] is None)
    check_true("state_schema 列表过滤",
               s["spawn_pool"] == ["slime"])
    check_true("state_schema 热键归一",
               s["hotkey"].get("vk") == hotkey.DEFAULT_HOTKEY["vk"] and s["hotkey"].get("ctrl"))
    check_true("state_schema 出生点坏值清空", s["sleep_spawn"] is None)


def test_character():
    c = character.Character.from_dict({
        "hair": "x", "skin_variant": None, "male": "yes",
        "colors": [1, 2], "custom": "true", "name": 123,
        "voice_variant": "bad", "voice_pitch": "nan",
    })
    d = c.to_dict()
    check_true("Character 坏字段不崩溃", isinstance(d, dict))
    check_true("Character hair/颜色回退",
               isinstance(d.get("hair"), int) and isinstance(d.get("colors"), dict))
    check_true("Character male/custom 字符串解析",
               bool(d.get("male")) is True and bool(d.get("custom")) is True)


class _FakeRoot:
    def __init__(self):
        self.top = False

    def attributes(self, key, *args):
        if key == "-topmost":
            if args:
                self.top = bool(args[0])
            return self.top
        return False


def _fake_pet():
    return SimpleNamespace(
        x=100.25, y=200.75, scale_name="小", scale_custom=1.0, form="ash",
        character=None, follow=True,
        root=_FakeRoot(), hunger=80.0, mood=82.0, intimacy=1.0,
        battle_on=False, event_on=False, bunny_on=True, spawn_pool={"slime"},
        coins=3, apples=0, fish=0, crates=0, stones=0, ores=0, tombstones=0,
        sound_on=True, hotkey=hotkey.normalize(hotkey.DEFAULT_HOTKEY),
        sleep_spawn={"x": 10.0, "y": 20.0},
    )


def test_store():
    tmp = tempfile.mkdtemp(prefix="deskpet_audit_store_")
    old_dir, old_path = store.CONFIG_DIR, store.CONFIG_PATH
    old_log = crash.paths.LOG_PATH
    try:
        store.CONFIG_DIR = tmp
        store.CONFIG_PATH = os.path.join(tmp, "state.json")
        crash.paths.LOG_PATH = os.path.join(tmp, "crash.log")
        with open(store.CONFIG_PATH, "w", encoding="utf-8") as f:
            f.write("{broken json")
        with open(store.CONFIG_PATH + ".bak", "w", encoding="utf-8") as f:
            json.dump({"coins": 77}, f)
        got = store.load()
        check_true("坏存档回退 .bak 备份", got.get("coins") == 77,
                   "got=%r" % (got,))
        os.remove(store.CONFIG_PATH + ".bak")
        check_true("主档和备份都坏时回退空存档", store.load() == {})

        p = _fake_pet()
        p.hotkey = hotkey.normalize(hotkey.DEFAULT_HOTKEY)
        ok = store.save(p)
        check_true("存档原子写入成功", ok and os.path.isfile(store.CONFIG_PATH))
        check_true("存档写完不留 .tmp",
                   not os.path.exists(store.CONFIG_PATH + ".tmp"))
        with open(store.CONFIG_PATH, encoding="utf-8") as f:
            saved = json.load(f)
        check_true("存档内容正确", saved.get("coins") == 3 and saved.get("x") == 100)
        # 再存一次应该生成 .bak 备份上一版
        p.coins = 9
        store.save(p)
        check_true("第二次写入生成 .bak 备份",
                   os.path.isfile(store.CONFIG_PATH + ".bak"))
        # 写入失败不能抛异常
        store.CONFIG_DIR = os.path.join(tmp, "missing_dir", "x")
        store.CONFIG_PATH = os.path.join(tmp, "missing_dir", "state.json")
        # 在 Windows 上把目标改成目录制造写失败
        bad_path = os.path.join(tmp, "as_dir")
        os.makedirs(bad_path, exist_ok=True)
        store.CONFIG_PATH = bad_path
        check_true("保存失败返回 False 不抛异常", store.save(p) is False)
    finally:
        store.CONFIG_DIR, store.CONFIG_PATH = old_dir, old_path
        crash.paths.LOG_PATH = old_log
        shutil.rmtree(tmp, ignore_errors=True)


def test_crash_rotation():
    tmp = tempfile.mkdtemp(prefix="deskpet_audit_crash_")
    old_log = crash.paths.LOG_PATH
    try:
        log = os.path.join(tmp, "crash.log")
        crash.paths.LOG_PATH = log
        with open(log, "wb") as f:
            f.write(b"x" * (crash.MAX_LOG_BYTES + 10))
        crash.log_error("test", "boom")
        check_true("crash.log 超限轮转 .1", os.path.isfile(log + ".1"))
        check_true("轮转后新日志可写", os.path.isfile(log))
    finally:
        crash.paths.LOG_PATH = old_log
        shutil.rmtree(tmp, ignore_errors=True)


def test_boss_hotkey_listener():
    hits = []
    lst = boss_hotkey.BossHotkeyListener(lambda: hits.append(1))
    cfg = {"vk": 0x7B, "ctrl": True, "alt": True, "shift": True}  # Ctrl+Alt+Shift+F12
    ok = lst.start(cfg)
    check_true("RegisterHotKey 注册成功", ok and lst.active, "active=%s" % lst.active)
    ok2 = lst.update(cfg)
    check_true("老板键 update 重新注册成功", ok2 and lst.active)
    lst.stop()
    check_true("老板键 stop 后线程停止", not lst.active and lst._thread is None)
    # 不能用默认 Ctrl+Alt+P 做断言：桌宠正在运行时它已被注册，
    # 第二个进程再注册必然失败；临时换一个没人占用的组合键验证归一化。
    old_default = hotkey.DEFAULT_HOTKEY
    hotkey.DEFAULT_HOTKEY = {"vk": 0x7A, "ctrl": True, "alt": True, "shift": True}
    try:
        bad = lst.start({"vk": 0})
        check_true("非法热键被 normalize 为默认并注册",
                   bad and lst.active and lst._config.get("vk") == 0x7A,
                   "ok=%s active=%s cfg=%s" % (bad, lst.active, lst._config))
    finally:
        lst.stop()
        hotkey.DEFAULT_HOTKEY = old_default


def test_win32_helpers():
    mr, wr, hmon = win32.monitor_info_at(0, 0)
    check_true("monitor_info_at 返回有效矩形",
               mr[2] > mr[0] and mr[3] > mr[1]
               and wr[2] > wr[0] and wr[3] > wr[1])
    wa = win32.work_area_at(0, 0)
    check_true("work_area_at 在工作区范围内",
               wa[0] <= 0 <= wa[2] and wa[1] <= 0 <= wa[3], "wa=%r" % (wa,))
    dpi = win32.monitor_dpi_at(0, 0)
    check_true("monitor_dpi_at 返回正数", bool(dpi and dpi > 0), "dpi=%r" % (dpi,))
    check_true("async_key_state 返回 int",
               isinstance(win32.async_key_state(0x01), int))
    # 单例：在独立子进程里调用，避免和真实运行的桌宠抢互斥量
    code = ("import sys; sys.path.insert(0, %r); import deskpet.win32 as w;"
            "print(w.single_instance('DeskPetAuditTestMutex'), "
            "w.single_instance('DeskPetAuditTestMutex'))" % os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))))
    r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=20)
    check_true("single_instance 首次成功/同进程二次拒绝",
               r.returncode == 0 and r.stdout.strip() == "True False",
               "out=%r err=%r" % (r.stdout.strip(), r.stderr[-200:]))


def test_skins_safety_cache():
    for bad in ("skin:../x", "skin:a/b", "skin:a\\b", "skin:..",
                "skin:.", "face:ash", "skin:", None):
        check_true("非法皮肤 id 拒绝 %r" % (bad,),
                   skins._safe_skin_name(bad) is None)
    check_true("profile 非法 id 返回 None",
               skins.profile("skin:../x") is None)
    check_true("load 非法 id 返回 None",
               skins.load("skin:../x") is None)
    skins.invalidate_cache()
    a = skins.scan(force=True)
    b = skins.scan()
    check_true("scan 结果在 TTL 内缓存复用", a is b)
    skins.invalidate_cache()
    c = skins.scan()
    check_true("invalidate_cache 后重新扫描", c is not a)


def test_paths_absolute_env():
    env = dict(os.environ)
    env.pop("APPDATA", None)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = "import sys; sys.path.insert(0, %r); from deskpet import paths; print(paths.CONFIG_DIR); print(paths.STARTUP_DIR)" % root
    r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                       text=True, encoding="utf-8", errors="replace",
                       env=env, timeout=20)
    lines = r.stdout.strip().splitlines()
    check_true("APPDATA 缺失时路径仍是绝对路径",
               r.returncode == 0 and len(lines) == 2
               and os.path.isabs(lines[0]) and os.path.isabs(lines[1]),
               "out=%r" % (lines,))


def test_app_integration():
    p = pet()
    try:
        check_true("DeskPet 初始化后 monitor/work_rect 有效",
                   p.work_rect[2] > p.work_rect[0] and p.ground > 0)
        # 异常后主循环续排 + 写 crash.log
        tmp = tempfile.mkdtemp(prefix="deskpet_audit_app_")
        old_log = crash.paths.LOG_PATH
        crash.paths.LOG_PATH = os.path.join(tmp, "crash.log")
        try:
            orig_tick = p._tick

            def boom():
                raise RuntimeError("audit boom")
            p._tick = boom
            p.tick()
            p._tick = orig_tick
            check_true("主循环异常写 crash.log",
                       os.path.isfile(crash.paths.LOG_PATH)
                       and "audit boom" in open(crash.paths.LOG_PATH,
                                                encoding="utf-8").read())
            jobs = p.root.tk.call("after", "info")
            check_true("主循环异常后仍续排下一帧", bool(jobs))
        finally:
            crash.paths.LOG_PATH = old_log
            shutil.rmtree(tmp, ignore_errors=True)

        # 隐藏期间暂停模拟并降低频率
        p.boss_api.set_hidden(True)
        check_true("老板键隐藏后降频到 150ms", p._next_delay() == 150)
        mode_before = p.mode
        p.tick()
        check_true("老板键隐藏期间不推进模拟", p.mode == mode_before)
        p._boss_pressed = True
        p.tick()
        check_true("隐藏期间收到热键标志可恢复显示", not p.boss_hidden)
        check_true("恢复显示后回到正常帧间隔", p._next_delay() == 24)

        # 接管钩子按需安装；关闭即卸载
        class FakeHook:
            def __init__(self):
                self.installed = False
                self.installs = 0
                self.uninstalls = 0

            def install(self):
                self.installed = True
                self.installs += 1
                return True

            def uninstall(self):
                self.installed = False
                self.uninstalls += 1
        fk = FakeHook()
        p.hook = fk
        p.takeover_var = tk.BooleanVar(value=True)
        p._toggle_takeover()
        check_true("打开接管才安装全局键鼠钩子",
                   p.takeover and fk.installed and fk.installs == 1)
        p.takeover_var.set(False)
        p._toggle_takeover()
        check_true("关闭接管立即卸载全局键鼠钩子",
                   not p.takeover and not fk.installed and fk.uninstalls == 1)

        # 多屏负坐标弹出面板夹取
        orig_mi = win32.monitor_info_at
        try:
            win32.monitor_info_at = lambda x, y: (
                (-1920, 0, 0, 1080), (-1920, 0, 0, 1040), 1)
            x, y = p._place_popup(-100, 100, 200, 100, gap=6, flip=12)
            check_true("负坐标显示器面板夹在工作区内",
                       -1920 < x and x + 200 <= 0 and 0 <= y and y + 100 <= 1040,
                       "x=%d y=%d" % (x, y))
        finally:
            win32.monitor_info_at = orig_mi

        # DPI 刷新辅助
        old_ui = p.ui
        actions.refresh_dpi(p, old_ui * 1.25)
        check_true("refresh_dpi 更新全局系数",
                   abs(p.ui - old_ui * 1.25) < 1e-6
                   and abs(p.zoom - p.scale_factor * p.ui) < 1e-6)
        actions.refresh_dpi(p, old_ui)
    finally:
        close(p)


def main():
    test_timebase()
    test_hotkey_normalize()
    test_state_schema()
    test_character()
    test_store()
    test_crash_rotation()
    test_boss_hotkey_listener()
    test_win32_helpers()
    test_skins_safety_cache()
    test_paths_absolute_env()
    test_app_integration()
    sys.exit(finish())


if __name__ == "__main__":
    main()