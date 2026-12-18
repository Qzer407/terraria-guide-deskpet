# 原版 Terraria UI 素材

本目录只放右键菜单、弹出面板和说明弹窗实际使用的原版 UI 贴图（1x 原尺寸 PNG）。
九宫格/拼接/按原版配色着色由 `deskpet/ui/terraria_theme.py` 完成，不程序化重画 UI。

来源仓库：<https://github.com/sullerandras/terraria-hd-textures>（`source-pngs/` 目录为原版尺寸贴图）
下载前缀：`https://raw.githubusercontent.com/sullerandras/terraria-hd-textures/master/source-pngs/`

| 本地文件 | 原版路径 | 尺寸 | 用途 |
| --- | --- | --- | --- |
| `chat.png` | `Chat.png` | 32×26 | 状态/提示/关于弹窗左上角气泡图标 |
| `icon_next.png` | `UI/IconNext.png` | 16×16 | 右键菜单级联子菜单箭头 |
| `inner_panel_background.png` | `UI/InnerPanelBackground.png` | 24×27 | 自定义大小读数框 / 老板键按键框底色 |
| `settings_inputs_border.png` | `UI/Settings_Inputs_Border.png` | 66×32 | 自定义大小读数框 / 老板键按键框描边 |
| `settings_toggle.png` | `UI/Settings_Toggle.png` | 30×14（左帧 x=0、右帧 x=16，各 14×14） | 勾选框与单选框（菜单实机验收：已选=带中心点左帧，未选=实心白右帧；固定 `Color.White` 绘制，不随悬停变色） |
| `settings_panel.png` | `UI/Settings_Panel.png` | 8×30 | 原版设置行底条（九宫格 2px 边框：常态 `_color*180/255`，悬停完整 `_color`；文字 Silver→White） |
| `inventory_back.png` | `Inventory_Back.png` | 52×52 | 原版主背包第 2–5 行槽位底（`ItemSlot.Draw` context 0 / slot≥10） |
| `inventory_back9.png` | `Inventory_Back9.png` | 52×52 | 原版主背包首行（快捷栏行）槽位底（`ItemSlot.Draw` context 0 / slot<10） |
| `inventory_back7.png` | `Inventory_Back7.png` | 52×52 | 原版主背包垃圾桶槽底（context 6） |
| `trash.png` | `Trash.png` | 32×32 | 原版垃圾桶图标（`Color(100,100,100,100)` 绘制） |
| `chest_stack.png` | `UI/ChestStack_0.png` | 32×30 | 原版「快速堆叠到附近宝箱」按钮（常态帧） |
| `sort_inventory.png` | `UI/Sort_0.png` | 30×30 | 原版「整理背包」按钮（常态帧） |
| `bestiary_button.png` | `UI/Bestiary.png` | 64×30（2 帧，取第 0 帧去 2px 边框） | 原版怪物图鉴按钮 `(498, 278, 30, 30)` |
| `emotes_button.png` | `UI/Emotes.png` | 64×32（2 帧，取第 0 帧去 2px 边框） | 原版表情按钮 `(534, 278, 30, 30)` |
| `lock_1.png` | `Lock_1.png` | 50×22（2 帧，取第 0 帧，0.9 缩放） | 原版左侧快捷栏锁图标 `(0, 21)` |
| `block_replace_0.png` | `UI/BlockReplace_0.png` | 72×22（3 帧，取第 0 帧，0.9 缩放） | 原版左侧方块替换图标 `(0, 44)` |

主面板底、边框、分隔线复用仓库已有的 `assets/characters/player/creation_ui/` 原版贴图：
`panelbackground.png`、`panelborder.png`、`separator1.png`（与角色创建面板同源、同配色）。