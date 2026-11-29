# Ember 汉化项目

## 游戏信息
- 原名：Ember
- 中文名：余烬（暂译）
- 开发商：N-Fusion Interactive
- 发行平台：Steam（Windows），2016-09-09 发售，App ID 339580，本机 Build ID 2430629
- 引擎：原生 Windows 程序，使用 OGRE 渲染库，具体版本待确认。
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
- 原 EXE 与校验清单存于 `LocalBackup/steam-utf8-wrap-original/`。若要恢复完整原版，先用 `scripts/install_local.py --restore --backup LocalBackup/steam-utf8-wrap-original` 恢复 EXE，再用同一入口配合 `LocalBackup/steam-build2430629-original` 恢复文本和贴图资源。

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

## 版本记录
- 2026-11-27 - 初始化汉化项目工作区（start-translate skill）
- 2026-11-27 - 安装包含常规文本、中文字体及 5 张中文贴图的 Steam 本机测试版。
- 2026-11-27 - 同步 1.046 主菜单 UTF-8 前缀测量修复，菜单实机复测待用户操作。

## 对外发布

首版拟用 `Ember_子非鱼汉化1.0.zip`，对应 Steam Windows 1.046（Build 2430629）。安装器用 Windows PowerShell 从玩家自己的 Steam 游戏文件重建 577 个目标文件，随后仍从 Steam 启动。发布候选的资源归档保留原版未改动的 ZIP 压缩成员，新增与更改内容以差分交付。覆盖安装和卸载会校验 SHA-256 并使用本地原件备份。

本地发布材料位于 `Dispatch/Preparation/`。已验证三个重建归档的成员列表、大小、CRC 与本机测试载荷一致，并在隔离副本完成安装、重复安装、卸载及再次安装。正式 ZIP 和 Release 待当前载荷完成发布检查。封面位于 `Dispatch/Artwork/title.png`，由 [Steam 官方图](https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/339580/header.jpg?t=1591259546)编辑制作。

[GitHub Releases](https://github.com/zfyu222/Ember-CN/releases/) · [百度网盘 Ember](https://pan.baidu.com/s/5Rlp8Oaiow3F9BVNZ1DW8fw)

### 开发入口

- 项目放在 [StaticHanHua](https://github.com/zfyu222/StaticHanHua) 的 `Projects/ember/` 下，`Game/` 指向自己的原版安装。使用 Python 3.12。共享框架提供资源映射辅助模块和贴图流程，源文 CSV 由 [提取脚本](scripts/extract.py)从本机生成。
- [正文译文](ember_text_translated.csv)通过[正文映射](ember_text.mapping.json)核对后，用[文本回填脚本](scripts/repack_text.py)生成载荷。
- [图片译文](ember_images_text_translated.csv)、[图片区域映射](ember_images_text.mapping.json)和[合入清单](ImageText/verified_manifest.json)记录贴图翻译及校验。图片分行用[排版脚本](scripts/draw_images.py)，生成贴图需共用静态验收流程。原图和派生成图需在本机准备，归档由[归档回填脚本](scripts/repack_images.py)写入，依赖 Pillow。
- [字体脚本](scripts/repack_fonts.py)依赖 fontTools 与 Noto Sans SC、Noto Serif SC 可变字体。将上游字体文件放在共用仓库的 `Tools/Fonts/NotoSC/`，使用 `NotoSansSC-variable.ttf`、`NotoSerifSC-variable.ttf` 文件名。 [Noto Sans SC](https://github.com/google/fonts/tree/main/ofl/notosanssc) [Noto Serif SC](https://github.com/google/fonts/tree/main/ofl/notoserifsc)
- [UTF-8 兼容修复](scripts/fix_utf8_wrap.py)读取原版 `Ember.exe`，依赖 pefile、GNU as 和 objcopy。将验收过的资源和修复 EXE 准备好后，可按[差分构建入口](scripts/prepare_release_delta.py)中的原件备份及测试载荷目录布局重建差分，再由[候选构建脚本](scripts/assemble_release_candidate.py)准备玩家文件树。
