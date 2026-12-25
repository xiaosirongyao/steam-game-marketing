# Launchroom · Steam 游戏海外宣发助手

**给它一张游戏截图或一段录屏，一键生成英文宣传文案、横竖版视频和 Steam 商店链接。**

录屏会自动挑精彩片段，截图会做成静态画面视频。你检查好内容，再决定发到哪里。

> [!CAUTION]
> **用 Docker 高级版，请先装好并启动 Docker Desktop，再双击本项目安装器！**
>
> 1. [点这里下载 Windows 版 Docker Desktop（官网）](https://docs.docker.com/desktop/setup/install/windows-install/)，按提示安装。提示重启时，先重启电脑。
> 2. 从开始菜单打开 **Docker Desktop**，等引擎显示正在运行，保持它开启。
> 3. 再双击 **Launchroom-Setup.exe**，勾选 Docker。看到「Docker 引擎运行中」后点「安装并打开」。
>
> **只想做视频、写文案或看报表？** 直接用基础版，不勾选 Docker 即可。

<a href="https://xiaosirongyao.github.io/steam-game-marketing/#zh/"><img src="https://xiaosirongyao.github.io/steam-game-marketing/try.svg" alt="免安装，点这里在线预演" width="214"></a> <a href="https://xiaosirongyao.github.io/steam-game-marketing/downloads/Launchroom-Setup.exe?v=f02da8d1b"><img src="https://xiaosirongyao.github.io/steam-game-marketing/windows.svg" alt="下载 Windows 安装器" width="210"></a> <a href="https://xiaosirongyao.github.io/steam-game-marketing/downloads/steam-game-marketing.zip?v=9662d6efd"><img src="https://xiaosirongyao.github.io/steam-game-marketing/skill.svg" alt="下载 Codex / Claude Code Skill" width="240"></a>

[用一张截图试试](https://xiaosirongyao.github.io/steam-game-marketing/#zh/screenshot)　·　[看自动剪辑效果](https://xiaosirongyao.github.io/steam-game-marketing/#zh/workbench/1)　·　[试试怎么发帖](https://xiaosirongyao.github.io/steam-game-marketing/#zh/posts)　·　[看愿望单数据](https://xiaosirongyao.github.io/steam-game-marketing/#zh/analytics)　·　[English demo](https://xiaosirongyao.github.io/steam-game-marketing/#en/)

## 哪些平台能发？

**素材自动做好，公开发帖由你决定。** 目前不支持全自动公开发布。

| 点平台看演示 | 安装后能帮你做什么 |
| --- | --- |
| [YouTube Shorts](https://xiaosirongyao.github.io/steam-game-marketing/#zh/posts/youtube_shorts) · [X（Twitter）](https://xiaosirongyao.github.io/steam-game-marketing/#zh/posts/x) | [连接 Buffer](references/connections.md) 后，一键把视频和文案存成草稿。在 Buffer 里点发布或定时发送。 |
| [TikTok](https://xiaosirongyao.github.io/steam-game-marketing/#zh/posts/tiktok) | 做好竖屏视频、英文文案和链接。你到 TikTok 上传。 |
| [Facebook](https://xiaosirongyao.github.io/steam-game-marketing/#zh/posts/facebook) · [Instagram](https://xiaosirongyao.github.io/steam-game-marketing/#zh/posts/instagram) · [Reddit](https://xiaosirongyao.github.io/steam-game-marketing/#zh/posts/reddit) | 可复用导出的视频和文案，自己上传，暂不支持直发。 |
| [Discord](https://xiaosirongyao.github.io/steam-game-marketing/#zh/posts/discord) | 可选机器人能回答常见问题、收集玩家反馈和 Bug。宣传帖由你发。 |

**哪条视频带来了愿望单？** 每个平台用不同的 Steam 链接。发帖后[导入 Steamworks 报表](https://xiaosirongyao.github.io/steam-game-marketing/#zh/connect)，就能比较访问量、愿望单和购买数。

## 点图就能试，右上角可切换中文和英文

| [看成片和文案](https://xiaosirongyao.github.io/steam-game-marketing/#zh/workbench/1) | [看渠道效果](https://xiaosirongyao.github.io/steam-game-marketing/#en/analytics) |
| --- | --- |
| [![中文看片页，横屏和竖屏预览](https://xiaosirongyao.github.io/steam-game-marketing/screens/02-review-zh.png?v=5e4cf4c14)](https://xiaosirongyao.github.io/steam-game-marketing/#zh/workbench/1) | [![English analytics and wishlist trends](https://xiaosirongyao.github.io/steam-game-marketing/screens/03-analytics-en.png?v=782a675a8)](https://xiaosirongyao.github.io/steam-game-marketing/#en/analytics) |

[打开数据看板原图](https://xiaosirongyao.github.io/steam-game-marketing/screens/03-analytics-en.png?v=782a675a8) · 预演用的是示例游戏，按钮可以点，不用登录，不会读取你的文件或发帖。[下载离线演示](https://github.com/xiaosirongyao/steam-game-marketing/raw/refs/heads/main/demo.html)也能双击体验。

## 用自己的游戏试试

- **Windows 10 / 11**　[下载安装器](https://xiaosirongyao.github.io/steam-game-marketing/downloads/Launchroom-Setup.exe?v=f02da8d1b)，双击，填游戏名和 Steam 链接，按提示装好工具。以后点桌面图标就能打开。安装器尚未签名，可[核对校验值](dist/SHA256SUMS.txt)。
- **Codex / Claude Code**　[下载 Skill](https://xiaosirongyao.github.io/steam-game-marketing/downloads/steam-game-marketing.zip?v=9662d6efd) 解压，让它读 `SKILL.md`。也可以直接复制[完整搭建指令](references/build-brief.md)。

默认按游戏资料套用英文模板。想让它看懂画面再写文案，可以选装 Ollama 视觉模型。[完整图文教程 / English guide](GUIDE.md) · [GitHub 备用下载](dist/)

## 联系作者

[点这里复制微信号和备注模板](https://xiaosirongyao.github.io/steam-game-marketing/#zh/contact)

微信 **`sipeng8899`**　·　QQ 邮箱 **[393869632@qq.com](mailto:393869632@qq.com?subject=GitHub%20steam-game-marketing%20%2B%20%E4%BD%A0%E7%9A%84%E9%9C%80%E6%B1%82)**

加微信请写在验证消息里，发邮件请写在标题里。按 **GitHub 项目名 + 具体需求** 填写，例如 `GitHub steam-game-marketing + 想接入 Facebook`。
