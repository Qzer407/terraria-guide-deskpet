# -*- coding: utf-8 -*-
"""大小菜单：只留 小/中/大 三档 + 自定义系数小面板（+/− 不关闭）。"""
import json
import sys

from harness import ROOT, check_true, close, finish, info, pet  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import app as petapp, scaling, store  # noqa: E402


def _walk(w):
    yield w
    for child in w.winfo_children():
        yield from _walk(child)


def _size_menu(p):
    for i in range(p.menu.index("end") + 1):
        if p.menu.type(i) != "cascade":
            continue
        if p.menu.entrycget(i, "label") == "大小":
            return p.menu.nametowidget(p.menu.entrycget(i, "menu"))
    return None


def main():
    # ---------- 1. 档位表和旧存档迁移 ----------
    check_true("SIZES 只保留 小 / 中 / 大",
               list(petapp.SIZES.items()) == [("小", 1.0), ("中", 3.75), ("大", 4.95)],
               str(petapp.SIZES))
    check_true("自定义系数范围与步长",
               petapp.CUSTOM_SCALE_MIN == 0.5
               and petapp.CUSTOM_SCALE_MAX == 8.0
               and petapp.CUSTOM_SCALE_STEP == 0.1)
    name, custom = petapp.normalize_scale_state({"scale_name": "芝麻"})
    check_true("旧存档 芝麻 → 小(1.0)", name == "小" and abs(custom - 1.0) < 1e-9)
    for old_name, old_val in (("袖珍", 1.575), ("迷你", 2.1), ("小", 2.7)):
        name, custom = petapp.normalize_scale_state({"scale_name": old_name})
        check_true("旧存档 %s → 自定义 %.3f" % (old_name, old_val),
                   name == "自定义" and abs(custom - old_val) < 0.02,
                   "%s %.2f" % (name, custom))
    check_true("旧存档 中/大 保持原倍率",
               petapp.normalize_scale_state({"scale_name": "中"}) == ("中", 3.75)
               and petapp.normalize_scale_state({"scale_name": "大"}) == ("大", 4.95))
    check_true("新版存档 小 不被当旧档迁移",
               petapp.normalize_scale_state(
                   {"scale_name": "小", "scale_version": 2}) == ("小", 1.0))
    check_true("新版自定义读回 scale_custom",
               petapp.normalize_scale_state(
                   {"scale_name": "自定义", "scale_custom": 2.35,
                    "scale_version": 2}) == ("自定义", 2.35))
    check_true("自定义系数越界会夹住",
               petapp.normalize_scale_state(
                   {"scale_name": "自定义", "scale_custom": 99,
                    "scale_version": 2})[1] == 8.0
               and petapp.normalize_scale_state(
                   {"scale_name": "自定义", "scale_custom": -3,
                    "scale_version": 2})[1] == 0.5)

    p = pet(boss=True)

    # ---------- 2. 菜单里只有 小/中/大 + 自定义 ----------
    sub = _size_menu(p)
    labels, kinds = [], []
    for j in range(sub.index("end") + 1):
        if sub.type(j) == "separator":
            continue
        labels.append(sub.entrycget(j, "label"))
        kinds.append(sub.type(j))
    check_true("大小菜单项 = 小 / 中 / 大 / 自定义",
               labels == ["小", "中", "大", "自定义"], str(labels))
    check_true("四项都是单选（自定义也是）",
               kinds == ["radiobutton"] * 4, str(kinds))
    check_true("旧档位名不再出现在菜单",
               not any(n in labels for n in ("芝麻", "袖珍", "迷你")), str(labels))

    # ---------- 3. 三档切换 ----------
    for name, factor in (("中", 3.75), ("大", 4.95), ("小", 1.0)):
        p.set_scale(name)
        check_true("切到「%s」世界倍率 = %s" % (name, factor),
                   p.scale_name == name
                   and abs(p.scale_factor - factor) < 1e-9
                   and abs(p.zoom - factor * p.ui) < 1e-9
                   and p.size_var.get() == name,
                   "name=%s factor=%s zoom=%.3f" % (
                       p.scale_name, p.scale_factor, p.zoom))
    p.set_scale("芝麻")
    check_true("老名字调用也归一到「小」", p.scale_name == "小")

    # ---------- 4. 自定义面板：+ / − 点完不退出 ----------
    panel = p.open_scale_panel(400, 300)
    panel.update_idletasks()
    panel_size0 = (panel.winfo_reqwidth(), panel.winfo_reqheight())
    title0 = next(w for w in _walk(panel) if w.winfo_class() == "Label"
                  and w.cget("text") == "自定义大小")
    title_font0 = title0.cget("font")
    check_true("打开自定义面板会进入「自定义」档",
               p.scale_name == "自定义" and p.size_var.get() == "自定义")
    check_true("首次自定义系数从当前小档 1.0 起步",
               abs(p.scale_custom - 1.0) < 1e-9,
               "custom=%.2f" % p.scale_custom)
    buttons = {w.cget("text"): w for w in _walk(panel)
               if w.winfo_class() == "Button"}
    check_true("面板有 － / ＋ / 关闭 三个按钮",
               {"－", "＋", "关闭"} <= set(buttons), str(sorted(buttons)))

    def _value_label():
        for w in _walk(panel):
            if w.winfo_class() == "Label":
                var_name = w.cget("textvariable")
                if var_name:
                    return str(panel.getvar(var_name))
        return ""

    check_true("面板只显示系数数值 1.00", _value_label() == "1.00",
               _value_label())
    before_zoom = p.zoom
    buttons["＋"].invoke()
    panel.update_idletasks()
    check_true("点 + 系数 +0.1",
               abs(p.scale_custom - 1.1) < 1e-9
               and abs(p.scale_factor - 1.1) < 1e-9
               and p.zoom > before_zoom,
               "custom=%.2f zoom=%.2f" % (p.scale_custom, p.zoom))
    check_true("点 + 后自定义面板还开着",
               panel.winfo_exists() and p.scale_panel is panel)
    check_true("面板读数刷新为 1.10", _value_label() == "1.10",
               _value_label())
    panel.update_idletasks()
    check_true("自定义面板自身不随系数缩放",
               (panel.winfo_reqwidth(), panel.winfo_reqheight()) == panel_size0
               and title0.cget("font") == title_font0,
               "初始 %s → 调大后 %s %s" % (
                   panel_size0,
                   (panel.winfo_reqwidth(), panel.winfo_reqheight()),
                   title0.cget("font")))
    check_true("全局缩放接口 factor 同步自定义系数",
               abs(scaling.of(p).factor - 1.1) < 1e-9,
               "%.3f" % scaling.of(p).factor)
    buttons["－"].invoke()
    panel.update_idletasks()
    check_true("点 − 系数 -0.1 且面板不关",
               abs(p.scale_custom - 1.0) < 1e-9
               and panel.winfo_exists() and p.scale_panel is panel,
               "custom=%.2f" % p.scale_custom)

    # 点 + 后存档已落盘
    try:
        with open(store.CONFIG_PATH, "r", encoding="utf-8") as f:
            saved = json.load(f)
        check_true("加完系数立刻存进 state.json",
                   saved.get("scale_name") == "自定义"
                   and abs(saved.get("scale_custom", -1) - 1.0) < 1e-9
                   and saved.get("scale_version") == 2,
                   str({k: saved.get(k) for k in
                        ("scale_name", "scale_custom", "scale_version")}))
    except Exception as exc:
        check_true("加完系数立刻存进 state.json", False, str(exc))

    # 上限 / 下限夹住，面板仍然不关
    p.set_custom_scale(7.95)
    buttons["＋"].invoke()
    panel.update_idletasks()
    check_true("自定义上限 8.00", abs(p.scale_custom - 8.0) < 1e-9
               and panel.winfo_exists() and p.scale_panel is panel,
               "custom=%.2f" % p.scale_custom)
    buttons["＋"].invoke()
    check_true("到上限继续点 + 不越界也不关",
               abs(p.scale_custom - 8.0) < 1e-9 and panel.winfo_exists())
    p.set_custom_scale(0.55)
    buttons["－"].invoke()
    panel.update_idletasks()
    check_true("自定义下限 0.50", abs(p.scale_custom - 0.5) < 1e-9
               and panel.winfo_exists() and p.scale_panel is panel,
               "custom=%.2f" % p.scale_custom)
    buttons["－"].invoke()
    check_true("到下限继续点 − 不越界也不关",
               abs(p.scale_custom - 0.5) < 1e-9 and panel.winfo_exists())

    p._close_scale_panel()
    check_true("关闭后面板对象清空", p.scale_panel is None)

    close(p)
    info("大小", "三档 小/中/大 + 自定义系数面板")
    return finish()


if __name__ == "__main__":
    sys.exit(main())