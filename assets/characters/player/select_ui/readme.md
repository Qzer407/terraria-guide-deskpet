# select_ui 素材说明

「我的外观」角色选择面板（`deskpet/ui/character_select.py`）使用的 UI 素材，
全部取自《泰拉瑞亚》1.4.5.8 原版游戏资源，按原始像素尺寸保留，未做程序化重绘。

| 文件 | 尺寸 | 原版用途 |
| --- | --- | --- |
| `divider.png` | 8×4 | 角色行内名字下方的横向分隔条（`UI/Divider`） |
| `button_play.png` | 22×22 | 行内「开始游戏」按钮 |
| `button_favorite_active.png` | 22×22 | 行内「收藏」按钮（已收藏态） |
| `button_favorite_inactive.png` | 22×22 | 行内「收藏」按钮（未收藏态） |
| `button_rename.png` | 22×22 | 行内「重命名」按钮 |
| `button_delete.png` | 22×22 | 行内「删除」按钮 |
| `heart.png` | 22×22 | 角色信息栏的生命图标（`100生命`） |
| `mana.png` | 22×24 | 角色信息栏的魔力图标（`20魔力`） |

行底框、列表容器、标题条、按钮底色和滚动条等使用 `creation_ui/` 中同一套
原版素材（`playerbackground.png`、`scrollbar.png`、`scrollbarinner.png` 等）；
字符样式与配色参考反编译源 `UICharacterSelect.cs` / `UICharacterListItem.cs`。