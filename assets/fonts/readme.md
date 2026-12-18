# 原版 Terraria 字体

状态弹窗（原版主背包）使用，均放在本目录随程序打包；仅用于还原原版 `Item_Stack` / `Mouse_Text` 字体样式。

| 文件 | 原版对应 | 尺寸（XNA pt） | 用途 | 来源 |
| --- | --- | --- | --- | --- |
| `andy_bold.ttf` | `Fonts/Item_Stack.xnb`（英文 `Mouse_Text.xnb` 同字体 Andy Bold） | 14 / 17 | 堆叠数字、快捷栏编号、英文宽度测量；中文界面里的 ASCII 数字/字母回退 | <https://github.com/devsnstuff/terraria-font>（`ANDYB.TTF`，SHA-256 与 `Smaragdine29/terraria-font/Terraria.TTF` 一致） |
| `droid_sans_fallback.ttf` | 官方简体中文 `Mouse_Text` 中文字体（Droid Sans Fallback） | 16 | 标题「物品栏」、钱币/弹药表头、底部状态条与关闭按钮中文 | <https://github.com/aosp-mirror/platform_frameworks_base/blob/master/data/fonts/DroidSansFallbackFull.ttf>（AOSP 完整版） |

说明：

- `DroidSansFallbackFull.ttf` 只含 CJK 字形，不含 ASCII/数字；`terraria_inventory.py` 按字符分流渲染（中文走 Droid，ASCII 走 Andy Bold），避免缺字变成豆腐块。
- XNA `SpriteFont` 的 `Size` 单位是 pt，PIL 字号是像素，渲染时按 96/72 换算。