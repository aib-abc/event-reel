# 逐帧 Event Reel

把 X、B 站的原帖截图整理成一条可核对的事件时间线，同时生成 **40 秒事件梳理**和 **28 秒功能演示**。读者可以放大截图、切换来源、打开原帖，也可以下载整份资料离线查看。

项目作者 **[aib-abc](https://github.com/aib-abc)**　·　[中文制作指南](references/production.md)　·　[版本记录](https://github.com/aib-abc/event-reel/releases)　·　[MIT 许可](LICENSE)

| 需要做什么 | 下载或入口 |
|---|---|
| 在 Codex 中从选题、核实原帖开始制作 | [下载 Skill 安装包](https://github.com/aib-abc/event-reel/releases/download/v1.0.0/event-reel-skill.zip) |
| 已准备好截图和资料清单，在电脑上渲染 | [下载 Python 命令行程序](https://github.com/aib-abc/event-reel/releases/download/v1.0.0/event-reel.pyz) |
| 检查下载文件是否完整 | [SHA-256 校验值](https://github.com/aib-abc/event-reel/releases/download/v1.0.0/SHA256SUMS.txt) |

## 效果截图

<table>
  <tr><th>网页入口</th><th>功能演示中的动态字幕</th></tr>
  <tr>
    <td width="61%"><img src="docs/screenshots/overview.jpg" alt="逐帧浅色专题页，事件梳理与功能演示两个播放入口"></td>
    <td width="39%"><img src="docs/screenshots/motion.jpg" alt="功能演示片中按来源筛选的字幕和光标动画"></td>
  </tr>
</table>

![时间线的排序、平台筛选、截图下载和来源检查面板](docs/screenshots/timeline.jpg)

以上图片截自本地实际运行的专题和演示片。测试用例有 9 个节点、20 张截图。公开配图仅截取本项目自行制作的界面与字幕区域，不包含当事人原帖、头像或作品画面。安装包中不附带该事件的数据。

## 功能

- **按平台选材**。只跟踪 X、只跟踪 B 站，或将同一进展在两站的发文并排核对。单站页面和功能片仅展示相应平台的操作。
- **区分时间与事实**。发帖时间、编辑时间和核对时间分别记录。例如首次看到“无法访问”的时间，不能直接推成稿件删除时间。
- **检查原图**。构建前核查平台域名、必填项、图片能否读取、重复文件、疑似纯色图及复核标记。缺少合格截图会停止构建。程序无法判断照片真伪或原帖主张是否成立。
- **一份清单生成网页和两支影片**。网页展示全部节点，40 秒事件片精选至多 9 个节点。影片使用真实截图、动态字幕和转场，正式版为 1920 × 1080、30 fps、H.264。命令行默认静音，可加入有权使用的配乐。
- **可追溯的分享包**。提供来源清单、截图 ZIP、抽帧对照表及文件校验值。确认专题地址后可在功能片片尾生成二维码。

## 运行环境

| 任务 | 所需工具 |
|---|---|
| 审核清单、只生成网页 | Python 3.9 或更新版本、Pillow 10 或更新版本 |
| 生成视频 | 加装 OpenCV、中文字体，以及在 PATH 中可用的 FFmpeg 和 FFprobe。FFmpeg 需支持 libx264，混音时还需 AAC |
| 分享二维码 | 推荐安装 qrcode，也可使用带二维码编码器的 OpenCV |
| 在 Codex 中查找和截取原帖 | 可加载 Skill 的 Codex 环境，以及有权访问相应来源的浏览器或连接器 |
| 浏览生成结果 | 支持 JavaScript、原生对话框和 H.264 播放的现代浏览器 |

Python 包和 FFmpeg 均需另行安装。可从 [FFmpeg 官网](https://ffmpeg.org/download.html) 选择适合系统的发行版。中文出现方框时，用环境变量 `EVENT_REEL_FONT` 指定可用中文 TTF、TTC 或 OTF 的完整路径。

## 使用方式一 · 安装 Codex Skill

1. 解压 Skill ZIP，将其中完整的 `event-reel` 文件夹放到 `$CODEX_HOME/skills/`。未配置时使用 `~/.codex/skills/`。确认最终路径是 `skills/event-reel/SKILL.md`。已有同名版本时请先保存本地修改。
2. 在解压后的 `event-reel` 目录运行 `python -m pip install -r requirements.txt`，并确认 `ffmpeg -version` 和 `ffprobe -version` 可用。如有虚拟环境，使用同一个 Python 解释器运行制作脚本。
3. 开启一个能发现这个 Skill 的会话，输入 `$event-reel`，说明要查的事件、账号或链接，以及允许使用的平台与输出范围。可直接参考下列三种写法。

```text
$event-reel 只查 X，按时间整理我给出的原帖和回复。保留原语截图，并在图片外给中文摘要。

$event-reel 只查 B 站，核对这条 BV 的公开状态、简介署名和 UP 主动态。只生成本地网页。

$event-reel 同时查 X 和 B 站。保留双方原文和每条发帖时间，做网页、事件片与功能演示。先给本地预览。
```

## 使用方式二 · 独立运行 Python 程序

已有经过核实的原图和清单时，可以跳过 Codex。把下载的 `event-reel.pyz` 放到工作目录，按下面的命令安装依赖并查看帮助。程序使用本地文件，**不会登录平台、爬取帖子或自行上传结果**。

```bash
python -m pip install "Pillow>=10" "opencv-python-headless>=4.8" "qrcode>=7.4"
python event-reel.pyz --help
```

若使用 Git 源码，在仓库根目录执行 `python -m pip install -r requirements.txt`，把下文的 `python event-reel.pyz` 换成 `python scripts/reel.py` 即可。将事件资料和生成结果放在仓库外。

### 1. 准备输入

每个事件单独建一个工作目录，其中放置 `case.json` 和 `evidence/`。下面是单站清单的**字段示例**。请替换为你实际核实过的发布时间、原帖、原图和说明。示例故意设为未复核，不能直接用于发布。

```json
{
  "title": "活动进展",
  "subtitle": "公开说明与后续",
  "summary": "整理活动方发布的时间安排。",
  "platforms": ["bilibili"],
  "checkedAt": "2026-05-01T20:00:00+08:00",
  "timeline": [
    {
      "id": "notice",
      "at": "2026-05-01T19:20:00+08:00",
      "timeKind": "published",
      "title": "主办方发布活动安排",
      "summary": "查阅原帖中的活动日期和报名说明。",
      "short": "活动安排已公布",
      "feature": true,
      "shots": [
        {
          "platform": "bilibili",
          "url": "https://www.bilibili.com/opus/替换为真实动态编号",
          "file": "evidence/notice.jpg",
          "caption": "主办方的活动公告",
          "kind": "page",
          "postedAt": "2026-05-01T19:20:00+08:00",
          "capturedAt": "2026-05-01T19:45:00+08:00",
          "reviewed": false
        }
      ]
    }
  ]
}
```

确认作者、时间、原文、网址、截图和使用权限后，才把对应的 `reviewed` 设为 `true`。每个节点至少一张真实截图。双站清单的两个平台都要有截图，单个节点可只来自其中一站。完整字段和约束见[制作指南](references/production.md)及[取证说明](references/sources.md)。

### 2. 选择平台，先检查再生成

| 范围 | 清单中的 platforms | 命令参数 |
|---|---|---|
| X | `["x"]` | `--platform x` |
| B 站 | `["bilibili"]` | `--platform bilibili` |
| 两站 | `["x","bilibili"]` | `--platform both` |

以下命令在 `event-reel.pyz` 和 `case.json` 所在目录运行。每次构建都要用新的输出目录，避免覆盖已核实版本。

```bash
python event-reel.pyz check case.json --platform bilibili
python event-reel.pyz build case.json --platform bilibili --preview --out review-01
python event-reel.pyz build case.json --platform bilibili --out release-01
python event-reel.pyz verify case.json --platform bilibili --out release-01
```

只需网页时改用 `build case.json --web-only --out web-01`。需要配乐时，在视频构建命令末尾添加 `--story-music story.wav --guide-music guide.wav`。请使用自己创作或获得相应授权的音轨。

### 3. 查看与发布

| 输出文件 | 用途 |
|---|---|
| `site/index.html` | 保留整个 site 目录即可离线打开或部署到静态站点 |
| `site/story.mp4`、`site/guide.mp4` | 事件片及功能片，纯网页模式省略 |
| `site/sources.json`、`site/screenshots.zip` | 每张截图的来源、时间、哈希和原图 |
| `story-review.jpg`、`guide-review.jpg` | 成片抽帧，供逐镜核对字幕与图像 |
| `share.zip`、`checksums.json` | 分发包和本地校验清单。低清预览模式不生成分享包 |

**更新范围**　离线版保留构建时的内容。在线版在页面可见时每分钟检查同站的 `data.json`，新版本的截图全部载入后才替换当前内容。持续检查原站需要另外配置授权的数据源、定时任务和部署权限，详见[发布与后续追踪](references/publishing.md)。

**发布前检查**　截图包会保留原始像素和来源链接。请核对授权、原帖上下文、图片元数据和链接参数，去除私信、登录信息、无关个人资料及可识别的追踪参数。仅上传审核通过的 `site/`，不要公开本地取证目录。分享链接须指向此次专题，二维码需从成片解码复查。

## 从源码打包

在仓库根目录运行 `python tools/package_release.py --out dist/v1.0.0`。打包工具只读取明确列出的项目文件，会生成 Skill ZIP、Python ZIP 应用和 SHA-256 校验清单。目标目录必须尚不存在。

## 许可、版权与反馈

- **非营利与学习交流**　项目以非营利的学习交流为初衷，欢迎用于资料整理、媒体素养教育和开源协作。此倡议不限制 MIT 许可授予的权利。
- **代码许可**　作者 aib-abc 对有权授权的原创代码及随附原创文档采用 [MIT License](LICENSE)。允许在遵守协议的前提下使用、修改、分发和商用，分发时请保留版权及许可声明。[MIT 许可原文](https://opensource.org/license/mit)
- **第三方素材**　原帖、截图中的作品、头像、账号标识、平台商标、字体、音乐、视频等权利属于相应权利人，均不随本项目的 MIT 许可授权。公开可见不代表已获转载或改编许可。依赖库和外部程序适用各自许可证。
- **免责声明**　软件按现状提供。检查器不能认定侵权、验证作者身份、保证消息完整实时，或代替对事实和使用权限的判断。发布者应核实内容、尊重隐私和平台规则，及时更正有误信息。请勿用于骚扰、诽谤或传播未经授权的个人信息。
- **侵权与更正反馈**　如认为仓库或发行包中的内容侵犯权益，请通过 [GitHub Issues](https://github.com/aib-abc/event-reel/issues/new) 提供涉及的文件路径、版本、公开原始出处和处理诉求。作者会核实并视情况更正或移除。请勿在公开 Issue 上传证件、私人联系方式或未公开的权属文件。如涉及独立运营的专题，也请联系相应发布者。
