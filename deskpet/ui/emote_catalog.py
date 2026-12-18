# -*- coding: utf-8 -*-
"""原版表情目录（素材取自 Terraria Wiki 151 个原版表情，1.4.5.8 UIEmotesMenu 分组）。

分组顺序/组名与 UIEmotesMenu.InitializePage 一致；菜单与头顶气泡的两帧动画现在
统一读取原版 `Images/Extra_48.png` 图集（8 列 × 39 行，34×28 单元格），
悬停名称直接取原版 1.4.5.8 简体中文 `EmojiName`（151 条），与原版按钮一致。
"""
from __future__ import annotations

from deskpet.ui.emote_zh import EMOTE_ZH

EMOTE_ATLAS_FILENAME = "extra_48.png"
EMOTE_BORDER_FILENAME = "emote_bubble_border.png"
EMOTE_ATLAS_COLS = 8
EMOTE_ATLAS_ROWS = 39
EMOTE_CELL_W = 34
EMOTE_CELL_H = 28


GROUPS = [
    ("General", "通用", [
        (0, 'Emotion Love'),
        (1, 'Emotion Anger'),
        (2, 'Emotion Cry'),
        (3, 'Emotion Alert'),
        (15, 'Emote Laugh'),
        (136, 'Emote Happiness'),
        (94, 'Emote Eating'),
        (16, 'Emote Fear'),
        (135, 'Emote Anger'),
        (134, 'Emote Sadness'),
        (137, 'Emote Wink'),
        (138, 'Emote Scowl'),
        (139, 'Emote Silly'),
        (17, 'Emote Note'),
        (87, 'Emote Confused'),
        (88, 'Emote Kiss'),
        (89, 'Emote Sleep'),
        (91, 'Emote Run'),
        (92, 'Emote Kick'),
        (93, 'Emote Fight'),
        (8, 'Debuff Poison'),
        (9, 'Debuff Burn'),
        (10, 'Debuff Silence'),
        (11, 'Debuff Curse'),
        (14, 'Misc Tree'),
        (100, 'Misc Fire'),
        (146, 'Peckish'),
        (147, 'Hunger'),
        (148, 'Starving'),
    ]),
    ("RPS", "石头、剪刀、布！", [
        (36, 'RPS Scissors'),
        (37, 'RPS Rock'),
        (38, 'RPS Paper'),
        (33, 'RPS Win Scissors'),
        (34, 'RPS Win Rock'),
        (35, 'RPS Win Paper'),
    ]),
    ("Items", "物品", [
        (7, 'Item Ring'),
        (73, 'Item Life Potion'),
        (74, 'Item Mana Potion'),
        (75, 'Item Soup'),
        (76, 'Item Cooked Fish'),
        (131, 'Item Beer'),
        (77, 'Item Ale'),
        (78, 'Item Sword'),
        (79, 'Item Fishing Rod'),
        (80, 'Item Bug Net'),
        (81, 'Item Dynamite'),
        (82, 'Item Minishark'),
        (83, 'Item Cog'),
        (84, 'Item Tombstone'),
        (85, 'Item Goldpile'),
        (86, 'Item Diamond Ring'),
        (90, 'Item Pickaxe'),
        (132, 'Item Defender Medal'),
        (126, 'Party Present'),
        (127, 'Party Balloons'),
        (128, 'Party Cake'),
        (129, 'Party Hats'),
        (149, 'Lucy the Axe'),
    ]),
    ("BiomesAndEvents", "自然与天气", [
        (22, 'Biome Space'),
        (23, 'Biome Forest'),
        (24, 'Biome Jungle'),
        (25, 'Biome Crimson'),
        (26, 'Biome Corruption'),
        (27, 'Biome Hallow'),
        (28, 'Biome Desert'),
        (29, 'Biome Beach'),
        (30, 'Biome Underground'),
        (31, 'Biome Underworld'),
        (32, 'Biome Snow'),
        (18, 'Event Blood Moon'),
        (19, 'Event Solar Eclipse'),
        (20, 'Event Pumpkin Moon'),
        (21, 'Event Frost Moon'),
        (99, 'Event Meteor'),
        (4, 'Weather Rain'),
        (5, 'Weather Lightning'),
        (6, 'Weather Rainbow'),
        (95, 'Weather Sunny'),
        (96, 'Weather Cloudy'),
        (97, 'Weather Storming'),
        (98, 'Weather Blizzard'),
    ]),
    ("TownNPCs", "城镇", [
        (101, 'Town Merchant'),
        (102, 'Town Nurse'),
        (103, 'Town Arms Dealer'),
        (104, 'Town Dryad'),
        (105, 'Town Guide'),
        (106, 'Town Oldman'),
        (107, 'Town Demolitionist'),
        (108, 'Town Clothier'),
        (109, 'Town Goblin Tinkerer'),
        (110, 'Town Wizard'),
        (111, 'Town Mechanic'),
        (112, 'Town Santa'),
        (113, 'Town Truffle'),
        (114, 'Town Steampunker'),
        (115, 'Town Dye Trader'),
        (116, 'Town Party Girl'),
        (117, 'Town Cyborg'),
        (118, 'Town Painter'),
        (119, 'Town Witch Doctor'),
        (120, 'Town Pirate'),
        (121, 'Town Stylist'),
        (122, 'Town Traveling Merchant'),
        (123, 'Town Angler'),
        (124, 'Town Skeleton Merchant'),
        (125, 'Town Tax Collector'),
        (130, 'Town Tavernkeep'),
        (140, 'Town Golfer'),
        (141, 'Town Zoologist'),
        (142, 'Town Zoologist Fox'),
        (145, 'Town Princess'),
    ]),
    ("Critters", "小动物与怪物", [
        (12, 'Critter Bee'),
        (13, 'Critter Slime'),
        (61, 'Critter Zombie'),
        (62, 'Critter Bunny'),
        (63, 'Critter Butterfly'),
        (67, 'Critter Spider'),
        (68, 'Critter Bird'),
        (69, 'Critter Mouse'),
        (70, 'Critter Goldfish'),
        (72, 'Critter Skeleton'),
        (64, 'Critter Goblin'),
        (66, 'Critter Snowman'),
        (65, 'Critter Pirate'),
        (71, 'Critter Martian'),
    ]),
    ("Bosses", "危险", [
        (39, 'Boss Eye of Cthulhu'),
        (40, 'Boss Eater of Worlds'),
        (41, 'Boss Brain of Cthulhu'),
        (51, 'Boss King Slime'),
        (150, 'Boss Deerclops'),
        (42, 'Boss Queen Bee'),
        (43, 'Boss Skeletron'),
        (44, 'Boss Wall of Flesh'),
        (144, 'Boss Queen Slime'),
        (45, 'Boss The Destroyer'),
        (46, 'Boss Skeletron Prime'),
        (47, 'Boss The Twins'),
        (48, 'Boss Plantera'),
        (49, 'Boss Golem'),
        (50, 'Boss Duke Fishron'),
        (143, 'Boss Empress of Light'),
        (52, 'Boss Lunatic Cultist'),
        (53, 'Boss Moon Lord'),
        (54, 'Boss Mourning Wood'),
        (55, 'Boss Pumpking'),
        (56, 'Boss Everscream'),
        (57, 'Boss Ice Queen'),
        (58, 'Boss Santa-NK1'),
        (59, 'Boss Flying Dutchman'),
        (60, 'Boss Martian Saucer'),
        (133, 'Event Old Ones Army'),
    ]),
]

EMOTE_BY_ID = {eid: (category, name) for category, _title, items in GROUPS for eid, name in items}
EMOTE_COUNT = len(EMOTE_BY_ID)

def icon_filename(eid: int) -> str:
    return "icon_%03d.png" % int(eid)

def gif_filename(eid: int) -> str:
    return "%03d.gif" % int(eid)

def emote_label(eid: int) -> str:
    """悬停名称：原版 `/EmojiName` 简体中文（1.4.5.8 官方本地化）。"""
    eid = int(eid)
    if eid in EMOTE_ZH:
        return EMOTE_ZH[eid]
    _cat, name = EMOTE_BY_ID.get(eid, ("", str(eid)))
    for prefix in ("Emotion ", "Emote ", "Debuff ", "Biome ", "Event ", "Item ", "Misc ", "Town ", "Critter ", "Boss ", "Weather ", "RPS "):
        if name.startswith(prefix):
            return name[len(prefix):]
    return name
