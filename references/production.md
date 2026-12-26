# 清单与成片制作

约定 `S` 为安装目录（含本 Skill 的 SKILL.md），`P` 为本次事件的工作目录。将可公开图像放在 `P/evidence/` 下。原始网页、待查信息、账号列表、内部笔记、音乐和浏览器会话保持在发布目录外。每个事件独立建档，不要从上个专题复制事实。

## case.json 字段

在 `P/case.json` 写 UTF-8 JSON。下表是字段定义，不要把字段说明或模拟记录写入文件。日期用带时区的 ISO 8601，例如 `2026-05-01T19:20:00+08:00`。脚本转换成北京时间，核对同日跨时区和跨年记录。

| 字段 | 填写要求 |
|---|---|
| title、subtitle | 两行主副标题，建议各 4 至 12 个字，单项上限 36 字 |
| summary | 已核实的最新进展与待确认点，建议 50 至 100 字 |
| platforms | 由用户选择决定，填 `["x"]`、`["bilibili"]` 或 `["x","bilibili"]` |
| checkedAt | 最后一次实际核实资料的时刻，不能用构建或浏览时间代替 |
| shareUrl | 选填。仅填写为本次事件分配并确认的正式 HTTPS 专题链接。缺省时不绘制二维码 |
| timeline | 节点对象数组，至少一项，构建时按时间升序排序 |
| questions | 可选数组，每项含问题 `q`、回答 `a` 和可回到对应证据的节点 `id`。适合“何时回应”“删除还是受限”“承诺是否落实” |

### 每个 timeline 节点

- `id` 是稳定、唯一、最多 64 位的字母数字、横线或下划线。多次核查不随意更改。
- `at` 和 `timeKind`。原帖发布填 `published`，原页只写编辑时间时填 `edited`，可见性核查、存档前后比对等填 `checked`。多站进展聚合时用主要节点的时间，原图各填自己的 `postedAt`。
- `title` 为动效标题，建议 8 至 18 字。让作者、证据和动作对应，避免堆砌副词。用 `summary` 展开网页说明，用 `short` 写补充字幕（1 至 36 字）。可在短标题中用换行安排断句。长文本排版出错时改稿重跑。
- 可选布尔值 `feature`。首尾和标为 `true` 的节点优先入事件片。首个重点节点的首图也用于开场，网页首屏优先展示每个平台最近的重点节点。默认选取至多 9 个节点，保证两个所选平台均出现。超出容量时拆短片或精简重点，网页保留全部资料。
- `shots` 为原图对象数组。至少一张。事件片每节点用首图，优先搭配异站首图，否则可用同站第二张。勿把与标题无关的图片排前面。功能片按真实材料演示筛选、看大图和打开原文，单站不演示跨站。特别要求某张图在某支片出现时核对 frames.json，按需在项目副本调整 `motion.py` 的 `_choose` 和分镜，再重做两片。

### 每张 shots 截图

| 字段 | 填写要求 |
|---|---|
| platform | `x` 或 `bilibili`，不能超出选择范围 |
| url | 原帖永久 HTTPS 网址，X 使用含 /status/ 和帖号的链接。B 站使用 bilibili.com 上实际稿件、动态或公告，官方名单原图可用 hdslb.com。将跳转短链打开后用真实来源，不留临时签名和个人跟踪参数 |
| file | 相对路径 `evidence/` 加简短 ASCII 文件名，只用英文、数字、点、短横线或下划线。真实 JPG、PNG、WEBP，不要改后缀。最少 160×48、总像素至少 25000，优先正文宽 600 像素以上 |
| caption | 简短、可辨的截图说明，建议 6 至 16 字。平台标签由模板添加 |
| kind | `page` 为实际页面，`archive` 为已核验原始存档，`user` 为用户提供的截图 |
| capturedAt | 采集时间。存档填原始留存时间。用户供图缺少时间时使用实际收件时间，并在 caption 写明“收件时间，拍摄时间未知” |
| postedAt | 可选，每张原帖各自的发布时间。状态检查图不填。不能晚于截图采集时刻 |
| reviewed | 只有看过实图并完成账号、正文、时间和链接核对后才能填布尔值 `true`。没有这个字段、空图或重复原图都会阻止构建 |
| sha256 | 选填。初次构建自动生成，后续可把上一版 site/data.json 复制回工作区作清单。旧文件哈希不匹配须核实变更，不能直接取消检查 |

## 运行

使用 Python 3.9+、Pillow 10+。影片还需 FFmpeg、FFprobe、OpenCV 4.8+ 和支持中文的字体。可在项目独立虚拟环境安装 `python -m pip install "Pillow>=10" "opencv-python-headless>=4.8" qrcode`。FFmpeg、FFprobe 应在 PATH 中。字体找不到或出现方框时，将 `EVENT_REEL_FONT` 设为本机可用的中文字体绝对路径。直接用已存在的运行环境即可，无需更改全局配置。

PowerShell 示例在事件工作目录运行。例中选双站，单站替换为 `x` 或 `bilibili`。如安装在别处，调整 `$S`。所有命令都使用新的输出目录。

```powershell
$S = Join-Path $HOME '.codex/skills/event-reel'
$tool = Join-Path $S 'scripts/reel.py'
$mode = 'both'
python -X utf8 $tool check ./case.json --platform $mode
python -X utf8 $tool build ./case.json --platform $mode --preview --out ./review-01
python -X utf8 $tool build ./case.json --platform $mode --out ./release-01
python -X utf8 $tool verify ./case.json --platform $mode --out ./release-01
```

- 正式构建默认生成无声视频。需要音乐时先按用户选择制作或取得可用音轨，在构建命令加 `--story-music ./story.wav --guide-music ./guide.wav`，使用无旁白器乐。脚本只混入提供的轨道，自动淡出，短音轨用静音补足。
- `--preview` 输出 960×540 低清校样，不打分享包。用户只要网页，或需要先取得已授权的站点地址时用 `--web-only`，页面隐藏播放器。网页测试成功后仍要完成用户要求的两片。
- 正式输出 `site/index.html`、`site/story.mp4`、`site/guide.mp4`、`site/screenshots.zip`、`site/sources.json` 及可直接解压的 `share.zip`。网页资源完整放在 `site/`。校验和、抽帧表与镜头索引在上一级，不随站点发布。若平台限制体积，另做网页压缩版、保留高清母版，并对实际发布版本重新检查。
- 打开 `story-review.jpg` 与 `guide-review.jpg`，逐组对照 `*.frames.json` 与原图，检查小字、断行、遮挡、时间、当事人归属和平台对应。脚本能确认来源文件、分辨率、时长、两站覆盖及抽出的画面非纯色，无法靠哈希判断图文是否匹配。若证据异常，回到对应来源重新采集。两片都应完整可播放，片尾二维码要从压缩成片实际解码并核对 URL。
