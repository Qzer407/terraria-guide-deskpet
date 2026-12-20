# -*- coding: utf-8 -*-
"""素材路径表 —— 全项目只有这一处知道「文件放在哪个目录」。

目录按 **用途 → 具体物件** 分层，一个物件一个文件夹：

    assets/
      characters/          角色（会动的东西，基本都是竖排帧表）
        guide/             向导：帧表 + 官方矢量图
        lost_girl/         迷失女孩
        nymph/             宁芙
        blue_slime/        蓝史莱姆
      food/                食物
        apple/             苹果
      items/               道具
        coins/             钱币（一个系列放一起，不各自一个文件夹）
        weapons/
          wooden_bow/      木弓
          wooden_arrow/    木箭

命名规则：全小写 `snake_case`，不用中文、不用空格、不用大写。
帧表统一叫 `<物件>_sheet.png`，单图叫 `<物件>.png`。

为什么要有这张表：以前每个模块各自 `os.path.join(ASSETS, "xxx.png")`，
改一次目录要翻五个文件；现在路径只在这里出现，别处一律 `paths.XXX`。
"""
from __future__ import annotations

import os
import sys

# 打成 exe 之后 __file__ 在解包出来的临时目录里，素材得从 PyInstaller 的
# _MEIPASS 找；源码运行时还是仓库里那个 assets/。存档不受影响（在 %APPDATA%）。
if getattr(sys, "frozen", False):
    HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
else:
    HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # 包在 deskpet/ 下，上跳一级
ASSETS = os.path.join(HERE, "assets")

CHARACTERS = os.path.join(ASSETS, "characters")
FOOD = os.path.join(ASSETS, "food")
ITEMS = os.path.join(ASSETS, "items")

# ---------------- 角色 ---------------- #
# 向导皮肤：40x56 一帧、竖排 26 帧
GUIDE_SHEET = os.path.join(CHARACTERS, "guide", "guide_sheet.png")
# 原版玩家分层（Player_0_*.png 灰度遮罩）：玩家逻辑的工具/挥臂姿态从这里合成
PLAYER_DIR = os.path.join(CHARACTERS, "player")
# 原版发型遮罩（Player_Hair_1..227.png）、衣服体型变体（Player_n_l.png）、创建角色 UI 贴图
PLAYER_HAIR_DIR = os.path.join(PLAYER_DIR, "hair")
# 原版 Player_HairAlt_N.png（帽檐下/头饰下的替代发型，GetHairSettings 的 hatHair 用）
PLAYER_HAIR_ALT_DIR = os.path.join(PLAYER_DIR, "hair_alt")
# 原版护甲贴图（Armor_Head_N / Armor/Armor_N / Armor_Legs_N），角色创建套装预览用
PLAYER_ARMOR_DIR = os.path.join(PLAYER_DIR, "armor")
PLAYER_VARIANT_DIR = os.path.join(PLAYER_DIR, "variants")
PLAYER_UI_DIR = os.path.join(PLAYER_DIR, "creation_ui")
# 原版角色选择界面贴图（UICharacterSelect / UICharacterListItem 用到的 button_* / divider 等）
PLAYER_SELECT_UI_DIR = os.path.join(PLAYER_DIR, "select_ui")
# 原版通用 UI 贴图（Images/UI、Inventory_Back、Settings_Toggle 等，逐文件取自原版）
UI_DIR = os.path.join(ASSETS, "ui", "terraria")
# 原版字体：Andy Bold（英文字体/背包堆叠数字）、Droid Sans Fallback（官方中文 MouseText 字体）
FONT_DIR = os.path.join(ASSETS, "fonts")
FONT_ITEM_STACK = os.path.join(FONT_DIR, "andy_bold.ttf")
FONT_MOUSE_TEXT = os.path.join(FONT_DIR, "droid_sans_fallback.ttf")
# 兔子：30x28 一帧、横排 7 帧（原版 Bunny 的跑跳循环，从 wiki 的动画图切出来）
BUNNY_SHEET = os.path.join(CHARACTERS, "bunny", "bunny_sheet.png")
GUIDE_SVG = os.path.join(CHARACTERS, "guide", "guide.svg")
# 迷失女孩：20x46 一帧、7 帧
LOST_GIRL_SHEET = os.path.join(CHARACTERS, "lost_girl", "lost_girl_sheet.png")
# 宁芙：38x56 一帧、14 帧
NYMPH_SHEET = os.path.join(CHARACTERS, "nymph", "nymph_sheet.png")
# 僵尸：34x46 一帧、3 帧（从 wiki 的 Zombie.gif 切出来），夜里刷的就是它
ZOMBIE_SHEET = os.path.join(CHARACTERS, "zombie", "zombie_sheet.png")
# 蓝史莱姆：32x22 单图（gif 是预览用的，程序不读）
BLUE_SLIME = os.path.join(CHARACTERS, "blue_slime", "blue_slime.png")
BLUE_SLIME_GIF = os.path.join(CHARACTERS, "blue_slime", "blue_slime.gif")

