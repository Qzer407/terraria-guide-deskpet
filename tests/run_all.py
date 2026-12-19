# -*- coding: utf-8 -*-
"""一次跑完所有测试：python tests/run_all.py

每个用例单独开进程（tkinter 在同一进程里反复建 Tk 不稳定），
全部通过退出码 0，否则 1 —— 可以直接接 CI 或 git hook。
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = [
    ("项目结构", "test_structure.py"),
    ("素材目录", "test_assets.py"),
    ("尺寸与挂点", "test_sizes.py"),
    ("单位与密度", "test_units.py"),
    ("持弓几何", "test_aim.py"),
    ("物理", "test_physics.py"),
    ("战斗节奏", "test_battle.py"),
    ("墓碑与复活挖掘", "test_grave.py"),
    ("动作优先级", "test_priority.py"),
    ("出手与受击", "test_combat.py"),
    ("减伤与暴击结算", "test_damage.py"),
    ("拾取", "test_loot.py"),
    ("接管与动作", "test_takeover.py"),
    ("迷失女孩", "test_nymph.py"),
    ("死亡复活事件重刷", "test_revive.py"),
    ("任务栏平台", "test_perch.py"),
    ("跨平台与落脚线", "test_platform.py"),
    ("跟随鼠标", "test_follow.py"),
    ("睡着与叫醒", "test_sleep.py"),
    ("怪物与向导脱离", "test_independence.py"),
    ("加新怪", "test_mobs.py"),
    ("砍树", "test_chop.py"),
    ("原版粒子（雨/木屑）", "test_effects.py"),
    ("天气菜单（手动雨天）", "test_rain_menu.py"),
    ("自定义皮肤", "test_skins.py"),
    ("兔子", "test_bunny.py"),
    ("兔子死亡特效", "test_bunny_death.py"),
    ("随机生成清单", "test_spawn_pool.py"),
    ("钓鱼/挖矿/昼夜", "test_work.py"),
    ("音效", "test_sfx.py"),
    ("玩家骨架与皮肤", "test_player_rig.py"),
    ("角色外观同步", "test_appearance_sync.py"),
    ("角色外观面板", "test_character_creator.py"),
    ("我的外观/选择玩家面板", "test_appearance_select.py"),
    ("逐帧像素比对", "test_pixel_align.py"),
    ("全局缩放接口", "test_scale_global.py"),
    ("大小三档与自定义", "test_scale_options.py"),
    ("换档场景实体跟随", "test_scale_entities.py"),
    ("老板键显隐接口", "test_boss_key.py"),
    ("复活点与出生下落", "test_respawn.py"),
    ("原版风格菜单与弹窗", "test_terraria_ui.py"),
    ("审计修复回归", "test_audit_fixes.py"),
    ("背包数据模型", "test_inventory.py"),
    ("背包交互面板", "test_inventory_ui.py"),
    ("投喂原版细节/Well Fed", "test_buffs.py"),
    ("掉落物物理/平台碰撞", "test_loot_physics.py"),
    ("统一 60Hz 模拟时钟", "test_simclock.py"),
    ("怪物图鉴记录", "test_bestiary.py"),
    ("原版表情菜单与气泡", "test_emotes.py"),
    ("图鉴原版风格面板", "test_bestiary_ui.py"),
    ("雀杖与小兵", "test_minion.py"),
    ("快捷栏/铜短剑/雀杖召唤/睡眠雀宝宝", "test_weapons.py"),
]


def main() -> int:
    bad = []
    for name, fn in CASES:
        print("\n===== %s (%s) =====" % (name, fn))
        t0 = time.perf_counter()
        r = subprocess.run([sys.executable, os.path.join(HERE, fn)],
                           cwd=HERE, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        out = (r.stdout or "") + (r.stderr or "")
        print(out.rstrip())
        print("-- %.1fs，退出码 %d" % (time.perf_counter() - t0, r.returncode))
        if r.returncode != 0:
            bad.append(name)
    print("\n===== 汇总 =====")
    if bad:
        print("失败：%s" % "、".join(bad))
        return 1
    print("全部通过（%d 组）" % len(CASES))
    return 0


sys.exit(main())


