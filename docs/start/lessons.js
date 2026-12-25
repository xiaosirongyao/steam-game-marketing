// The public guide, video captions and chapter navigation share the same steps.
const links = {
 setup:['下载 Windows 安装器','../downloads/Launchroom-Setup.exe'],
 demo:['打开中文预演','../#zh/'],
 sample:['试用一张截图','../#zh/screenshot'],
 connect:['练习连接平台','../#zh/connect'],
 review:['打开示例成片','../#zh/workbench/1'],
 tracking:['试做一条链接','../#zh/tracking'],
 stats:['看示例报表','../#zh/analytics'],
 docker:['Docker 官方下载','https://docs.docker.com/desktop/setup/install/windows-install/'],
 python:['Python 官网','https://www.python.org/downloads/windows/'],
 ffmpeg:['FFmpeg 官网','https://ffmpeg.org/download.html#build-windows'],
 ollama:['下载 Ollama','https://ollama.com/download/windows'],
 buffer:['打开 Buffer','https://publish.buffer.com/'],
 add:['Buffer 官方连接说明','https://support.buffer.com/en-us/articles/connecting-your-channels-to-buffer-HvWLgAJvL9'],
 api:['打开 Buffer 的 API 设置','https://publish.buffer.com/settings/api'],
 oauth:['查看授权说明','https://developers.buffer.com/guides/authentication.html'],
 steam:['打开 Steamworks','https://partner.steamgames.com/'],
 steamHelp:['Steam 中文说明','https://partner.steamgames.com/doc/marketing/utm_analytics?l=schinese'],
 bili:['打开 B 站创作中心','https://member.bilibili.com/'],
 yt:['打开 YouTube Studio','https://studio.youtube.com/'],
 x:['打开 X','https://x.com/'],
 tiktok:['打开 TikTok','https://www.tiktok.com/'],
 facebook:['打开 Facebook','https://www.facebook.com/'],
 instagram:['打开 Instagram','https://www.instagram.com/'],
 reddit:['打开 Reddit','https://www.reddit.com/'],
 discord:['Discord 开发者页面','https://discord.com/developers/applications'],
 ids:['查看 Discord 编号说明','https://support.discord.com/hc/en-us/articles/206346498-Where-can-I-find-my-User-Server-Message-ID'],
 botHelp:['Discord 官方教程','https://docs.discord.com/developers/quick-start/getting-started'],
 n8n:['n8n 官方说明','https://docs.n8n.io/hosting/cli-commands/'],
 repo:['回 GitHub 看完整说明','https://github.com/xiaosirongyao/steam-game-marketing#readme']
};
const lessons=[
{
 id:'install',group:'第一次使用',title:'在电脑上装好工作台',
 intro:'只想把录屏做成宣传视频？用基础版即可。需要定时任务时，先看「安装 Docker」再回来。两种方式用同一个安装器。',
 done:'桌面出现「Launchroom - 你的游戏编号」，浏览器打开「连接平台」。',tip:'不要反复填不同的游戏编号。中途失败时先关闭报错窗口，用原编号重试。旧游戏会沿用原来的安装方式。',
 steps:[
 ['先下载，再双击','点下方按钮下载 Launchroom-Setup.exe。浏览器按 Ctrl + J 可找到刚下载的文件。安装器尚未签名，请从项目官方仓库核对校验值。设备策略阻止时不要关闭防护。','Windows · 下载|浏览器下载记录　Ctrl + J|*Launchroom-Setup.exe|双击打开安装向导','setup'],
 ['填游戏名称和商店网址','打开自己的 Steam 商店页，复制浏览器上方整条网址。回到安装器，第一格填游戏名，第二格粘贴网址。网址中 app/ 后面的那串数字就叫 AppID，也可以只填它。卖点可以先留空。','@profile'],
 ['第一次用，先不勾选','两个选项都留空，点「下一步」。基础版能剪片、按资料写文案和看报表。想用定时任务先看 Docker 章节，想让模型看图写文案先看本机 AI 章节。','@basic'],
 ['缺什么就补什么','Python 让程序运行，FFmpeg 和 FFprobe 用来剪片、读视频。看到空圆圈就点该行「下载并安装」，按 Windows 提示完成，再点「重新检测」。已经打勾的直接跳过。','@tools','python'],
 ['安装并打开','确认每行都打勾，点右下角「安装并打开」。第一次要联网下载，保留窗口等它完成。出现红色 Docker 提示时，先启动 Docker Desktop 再重新检测。','@start'],
 ['打开你的工作台','看到「可以开始创作了」就装好了。网页由本机程序打开。下次点桌面的 Launchroom 图标，别收藏带登录信息的临时网址。','@finish'],
 ['先试剪一条视频','打开「连接平台」后，点右上角「先去剪辑」。账号、API 和报表现在都能跳过。需要换语言时点右上角「中文」。','@skip','connect']
 ]},
{
 id:'clip',group:'第一次使用',title:'把截图或录像变成宣传片',
 intro:'准备一段你有权发布的游戏录屏，或一张游戏截图。先做好第一条视频，再决定发到哪里。',
 done:'找到横屏或竖屏 MP4、英文文案 post.txt 和带链接的 post.json。',tip:'刚开始找不到导出文件？双击桌面图标，在启动器点「打开文件夹」，按顺序进入 data、outputs、drafts，打开最新的 pack 文件夹。仅点预览不会导出。',
 steps:[
 ['有录屏就点「选择视频」','在左边点「运营总览」，点「选择视频」。选一段 MP4 或 MOV，单个文件不超过 2 GB。准备好后点「上传并处理」。','@upload','demo'],
 ['只有图片就走素材库','左边点「素材库」，在「批量上传」里选一张 PNG 或 JPG，选「上传并处理」再点「上传」。截图会做成静态画面的 MP4。已经选了录屏就跳过这一步。','@assets','sample'],
 ['检查横屏和竖屏','等工作台处理完，在「近期内容」点「看片」。长录屏会按画面和声音变化自动选段。检查精彩镜头、画面边缘与声音，必要时换一段素材重做。','@preview','review'],
 ['展开对应平台的文案','点 X、YouTube Shorts 或 TikTok 那一行。检查英文有没有写错玩法，下面的 Steam 链接也要保留。每个平台用自己的链接，便于比较效果。','@copy'],
 ['确认并导出到本机','滚到最下方，点「确认并导出到本机」。这一步把成片和文案放进电脑，不会公开发帖。','@export'],
 ['打开导出文件夹','回到启动器，点「打开文件夹」，依次双击 data → outputs → drafts → pack_编号 → 平台名。横屏看 x，竖屏看 youtube_shorts 或 tiktok。','@folder'],
 ['认清要拿走的文件','MP4 是视频，post.txt 是文案。用记事本打开 post.json，找 tracking_url，或直接复制看片页里的网址。核对音乐、画面和素材的使用权。','本机文件 · drafts|*portrait.mp4　竖屏视频|post.txt　英文文案|post.json　链接与其他信息']
 ]},
{
 id:'manual',group:'把视频发出去',title:'自己投稿到 B 站等平台',
 intro:'下面每一步是一种平台，直接点你要发的平台即可。先照上一章导出视频，再到平台官网操作。这里不需要输入 API 密钥。',
 done:'在你选的平台上看到自己的草稿、待审核稿件或已发布内容。',tip:'B 站、Facebook、Instagram 和 Reddit 暂未接入工作台直发。B 站没有 API 输入框，去创作中心手动投稿即可。其他网站的按钮文字会随地区、账号和版本变化。',
 steps:[
 ['B 站 · 进入视频投稿','点下方「打开 B 站创作中心」。在 B 站登录，找「投稿」→「视频投稿」，选择 x 文件夹里的 landscape.mp4。也可从 B 站首页右上方进入「投稿」。','哔哩哔哩 · 创作中心|投稿|*视频投稿|landscape.mp4','bili'],
 ['B 站 · 填好再提交','等进度条走完，填写中文标题、简介、分区和标签，检查封面、版权声明及所需标识。自己确认后点「投稿」，再到「稿件管理」看审核状态。','哔哩哔哩 · 视频投稿|标题、简介、封面|分区、标签、所需声明|*投稿 → 稿件管理','bili'],
 ['YouTube Shorts','登录 YouTube Studio，核对右上角频道。点「创建」→「上传视频」，选 portrait.mp4。填标题、描述、受众和公开范围。先选「私享」检查内容，再自行决定公开时间。','YouTube Studio|创建　Create|*上传视频　Upload videos|portrait.mp4','yt'],
 ['X · 原 Twitter','进入自己的账号，点发帖框，选择媒体图标上传横屏 MP4。粘贴 post.txt，检查是否已经带有 Steam 链接，确认字数和预览再发。','X · 发帖|媒体 → landscape.mp4|*文案 + Steam 链接|核对账号再发布','x'],
 ['TikTok','用电脑登录 TikTok，点 Upload（上传），选 portrait.mp4。填文案，核实音乐授权、推广自己游戏所需的商业内容披露和可见范围，确认后发布。','TikTok · 上传|*Upload　上传|portrait.mp4|检查披露与受众','tiktok'],
 ['Facebook','先切换到你的游戏主页，再打开创建帖子或短视频入口。选择照片或视频，上传 MP4，检查文字、受众和账号。想发竖屏短片可选择 Reels。','Facebook · 游戏主页|切换为游戏主页|*照片或视频 / Reels|检查受众','facebook'],
 ['Instagram','登录要发布的账号，点「创建」，选竖屏视频。检查画面裁剪和封面，粘贴文案，再确认是否分享。','Instagram|*创建　Create|portrait.mp4|裁剪、封面和说明','instagram'],
 ['Reddit','先读目标社区的自荐规则。允许宣传且支持视频时，点 Create Post，选图片和视频，上传文件，填写标题并选择社区要求的标签。禁止推广的社区请跳过。','Reddit · 社区|先阅读社区规则|*Create Post　创建帖子|Images & Video','reddit']
 ]},
{
 id:'buffer',group:'把视频发出去',title:'把社交账号连到 Buffer',
 intro:'Buffer 是一个帮你存草稿、安排发帖时间的网站。它不用下载。先让 Buffer 知道你要用哪个账号，再决定要不要从工作台直接送草稿。',
 done:'在 Buffer 的频道列表里看到了自己的头像和正确频道名。',tip:'没看到想用的频道？检查浏览器登录的是哪个账号、你是否有权管理该频道。连接成功后想手动上传，可以在 Buffer 新建帖子，不必登记 API。',
 steps:[
 ['先登录自己的频道','想发 YouTube，就在浏览器登录管理频道的 Google 账号，打开 YouTube Studio 核对频道名。想发 X，就登录 X。先只连一个，成功后再加。','社交平台 · 任选一个|*YouTube Studio　核对频道|或者　X　核对账号|保持浏览器打开','yt'],
 ['在同一个浏览器打开 Buffer','回工作台点「连接平台」，找到第 02 块并点「前往 Buffer」。第一次使用在 Buffer 网站注册，已有账号就登录。密码和验证码只在对应官网输入。','@buffer','buffer'],
 ['找到新增频道入口','在 Buffer 顶部点 + New（新建），再选 Connect a New Channel（连接新频道）。已经连过账号时找 Connect New Channel。','Buffer · 频道管理|+ New　新建|*Connect a New Channel|连接新频道','add'],
 ['选择要运营的平台','选择 YouTube 或 X。跟着页面跳到对应官网。如果同一账号管理多个频道，选择准备发布游戏内容的那一个。','Buffer · 选择频道|*YouTube　选中游戏频道|X　选择对应账号|每个账号分别授权'],
 ['在官网核对，再同意','看清网站、头像、频道和申请的权限。确认无误才点同意或允许。回到 Buffer 后看频道列表，确认名字正确。','平台授权 · 不在此处登录|账号　Ember Coast（示例）|阅读申请的权限|*允许后返回 Buffer'],
 ['选择下一步','只想排时间？在 Buffer 创建帖子，选频道，上传 MP4、粘贴文案并存草稿。需要从工作台直接送草稿时，再看下一章。','Buffer · 两种方式|手动上传 → 新建帖子|*直传草稿 → 继续下一章|公开发布由你决定','buffer']
 ]},
{
 id:'api',group:'把视频发出去',title:'连接 API，把草稿送到 Buffer',
 intro:'API 是让两个软件传东西的接口。这里用官网授权，叫 OAuth。全程只要把一个地址复制过去，再把一个公开编号复制回来。先完成上一章。',
 done:'工作台能看到正确的频道，Buffer 的 Drafts 里能找到刚才确认上传的草稿。',tip:'如果只有 API Key、只有保密应用、没有注册权限，或平台拒绝本机网址，请停在这里，改用上一章的手动上传。不要把 API Key、Client Secret、密码、令牌或验证码粘进工作台或聊天。',
 steps:[
 ['打开「连接平台」第 03 块','在安装好的工作台左边点「连接平台」，找到「授权此工作台创建 Buffer 草稿」。点「怎么连接 API？点开跟着做」。只在练习时使用下方示例。','@api','connect'],
 ['把本机地址复制出来','点「复制我的回调地址」。这是授权后把你送回工作台的地址。保留 http、端口号和最后的 /connect/buffer/callback。每个游戏可能不同，不要抄视频里的数字。','@redirect'],
 ['在 Buffer 找应用注册','保持工作台打开，另开同一浏览器的标签页。进入 Buffer 的 Settings（设置）→ API。找 OAuth 应用注册入口。只有 API Key 时不用创建密钥，改用手动上传。','Buffer · Settings|Settings　设置|API　接口|*OAuth 应用注册入口','api'],
 ['登记地址并保存','应用名可填 Launchroom。选择 Public（桌面公开客户端），找到 Redirect URI 或 Redirect URL，把刚才的地址整行粘进去并保存。如果页面不接受，别改成陌生网址。','Buffer · 登记公开应用|应用名　Launchroom|客户端类型　Public|*Redirect URI ← 本机回调地址','oauth'],
 ['复制公开编号 Client ID','保存后，在刚登记的应用信息里找到 Client ID。只复制这一项。Client Secret 是保密密钥，API Key 是另一种凭证，两个都不要拿来填。','Buffer · 应用信息|*Client ID　复制公开编号|Client Secret　不要复制|API Key　不要复制'],
 ['粘贴回工作台','切回工作台，在「公开编号 Client ID」框里粘贴。点「去 Buffer 授权」。如果发行版本已经配置好编号，直接点授权即可。','@client'],
 ['看清官网申请的权限','核对是 Buffer 的授权页、自己的账号以及读写帖子和上传素材等权限。愿意授权才点同意，浏览器会返回工作台。出现正确频道名才算成功。','Buffer · 官网授权|核对账号与申请的权限|*同意后自动返回工作台|确认频道名'],
 ['看片页确认上传','在「运营总览」打开成片，展开 X 或 YouTube Shorts。选择正确频道，确认文件不超过 100 MiB。勾选上传确认，点「存为 Buffer 草稿」。这一步会把素材传到该账号。','@draft','review'],
 ['到草稿箱核对','回 Buffer，选同一频道，打开 Drafts（草稿箱）。看到内容后先检查，再决定发布或排期。若结果不明先检查草稿箱，避免重复。连接最长保留一小时，服务重启后需重新授权。','Buffer · 核对结果|选择刚才的频道|*Drafts　草稿箱|核对视频和文字再发布','buffer']
 ]},
{
 id:'steam',group:'看宣传效果',title:'哪条视频带来了愿望单？',
 intro:'Steamworks 是游戏开发者后台。UTM 是给链接加的来源标记，CSV 是导出的表格文件。这里导入报表，不用找 Steam API 密钥。',
 done:'「营销分析」里能切换日期，看到渠道、访问和愿望单。只统计能归到这些链接的结果。',tip:'没看到「UTM 分析」？向游戏后台管理员申请「查看营销流量数据」。报表为空就检查日期、来源和表头。最近的转化还可能变化。',
 steps:[
 ['先准备一条能认出来源的链接','打开「追踪链接」。选 youtube_shorts，活动名称填 demo_week，内容编号填 clip_01，点「生成追踪链接」。用看片页自动生成的链接也可以。','@tracking','tracking'],
 ['把完整链接放到对应渠道','从 https 开始复制，问号后面也要保留。放到平台允许使用链接的位置。下一条视频换一个内容编号，例如 clip_02。','@url'],
 ['登录自己的 Steamworks','点「连接平台」第 01 块的「打开 Steamworks」。在官网完成登录和 Steam Guard 验证，选择和工作台相同的游戏。','@steam','steam'],
 ['进入「UTM 分析」','在游戏后台找「营销与曝光」→「UTM 分析」。切换到发帖之后的日期范围。英文界面找 Marketing & Visibility → UTM Analytics。','Steamworks · 游戏后台|营销与曝光|*UTM 分析　UTM Analytics|选择宣传日期','steamHelp'],
 ['下载含日期的 CSV','点下载或导出 CSV。选择带日期、按日统计的表格，保留原始表头。别选按国家或地区汇总的文件。可按 Ctrl + J 查看下载位置。','Steamworks · 报表|选择日期范围|*CSV　含日期的每日数据|保留原始表头'],
 ['把表格放回工作台','切回「连接平台」，在第 01 块点「选择文件」，选刚才的 .csv，然后点「导入并查看」。不用上传截图，也不用填写账号密码。','@import','connect'],
 ['看哪个渠道值得继续做','打开「营销分析」，选择覆盖发帖日期的时间范围，比较「各渠道愿望单」。往下看「素材归因」，对照视频编号。曝光、社交点击、费用需单独导入。','@analytics','stats']
 ]},
{
 id:'docker',group:'按需加功能',title:'下载并启动 Docker Desktop',
 intro:'Docker Desktop 是让数据库和定时任务一起运行的电脑软件。准备使用高级版时，先装好它并让它运行，再打开 Launchroom 安装器。',
 done:'安装器显示绿色「Docker 引擎运行中」，最后「连接平台」页面出现 n8n 入口。',tip:'遇到 WSL、虚拟化或系统版本错误，先核对 Docker 官方系统要求，按其提示处理后重启。未启用高级版时不用处理这些组件。已经装好的工作区会保留原模式，请先备份，切勿为了重试随意更换 AppID。',
 steps:[
 ['先确认自己的电脑类型','按 Windows 键 + I，点「系统」→「系统信息」或「关于」，查看「系统类型」。常见 Intel 或 AMD 电脑选 x86_64；只有明确写着 ARM 的机器才看 Arm 选项。','Windows 设置 · 系统|系统信息 / 关于|*系统类型　基于 x64 的处理器|对应下载项　x86_64'],
 ['打开 Docker 官方下载页','点下面的官网按钮，核对地址栏是 docs.docker.com。普通 x64 电脑选 Docker Desktop for Windows - x86_64。先核对系统要求及适用的许可条件。','Docker 官网 · Windows|docs.docker.com|*Docker Desktop for Windows - x86_64|等待下载完成','docker'],
 ['运行刚下载的文件','按 Ctrl + J 找到 Docker Desktop Installer.exe，双击安装。按提示选择适合电脑的安装方式。通常可用默认 WSL 2 选项。需要重启时先重启。','Windows · 下载记录|Ctrl + J|*Docker Desktop Installer.exe|依提示安装或重启'],
 ['从开始菜单打开 Docker','按 Windows 键，输入 Docker Desktop，打开它。首次使用时阅读许可和欢迎页，按自己的情况处理。安装完成后仍需启动程序。','Windows · 开始菜单|搜索　Docker Desktop|*Docker Desktop　打开|等待引擎启动'],
 ['等到引擎运行中','保持 Docker Desktop 开启。看到 Engine running 或同义的运行中状态，再继续。若提示使用 Windows 容器，请切换到 Linux 容器。','Docker Desktop · 状态|Starting　仍在启动|*Engine running　可以继续|使用 Linux 容器'],
 ['再运行我们的安装器','双击 Launchroom-Setup.exe，填自己的游戏信息。第 2 步勾选「使用 Docker Desktop」，需要本机 AI 再勾第二项。点下一步。','@advanced','setup'],
 ['检查绿色对勾','工具检测页未就绪就点「打开 Docker」，等待后点「重新检测」。看到绿色「Docker 引擎运行中」再点「安装并打开」。首次下载镜像可能较久，别另开同一个安装器。','@ready'],
 ['以后先开 Docker','看到「可以开始创作了」即可。以后开机后，先等 Docker 运行，再双击桌面的 Launchroom 图标。需要自动任务就继续下一章。','@finish']
 ]},
{
 id:'n8n',group:'按需加功能',title:'用 n8n 跑第一次自动任务',
 intro:'n8n 是随 Docker 高级版一起部署的自动任务工具。一组排好顺序的操作叫工作流。先用检查任务试跑，不需要自己复制数据库密码。',
 done:'任务列表出现 8 个模板，04 检查任务运行成功。导入后默认都没有自动执行。',tip:'本机工作台和 n8n 的地址不同。请从自己的连接页打开，别照抄别人截图里的数字。看不到入口通常是基础版。测试失败先确认 Docker 没有关掉。',
 steps:[
 ['从连接页打开 n8n','打开工作台「连接平台」，拉到最下面点 n8n。这个链接由工作台生成，无需再下载。不要在演示页面建立真实账号。','@n8n','connect'],
 ['建立本机管理员','首次进入，在本机 n8n 页面按提示创建自己的管理员。记好登录方式。这个账号只用于你部署的 n8n，别填 Steam 密码。','本机 n8n · 首次使用|浏览器地址　localhost|*创建自己的管理员账号|进入工作流列表'],
 ['导入配好的任务','双击桌面 Launchroom 图标，回到「可以开始创作了」窗口，点「导入工作流」。已建好管理员再确认。内部 API 和数据库连接由启动器在本机配置。','启动器 · Docker 版|可以开始创作了|*导入工作流|确认已创建本地管理员'],
 ['试跑 Infra Smoke Test','回到 n8n 刷新，在 Workflows（工作流）列表搜索 Infra Smoke Test。打开后点执行工作流，查看各节点是否成功。导入只做一次。','n8n · Workflows|刷新任务列表|*Infra Smoke Test|Execute workflow　执行'],
 ['按需启用定时任务','先检查时区和执行时间，逐个试跑。Daily Scan 扫描素材，Weekly Report 生成周报，Daily Tracking 导入数据。确认效果后，只启用需要的任务。启用定时任务也不会自动公开发帖。','n8n · 任务选择|Daily Scan　扫描素材|*Weekly Report　生成周报|Daily Tracking　导入数据','n8n']
 ]},
{
 id:'ai',group:'按需加功能',title:'让本机 AI 看图写文案',
 intro:'Ollama 是在电脑上运行 AI 模型的工具。基础版根据游戏资料写英文文案；要分析画面，再选择这个功能。模型需要额外下载数 GB 文件。',
 done:'安装后试用一张图片，看片页能显示生成的英文文案。检查是否有模板回退提示。',tip:'画面分析失败时先检查 Ollama 有没有启动、模型有没有下载完整和硬盘空间是否足够。不要为了连通而把本机模型地址开放给公网。',
 steps:[
 ['下载安装 Ollama','点下方官网按钮，选择 Windows 下载项，打开安装文件完成安装。保持网络畅通，留足模型所需磁盘空间。','Ollama 官网 · Windows|ollama.com/download/windows|*Download for Windows|运行安装程序','ollama'],
 ['打开 Ollama','从开始菜单搜索 Ollama 并打开，保持它在后台运行。普通本机用户不需要另买云服务或把素材发到聊天里。','Windows · 开始菜单|搜索 Ollama|*打开 Ollama|保持运行'],
 ['勾选第二项','首次安装工作台时，在「选择本机功能」页勾选「启用本机 AI 看图与英文文案」。只用 AI 不必同时勾选 Docker。','@ai'],
 ['等模型准备完成','点「安装并打开」。安装器会下载 qwen2.5vl:3b。若网络中断，等服务和网络恢复后用原游戏编号再试。','安装进度 · 本机 AI|Ollama 已启动|*qwen2.5vl:3b　下载模型|等待工作台打开'],
 ['用一张截图检查','到「素材库」上传一张画面清楚的游戏截图并处理。检查英文文案提到的角色、玩法、上线日期是否属实。看到模板提示说明这次没有用视觉模型。','@assets','sample']
 ]},
{
 id:'discord',group:'按需加功能',title:'Discord 社区机器人',
 intro:'这是可选的开发者功能。它能回答已确认的问题、收集反馈。只在 Discord 发一条宣传消息时，自己把视频和文案发到允许宣传的频道即可。',
 done:'在自己的测试服务器中能找到 /help，提交测试反馈后可在工作台「社区反馈」核对。',tip:'机器人需要在本机运行。没有服务器管理权限就先联系管理员。如果令牌泄露，在 Discord 开发者后台重置。不要把个人账号密码、Bot Token 或 .env 发给任何人。',
 steps:[
 ['先创建自己的机器人','登录 Discord 开发者页面，点 New Application，输入游戏名并创建。打开 Bot 项，按官网指引配置机器人。先用自己的测试服务器。','Discord · Developer Portal|Applications|*New Application|Bot　机器人','discord'],
 ['把它邀请到测试服务器','在 Installation 中配置服务器安装 Guild Install，选 bot 和 applications.commands。只授予需要的查看频道、发送消息等权限。用安装链接选择自己的服务器并确认。','Discord · Installation|Guild Install|*bot + applications.commands|Install Link　邀请至服务器','botHelp'],
 ['找两个编号','在 Discord 用户设置里打开「高级」→「开发者模式」。右键服务器图标复制服务器 ID，右键自己的头像复制用户 ID。它们分别识别测试服务器和管理员。','Discord · 用户设置|高级 → 开发者模式|*复制服务器 ID|复制用户 ID','ids'],
 ['准备本地启动程序','点启动器「打开文件夹」。在文件夹空白处右键打开终端。按本章下方命令区逐行执行，前两行只需做一次。工作台要保持运行。','本机 · 游戏工作区|打开文件夹|*在此处打开 PowerShell|运行下方准备命令'],
 ['只在本机输入机器人令牌','回 Developer Portal → Bot 获取自己应用的令牌。执行下面的启动命令后，只在本机 PowerShell 的隐藏输入提示粘贴。别把它填在 Buffer 的 Client ID 栏。','Discord · Bot|在官网管理机器人令牌|*只在本机隐藏输入框填写|不要截图或分享'],
 ['在测试频道检查','保持终端运行。在测试频道输入 /help，再用 /feedback 提交一条测试建议。回工作台点「社区反馈」。若要改问答，先核对 bot/community.json 里的示例，保存后重新启动机器人。','@feedback']
 ]}
];