# ---------------- 食物 ---------------- #
APPLE = os.path.join(FOOD, "apple", "apple.png")
# 鲈鱼：原版物品图 34x34，钓上来的就是它
BASS = os.path.join(FOOD, "bass", "bass.png")

# ---------------- 道具：钱 ---------------- #
COPPER_COIN = os.path.join(ITEMS, "coins", "copper_coin.png")
SILVER_COIN = os.path.join(ITEMS, "coins", "silver_coin.png")
GOLD_COIN = os.path.join(ITEMS, "coins", "gold_coin.png")
PLATINUM_COIN = os.path.join(ITEMS, "coins", "platinum_coin.png")

# ---------------- 道具：家具 ---------------- #
# 床：原版「已放置的床」贴图，64x32（4x2 格）；原图床头板和枕头都在右，
# 渲染时镜像到左边
BED = os.path.join(ITEMS, "bed", "bed.png")
# 睡觉图标：原版 Sleeping Icon，32x18，斜排的 Zzz，透明底
SLEEP_ICON = os.path.join(ITEMS, "bed", "sleeping_icon.png")

# ---------------- 道具：武器 ---------------- #
WOODEN_BOW = os.path.join(ITEMS, "weapons", "wooden_bow", "wooden_bow.png")
WOODEN_ARROW = os.path.join(ITEMS, "weapons", "wooden_arrow", "wooden_arrow.png")
# 雀杖：原版 ItemID 4281 / Item_4281.png（sullerandras/terraria-hd-textures）
FINCH_STAFF = os.path.join(ITEMS, "weapons", "finch_staff", "finch_staff.png")
# 铜短剑：原版 ItemID 3507 / Item_3507.png（32x32，图标与弹幕同像素）
COPPER_SHORTSWORD = os.path.join(ITEMS, "weapons", "copper_shortsword",
                                 "copper_shortsword.png")
# 铜短剑的挥刺弹幕：原版 ProjectileID 938 / Projectile_938.png（32x32）
COPPER_SHORTSWORD_STAB = os.path.join(ITEMS, "weapons", "copper_shortsword",
                                      "copper_shortsword_stab.png")
# 雀宝宝弹幕：原版 ProjectileID 759 / Projectile_759.png（30x120，5 帧 30x24）
FINCH_MINION = os.path.join(ASSETS, "minions", "finch", "projectile_759.png")

# ---------------- 道具：工具 ---------------- #
# 铜斧：原版物品图 32x28，斧刃在右上、柄往左下伸；砍树时按手柄尾端挂在拳头上
COPPER_AXE = os.path.join(ITEMS, "tools", "copper_axe", "copper_axe.png")
# 铜镐：原版物品图 32x32，镐头在上、柄往左下伸；挖矿时同样按柄尾挂手
COPPER_PICKAXE = os.path.join(ITEMS, "tools", "copper_pickaxe", "copper_pickaxe.png")
# 木钓竿：原版物品图 48x42，竿梢朝右上、卷线器在右上角；钓鱼时握把在手心
WOOD_FISHING_POLE = os.path.join(ITEMS, "tools", "wood_fishing_pole",
                                 "wood_fishing_pole.png")

