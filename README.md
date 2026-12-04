# Ember 汉化项目

## 游戏信息
- 原名：Ember
- 中文名：余烬（暂译）
- 开发商：N-Fusion Interactive
- 发行平台：Steam（Windows），2016-09-09 发售，App ID 339580，本机 Build ID 2430629
- 引擎：原生 Windows 程序，使用 OGRE 1.9.0 渲染库。
- 原语言：英语（界面、音频、字幕）
- 发行商：505 Games

## 游戏简介

《Ember》是一款向经典角色扮演游戏致敬的奇幻 RPG。玩家带领小队探索世界，经历分支剧情，在可暂停的即时战斗中指挥队友，并制作装备和物品。故事围绕从天而降、给世界带来光明的魔法火种及争夺它们的战争展开。ESRB T 级，含血腥与暴力内容。[Steam 商店](https://store.steampowered.com/app/339580/Ember/)

## 汉化目标
- 范围：界面、剧情、任务、物品、书籍及游戏内贴图文字。
- 目标语言：简体中文
- 图片文字翻译：启用

## 图片文字流程
- 选择记录：`localization_project.json`；未决定时可先提取常规文本，不能默认启用图片步骤。
- 启用时：常规解包 → `game-image-extract` → `game-translate`（常规/图片数据集独立）→ `game-image-repack` → 引擎回填。

## 技术栈
| 环节 | 工具 | 版本 |
|------|------|------|
| 提取 | Python + 共用逐字段映射工具 | 见工程脚本 |
| 翻译 | StaticHanHua API 流程 | 已冻结术语 r2 |
| 回填 | Python、fontTools、OGRE 字体定义 | Steam Build 2430629 |

## 文本提取
- 文本位置：strings 下的六张字符串表，以及 world 下的书籍、角色、物品、任务、成就、地图显示名、快速旅行与加载提示，另含制作人员职务。
- 工具与命令见 `scripts/extract.py`。运行 `python scripts/extract.py` 建立 `ember_text.csv`、逐字段映射和上下文。
- 总计 8,562 条，含 6,749 条字符串表记录。字符串表以制表符、竖线与 CRLF 定界，个别对话包含裸 LF。交叉检查了各显示字段引用的字符串 ID。
- 不按原文字面合并不同资源字段。角色和物品的内部 Name 字段、SCRIPT 调试节点及制作人员实名留在原资源中。书页去除英文硬折行，保留 CRLF 段落边界。图片贴图另走 OCR 流程。

## 翻译
- 词典：全文术语提取覆盖 8,562 条。521 个候选进入四维语义审校，术语已冻结至 r2。最终术语表和变更报告见 TranslateFiles/glossary/r2/freeze_4a61be63/built/。
- 策略：程序 API 路线，沿用工作区接口优先级。150 条随机试译已通过整体校准。
- 常规文本 8,562 条已完成独立润色、独立审校及最终验收。正式译文见 ember_text_translated.csv，校验数据见 TranslateFiles/reports/final_validation.json。
- 特殊格式：尖括号和方括号内的可见选项与动作已汉化并保留括号。书页保留源页 CRLF 段落边界，校验占位符、换行与术语。跨页重复内容按原页核对并裁切，之后纳入独立审校。
- 图片的 14 条原文在独立的 TranslateFiles/image-text/ 工程完成翻译、润色与审校，正式译文见 ember_images_text_translated.csv。对照主译文统一了“余烬矿坑”等名称。
- 游戏中的 Pennroyal 按 pennyroyal 对应的物种译为“唇萼薄荷”。[中国植物志](https://www.iplant.cn/z/frps/40011) [英国皇家植物园](https://mpns.science.kew.org/mpns-portal/drugDetail?drugName=pennyroyal)

## 回填
- 文本载荷由 scripts/repack_text.py 生成，逐条检查源文、映射和字段。XML 回写仅修改确认为显示文本的节点。
- REA / Ghidra 12.1.4 定位到 Ember.exe 的字符串载入函数 0x4864a0。读入原始字节、按竖线分隔，以固定 8 KiB 缓冲区处理记录，去除分隔符前的制表符和外层引号。补丁按 UTF-8 生成字符串表。
- 字体载荷由 scripts/repack_fonts.py 生成，保留原字体资源名称，通过 OGRE code_points 声明本次实际用字。已用试译样本打包 1,113 个字形。字体定义参考 [OGRE 文档](https://ogrecave.github.io/ogre/api/1.11/_font-_definition-_scripts.html)。
- 试译样本曾在隔离目录完成 36 个载荷的安装和原样恢复。正式包包含 576 个文件，已安装到 Steam Build 2430629，逐个复算安装文件与原件备份的 SHA-256。安装清单位于 LocalBackup/steam-build2430629-original/manifest.json。
- 正式字体共有 3,201 个所需字形，检查了写入的每个字体文件。通过 Steam 启动后，OGRE 日志记录了加载图和主菜单背景，以及 4,096–8,192 像素宽的字体图集。游戏窗口保持响应；Windows 锁定期间未观察实际画面，菜单、对白、任务和场景显示由解锁后的实机测试验证。
- scripts/install_local.py 的 --restore 入口按清单校验和恢复此次改动。初版载荷仅安装资源文件。安装与恢复都不读取或修改存档。

### 主菜单崩溃修复

- 1.046（Steam Build 2430629）的「选项」和「新游戏」在布局时逐字节测量文本前缀。用异常堆栈和 REA/Ghidra 12.1.4 确认，在原版 `Ember.exe` 中，`0x48FB16` 的逐次前缀拷贝会把不完整的 UTF-8 交给 `0x48FF90` 的 `Ogre::UTFString` 构造函数。
- [构建脚本](scripts/fix_utf8_wrap.py)核对原版 EXE 哈希，仅在该宽度测量调用点改用[完整码点拷贝](scripts/utf8_width_prefix.s)。临时缓冲区最多写入 2,047 字节正文和结尾零字节，显示用的原文不被改写。构建依赖 Python `pefile` 和 GNU `as`、`objcopy`。
- 独立 x86 进程执行 4,572 个前缀边界用例全部通过，包含中文、4 字节码点、截断和不合法序列。隔离目录验证了安装和原样回退。本机 Steam 安装只更新了这个 EXE，并复核了哈希。
- 原 EXE 与校验清单存于 `LocalBackup/steam-utf8-wrap-original/`。

### 任务说明换行

- 「逃离深层古冢」的中文说明曾超出任务页右栏。REA/Ghidra 12.1.4 确认原版 `Ember.exe` 的 `0x48F9B0` 使用 ASCII 空格作为自动换行点，并识别已有的 LF。[文本回填脚本](scripts/repack_text.py) 对任务说明和完成说明按约 18 个全角字符的宽度插入 LF，尽量避开行首的闭合标点。
- 从 Steam Build 2430629 原资源重建 8,562 条记录。与上一版比较，只有 `strings/stringtable05.txt` 的 211 条记录和 `world/quests.xml` 的 12 个字段增加了换行。「逃离深层古冢」的说明排成 3 行。已同步本机并核对文件哈希，游戏内显示待复测。
- 任务排版修复的安装前备份位于 `LocalBackup/steam-quest-journal-before-wrap/`。

### 共用中文自动换行

- REA/Ghidra 确认任务日志、对话、物品详情各有启用自动换行的文本控件，均经 `0x48FD30` 进入 `0x48F9B0`。原版只把 ASCII 空格当作换行点，连续中文可以超出栏宽。已在 `0x48FACE` 接入[中文换行](scripts/cjk_wrap.c)，复用游戏的测宽函数和各控件的最大宽度。保留显式换行和原有的英文排版，中文在完整字符边界换行，并尽量避开不宜出现在行首和行尾的标点。
- 本轮只更新 `Ember.exe`。「逃离深层古冢」等任务已有的换行继续保留。单行控件和其他绘制路线需要各自的布局检查。
- 独立 x86 进程经游戏的调用位置测试 25,629 个用例，包括三档模拟栏宽下的全部含汉字正文、混排、显式段落和极窄宽度。4,572 个测宽前缀和 622 个 UTF-8 转换回归用例继续通过。已安装并校验本机 EXE，实机界面待复测。构建额外依赖支持 `-m32` 的 GCC、GNU objdump。安装前备份位于 `LocalBackup/steam-before-cjk-auto-wrap/`。

### 物品名称、拾取提示和鼠标版教程书

- 物品 XML 含直接填写的名称，也可通过字符串表 ID 取名。空白截图中的五个物品使用内嵌名称，「墓穴钥匙」使用字符串表 ID。REA/Ghidra 12.1.4 确认游戏的通用字符串处理函数 `0x48A360` 会把内嵌值走到旧转换函数 `0x48A2A0`，后者将每个 UTF-8 字节视为一个字符。「全部拿取 [G]」在 `0x482320` 拼好后也经此转换。
- [构建入口](scripts/fix_utf8_wrap.py)在原菜单测宽修复之上增加[UTF-8 转换](scripts/utf8_text_fallback.s)。严格验证后交给 OGRE 的 UTF-8 构造函数，同时保留 ASCII、旧编码和制表符行为。独立 x86 进程调用原版及修复后的函数与游戏自带的 OgreMain.dll，通过 622 个转换用例，包含截图物品的实际名称、全部拿取提示、鼠标版书籍、混合文本与无效序列。菜单测宽的 4,572 个回归用例仍通过。
- [书籍补充入口](scripts/mouse_books.py)覆盖 `world/books/mouse_input/` 的七本教程。标题、作者和两页已适合鼠标操作的正文复用原有译文。其余五页鼠标操作原文经独立 API 翻译、润色和审校，按[资源映射](ember_mouse_books_text.mapping.json)导出[正式译文](ember_mouse_books_text_translated.csv)。验收包含点击、悬停及拖动语义、段落、书页行数、字体。使用原版或备份作为 `--game`（鼠标书）与 `--base`（基础书）输入。
- 新 EXE 与七本书已装到本机。安装、重复安装与逐文件回退在隔离副本验证，游戏内视觉检查待复测。完整恢复原版时，按顺序通过 `scripts/install_local.py --restore --backup` 使用 `LocalBackup/` 下的 `steam-before-cjk-auto-wrap`、`steam-display-fixes-original`、`steam-quest-journal-before-wrap`、`steam-utf8-wrap-original`、`steam-build2430629-original`。

## 图片文字提取
- 导出 4,798 个纹理资源、4,706 张唯一图片，解码错误 0。保留 ZIP 成员、实际路径和像素哈希的映射。
- PP-OCRv6 medium CUDA 已全量扫描，生成 28,547 个候选区域；按拉丁文字和资源风险分配 800 张给本地 Qwen，另有 2 张直接视觉复核。
- 已视觉确认主菜单、加载图、启动图上的 EMBER 标题，以及启动图中的世界观正文。数字徽标和第三方 BINK VIDEO 标识保留原样。

- 8 批共 800 次本地 Qwen 请求，797 份提案通过结构接收。802 张候选完成对话侧视觉复核。导出 14 条原文、16 个位置，包括世界地图标题和光明之城墙面铭文。保留 7 张字迹无法可靠辨认的装饰贴图。
- DDS 图集适配已在原版光明之城 DXT1 素材验证，保留 12 个 mip 层，未更改原图中无关的压缩块。

## 图片合入
- 5 张贴图、13 个改动区域完成局部清字和同尺寸排版。主菜单、加载和启动图使用中文标题，启动图同时包含中文序言。地图题字及光明之城石碑也已汉化。PNG 与 TGA 回解像素与静态验收稿一致，石碑 DXT1 回解图保持纹理和完整文字。
- qa 记录和两轮对照预览保存在 LocalPatch/img-testing-clean-qa 和 LocalPatch/img-steam-final-qa。本机图像构建复用 Tools/image_text/staged_patch.py，中文换行在 scripts/draw_images.py 处理。图像谱系和原档成员见 ImageText/verified_manifest.json。
- media/ui.zip 替换 4 个成员，media/textures/chunks.zip 替换 1 个成员。其余 ZIP 成员的 CRC 与尺寸一致。图集沿用原始头部和 12 层 mipmap。

## 已知问题
- 7 张微缩道具贴图上无法从原画可靠转写的装饰字迹保留。个别徽记和石碑的局部清字可能在近距离放大时显出轻微补纹。
- 已发布的 v1.0 含有队友英文标识无法匹配中文显示名的问题。下述修复已同步到本机。

### 队友对白触发

- REA/Ghidra 确认 `Talk` 等脚本动作和任务完成对白经 `0x511E30` 查找队友。原版使用显示名和脚本里的角色名做不区分大小写的比较。汉化后，原英文标识无法命中在场的中文名队友。
- [队友查找修复](scripts/party_lookup.c)保留原有比较，并根据字符串表 03 的角色 ID 查找 Coren、Fia、Corra、Zannon 的当前显示名。场景条件、对白正文和存档兼容，无需替换旧存档中的英文标识。
- 在隔离 x86 进程调用原版和修复后的队友查找函数，回放 130 个队友覆盖动作和 10 个任务完成对白选择器，并检查队友缺席、英文名和显示名更换。中文换行、UTF-8 转换及测宽的既有回归检查仍通过。已同步本机，游戏场景待复测。
- 单独回退本轮时使用 `scripts/install_local.py --restore --backup LocalBackup/steam-before-party-dialog-lookup`。完整恢复原版时，先回退本轮，再按前文顺序恢复其他层。

### 离队后的对白与归位

- `StartDialog` 在队伍内找不到指定角色时，会在附近的角色中再找一次。原版 `0x537E21` 处的比较仍要求英文名和显示名完全相同。修复复用字符串表 03 的队友别名，并保留这条查找原有的大小写规则。
- `LeaveParty` 中允许离队角色归位的分支把角色加入待归位队列。玩家控制器在 `0x50D5F0`、`0x50D6DC`、`0x50D771` 按科伦、科拉和扎农的名字选择原有坐标。修复保留归位时机、坐标和原有清理逻辑，并让中文显示名命中同一分支。
- 隔离 x86 进程回放了附近角色匹配及三个归位分支，覆盖英文名、中文名、译名变化、大小写差异和拒绝错误角色。v1.1 的 140 处脚本选择器及既有 UTF-8、中文换行回归验证继续通过。修复已装到本机，具体场景待实机复测。
- 本轮安装前备份位于 `LocalBackup/steam-before-party-world-lookup/`。完整还原原版时先回退本轮，再按前文顺序恢复其他层。已公开的 v1.1 不含本轮修复。

### 书页正文排版

- 《守墓人日记》的中文行越过书脊和右侧纸边。REA/Ghidra 确认 `BookState` 的页面绘制函数 `0x455AB0` 按 BCK 中的换行渲染正文，`page_width` 用于定位居中的标题或页码。
- [文本回填脚本](scripts/repack_text.py)按书本版式和字体限制行宽和行数。双页书过长时沿用引擎的翻页机制并同步更新页数。单页便笺和固定教程仍使用原版布局，鼠标版教程也走同一套排版。
- 校验了 126 本书的 810 页，23 本书增加了页面。书页次序、非空白正文字符和除页数外的书本元数据与原汉化一致。隔离安装、重复安装、还原和 584 个增量目标重建通过。已同步 125 个更新文件至本机，游戏内显示待复测。
- 单独回退本轮使用 `scripts/install_local.py --restore --backup LocalBackup/steam-before-book-page-layout`。完整还原原版时先回退本轮，再按前文顺序恢复其他层。

### 书页字体贴图分配失败

- 03 号存档载入后打开《守墓人日记》，`scripting.log` 记录 `ReadBook`，`Ogre.log` 紧接着记录 `gunny-rewritten-32` 申请 8192×4096 贴图时收到 D3D9 内存分配错误。
- [字体脚本](scripts/repack_fonts.py)的 `--limit-book-atlas <world/books>` 从实际回填的书本提取专用字体字形，包括翻页标记所用 ASCII。17 本使用该字体的书共需 1,123 个字形，原定义声明了 3,201 个。验证了字形覆盖及字体 ZIP 完整性，ZIP 内只有该字体的字形范围发生改动。已通过隔离安装和回退并同步本机，实际开书待复测。
- 如需完整还原原版，先按 `scripts/install_local.py --restore --backup LocalBackup/steam-before-book-atlas-memory` 恢复字体层，再恢复书页排版和更早各层。

### 全套字体图集预生成

- Ember 的 OGRE 1.9 在使用字体时生成运行时贴图。主菜单的 `trajan-black-shadow-56` 基础贴图为 64 MiB，读档时的 `emberpro-36` 为 128 MiB。使用 [图集构建脚本](scripts/pack_font_atlases.py)和随游戏分发的 32 位 FreeType 光栅器，预生成九套 4096×4096 DXT5 图集，每张 16 MiB。
- 使用原字号、DPI、字形基线和前进宽度，保留全部 26,731 个字体与字符对应条目。OGRE 的 `image` 字体从 ZIP 直接加载图集。DXT5 会量化抗锯齿透明度，校验确认压缩未抹掉原本可见的字形。
- 本机 32 位隐藏 Direct3D 9 设备一次创建并上传九张实际贴图，归档字形覆盖、隔离安装、回退和 584 个增量目标重建通过。已同步 `media/fonts.zip`，游戏内整体视觉与长时间运行待验证。
- 重建时用 `scripts/pack_font_atlases.py --game Game --source LocalBackup/steam-before-font-atlas-prepacked/originals/media/fonts.zip --output <新归档路径>`。需要 Python、Pillow 和原版 OGRE DLL。单独回退时先使用 `scripts/install_local.py --restore --backup LocalBackup/steam-before-font-atlas-prepacked`。

## 版本记录
- 2026-11-27 - 初始化汉化项目工作区（start-translate skill）
- 2026-11-27 - 安装包含常规文本、中文字体及 5 张中文贴图的 Steam 本机测试版。
- 2026-11-27 - 同步 1.046 主菜单 UTF-8 前缀测量修复，菜单实机复测待用户操作。
- 2026-11-30 - 同步任务说明换行修复。
- 2026-11-30 - 同步背包名称、全部拿取提示及七本鼠标版教程书修复。
- 2026-11-30 - 同步共用中文自动换行。
- 2026-11-30 - 发布 v1.0。
- 2026-12-03 - 同步队友对白触发修复。
- 2026-12-03 - 发布 v1.1。
- 2026-12-03 - 同步离队后的对白和归位修复。
- 2026-12-03 - 发布 v1.2。
- 2026-12-04 - 同步书页换行与分页修复。
- 2026-12-04 - 同步书页字体贴图内存修复。
- 2026-12-04 - 同步全套预生成字体图集。
- 2026-12-04 - 发布 v1.3。

## 对外发布

首版 `Ember_子非鱼汉化1.0.zip` 适用于 Steam Windows 1.046（Build 2430629）。安装器用 Windows PowerShell 从玩家自己的 Steam 游戏文件重建 584 个目标文件，随后仍从 Steam 启动。资源归档保留原版未改动的 ZIP 压缩成员，变更内容以差分交付。覆盖安装和卸载时校验 SHA-256，并使用本地原件备份。

首版包括背包和拾取提示修复、七本鼠标版教程，以及任务日志、对话和物品详情使用的中文自动换行。封面位于 [Dispatch/Artwork/title.jpg](Dispatch/Artwork/title.jpg)，以 [Steam 官方图](https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/339580/header.jpg?t=1591259546)为素材。

已验证安装、旧候选版升级、重复安装、卸载、损坏载荷拒绝和匿名下载。公开工程版本为 `91d1279`，发布包 SHA-256 为 `23cc62c4ce849365d4d59cc5ba20d2f77910dc94d0b31228c2415520f725ba52`。

[GitHub v1.0 发布页](https://github.com/zfyu222/Ember-CN/releases/tag/v1.0) · [百度网盘 Ember](https://pan.baidu.com/s/5Rlp8Oaiow3F9BVNZ1DW8fw)

v1.1 使用同一 Steam 版本和安装入口，修复队友对白触发。已从公开的 v1.0 ZIP 回放覆盖升级，验证重复安装、全新安装、卸载及拒绝损坏载荷。公开工程版本为 `63c5a97`，发布包 SHA-256 为 `99817d3af87c7654534a1d2e7724373b9aab89e34c8dcc6e2a7ed238b63dc189`。[GitHub v1.1 发布页](https://github.com/zfyu222/Ember-CN/releases/tag/v1.1)

v1.2 使用同一 Steam 版本和安装入口，修复离队角色的对白触发与归位。已从公开的 v1.1 ZIP 验证覆盖升级，并验证全新安装、重复安装、卸载和损坏载荷拒绝。公开工程版本为 `b8d3288`，发布包 SHA-256 为 `f484cf30c53b9baa8c2c951bf5e7084c60ba11243337bee388de6746cf0a9dfb`。[GitHub v1.2 发布页](https://github.com/zfyu222/Ember-CN/releases/tag/v1.2)

v1.3 适用于 Steam Windows 1.046（Build 2430629），修复书页跨栏重叠，并将九套中文字体改成预生成图集。载荷共 584 个差分目标，覆盖 v1.2 升级、全新安装、重复安装、卸载、异常载荷拒绝和设置保留均已验证。公开工程版本为 `780d8cf`，发布包 SHA-256 为 `40c29e4bd4be364c3b61d3ae1de8f1c21b9c331e2da173c42976b5ffd3885d1a`。[GitHub v1.3 发布页](https://github.com/zfyu222/Ember-CN/releases/tag/v1.3)

### 开发入口

- 项目放在 [StaticHanHua](https://github.com/zfyu222/StaticHanHua) 的 `Projects/ember/` 下，`Game/` 指向自己的原版安装。使用 Python 3.12。共享框架提供资源映射辅助模块和贴图流程。[提取脚本](scripts/extract.py)从本机生成源文 CSV。已存在映射的检出目录可以先运行 `python scripts/extract.py --output LocalPatch/source/ember_text.csv`，核对生成映射后，把生成的源文 CSV 放在项目根目录。
- [正文译文](ember_text_translated.csv)通过[正文映射](ember_text.mapping.json)核对后，用[文本回填脚本](scripts/repack_text.py)生成载荷。
- [鼠标版教程译文](ember_mouse_books_text_translated.csv)对应[鼠标版教程映射](ember_mouse_books_text.mapping.json)。运行 `python scripts/mouse_books.py prepare` 提取鼠标版原文，然后用 `python scripts/mouse_books.py build --base Game --source TranslateFiles/mouse-books/ember_mouse_books_text.csv --output LocalPatch/mouse-books` 回填。
- [图片译文](ember_images_text_translated.csv)、[图片区域映射](ember_images_text.mapping.json)和[合入清单](ImageText/verified_manifest.json)记录贴图翻译及校验。图片分行用[排版脚本](scripts/draw_images.py)，生成贴图需共用静态验收流程。原图和派生成图需在本机准备，归档由[归档回填脚本](scripts/repack_images.py)写入，依赖 Pillow。
- [字体脚本](scripts/repack_fonts.py)依赖 fontTools 与 Noto Sans SC、Noto Serif SC 可变字体。将上游字体文件放在共用仓库的 `Tools/Fonts/NotoSC/`，使用 `NotoSansSC-variable.ttf`、`NotoSerifSC-variable.ttf` 文件名。 [Noto Sans SC](https://github.com/google/fonts/tree/main/ofl/notosanssc) [Noto Serif SC](https://github.com/google/fonts/tree/main/ofl/notoserifsc)
- 完成中文 TrueType 归档和书页用字筛选后，运行 `python scripts/pack_font_atlases.py --game Game --source <中文 TrueType fonts.zip> --output LocalPatch/font-atlas-prepacked/media/fonts.zip`。该步骤依赖 Pillow 和原版 OGRE DLL，不打包游戏 DLL。
- [原生兼容修复](scripts/fix_utf8_wrap.py)读取原版 `Ember.exe`，依赖 pefile、支持 `-m32` 的 GCC 和 GNU as、nm、objdump、objcopy。运行 `python scripts/fix_utf8_wrap.py Game/Ember.exe LocalPatch/party-world-lookup/Ember.exe` 构建。
- [差分构建入口](scripts/prepare_release_delta.py)使用本机核验过的原件备份和分阶段载荷，并可重建供对照的目标文件。[候选构建脚本](scripts/assemble_release_candidate.py)使用差分、[配置](Dispatch/Preparation/release-config.json)、字体许可和[安装器](scripts/player_delta_installer.ps1)准备玩家文件树。工程的完全重建还需本机生成汉化字体和图像载荷。
