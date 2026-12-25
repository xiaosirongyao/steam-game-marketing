# 安装和连接指南 · Setup and connection steps

**[中文分步视频，点哪一步就看哪一步](https://xiaosirongyao.github.io/steam-game-marketing/start/)**

- [安装与打开](https://xiaosirongyao.github.io/steam-game-marketing/start/#install) → [第一次出片](https://xiaosirongyao.github.io/steam-game-marketing/start/#clip) → [B 站等平台手动投稿](https://xiaosirongyao.github.io/steam-game-marketing/start/#manual)
- [把社交账号连到 Buffer](https://xiaosirongyao.github.io/steam-game-marketing/start/#buffer) → [配置回调地址、Client ID 和存草稿](https://xiaosirongyao.github.io/steam-game-marketing/start/#api)
- [查看 Steam 愿望单](https://xiaosirongyao.github.io/steam-game-marketing/start/#steam) · [安装 Docker](https://xiaosirongyao.github.io/steam-game-marketing/start/#docker) · [导入 n8n 任务](https://xiaosirongyao.github.io/steam-game-marketing/start/#n8n) · [本机 AI](https://xiaosirongyao.github.io/steam-game-marketing/start/#ai) · [Discord](https://xiaosirongyao.github.io/steam-game-marketing/start/#discord)

只想剪片和自己发帖，第一行就够了。Buffer 是一个存草稿、定时发帖的网站。把频道连到 Buffer 以后，工作台还需要单独授权才能把视频送过去。

## 本机环境 / Prerequisites

Use Python 3.12 and a short writable workspace path. Windows users can launch the packaged installer or use WinGet after reviewing each selected package. Check versions and reopen the terminal if necessary. The installer also links to the official sites.

| 组件 | Windows 安装命令 | 用途 |
| --- | --- | --- |
| [Python](https://www.python.org/downloads/windows/) | `winget install -e --id Python.Python.3.12` | 本机安装和启动 / Setup and launch |
| [FFmpeg](https://ffmpeg.org/download.html) | `winget install -e --id Gyan.FFmpeg` | 默认模式需要 ffmpeg 和 ffprobe / Native editing |
| [Ollama](https://ollama.com/download/windows) | `winget install -e --id Ollama.Ollama` | 可选本机视觉模型 / Optional local vision |
| [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) | `winget install -e --id Docker.DockerDesktop` | Windows 高级模式 / Optional Windows containers stack using Linux containers |

第 1 步，填写游戏名和 Steam 商店网址。工具缺失时逐项安装并重新检测。若 WinGet 不可用，使用官网安装程序。下载和依赖安装需联网。首次使用 Docker 前请核对许可、WSL 2 和虚拟化要求，启动 Docker Desktop 等引擎就绪。可选 Ollama 必须已启动。选择 AI 会执行 `ollama pull qwen2.5vl:3b`，需要数 GB 空间。若失败可在 Ollama 中拉取该模型后重新运行。Docker 通过 host.docker.internal 访问宿主机 Ollama，无法连接时优先使用原生运行模式，不要把模型服务暴露到互联网。

第 2 步，启动工作台。首次启动将打开「连接平台」。再次访问请用桌面快捷方式或工作区的 `python start.py open`，一次性入口两分钟有效。若默认浏览器拦截跳转，重新打开入口即可。右上角切换语言。可先跳过所有账号连接，在本地完成剪辑与导出。素材在 data/assets，输出在 data/outputs，私有配置为 .env，勿上传整个安装目录。

## Steamworks

1. 从「连接平台」点击 [Steamworks](https://partner.steamgames.com/)，只在官网输入账号、密码并完成 Steam Guard。
2. 选择对应 AppID，进入 Marketing & Visibility → UTM Analytics。无权限时向发行方管理员申请 View Marketing Traffic Data。
3. 下载含日期的 daily CSV。回到工作台选择文件并导入。打开营销分析核对日期和总量。详情见 [口径](metrics.md)。不会接管 Steam 登录会话或读取完整财务后台。

Log in on Steamworks only, choose the game, export its dated UTM report and import it under Connections. An AppID alone does not grant reporting access.

## Buffer

1. 在浏览器先登录想连接的社交平台，再进入 [Buffer](https://publish.buffer.com/)。选 + New → Connect a New Channel 或 Connect New Channel。选对频道并在对应平台官方同意页确认。回到 Buffer 检查频道。每个账号重复操作。无需下载 Buffer 客户端。
2. 直接导出用户可在 Buffer 新建内容、选择频道、上传成片并粘贴 post.txt。核对 post.json 中的追踪链接、公开范围和实际发布时间。TikTok 在官方发布页完成商业内容披露、音轨权利和受众检查。
3. 可选的直传草稿需要 Buffer 公共 OAuth 客户端。发行者可先注册并在配置中提供公开 BUFFER_CLIENT_ID。此包未内置任何人的凭证。个人用户也可进入 [Settings → API](https://publish.buffer.com/settings/api)，注册 Public / Desktop 类型的 OAuth 应用。把「连接平台」显示的完整回调 URL 原样登记，包括当前端口和 /connect/buffer/callback。不同工作区端口可能不同。仅将公开 Client ID 填入向导。若不可注册、只支持 confidential 或拒绝本机回调，保留手动导出路径。
4. 点「去 Buffer 授权」，在同一浏览器检查网站域名、账号、权限后同意。回到工作台核对频道列表。使用 PKCE，令牌仅保存在当前服务进程的会话内，最长一小时。取消、超时或重启后需重新连接。「断开本机连接」清除本地会话，撤销授权需另到 Buffer 管理。
5. 打开看片页对应渠道，选择准确的频道。确认有权分享后，勾选同意并发送草稿。X 和 YouTube 走单文件上传，视频上限 100 MiB。响应不明确时到 Buffer Drafts 核对，避免重复提交。最终排期和发布在 Buffer 中确认。不要要求用户提供密码、验证码、Cookie、Client Secret 或 API Key。

Use the same browser for login and callback. Connect channels inside Buffer, then register the exact loopback URI shown under Connections for a public OAuth client. Only the public client ID belongs in the app. You may always skip account linking and upload exported files manually. Draft upload sends media and text to the selected account. Verify Drafts before retrying.

[Channel help](https://support.buffer.com/en-us/articles/connecting-your-channels-to-buffer-HvWLgAJvL9) · [Authorization](https://developers.buffer.com/guides/authentication.html) · [Media](https://developers.buffer.com/guides/hosting-media.html) · [Drafts](https://developers.buffer.com/examples/create-draft-post.html)

## Docker、n8n 与可选社区功能

1. 选用 Docker 方式，打开连接页底部的本机 n8n 链接，在该页面创建自己的本地管理员。该登录只属于自托管的 n8n。
2. 返回完成页点「导入工作流」或在该独立工作区执行 `python start.py workflows`。命令将新工作区的内部凭据和 8 个停用的工作流导入同一 Compose 项目的 n8n。无需在聊天内填写数据库或 API 密钥。刷新后先运行 Infra Smoke Test 检查数据库，再按需试跑 Daily Scan、Weekly Report、Vision Content Pipeline、Daily Tracking。03 和 06 是发布队列相关模板，默认只能本地处理。07 为社区摘要。避免同时启用重复任务，检查 Asia/Shanghai 时区后再发布所需工作流。已导入时不重复覆盖。
3. Discord 仅提供可选开发者模块。先在 [Discord Developer Portal](https://discord.com/developers/applications) 配置自己的 Bot 和服务器授权。在单独的本地 Python 虚拟环境安装 requirements-bot.txt，通过本机受保护的环境变量注入 DISCORD_BOT_TOKEN、DISCORD_GUILD_ID、DISCORD_ADMIN_USER_IDS，更新 bot/community.json 的确认事实后从工作区执行 `python -m bot.discord_bot`。令牌不进入聊天或网页工作台。未选择此模块时不会运行 Bot。

Use Docker only on a machine you control. Initialize the local n8n owner in its own web UI, import once from the launcher, then manually check each workflow before activation. The Discord developer module requires its own application and permissions. [n8n CLI](https://docs.n8n.io/hosting/cli-commands/)

## 停止与保留数据

桌面图标 → 停止本机服务，或在独立工作区运行 `python start.py stop`。SQLite 工作区停止后应备份 .env、data 和自己的配置。Docker 的两个数据卷需另备份。升级前保留原工作区，安装器不会覆盖其源码。移除快捷方式不会删除资料。请勿公开端口、复制运行目录给其他玩家或使用带删除卷选项的命令。
