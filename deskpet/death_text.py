# -*- coding: utf-8 -*-
"""死亡信息 + 日期（墓碑 miscText）——照 Terraria 1.4.5.8 源码。

出处（GitHub 反编译源 11NU0/Terraria-1.4.5.8-decomp-recomp）：
  * Player.cs DropTombstone()：
        miscText = deathText.ToString() + "\\n" + DateTime.Now.ToString("D")
        （英文环境用 DateTime.Now.ToString("MMMM d, yyy")，源码拼写就是 yyy）
  * PlayerDeathReason.cs GetDeathText() → Lang.CreateDeathMessage()：
        被 NPC 打死：DeathTextGeneric 类随机抽一条（{0}=玩家名），
        再套 DeathSource.NPC："{0}，凶手是{1}。"（简体中文本地化）
        其它（默认/无来源）：DeathText.Slain = "{0}被杀死了……"
  * 本地化文本取自 Terraria 的 zh-Hans 语言文件
    （_deps/Terraria.Localization.Content.zh-Hans.json 与 .NPCs.json）。
桌宠玩家名固定为「向导」；世界名桌宠没有，占位用「向导桌宠」。
"""
from __future__ import annotations

import datetime
import random

# zh-Hans DeathTextGeneric 全部 76 条（顺序同原版语言文件）
_DEATH_GENERIC = [
    "{0}被杀死了", "{0}被掏空了", "{0}被谋杀了", "{0}的脸被撕烂了",
    "{0}的内脏被扯掉了", "{0}被毁灭了", "{0}的头骨被压碎了", "{0}被屠杀了",
    "{0}被刺穿了", "{0}被撕成两半了", "{0}被斩首了", "{0}的手臂没了",
    "{0}看着自己的内脏变成了“外脏”", "{0}被野蛮地解剖了", "{0}的四肢被扯掉了",
    "{0}的身体血肉模糊了", "{0}的重要器官毁了", "{0}变成了一滩肉",
    "{0}被踢出了{1}", "{0}被折成两半了", "{0}被腰斩了", "{0}被千刀万剐了",
    "{0}求死的愿望实现了", "{0}被削肉去骨了", "{0}的挣扎终于停止了",
    "{0}的脑袋搬家了", "{0}的肠子被扯出来了", "{0}的旅程结束了",
    "{0}被送去见奥库瑞姆了", "{0}被浸渍了", "{0}被放干了血",
    "{0}被送到了骷髅区", "{0}被自发切除了脑叶", "{0}被压成了肉酱",
    "{0}被碾成了肉泥", "{0}的骨头被敲得粉碎", "{0}成了怪物的食物",
    "{0}的家被重塑了", "{0}被迫自愿献血了", "{0}的天灵盖被掀了",
    "{0}的头顶被削掉了", "{0}的零件放错了位置", "{0}被打成了爽口酱汁",
    "{0}的脊椎被扯掉了", "{0}的存活纪录被终结了", "{0}接受了强制截肢",
    "{0}的脖子被折断了", "{0}被撕成了碎片", "{0}重伤不治",
    "{0}被告知阳寿已尽", "{0}的无能被展示了", "{0}的灵魂被抽离了",
    "{0}经历了仁慈的安乐死", "{0}被自下而上地吃掉了", "{0}被去骨了",
    "{0}的两个肾都被偷了", "{0}的堕落结束了", "{0}的椎间盘脱出了",
    "{0}的遗体被捐赠给了科学", "{0}的大脑变成了果酱", "{0}变成了下酒菜",
    "{0}被送到了农场", "{0}咽下了最后一口气", "{0}的心跳停止了",
    "{0}的头部挨了一记猛的", "{0}被抹杀了", "{0}受了脱套伤", "{0}被剥了皮",
    "{0}被围杀了", "{0}被打屁股了", "{0}被抓到了", "{0}被杀掉了",
    "{0}被放进水晶棺里了", "{0}已经被埋了", "{0}很快就会被遗忘",
    "{0}被劈了", "{0}被送进了土牢",
]

# 桌宠场上会打死人的怪：mob.spec.key → 简体中文 NPC 名（zh-Hans.NPCs.json）
MOB_NAMES_ZH = {
    "slime": "蓝史莱姆",
    "zombie": "僵尸",
    "nymph": "宁芙",
    "girl": "迷失女孩",
    "lost_girl": "迷失女孩",
}

PLAYER_NAME = "向导"
WORLD_NAME = "向导桌宠"


def death_message(killer_key=None, rng=random) -> str:
    """按原版规则拼死亡文本：随机抽 DeathTextGeneric，再套 DeathSource。"""
    generic = rng.choice(_DEATH_GENERIC)
    line = generic.replace("{0}", PLAYER_NAME).replace("{1}", WORLD_NAME)
    name = MOB_NAMES_ZH.get(killer_key) if killer_key else None
    if name:
        # DeathSource.NPC: "{0}，凶手是{1}。"
        return "%s，凶手是%s。" % (line, name)
    # DeathText.Slain（无具体来源 / 其它 255）
    return "%s被杀死了……" % PLAYER_NAME


def date_text(now=None) -> str:
    """原版 DateTime.Now.ToString("D") 的简体中文格式：2026年12月16日。"""
    now = now or datetime.datetime.now()
    return "%d年%d月%d日" % (now.year, now.month, now.day)


def misc_text(killer_key=None, rng=random, now=None) -> str:
    """墓碑里存的文字：死亡信息换行 + 日期（Player.DropTombstone 的 miscText）。"""
    return death_message(killer_key, rng=rng) + "\n" + date_text(now)