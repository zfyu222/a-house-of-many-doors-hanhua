# A House of Many Doors（重门之室）汉化工程

> 玩家下载与安装说明请前往 **[GitHub Releases](https://github.com/zfyu222/a-house-of-many-doors-hanhua/releases/)**。本仓库面向二次开发者，公开简体中文正式译文、逐资源定位映射、冻结术语表、GM:S 1.4 字节码提取/注入/字库烘焙与回填脚本，不包含游戏本体及原始游戏资源。

## 公开工程索引与本地构建说明
- **正式译文与映射**：
  - 主文本：[a-house-of-many-doors_text.csv](a-house-of-many-doors_text.csv)、[a-house-of-many-doors_text_translated.csv](a-house-of-many-doors_text_translated.csv)、[a-house-of-many-doors_text.mapping.json](a-house-of-many-doors_text.mapping.json)、[a-house-of-many-doors_text.context.json](a-house-of-many-doors_text.context.json)
  - 图片文字：[a-house-of-many-doors_images_text.csv](a-house-of-many-doors_images_text.csv)、[a-house-of-many-doors_images_text_translated.csv](a-house-of-many-doors_images_text_translated.csv)、[a-house-of-many-doors_images_text.mapping.json](a-house-of-many-doors_images_text.mapping.json)
  - 字节码与贴图定位：[Analysis/data_win_patch_map.json](Analysis/data_win_patch_map.json)、[ImageText/provenance.json](ImageText/provenance.json)、[ImageText/policy.json](ImageText/policy.json)、[ImagePatch/cleanup_styles.json](ImagePatch/cleanup_styles.json)
- **术语与质量报告**：[glossary_reviewed.json](TranslateFiles/glossary/r2/freeze_4d588a0a/built/glossary_reviewed.json)、[workflow.json](TranslateFiles/config/workflow.json)、[TranslateDoc.md](TranslateFiles/TranslateDoc.md)、[final_validation.json](TranslateFiles/reports/final_validation.json)、[final_quality_review.json](TranslateFiles/reports/final_quality_review.json)、[mixed_language_audit.json](TranslateFiles/reports/mixed_language_audit.json)、[release_acceptance.json](TranslateFiles/reports/release_acceptance.json)
- **核心脚本入口**：
  - 提取：[scripts/extract_text.py](scripts/extract_text.py)、[scripts/gm_tools.py](scripts/gm_tools.py)、[scripts/export_images.py](scripts/export_images.py)
  - 构建与回填：[scripts/repack_data_win.py](scripts/repack_data_win.py)、[scripts/gm_builder.py](scripts/gm_builder.py)、[scripts/gm_font_baker.py](scripts/gm_font_baker.py)、[scripts/gm_gml_injector.py](scripts/gm_gml_injector.py)、[scripts/sync_local_game.py](scripts/sync_local_game.py)
- **发布配置与封面**：[Dispatch/installer_config.json](Dispatch/installer_config.json)、[Dispatch/release_links.json](Dispatch/release_links.json)、[Dispatch/Artwork/title.jpg](Dispatch/Artwork/title.jpg)、[Dispatch/Artwork/source.json](Dispatch/Artwork/source.json)
- **外部依赖与重建条件**：需正版 Steam *A House of Many Doors*（v2.3 / GM:S 1.4.1763，置于 `Game/` 或 `Backup_Original/`）、Python 3.11+（`Pillow`）、Noto Serif SC / Noto Sans SC 可变字体（`NotoSerifSC-variable.ttf`、`NotoSansSC-variable.ttf`）及 StaticHanHua 共用映射校验器 `workflow_resource_occurrences.py`；公开仓库不含原始游戏资源及衍生贴图 PNG，完整贴图回填需先以本地原版资源导出并生成 `ImagePatch/verified-final`。

## 游戏信息
- 原名：A House of Many Doors
- 中文名：重门之室（暂译/社区常见译名）
- 开发商：Pixel Trickery（主创与编剧：Harry Tuffs）
- 发行商：Pixel Trickery
- 发行平台：Steam（[Steam 商店页面](https://store.steampowered.com/app/437250/)，AppID: `437250`，2017-02-03 发售）
- 引擎：GameMaker: Studio 1.4（由本地 `Game/data.win` 探测：`GEN8` 版本 `1.0.0.1763`，字节码版本 `15`，VM 模式）
- 原语言 / 支持语言：英语（本地版本含 `changelog 2.3.txt`）

## 游戏简介
《重门之室》（A House of Many Doors）是一款 2D 探索向角色扮演游戏，灵感源自《无光之海》（Sunless Sea）、柴纳·米耶维（China Miéville）的奇诡文学、《异域镇魂曲》与伊塔洛·卡尔维诺的《看不见的城市》。玩家扮演一名探险家、诗人与间谍，驾驶一辆靠机械足行走的列车，深入名为“大屋”（The House）的寄生维度——它会从其他世界窃取城邦、人物与奇观。游戏包含超过 30 万字分支叙事文本、90 余处风格迥异的探索地点、性格各异的船员伙伴、回合制战斗，以及可创作数百万首拙劣诗歌的写诗系统（资料来源：[Steam 商店页面](https://store.steampowered.com/app/437250/)、[SteamDB](https://steamdb.info/app/437250/)）。

## 汉化目标
- 范围：全文本（剧情、对话、选项、诗歌生成、UI、日志、物品与系统文本）及图片文字
- 目标语言：简体中文
- 图片文字翻译：启用

## 图片文字流程
- 选择记录：`localization_project.json`；未决定时可先提取常规文本，不能默认启用图片步骤。
- 启用时：常规解包 → `game-image-extract` → `game-translate`（常规/图片数据集独立）→ `game-image-repack` → 引擎回填。

## 技术栈
| 环节 | 工具 | 版本 |
|------|------|------|
| 提取 | 自研 Python GM:S 1.4 BC15 字节码栈追踪提取器 (`scripts/extract_text.py`) | GM:S 1.4.1763 / BC15 |
| 翻译 | `game-translate`（`Tools/localization/translation_workflow.py` + `run_api_round.py`，API 后端 `antigravity` 优先） | custom v5 / 冻结词典 r2 |
| 回填 | 自研 Python GM:S 1.4 重建与字节码注入工具链 (`scripts/repack_data_win.py`、`gm_builder.py`、`gm_font_baker.py`、`gm_gml_injector.py`、`sync_local_game.py`) + Noto Serif/Sans SC | GM:S 1.4.1763 / BC15 |

## 文本提取
- 文本位置：`Game/data.win`（`CODE` 字节码中的 `Push.s` 字符串引用、`STRG` 字符串池）；图片资源位于 `Game/Images/` 及 `data.win` 的 `SPRT`/`BGND`/`TXTR`
- 工具/命令：`python Projects/a-house-of-many-doors/scripts/extract_text.py`
- 提取文本数量：78,463 条独立出现记录（41,826 条不重复原文，约 83.3 万英文词），保留完整 `.mapping.json` 与 `.context.json` 及 `Analysis/data_win_patch_map.json`
- 步骤：
  1. 解析 `data.win` 的 `STRG`、`VARI`、`FUNC`、`CODE`（共 3,078 个脚本/事件，214,116 处 `Push.s`，栈追踪未归类数为 0）。
  2. 区分玩家可见显示调用（`DialogueText`、`DialogueButtonPressedNew*`、`ChallengeText[0]`、`CrewSpeechText`、`draw_text*` 等）、显示变量（`oInventories_Create_0` 各类 `*Items` 表、`News1..14`、结局 `message*` 等）与内部逻辑/存档键（`DialogueScreen`、`RoomToLoad`、`ini_*`、`file_text_write_string`、`sprite_add` 等，全部跳过）。
  3. 自动合并拆分的对话标题对（`DialogueHeadingFirstLetter` + `DialogueHeadingRest` 共 6,672 处及 5 个同类包装脚本，回填时按中文首字重新拆分）。
  4. 对同时参与 `CMP` 比较/存档和屏幕显示的混合变量（船员名、地名、属性名、职位、伤势、居所、选项状态、诗歌核心词等），保持内存与存档中的英文原值不变，将其显示值独立提取为 `HYBRID/*` 走正式翻译后编译为运行时显示映射表。
- 注意事项：
  - GM:S 1.4 使用 `#` / `##` 作为文本换行符，翻译阶段需保护 `#` 与 `##`。
  - `ChallengeText` 与 `CrewLogbookInventory` 使用 `string_pos` 匹配船员名与职位来选择头像，`DialogueButtonPressedNew` 使用 `string_pos("combat", argument2)` 检测战斗标记，回填阶段需按冻结术语同步修补对应 `string_pos` 匹配词。
  - `AllAvailableMiscellaneousEventScreens` 中玻璃之城输入谜题依赖键盘输入 `Unmoving Star` / `star`（GM:S 1.4 `keyboard_string` 不支持中文输入法），保留英文关键词判定。

## 图片文字提取
- 导出来源：`Game/data.win`（664 个 `SPRT` 共 3,102 帧 + 19 个 `BGND`）与 `Game/Images/`（87 张 PNG），合计导出 3,208 张图片，像素去重后 2,697 张。
- 工具与管线：`Tools/image_text/run.ps1 pipeline`（GPU PP-OCRv6 medium → 本地 Qwen3-VL 8B → 当前对话 Agent 逐批看图裁决，策略 `ImageText/policy.json`，`script=latin`）。
- 复核统计：2,327 张 OCR 排除，370 张进入本地 Qwen 复核（初判 74 张有字、1 张不确定、295 张无字），全部 360 张 Agent 复核包图片均已由对话 Agent 实图审阅并导入裁决。
- 导出结果：`a-house-of-many-doors_images_text.csv` 与 `.mapping.json` 共确认 **50** 条独立图片文字（覆盖 **103** 处显示位置，含主标题 `A HOUSE OF MANY DOORS`、HUD `HEARTLIGHT`/`HULL`/`SANITY`/`FUEL`/`NOTES`/`LAST VISITED`、战斗按钮 `BOARD`/`RETURN`/`FLEE`/`CANNOT BOARD`/`CANNOT FLEE`/`AUTOFIRE`/`ACTIONS`/`MISS`/`HA`、下层船员栏、布告栏 `sHelpWanted`、霓虹招牌 `buzzardsOmen.png` 等）；未决项 **1** 处（`sprt/594_sGrave_f000.png` 墓碑 `R I P` 下方三行极度模糊小字不可辨认，使用 `--allow-partial` 保留可读部分导出）。
- 翻译交接：已通过 `image_workflow.py prepare-translation` 建立隔离子工程 `TranslateFiles/image-text/`。

## 图片文字翻译与合入
- 图片正式翻译：在 `TranslateFiles/image-text/` 隔离子工程中完成 `extract` → `glossary_review` → `freeze-glossary (r2)` → `pilot_translate` → `translate` → `draft_check` → `polish` → `review` → `standard-round-finish` → `export` 全套流程，校验通过（`mixed_language_audit: 0`），经 `collect-translation` 收回 `a-house-of-many-doors_images_text_translated.csv`（50 条，校验报告 `TranslateFiles/image-text/TranslateFiles/reports/final_validation.json`）。
- 合入方式：`texture`（两阶段 `Tools/image_text/staged_patch.py`：`cleanup` 清字前置质检 → `draw` 绘字成图质检 → `collect_verified_patch.py` 收集至 `ImagePatch/verified-final`，状态 `ready_for_engine_adapter`，`installed=false`）。
- 字体与哈希：
  - 主字体：`NotoSerifSC-variable.ttf`（SHA-256 `050080d9255a86808f2945bffac582b31ef32bc36411ce29563b4961670c66f9`）
  - 手绘海报与霓虹灯招牌字体：`NotoSansSC-variable.ttf`
- 视觉验收边界：已由对话 Agent 在 `qa-clean-v4` 与 `qa-final-v4` 共享预算账本下对全部 75 张独立贴图（27 个资源族，覆盖 103 处文字区域，含 30 帧 `sHeartlightAnimated`、5 帧 `sMemoirs`、全部 HUD 丝带按钮、`sGauge`/`sEnemyGauge`、`sLowerCrewBackground`、`sHelpWanted`、`buzzardsOmen.png` 等）完成两阶段实图与联系表视觉复核，确认无英文重影、透明渐变与原画完整、中文排版协调；实机显示效果待主文本回填后在 Steam 中实测。
- 引擎适配就绪：`scripts/repack_data_win.py` 的 `apply_image_patches()` 已验证可将 `ImagePatch/verified-final` 精确回写至 `data.win` 的 20 张 `TXTR` 贴图集及 2 张外部 PNG（`Images/buzzardsOmen.png`、`Images/Placeholder.png`）。

## 翻译
- 词典：冻结术语表 `TranslateFiles/glossary/r2/freeze_4d588a0a/built/glossary_reviewed.json`（SHA-256 `a342f8cc862cb3521aff0a5c4a1700288065fbd615200c481e3e7a3aa54a237a`，共 2,118 条：角色 560 条、专名与机制术语 1,516 条、禁翻项 42 条）。
- 策略：
  - 使用 `game-translate` 文件驱动流水线（`backend=api`、`escalation_backend=api`，沿用 `Tools/localization/api.local.jsonc` 默认优先级），依次完成全量术语提取（133 批）、术语语义审校（318 批并消解 29 处跨批冲突与 3 处大小写新增冲突）、术语冻结、150 条随机样本试译校准、全量正文翻译（1,135 批）、草稿程序校验（0 失败）、全量独立润色（2,217 批）、全量独立审校（3,832 批 + 修复批，0 失败）及标准级终审抽查裁决（27 项实证核对，修复 12 项实际问题后重审归零批准）。
  - 占位符与格式规则：严格保护 GM:S 1.4 换行符 `#` / `##` 及拼接片段首尾空格；针对 GM:S 1.4 无 `[...]`/`<...>` 标记语法的特点，配置 `placeholder_family_overrides: {"square_bracket": null, "angle_tag": null}` 使方括号机制提示与尖括号手势说明正常汉化；对单条 19,063 字符 Kickstarter 致谢墙（`R0046000_4e0b2f0cef`）按授权将 `review_output_tokens` 调整为 `40960`。
- 校验与导出结果：
  - 正式译文：`a-house-of-many-doors_text_translated.csv`（78,463 条逻辑记录，1:1 对齐原文；源文 SHA-256 `75a2e6e33ee5e837f953c026a835263fceed3910bdc089f1cc5a0da5c959b53e`，译文 SHA-256 `8b4ec83ff4c46647ed1bebc8fd6f45ce9be4bcabc40d1d33d90a2fc5e8d58c96`）。
  - 校验报告：`TranslateFiles/reports/final_validation.json`（`status: passed`，`semantic_review: full`，`polish: true`，`quality_review: 4ee3bad2352a8cd3b68fb65d2110f03933ae97b3dc1ec3b625ba10125149ea31`，`in_game_check: pending_repack`）。
  - 混合语言审计：`TranslateFiles/reports/mixed_language_audit.json`（48 条候选，主要为英文人名/致谢、玻璃之城 `U-` 解谜线索与 `T,` 标题拆字结构）。

## 回填
- 工具/命令：
  - 构建：`Tools/AINiee/venv/Scripts/python.exe Projects/a-house-of-many-doors/scripts/repack_data_win.py --image-patch Projects/a-house-of-many-doors/ImagePatch/verified-final`
  - 本机同步与回滚：`Tools/AINiee/venv/Scripts/python.exe Projects/a-house-of-many-doors/scripts/sync_local_game.py`（`--restore` 可一键还原 `Backup_Original/`）
- 策略与改动内容：
  1. 通过 `Tools/localization/workflow_resource_occurrences.project_resolutions` 按逐资源定位符 100% 校验并解析 78,463 处文本映射（覆盖 100% `Analysis/data_win_patch_map.json` 定位符）。
  2. 直接替换 `CODE` 字节码中的 `Push.s` 字符串索引（含首字放大标题自动按中文首字拆分），并修补 `ChallengeText`（77 处）、`CrewLogbookInventory`（77 处）与 `DialogueButtonPressedNew`（1 处）合计 155 处 `string_pos()` 头像与战斗图标匹配词，零英文残留。
  3. 保持 `HYBRID` 混合变量在内存与存档中的英文原值不变，注入 11 个 BC15 GML 脚本（`scr_cn_boot`/`scr_cn_init`/`scr_cn_tr`/`scr_cn_wrap` 及 7 个绘制/测宽测高钩子），在 `gml_Script_TGMS_Ext_Init` 初始化 1,681 条精确映射与 166 条长词优先子串替换表，并实现中文逐字自动换行与 `#`/`##` 保留。
  4. 使用 `NotoSerifSC-variable.ttf` / `NotoSansSC-variable.ttf` 将全部 48 套 GM:S 1.4 位图字体以原生 `1:1`（`sx=sy=1.0`，避免 `string_width()` 测宽偏差与双线性发虚）合并烘焙为 11 张共享主图集（合计 104 MB RGBA / 10.85 MB PNG），正文与斜体默认字号提升至原生 `13pt`（17px，字重 550）并适配 `LineBreak=25`，对全部 4,091 个中文译文字符零缺字。
  5. 将 `ImagePatch/verified-final` 全部 75 张已视觉验收中文贴图合入 `data.win` 的 20 张 `TXTR` 贴图集（148 处精灵/背景区域）及 2 张外部 PNG（`Images/buzzardsOmen.png`、`Images/Placeholder.png`），同步设置窗口标题为 `重门之室 - A House of Many Doors`。
- 本机部署与文件校验：
  - 原件备份：`Backup_Original/`（`BACKUP_SHA256.json` 记录原版 `data.win` `dbc01dcf416e6002...`、`buzzardsOmen.png`、`Placeholder.png`，不覆盖用户存档 `SaveFile*.homd`、`HOMD.homd`、`Game Data.ini`、`options.ini`）。
  - 本机目标目录：`D:\Program Files (x86)\Steam\steamapps\common\A House of Many Doors`（部署记录 `Build/LOCAL_SYNC_REPORT.json`）：
    - `data.win`：`228,724,924` 字节，SHA-256 `e1d19bfab8fd20ccf177739632ee1a8f7d4bd306420e156c34b95ee44133ba44`
    - `Images/buzzardsOmen.png`：`3,285,133` 字节，SHA-256 `884f9209350f4bab7c3706e5325904e965ba1b439ebcab5360f30f04f2eaac35`
    - `Images/Placeholder.png`：`30,370` 字节，SHA-256 `f7a4511e2187b1c607d490118aacf73484e77b8af9195e2de5277c69e82eb164`
- 离线校验结果（全部通过）：
  - `FORM` 区块头与 24 个数据块结构合法；全部 3,089 个 `CODE` 脚本（2,035,643 条指令）反汇编 0 错误。
  - 48 套字体对全部 4,091 个译文字符 0 缺字，全部 29 张字库图集 PNG 可正常解码且尺寸 ≤2048×2048。
  - 全部 148 处已合入 `TXTR` 精灵/背景回读后与 `ImagePatch/verified-final/` 逐像素完全一致；2 张外部 PNG 尺寸与原件一致。
  - 本机 Steam 目录 3 个部署文件 SHA-256 与 `Build/` 逐字节一致。
- 实机测试状态：**待用户 Steam 实机验证**（`in_game_check: pending_repack`，待玩家启动测试反馈后记录 `record-game-check`）。

## 对外发布
- 公开仓库：`https://github.com/zfyu222/a-house-of-many-doors-hanhua`
- 发布地址：`https://github.com/zfyu222/a-house-of-many-doors-hanhua/releases/`（`v1.0`：`https://github.com/zfyu222/a-house-of-many-doors-hanhua/releases/tag/v1.0`）
- 网盘镜像：`a-house-of-many-doors` — `https://pan.baidu.com/s/5mKgjJo0plW2De_mCL8NaqA`
- 反馈入口：`https://github.com/zfyu222/a-house-of-many-doors-hanhua/issues`（GitHub Issues）
- 补丁名称：`重门之室_子非鱼汉化1.0.zip`（`182,733,012` 字节，SHA-256 `cf6233c30f5623d282ab4bf2b5f1c5f0b3ab3deb1ef5e0015694a0cdf003b0de`；标题：`[子非鱼Ai汉化]《重门之室》/《A House of Many Doors》`，`launch_mode: original_exe`）
- 汉化封面：[Dispatch/Artwork/title.jpg](Dispatch/Artwork/title.jpg)（新建，1344×756 / 430.5 KiB，来源见 [Dispatch/Artwork/source.json](Dispatch/Artwork/source.json)，基于 Steam 官方主视觉 `https://store.steampowered.com/app/437250/` 绘制并通过逐字视觉复核；仅用于发布页展示，不进入安装载荷）
- 适用版本：Steam 2.3（GM:S 1.4.1763），Windows (Steam)
- 补丁载荷（脚本安装模式，`汉化文件/` + 根目录 `安装汉化.cmd` / `卸载汉化.cmd`）：
  - `data.win`（SHA-256 `e1d19bfab8fd20ccf177739632ee1a8f7d4bd306420e156c34b95ee44133ba44`）
  - `Images/buzzardsOmen.png`（SHA-256 `884f9209350f4bab7c3706e5325904e965ba1b439ebcab5360f30f04f2eaac35`）
  - `Images/Placeholder.png`（SHA-256 `f7a4511e2187b1c607d490118aacf73484e77b8af9195e2de5277c69e82eb164`）
- 发布前验证：
  - 质量门禁：已按用户明确发布指令通过 `record_release_acceptance` + `release-check`（机器授权记录见 [release_acceptance.json](TranslateFiles/reports/release_acceptance.json)）。
  - 打包与安装验证：ZIP CRC、清单与 `SHA256SUMS.txt` 全量核对，隔离副本（含空格与中文路径）安装/重复安装/篡改拦截/卸载还原原版哈希全通过。

## 已知问题
- 实机测试尚未执行：当前仅完成离线结构、字节码、字库覆盖、贴图回读与本机 SHA-256 部署校验，待用户在 Steam 启动游戏实测对话排版、字号切换、船员日志头像、战斗界面及存档兼容性。
- 玻璃之城键盘解谜输入：GM:S 1.4 `keyboard_string` 仅支持英文 ASCII 输入，谜题判定保留原英文关键词 `Unmoving Star` / `star`；信件线索已修订为保留中文与英文双线索 `我们的新目的地是不——（U-）`。
- `Heartlight` 译名细微差异：主文本冻结术语采用「心灯」，独立图片翻译子工程中的 HUD 贴图 `sHeartlightGUI` / `sHeartlightAnimated` 采用「心光」，如有需要可在实测后按需统一。
- 墓碑贴图模糊小字：`sprt/594_sGrave_f000.png` 仅保留清晰可读的 `R I P` 处理，下方三行极度模糊小字因原图不可辨认未强行臆测改写。
- 原版游戏代码固有缺陷：`R0033205` 原文字符串字面误包含了 `oPlayer.PlayerName` 标识符（原版编剧漏闭引号），按原样保留以免破坏原文对应关系。

## 版本记录
- 2026-12-27 - 正式对外发布 `v1.0`（`重门之室_子非鱼汉化1.0.zip`），公开开发仓库 `zfyu222/a-house-of-many-doors-hanhua` 并完成 GitHub Release 发布与匿名下载校验
- 2026-12-27 - 优化右侧对话字体清晰度与字号、修复首字放大标题重合及底部日期栏漏翻：48 套字体改为 11 张原生 `1:1`（`sx=sy=1.0`，合计 104 MB RGBA）共享主图集，消除双线性模糊与 GM:S 1.4 `string_width()` 忽略 `sx` 导致的 6,712 处首字标题重合，默认正文/斜体提升至原生 `13pt`（字重 550）；运行时子串表补充全部 15 个大区名、12 个历法月份与选项模式词，重打包并同步至本机 Steam 目录
- 2026-12-27 - 修复进入首场景卡顿及 `Out of Memory!`：补齐 `scr_cn_tr` / `scr_cn_wrap` 中 4 处 `ds_exists`/`ds_map_exists` 返回值转布尔指令 `Conv.v.b`（`0x07450000`），解决每帧重复执行 `scr_cn_init()` 泄漏 DS 结构与缓存失效问题；在 `gm_gml_injector.py` 内置严格带类型（`i`/`s`/`v`/`b`）BC15 静态栈校验器，重建并同步至本机 Steam 目录
- 2026-12-27 - 修复点击「开始」触发 `Fatal Memory Error: Out of Memory!`：将 48 套位图字体由 29 张独立图集（272 MB RGBA / 27.58 MB PNG）合并为 5 张共享主图集（36 MB RGBA / 4.84 MB PNG，通过 `FONT` 原生 `sx`/`sy` 缩放），释放 ~470 MB 32 位虚拟地址空间，重打包（`data.win` 222.6 MB）并同步至本机 Steam 目录
- 2026-12-27 - 修复点击「开始新游戏」触发 `0xc0000005`（`Code_Variable.cpp` / `MemoryManager`）崩溃：修正 `gm_gml_injector.py` 中 `VARI` 区块头全局/实例变量计数写反（`vc1=334, vc2=9415`）、补齐注入脚本 `arguments` 槽位 `0` 与 `CODE` 头规范、将子串映射改为标量 `ds_list` 并增加 `ds_exists` 守卫与回归断言，重打包并重新同步本机 Steam 目录
- 2026-12-26 - 完成全量 78,463 条主文本正式导出、GM:S 1.4 全量资源重建（48 套中文字体 + GML 钩子 + 75 张中文贴图）、离线深度校验及本机 Steam 同步部署（待 Steam 实机测试）
- 2026-12-24 - 初始化汉化项目工作区（start-translate skill）