# ---------------- 音效 ---------------- #
# 原版 wav（wiki 下载后压到 45% 音量、截到 0.45 秒），名字按「什么时候响」起
AUDIO = os.path.join(ASSETS, "audio")
SFX = {
    "chop": os.path.join(AUDIO, "chop.wav"),
    "dig": os.path.join(AUDIO, "dig.wav"),
    "hit": os.path.join(AUDIO, "hit.wav"),
    "hurt": os.path.join(AUDIO, "hurt.wav"),
    "pickup": os.path.join(AUDIO, "pickup.wav"),
    "jump": os.path.join(AUDIO, "jump.wav"),
    "splash": os.path.join(AUDIO, "splash.wav"),
    # [代码] 苹果 DefaultToFood 默认 useGulpSound=false → UseSound=SoundID.Item2
    # 原版文件 Content/Sounds/Item_2.xnb，解出 wav 后放这里；缺文件时 sfx.play 静默跳过
    "eat": os.path.join(AUDIO, "eat.wav"),
}
# 原版玩家语音（Content/Sounds）：男声/女声受伤 0..2、死亡；素材来自原版 wav。
VOICE = os.path.join(AUDIO, "voice")
VOICE_FILES = {
    "hurt_male": [os.path.join(VOICE, "player_hit_%d.wav" % i) for i in range(3)],
    "hurt_female": [os.path.join(VOICE, "female_hit_%d.wav" % i) for i in range(3)],
    "hurt_default": os.path.join(VOICE, "player_hit_default.wav"),
    "killed": os.path.join(VOICE, "player_killed.wav"),
}

# ---------------- 道具：材料 ---------------- #
# 木匣 34x34、石块 16x16、铜矿 16x16，都是原版物品图
MATERIALS = os.path.join(ITEMS, "materials")
WOODEN_CRATE = os.path.join(MATERIALS, "wooden_crate", "wooden_crate.png")
STONE_BLOCK = os.path.join(MATERIALS, "stone_block", "stone_block.png")
COPPER_ORE = os.path.join(MATERIALS, "copper_ore", "copper_ore.png")
# 橡实：原版 ItemID 27 / Item_27.png（20x20），砍倒树掉落的种子
ACORN = os.path.join(MATERIALS, "acorn", "acorn.png")
# 世界图块（不是物品图标）：Tiles_1 / Tiles_7 图集左上角 16x16 实心格，
# 挖矿时直接贴在被敲的矿块上，配原版 TileCracks 裂纹
STONE_TILE = os.path.join(ASSETS, "effects", "mining", "stone_tile.png")
COPPER_ORE_TILE = os.path.join(ASSETS, "effects", "mining", "copper_ore_tile.png")

# ---------------- 场景 ---------------- #
# 森林树：原版 1.4 的树是**三段拼**的，不是一整张图 ——
#   tree_top.png    Tree_Tops_0.png 的一个树冠变体 82x82（底部自带一小节树干）
#   tree_branch.png Tree_Branches_0.png 的一段树枝 84x42（中间是树干、两边伸枝带叶）
#   tree_trunk.png  Tiles_5.png 森林组的一格竖直树干 14x16，往上重复就是长树干
# 全部取自原版 Images 解包（sullerandras/terraria-hd-textures 的 source-pngs）。
SCENERY = os.path.join(ASSETS, "scenery")
# 自定义皮肤：一个皮肤一个文件夹，里面放 skin.png（+ 可选 skin.json）
SKINS = os.path.join(ASSETS, "skins")
TREE_TOP = os.path.join(SCENERY, "tree", "tree_top.png")
TREE_BRANCH = os.path.join(SCENERY, "tree", "tree_branch.png")
TREE_TRUNK = os.path.join(SCENERY, "tree", "tree_trunk.png")
# 根部左右斜根帧（Tiles_5 森林组的边角根帧，16x20）
TREE_ROOT_L = os.path.join(SCENERY, "tree", "tree_root_l.png")
TREE_ROOT_R = os.path.join(SCENERY, "tree", "tree_root_r.png")
# 墓碑：原版 Tiles_85.png 共 11 档（2x2 格 = 32x32 游戏像素），全部取自原版图集
# （sullerandras/terraria-hd-textures 的 source-pngs/Tiles_85.png，按 18px 步长取 2x2 图格拼回 32x32）。
# 档位 0~5 = 普通墓碑 6 种；6~10 = 持 >10 金币时的金色墓碑 5 种（原版无金色方尖碑）。
TOMBSTONE_TILES = [
    os.path.join(SCENERY, "grave", "tombstone_%d.png" % i) if i else
    os.path.join(SCENERY, "grave", "tombstone.png")
    for i in range(11)
]
# 项目符号：Tiles_85.png 原图集也留档，便于核对
TOMBSTONE_SHEET = os.path.join(SCENERY, "grave", "tiles_85.png")
TOMBSTONE = TOMBSTONE_TILES[0]
# 墓碑掉落物图标：原版物品图 Item_321（Tombstone）、Item_1173~1177、Item_3229~3233
TOMBSTONE_ITEMS = [
    os.path.join(ITEMS, "misc", "tombstone",
                 "tombstone.png" if i == 0 else "tombstone_%d.png" % i)
    for i in range(11)
]
# 原版 Projectile_43 / 201~205 / 527~531（style 0~10 一一对应）
TOMBSTONE_PROJECTILES = [
    os.path.join(ITEMS, "misc", "tombstone", "projectile_%d.png" % i)
    for i in range(11)
]
TOMBSTONE_ITEM = TOMBSTONE_ITEMS[0]

