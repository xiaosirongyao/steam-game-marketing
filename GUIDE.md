# Launchroom · 图文教程 / User guide

[← 项目首页 / Overview](README.md) · [Try a screenshot](https://xiaosirongyao.github.io/steam-game-marketing/#en/screenshot) · [Explore channels](https://xiaosirongyao.github.io/steam-game-marketing/#en/posts)

## 第一次用？选一件事跟着做

[打开中文视频教程](https://xiaosirongyao.github.io/steam-game-marketing/start/)。点任意一步，视频会停在相应画面。右边有详细说明，手机上在视频下方。

| 想做什么 | 按顺序看 |
| --- | --- |
| 今天先做一条宣传片 | [装工作台](https://xiaosirongyao.github.io/steam-game-marketing/start/#install) → [截图、录屏变视频](https://xiaosirongyao.github.io/steam-game-marketing/start/#clip) → [发到 B 站、TikTok 等平台](https://xiaosirongyao.github.io/steam-game-marketing/start/#manual) |
| 让工作台帮我存草稿 | [把 YouTube 或 X 连到 Buffer](https://xiaosirongyao.github.io/steam-game-marketing/start/#buffer) → [设置 API 并试存草稿](https://xiaosirongyao.github.io/steam-game-marketing/start/#api) |
| 看哪条视频带来了愿望单 | [生成链接，再导入 Steam 报表](https://xiaosirongyao.github.io/steam-game-marketing/start/#steam) |
| 想自动跑周报 | [装好并启动 Docker](https://xiaosirongyao.github.io/steam-game-marketing/start/#docker) → [在 n8n 里导入任务](https://xiaosirongyao.github.io/steam-game-marketing/start/#n8n) |
| 需要更多功能 | [本机 AI 看图写文案](https://xiaosirongyao.github.io/steam-game-marketing/start/#ai) · [Discord 社区机器人](https://xiaosirongyao.github.io/steam-game-marketing/start/#discord) |

**Buffer** 是存草稿、排发帖时间的网站，不用下载。**API** 让工作台把视频和文案送过去。手动上传可以跳过这两项。

<details><summary>看动图 · 回调地址和 Client ID 分别粘到哪里？</summary>

把工作台的「回调地址」复制到 Buffer 的 Redirect URI。再从 Buffer 复制公开编号 Client ID，粘回工作台。只有 API Key 或看不到公开应用注册选项时，请使用手动上传。密码和验证码只在对应官网输入。

[![Buffer 授权操作示意，点开可逐步暂停](https://xiaosirongyao.github.io/steam-game-marketing/start/media/buffer-api.gif)](https://xiaosirongyao.github.io/steam-game-marketing/start/#api)

[看可暂停的视频](https://xiaosirongyao.github.io/steam-game-marketing/start/#api) · [只看回调地址这一步](https://xiaosirongyao.github.io/steam-game-marketing/start/#api/2)

</details>

Start with one screenshot or gameplay clip. Get English captions, a landscape and a portrait MP4, and Steam links for each channel. Screenshots become still-image videos. You can send drafts to Buffer for YouTube Shorts and X after setup and approval. Publish or schedule there. For TikTok, Facebook, Instagram and Reddit, upload the exported files yourself. An optional Discord bot answers FAQs and collects player feedback.

> [!CAUTION]
> **用 Docker 高级版，请先装好并启动 Docker Desktop，再双击本项目安装器！**
>
> 1. [点这里下载 Windows 版 Docker Desktop（官网）](https://docs.docker.com/desktop/setup/install/windows-install/)，按提示安装。提示重启时，先重启电脑。
> 2. 从开始菜单打开 **Docker Desktop**，等引擎显示正在运行，保持它开启。
> 3. 再双击 **Launchroom-Setup.exe**，勾选 Docker。看到「Docker 引擎运行中」后点「安装并打开」。
>
> **只想做视频、写文案或看报表？** 直接用基础版，不勾选 Docker 即可。

**Docker users** · [Install Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/), launch it, wait until the Linux engine is running and leave it open. Only then run Launchroom-Setup.exe. For basic editing, leave Docker unchecked.

**[在线试用中文界面](https://xiaosirongyao.github.io/steam-game-marketing/#zh/)　·　[Try the English demo](https://xiaosirongyao.github.io/steam-game-marketing/#en/)　·　[Windows 安装器](https://xiaosirongyao.github.io/steam-game-marketing/downloads/Launchroom-Setup.exe?v=e59776e22)　·　[Agent Skill ZIP](https://xiaosirongyao.github.io/steam-game-marketing/downloads/steam-game-marketing.zip?v=27ef495f3)**

把一段实机录像做成横竖两版短片，检查英文文案，为每个渠道生成独立 Steam 链接。投放后导入 Steamworks 报表，看看哪些视频带来了愿望单。右上角的 **中文 / English** 可以随时切换。

Turn one gameplay recording into landscape and portrait cuts. Review English copy for X, YouTube Shorts and TikTok, export locally, then compare attributed wishlists from Steamworks reports. Switch languages in the top right without changing workspaces.

[![English workspace with a video upload area and three fictional projects](https://xiaosirongyao.github.io/steam-game-marketing/screens/01-workspace-en.png?v=1eed6328d)](https://xiaosirongyao.github.io/steam-game-marketing/#en/)

## 先点一点 · Try it before installing

[进入互动演示](https://xiaosirongyao.github.io/steam-game-marketing/) → **Choose video** → **Create cuts** → **Review cuts**。切到中文，展开三条渠道文案，模拟导出。点左侧「营销分析」切换 7、14、28、90 天，再到「追踪链接」给视频生成一个网址。

Try the sample flow above, click a preview to see an illustrated motion sample, or open **Connections** to rehearse consent. The demo uses the fictional game *Ember Coast*. It never reads your files, connects accounts, renders real video or sends posts. [Download demo.html](https://github.com/xiaosirongyao/steam-game-marketing/raw/refs/heads/main/demo.html) for a single-file offline tour. Save it locally and double-click. Screenshots below come from that demo, using the same templates as the app.

## 两种安装方式 · Two ways to install

| 使用场景 / Choose | 获取方式 / Get it | 安装后 / Result |
| --- | --- | --- |
| Windows 10/11 电脑 | [Launchroom-Setup.exe](https://xiaosirongyao.github.io/steam-game-marketing/downloads/Launchroom-Setup.exe?v=e59776e22) | 图形向导、每款游戏一个桌面入口 / Guided setup and shortcut |
| Codex、Claude Code | [steam-game-marketing.zip](https://xiaosirongyao.github.io/steam-game-marketing/downloads/steam-game-marketing.zip?v=27ef495f3) | Skill、内置应用源码、安装脚本及离线演示 / Runnable template and offline demo |
| 只想粘贴需求 / Prompt only | [完整搭建指令](references/build-brief.md) | 给编程 Agent 的独立实现规格 / Standalone build specification |

### A · Windows

1. 双击安装器，填游戏名和 Steam 商店链接或数字 AppID。英文卖点可留空。Double-click the installer. Enter the game name and store URL or numeric AppID. An English tagline is optional.
2. 默认使用 SQLite 和 FFmpeg。根据提示检查 Python 3.12、FFmpeg 和 ffprobe。缺少时选择 WinGet 或官网安装，随后重新检测。Use **Refresh** after installing missing tools. The first setup requires internet access for dependencies.
3. 可选 Ollama 视觉模型和 Docker 高级模式见下表。先打开选中的服务，再点「安装并打开」。The wizard installs into `%LOCALAPPDATA%\Launchroom\<AppID>`. It creates a desktop shortcut and opens your local browser.
4. 首次可跳过账号，直接点「先去剪辑」。关闭浏览器后本机服务仍可运行。再次双击桌面图标可重新打开、查看文件夹或停止服务。Skip connections to edit locally. Reopen from the shortcut to manage the service. A one-time launch link expires in two minutes.

安装器尚未数字签名。核对[文件校验值](dist/SHA256SUMS.txt)和[安装器源码](windows/Setup.cs)。若设备策略不允许运行未签名应用，使用下方源码方式。The installer is unsigned. Verify the checksums or use the source setup. Keep your operating system protections enabled.

#### 卡在第 4 步怎么办？ / Stuck on step 4?

- **Docker 引擎未就绪**　点「打开 Docker」，在 Docker Desktop 里等引擎启动，保持窗口开启。回到向导，点「重新检测」。显示绿色「Docker 引擎运行中」后继续。If you see “Engine is not ready”, start Docker Desktop, wait until the engine is running and click Refresh.
- **正在下载或构建**　第一次需要下载镜像和组件。等待当前安装结束，重试时使用原来的 AppID，避免创建另一套工作区。Allow the first build to finish. Retry with the same AppID to keep your profile.
- **再次打开**　先启动 Docker Desktop，再双击桌面上的 Launchroom 图标。每款游戏使用独立的本机地址。For Docker workspaces, start Docker Desktop before reopening the shortcut.

### B · Codex / Claude Code

解压 ZIP，保留整个 `steam-game-marketing` 文件夹。任选一种路径。Extract the whole folder under the relevant skill directory. Restart your agent if discovery requires it.

| Agent | 个人目录 / Personal folder | 调用 / Invoke |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `~/.agents/skills/steam-game-marketing/` | `$steam-game-marketing` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/steam-game-marketing/` | `/steam-game-marketing` |

也可以直接让 Agent 读取解压目录中的 [SKILL.md](SKILL.md)，把下面一段给它。You can also point the agent at the extracted SKILL.md and give it this request.

> 用这个 Skill 搭建我的 Steam 游戏海外营销工作台。先检查本机依赖，缺少游戏名或商店链接时问我。默认使用本地剪辑，建立独立工作区，打开浏览器后教我连接平台。未经我单独确认，不上传任何素材或发帖。
>
> Set up my Steam marketing workspace using this skill. Check dependencies, ask for any missing game name and Steam URL, then launch an isolated local workspace. Walk me through official sign-in. Do not upload or publish anything without separate approval.

在 Skill 根目录也能直接执行下列命令。替换游戏名称和 AppID。Run from the skill root with your own name and ID.

```sh
python -B -X utf8 scripts/install.py --appid 123456 --name "Your game" --lang en
```

默认工作区为 `~/Launchroom/<AppID>`，与图形安装器的目录独立。两种方式任选其一。工作区内运行 `python start.py open`、`python start.py status`、`python start.py stop`。Use one installation method per workspace. Add `--prepare-only` for offline preparation. Later run `python start.py install --profile setup.json` in the prepared folder.

## 录像变成短片 · From footage to clips

[![中文版横屏和竖屏看片页面，显示三条渠道文案和导出按钮](https://xiaosirongyao.github.io/steam-game-marketing/screens/02-review-zh.png?v=6653be123)](https://xiaosirongyao.github.io/steam-game-marketing/#zh/workbench/1)

- **上传 / Import**　支持 MP4、MOV、MKV、WEBM、AVI、M4V。单文件上限 2 GiB。在「素材库」选择截图并点「上传并处理」可做静态画面视频、英文文案和链接。也可以导入开发日志，或扫描 `data/assets`。Repeated files are detected by content. A text log does not produce fake footage.
- **剪辑 / Edit**　默认 45 秒起自动选段，按场景切换、帧间运动和音量评分，最多拼接三个十秒片段。短片直接转码并限长。Silent video is supported. These signals can miss a quiet moment. Review the result before sharing.
- **出片 / Render**　1280 × 720 横版、1080 × 1920 竖版 MP4。优先保留游戏界面和边缘内容，画幅差异较大时会补边。Includes covers, thumbnails and promotional SRT captions from the copy, without speech transcription.
- **文案 / Copy**　默认利用游戏资料填充英文模板。可选视觉模型在剪辑后分析抽帧生成文案。Agent 也可以用[成片入库接口](references/editorial.md)提交人工选段和重剪。Local templates work without a model. Vision analysis is separate from highlight selection.
- **审核 / Review**　点开每个渠道检查对应文案、链接、画面、音轨使用权和商业披露。确认导出到 `data/outputs/drafts`，包含视频、post.txt 和 post.json。Exports stay local. Covers and SRT files are available from the source detail page.

## 数据看板 · Measure results

[中文互动看板](https://xiaosirongyao.github.io/steam-game-marketing/#zh/analytics) · [English dashboard](https://xiaosirongyao.github.io/steam-game-marketing/#en/analytics) · [打开看板原图 / Full screenshot](https://xiaosirongyao.github.io/steam-game-marketing/screens/03-analytics-en.png?v=829da5a43)

[![English channel analytics with separate total and tracked visit counts](https://xiaosirongyao.github.io/steam-game-marketing/screens/03-analytics-en.png?v=829da5a43)](https://xiaosirongyao.github.io/steam-game-marketing/#en/analytics)

为每个视频和渠道使用不同链接。在 Steamworks 选择游戏，打开「营销与曝光 → UTM 分析」，下载每日 CSV，在「连接平台」导入。可比较曝光、点击、总访问、跟踪访问、归因愿望单、购买与成本。社交平台曝光等需另行导入，表头如下。

Use a dated Steamworks UTM CSV, not the geographic summary. Social impressions, clicks and spend require a separate CSV. Match platform and content_id to the tracking link. Keep costs in the same currency.

```csv
date,platform,campaign,content_id,impressions,clicks,spend
2026-09-21,youtube_shorts,demo_week,pack1_youtube_shorts,1000,42,0
```

看板用归因愿望单除以跟踪访问量。缺少跟踪访问量时显示「—」。重新导入同一日期和 UTM 组合会更新记录。Steam 转化数据在访问发生四天后结算。此处读取导出报表，不自动登录或同步所有销售和全站愿望单数据。详见[统计口径](references/metrics.md)和 [Steamworks 官方说明](https://partner.steamgames.com/doc/marketing/utm_analytics)。

The dashboard distinguishes clicks, total visits and tracked visits. Its rate uses tracked visits as the denominator. Recent conversions may still change. Generate daily and weekly Markdown reports in Analytics. The weekly report covers the last seven complete UTC days.

## 授权指引 · Sign-in and sharing

[![中文连接向导，按顺序展示 Steam 报表、Buffer 频道和模拟授权](https://xiaosirongyao.github.io/steam-game-marketing/screens/04-connect-zh.png?v=a4a37e745)](https://xiaosirongyao.github.io/steam-game-marketing/#zh/connect)

第三方密码、验证码只在对应官网输入。工作台不接收第三方密码。**连接账号不触发自动发帖。** Buffer 是网页服务，无需下载安装。

1. 打开 [Buffer](https://publish.buffer.com/)，选择 **+ New → Connect a New Channel**，在对应社交平台的授权页核对账号和权限。Sign in on the network’s official page and verify the connected profile in Buffer.
2. 只做本地导出可跳过 OAuth。直传需要注册的公共 OAuth Client ID 和与当前工作区匹配的回调地址。本发行包未绑定开发者账号。具体步骤见[连接指南](references/connections.md)。If public app registration or the loopback redirect is unavailable, upload exported files manually.
3. 授权成功后，在看片页选频道，明确同意后才向 Buffer 发送 X 或 YouTube 草稿。视频单次上限 100 MiB。最终排期和正式发布在 Buffer 中完成。TikTok 使用手动导出。Direct drafts use the selected account. Check Drafts before retrying an uncertain upload. Authorizations stay in memory for at most one hour. [Buffer OAuth](https://developers.buffer.com/guides/authentication.html) · [Media](https://developers.buffer.com/guides/hosting-media.html) · [Drafts](https://developers.buffer.com/examples/create-draft-post.html)

## 更多工具 · Optional tools

| 模块 | 功能与条件 / What it needs |
| --- | --- |
| Ollama · `--ai` | 启动 Ollama，下载 qwen2.5vl:3b。需要数 GB 存储。Model capability is checked before visual analysis. |
| Docker · `--docker` | Windows Docker Desktop 使用 Linux 容器，含 PostgreSQL、应用和 n8n。先核对 Docker 许可及 WSL 要求。After local n8n owner setup, import eight inactive workflows once from the launcher or use `python start.py workflows`. |
| Discord | 可选开发者模块，须自行建立 Bot 并配置服务器权限。Confirmed FAQ, feedback intake and admin controls. It does not start automatically. |
| 更多渠道 / Other networks | 可生成其他来源的 UTM 链接。A generated link does not authorize posting to that network. |

<details><summary>更多界面 · Media library and tracking links</summary>

[![English media library with batch uploads](https://xiaosirongyao.github.io/steam-game-marketing/screens/05-media-en.png?v=2b7d8e8ed)](https://xiaosirongyao.github.io/steam-game-marketing/#en/assets)

[![中文 UTM 链接生成器](https://xiaosirongyao.github.io/steam-game-marketing/screens/06-tracking-zh.png?v=c31ff74b5)](https://xiaosirongyao.github.io/steam-game-marketing/#zh/tracking)

</details>

## 维护和验证 · Maintenance

[中文视频教程](https://xiaosirongyao.github.io/steam-game-marketing/start/) 使用独立示例资料。安装器和工作台使用实机界面及虚构游戏资料，第三方页面为操作示意。各章节可下载 MP4，无配音。文字与按钮名称以实际官网为准。

- 请只分享干净的发布包。工作区中的 `.env`、数据库、素材和导出文件属于你自己。默认回环地址仅供本机使用。停止服务后再备份配置和 data。Docker 还需备份数据卷。Keep the workspace private. Back up local data before changing versions. Reopening an existing AppID preserves files and does not upgrade the existing code.
- [分步安装、连接和故障处理](references/connections.md) · [Agent editing API](references/editorial.md) · [统计与归因](references/metrics.md)
- 从源码构建时，使用 Python 3.12 和 Windows .NET Framework C# 编译器。安装 Jinja2 后执行 `python tools/demo.py` 与 `python tools/build.py`。用 `python tools/test_start.py` 检查启动器。To run tests, use a clean virtual environment in `assets/studio`, install `requirements-bot.txt` plus FFmpeg, and run `python -m pytest`. A live vision check is opt-in. Account tests use simulated responses.
- 这是独立工具，与 Valve、Buffer、OpenAI 和 Anthropic 没有官方从属关系。An independent project. Check the terms and media rights for your own accounts before sharing.
