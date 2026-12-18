# -*- coding: utf-8 -*-
"""怪物图鉴记录：累计击杀、清洗、存档字段、背包面板提示（老板键隐藏态）。"""
import sys

from harness import ROOT, check_true, close, finish, pet  # noqa: E402

sys.path.insert(0, ROOT)

from deskpet import bestiary, store  # noqa: E402


def main_():
    b = bestiary.Bestiary()
    check_true("初始为空", b.discovered() == 0 and "还没有记录" in b.summary())
    check_true("record 累计", b.record("slime") == 1 and b.record("slime") == 2
               and b.record("zombie") == 1)
    check_true("计数与发现种数", b.count("slime") == 2 and b.discovered() == 2)
    check_true("summary 中文名与次数", "蓝史莱姆×2" in b.summary()
               and "僵尸×1" in b.summary(), b.summary())
    b2 = bestiary.Bestiary({"nymph": 3, "bad": "x", "zero": 0, "neg": -2})
    check_true("from_state 清洗非法与零值",
               b2.discovered() == 1 and b2.count("nymph") == 3)
    check_true("to_state 往返", bestiary.Bestiary(b2.to_state()).count("nymph") == 3)
    # 原版 CommonEnemyUICollectionInfoProvider 解锁阈值：1 / 10 / 25 / 50
    b3 = bestiary.Bestiary()
    seen = []
    for k in range(0, 51):
        if k:
            b3.record("slime")
        if k in (0, 1, 9, 10, 24, 25, 49, 50):
            seen.append((k, b3.unlock_state("slime")))
    check_true("图鉴解锁分级对齐原版 0/1/10/25/50",
               seen == [(0, 0), (1, 1), (9, 1), (10, 2), (24, 2),
                        (25, 3), (49, 3), (50, 4)], str(seen))
    check_true("summary 带原版解锁状态名称",
               "仅肖像" in bestiary.Bestiary({"slime": 1}).summary()
               and "可看掉落与掉率" in bestiary.Bestiary({"slime": 50}).summary(), "")

    p = pet(hidden=True, boss=True)
    try:
        p.bestiary.record("slime")
        p.bestiary.record("nymph")
        store.save(p)
        import json
        raw = json.load(open(store.CONFIG_PATH, encoding="utf-8"))
        check_true("存档写入 bestiary 字段",
                   raw.get("bestiary") == {"slime": 1, "nymph": 1},
                   str(raw.get("bestiary")))
        check_true("app 启动时从 state 恢复 bestiary",
                   bestiary.Bestiary(raw.get("bestiary")).discovered() == 2)
    finally:
        close(p)


main_()
sys.exit(finish())