# ---------------- 原版粒子贴图 ---------------- #
# 都从 Terraria 原版 Images/ 里取（sullerandras/terraria-hd-textures 的 source-pngs，
# 未经过 HD 处理），尺寸即原版：Dust 1000x120、Rain 168x42
EFFECTS = os.path.join(ASSETS, "effects")
DUST_SHEET = os.path.join(EFFECTS, "dust", "dust.png")   # 1000x120，步长 10、内容 8x8，100 列 12 行共 1200 颗
RAIN_SHEET = os.path.join(EFFECTS, "rain", "rain.png")   # 14 种颜色 x 3 帧，每帧 2x42
# 被砍裂纹：TileCracks.png 108x72，4 行 x 6 列、每帧 18x18，行号越大裂纹越密
CRACK_SHEET = os.path.join(EFFECTS, "cracks", "cracks.png")
# 木材物品图 24x22（Item_9 = Wood）
WOOD_ITEM = os.path.join(MATERIALS, "wood", "wood.png")

# ---------------- 战利品表 ---------------- #
# 键是存档里记的 kind（别改，改了老存档的钱就对不上图标），值是图标路径
LOOT = {
    "coin": COPPER_COIN,
    "coin_silver": SILVER_COIN,
    "coin_gold": GOLD_COIN,
    "apple": APPLE,          # 苹果（摇树/旧存档保留），捡到进苹果仓
    "wood": WOOD_ITEM,       # 砍树每格掉的木材
    "acorn": ACORN,          # 砍倒树底部掉的原版橡实
    "fish": BASS,            # 钓鱼钓上来的鲈鱼，进鱼仓
    "crate": WOODEN_CRATE,   # 钓鱼偶尔钓上木匣
    "stone": STONE_BLOCK,    # 挖矿崩出来的石头
    "copper_ore": COPPER_ORE,  # 挖矿挖到的铜矿
    "tombstone": TOMBSTONE_ITEMS[0],   # 向导挖掉自己的墓碑后掉的那块（style 0）
    # 其余 10 种墓碑物品（原版按样式掉对应物品：style 1~5 普通五种，6~10 金色五种）
    **{"tombstone_%d" % i: TOMBSTONE_ITEMS[i] for i in range(1, 11)},
}
# 墓碑掉落物 kind 全集：loot.take 给每一种都接上结算
TOMBSTONE_LOOT_KINDS = ["tombstone"] + ["tombstone_%d" % i for i in range(1, 11)]

# ---------------- 用户数据 ---------------- #
# 存档和开机自启脚本放在系统目录，不在仓库里；app.py 与 ui/actions.py 共用这份定义。
APP_NAME = "玩家桌宠"


def _roaming_appdata() -> str:
    """返回绝对路径的漫游 AppData 目录；环境变量缺失/为空时回退到用户目录下。"""
    raw = (os.environ.get("APPDATA") or "").strip()
    if raw and os.path.isabs(raw):
        return raw
    home = os.path.expanduser("~")
    return os.path.join(home, "AppData", "Roaming")


_ROAMING = _roaming_appdata()
# 沿用旧目录名：改了会读不到已有存档（尺寸档、配色、亲密度都在里面）
CONFIG_DIR = os.path.join(_ROAMING, "DeskPet")
CONFIG_PATH = os.path.join(CONFIG_DIR, "state.json")
# 运行期异常落盘：exe 是 windowed，没控制台，Tk 回调里的异常默认没人看得见，
# 表现就是「画面定格、怪不走」这种哑故障。写到这里，出问题直接读文件。
LOG_PATH = os.path.join(CONFIG_DIR, "crash.log")
STARTUP_DIR = os.path.join(
    _ROAMING, "Microsoft", "Windows", "Start Menu", "Programs", "Startup"
)
AUTOSTART_VBS = os.path.join(STARTUP_DIR, "DeskPet.vbs")



