using System;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using System.Drawing;
using System.Diagnostics;
using System.Reflection;
using System.Web.Script.Serialization;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Linq;
using System.Runtime.InteropServices;

class Setup : Form {
 [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
 static string home=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Launchroom");
 static string Desktop=Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
 string appId="",root="",py=""; bool en=false,busy=false;
 int stage=0;
 TextBox title=new TextBox(),steam=new TextBox(),tagline=new TextBox(),status=new TextBox();
 CheckBox docker=new CheckBox(),ai=new CheckBox();
 Panel body=new Panel();
 Button next,back,lang,tutorial;
 Label head,step;
 const string TutorialUrl="https://xiaosirongyao.github.io/steam-game-marketing/start/";
 const string DockerUrl="https://docs.docker.com/desktop/setup/install/windows-install/";
 static readonly Color red=Color.FromArgb(180,30,39);
 Color purple=Color.FromArgb(91,72,224);
 string T(string cn,string us){return en?us:cn;}
 Label TextAt(Control parent,string text,int x,int y,int w,int h,float size,bool bold){
  var l=new Label{UseMnemonic=false,Text=text,Font=new Font("Microsoft YaHei UI",size,bold?FontStyle.Bold:FontStyle.Regular),ForeColor=Color.FromArgb(36,42,68),AutoEllipsis=true};
  l.SetBounds(x,y,w,h);parent.Controls.Add(l);return l;
 }
 Button Btn(Control parent,string text,int x,int y,int w,bool main,Action click){
  Button b=new Button{UseMnemonic=false,Text=text,BackColor=main?purple:Color.FromArgb(241,240,253),ForeColor=main?Color.White:purple,Cursor=Cursors.Hand,FlatStyle=FlatStyle.Flat};
  b.FlatAppearance.BorderSize=0;b.SetBounds(x,y,w,38);parent.Controls.Add(b);
  b.Click+=(sender,e)=>{try{click();}catch(Exception ex){Alert(ex.Message);}};return b;
 }
 void Alert(string msg){MessageBox.Show(this,msg,"Launchroom",MessageBoxButtons.OK,MessageBoxIcon.Information);}
 void Field(TextBox box,int y,string label){
  TextAt(body,label,0,y,650,26,10,true);box.SetBounds(1,y+27,653,32);body.Controls.Add(box);
 }
 void Check(CheckBox c,int y,string text){c.Text=text;c.SetBounds(0,y,650,38);body.Controls.Add(c);}
 static void Browse(string url){Process.Start(new ProcessStartInfo(url){UseShellExecute=true});}
 void Status(string msg){
  if(IsDisposed||!IsHandleCreated)return;
  if(InvokeRequired){BeginInvoke(new Action<string>(Status),msg);return;}
  status.AppendText(msg+Environment.NewLine);
 }
 public Setup(string[] args){
  Text="Launchroom · Steam Marketing Studio";
  Font=new Font("Microsoft YaHei UI",10); BackColor=Color.White;AutoScaleMode=AutoScaleMode.None;
  ClientSize=new Size(728,578); FormBorderStyle=FormBorderStyle.FixedSingle; MaximizeBox=false;StartPosition=FormStartPosition.CenterScreen;
  Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
  TextAt(this,"◩  Launchroom",34,22,370,36,16,true).ForeColor=purple;
  tutorial=Btn(this,"新手视频 ↗",400,19,150,false,()=>Browse(TutorialUrl));
  lang=Btn(this,"English",571,19,120,false,()=>{en=!en;Render();});
  step=TextAt(this,"",35,69,600,24,10,true);step.ForeColor=purple;
  head=TextAt(this,"",32,95,675,47,18,true);
  body.SetBounds(35,148,665,337);Controls.Add(body);
  back=Btn(this,"",35,511,138,false,()=>{stage=Math.Max(0,stage-1);Render();});
  next=Btn(this,"",473,511,218,true,Next);
  status.Multiline=true;status.ReadOnly=true;status.ScrollBars=ScrollBars.Vertical;status.BackColor=Color.FromArgb(245,246,250);
  steam.MaxLength=180;title.MaxLength=90;tagline.MaxLength=170;ai.Checked=false;
  FormClosing+=(s,e)=>{if(busy)e.Cancel=true;};
  if(args.Length>=2&&Regex.IsMatch(args[1],@"^[1-9]\d{0,9}$")&&(args[0]=="--open"||args[0]=="--stop")){
    appId=args[1];root=Path.Combine(home,appId);stage=3;
    if(File.Exists(Path.Combine(root,".en")))en=true;
    Shown+=(s,e)=>Launch(args[0]=="--stop");
  }
  Render();
 }
 void Render(){
  body.Controls.Clear();tutorial.Text=T("新手视频 ↗","Guide · 中文 ↗");lang.Text=T("English","中文");back.Text=T("上一步","Back");back.Visible=stage>0&&stage<3;next.Visible=true;
  step.Text=stage<4?("0"+(stage+1)+"    /    04    ━━━━━━━"):"✓   READY";
  next.Text=T("下一步   →","Continue   →");
  if(stage==0){
   head.Text=T("先认识一下你的游戏","Tell us about your game");
   Field(title,0,T("游戏名（建议用商店英文名）","Game name  ·  as shown on Steam"));Field(steam,76,T("Steam 商店链接或数字 AppID","Steam store URL or numeric AppID"));
   Field(tagline,152,T("一句英文卖点（可选，仅使用真实玩法）","One factual English tagline  ·  optional"));
   TextAt(body,T("⚠ 用 Docker 高级版，必须先安装并启动 Docker Desktop！","Docker mode requires Docker Desktop to be installed and running."),0,224,655,32,11,true).ForeColor=red;
   TextAt(body,T("等引擎显示运行中，再继续。只剪视频、写文案可跳过。","Wait for the engine to run. Basic editing can skip Docker."),0,260,455,55,10,false);
   Btn(body,T("Docker 官方下载 ↗","Get Docker ↗"),463,259,185,false,()=>Browse(DockerUrl));
  }else if(stage==1){
   head.Text=T("选择本机功能","Choose your tools");
   Check(docker,0,T("使用 Docker Desktop · PostgreSQL + n8n（高级，可选）","Docker Desktop · PostgreSQL + n8n  (advanced, optional)"));
   TextAt(body,T("勾选前先打开 Docker Desktop，等引擎显示运行中。只剪辑和做文案，不用勾选。","Start Docker Desktop and wait for the engine before selecting this. Skip for local editing."),22,41,420,78,10,true).ForeColor=red;
   Btn(body,T("Docker 官方下载 ↗","Get Docker ↗"),463,47,185,false,()=>Browse(DockerUrl));
   Check(ai,125,T("启用本机 AI 看图与英文文案 · Ollama（可选）","Local vision and AI copy · Ollama  (optional)"));
   TextAt(body,T("将下载 qwen2.5vl:3b 模型，需要数 GB 空间。未勾选时仍可自动选段、剪辑、制作封面和模板文案。","Downloads qwen2.5vl:3b (several GB). Without AI, cuts, covers and template copy still work."),22,169,613,74,10,false);
   TextAt(body,T("Buffer 和 Steamworks 均在浏览器授权或登录，安装完成后有逐步指引。","Use the browser for Buffer and Steamworks. A connection guide opens after installation."),0,250,640,67,10,true);
  }else if(stage==2){
   head.Text=T("检查工具并按需下载","Check prerequisites");
   Tool(0,"Python 3.12","Python.Python.3.12","https://www.python.org/downloads/windows/",FindPython()!="");
   if(docker.Checked){
    bool found=Find("docker")!="";
    if(!found)Tool(53,"Docker Desktop","Docker.DockerDesktop",DockerUrl,false);
    if(found){
     Btn(body,T("打开 Docker","Start Docker"),310,53,157,false,StartDesktop);
     Btn(body,T("官网 ↗","Official site ↗"),482,53,165,false,()=>Browse(DockerUrl));
     var state=TextAt(body,T("检测引擎中…","Checking engine…"),0,60,306,36,10,true);
     CheckEngine(state);
    }
   }
   else Tool(53,"FFmpeg + FFprobe","Gyan.FFmpeg","https://ffmpeg.org/download.html#build-windows",Find("ffmpeg")!=""&&Find("ffprobe")!="");
   if(ai.Checked)Tool(106,"Ollama","Ollama.Ollama","https://ollama.com/download/windows",Find("ollama")!="");
   Btn(body,T("重新检测","Refresh"),0,165,133,false,()=>Render());
   if(docker.Checked)TextAt(body,T("先打开 Docker Desktop，等引擎运行后点「重新检测」。安装过程中保持 Docker 开启。","Open Docker Desktop. Wait until the engine is running, select Refresh and keep Docker open."),148,164,498,66,9,true).ForeColor=red;
   else TextAt(body,T("先安装缺少的组件。可用 WinGet 或前往官网，安装后点重新检测。","Install missing tools via WinGet or official sites. Refresh after manual setup."),148,164,498,61,9,false);
   TextAt(body,T("点击安装将从 PyPI 或 Docker 下载组件，创建桌面图标并打开浏览器。","Install downloads dependencies from PyPI or Docker, creates a shortcut and opens your browser.")+"\r\n"+root,0,235,652,95,9,false);
   next.Text=T("安装并打开   →","Install & open   →");
  }else if(stage==3){
   head.Text=T("正在准备工作台","Preparing your workspace");status.SetBounds(0,0,652,316);body.Controls.Add(status);next.Visible=false;
  }else{
   head.Text=T("可以开始创作了","Your studio is ready");
   TextAt(body,T("桌面上的 Launchroom 图标可随时重新打开工作台。首次进入「连接平台」后，按网页中的步骤登录官网，或直接开始本地剪辑。","Use the Launchroom shortcut to return. Follow Connections to sign in on official sites or start editing locally."),0,0,640,92,11,false);
   Btn(body,T("打开文件夹","Open folder"),0,119,158,false,()=>Browse(root));
   Btn(body,T("重新打开","Reopen"),175,119,145,false,()=>Launch(false));
   Btn(body,T("停止本机服务","Stop services"),337,119,163,false,()=>Launch(true));
   TextAt(body,T("关闭本窗口会保留后台服务。再次双击桌面快捷方式可管理服务。","Closing this window leaves the studio running. Reopen the desktop shortcut to stop it."),0,194,624,90,10,false);
   if(File.Exists(Path.Combine(root,".env")) && File.ReadAllLines(Path.Combine(root,".env")).Contains("STUDIO_ENGINE=docker")){
     Btn(body,T("导入工作流","Import workflows"),0,265,214,true,Seed);
   }
   next.Text=T("完成","Done");
  }
 }
 void Tool(int y,string label,string id,string url,bool found){
  TextAt(body,(found?"✓  ":"○  ")+label,0,y+7,306,36,11,true);
  if(!found)Btn(body,T("下载并安装","Use WinGet"),310,y,157,true,()=>Download(id,url));
  Btn(body,T("官网 ↗","Official site ↗"),482,y,165,false,()=>Browse(url));
 }
 static string Find(string name){
  var paths=new List<string>();
  foreach(var where in new[]{EnvironmentVariableTarget.Machine,EnvironmentVariableTarget.User,EnvironmentVariableTarget.Process}){
   paths.AddRange((Environment.GetEnvironmentVariable("PATH",where)??"").Split(';'));
  }
  string local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
  for(int i=12;i<=13;i++)paths.Insert(0,Path.Combine(local,"Programs","Python","Python3"+i));
  paths.Add(Path.Combine(local,"Programs","Ollama"));
  paths.Add(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),"Docker","Docker","resources","bin"));
  foreach(string raw in paths){
    string dir=Environment.ExpandEnvironmentVariables(raw.Trim().Trim('"'));
    if(!Path.IsPathRooted(dir)||(name=="python"&&dir.EndsWith("WindowsApps",StringComparison.OrdinalIgnoreCase)))continue;
    string exe=Path.Combine(dir,name+".exe");
    if(File.Exists(exe))return exe;
  }
  return "";
 }
 static string FindPython(){
  string path=Find("python");
  if(path=="")return "";
  var ver=FileVersionInfo.GetVersionInfo(path);
  if(ver.FileMajorPart==3&&ver.FileMinorPart>=11)return path;
  return "";
 }
 void StartDesktop(){
  string[] folders={Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData)};
  foreach(string folder in folders){
   foreach(string sub in new[]{@"Docker\Docker\Docker Desktop.exe",@"Programs\DockerDesktop\Docker Desktop.exe"}){
    var exe=Path.Combine(folder,sub);
    if(File.Exists(exe)){Browse(exe);return;}
   }
  }
  Alert(T("请从开始菜单打开 Docker Desktop。找不到时点官网下载安装。","Open Docker Desktop from Start. Use the official download if it is missing."));
 }
 // Never infer engine readiness from the presence of docker.exe alone.
 static string DockerOutput(string args){
  var exe=Find("docker");
  if(exe=="")return "";
  try{
   var psi=new ProcessStartInfo(exe,args){UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};
   using(var probe=Process.Start(psi)){
    var text=probe.StandardOutput.ReadToEndAsync();
    var errors=probe.StandardError.ReadToEndAsync();
    if(!probe.WaitForExit(6500)){try{probe.Kill();}catch{}return "";}
    if(probe.ExitCode!=0||!text.Wait(1000)||!errors.Wait(1000))return "";
    return text.Result.Trim();
   }
  }catch{return "";}
 }
 static int DockerState(){
  var os=DockerOutput("version --format {{.Server.Os}}");
  if(os=="")return 1;
  if(os!="linux")return 2;
  return DockerOutput("compose version --short")==""?3:0;
 }
 async void CheckEngine(Label state){
  int result=await Task.Run(()=>DockerState());
  if(IsDisposed||state.Parent!=body||stage!=2)return;
  state.Text=result==0?T("✓  Docker 引擎运行中","✓  Docker is running"):result==2?T("请切换到 Linux 容器","Switch to Linux containers"):result==3?T("缺少 Docker Compose","Compose missing"):T("Docker 引擎未就绪","Engine is not ready");
  state.ForeColor=result==0?Color.FromArgb(18,110,76):red;
 }
 string DockerHint(int result){
  if(result==2)return T("请在 Docker Desktop 中切换到 Linux 容器，再点重新检测。","Switch to Linux containers in Docker Desktop and check again.");
  if(result==3)return T("Docker Compose 不可用，请从官网更新 Docker Desktop。","Update Docker Desktop to get Docker Compose.");
  return T("Docker 引擎还没启动。\r\n1. 安装并打开 Docker Desktop。\r\n2. 等引擎显示运行中。\r\n3. 保持 Docker 开启，点「重新检测」后再安装或打开工作台。","Docker is not ready. Install and start Docker Desktop. Wait for the engine to run, leave it open, then retry.");
 }
 void Download(string id,string url){
  string winget=Find("winget");
  if(winget==""){Browse(url);return;}
  if(MessageBox.Show(this,T("通过 WinGet 安装 ","Install via WinGet: ")+id+T("？请查看安装界面并按提示完成。","? Follow the installer prompts."),"Launchroom",MessageBoxButtons.OKCancel)!=DialogResult.OK)return;
  var p=Process.Start(new ProcessStartInfo(winget,"install --exact --source winget --id "+id){UseShellExecute=true});
  if(p!=null){p.EnableRaisingEvents=true;p.Exited+=(s,e)=>{if(!IsDisposed&&IsHandleCreated)BeginInvoke(new Action(()=>{if(stage==2)Render();}));};}
 }
 void Next(){
  if(stage==4){Close();return;}
  if(stage==0){
   docker.Enabled=ai.Enabled=true;
   var m=Regex.Match(steam.Text.Trim(),@"^(?:https?://store\.steampowered\.com/app/)?([1-9][0-9]{0,9})(?:/.*|\?.*)?$",RegexOptions.IgnoreCase);
   uint value;if(!m.Success||!uint.TryParse(m.Groups[1].Value,out value)||String.IsNullOrWhiteSpace(title.Text)){Alert(T("请填写游戏名及有效 AppID。","Please enter the game name and a valid AppID."));return;}
   appId=m.Groups[1].Value;root=Path.Combine(home,appId);
   if(File.Exists(Path.Combine(root,".env"))){
    var cfg=File.ReadAllLines(Path.Combine(root,".env"));
    docker.Enabled=ai.Enabled=false;docker.Checked=cfg.Contains("STUDIO_ENGINE=docker");ai.Checked=cfg.Contains("AI_PROVIDER=ollama");stage=2;Render();return;
   }
  }
  if(stage==2){
   if(docker.Checked&&Find("docker")==""){Alert(DockerHint(1));Render();return;}
   if(FindPython()==""||(!docker.Checked&&(Find("ffmpeg")==""||Find("ffprobe")==""))||(docker.Checked&&Find("docker")=="")||(ai.Checked&&Find("ollama")=="")){
    Alert(T("请先安装所选工具，再点重新检测。","Install missing tools, then click Refresh."));Render();return;
   }
   Install();return;
  }
  stage++;Render();
 }
 public static void Extract(string folder){
  string basePath=Path.GetFullPath(folder)+Path.DirectorySeparatorChar;
  using(var zip=new ZipArchive(Assembly.GetExecutingAssembly().GetManifestResourceStream("studio"),ZipArchiveMode.Read)){
   foreach(var item in zip.Entries){
    string to=Path.GetFullPath(Path.Combine(folder,item.FullName));
    if(!to.StartsWith(basePath,StringComparison.OrdinalIgnoreCase))throw new IOException();
    Directory.CreateDirectory(Path.GetDirectoryName(to));
    if(!File.Exists(to))item.ExtractToFile(to);
    else if(item.FullName=="start.py" && !File.Exists(Path.Combine(folder,"Launchroom.exe"))){
     // Repair only the original interrupted install. Preserve customized scripts.
     using(var sha=System.Security.Cryptography.SHA256.Create()){
      string hash=BitConverter.ToString(sha.ComputeHash(File.ReadAllBytes(to))).Replace("-","");
      if(hash=="F4D3EF209F3A9C116AB7AFA7C55C0E3F6A2D7CCA783EC1E462C199BF92C1C531"){
       string tmp=to+"."+Guid.NewGuid().ToString("N");
       item.ExtractToFile(tmp);File.Replace(tmp,to,null);
      }
     }
    }
   }
  }
 }
 int Run(string args){
  var psi=new ProcessStartInfo(py,"-B -X utf8 start.py "+args){WorkingDirectory=root,CreateNoWindow=true,UseShellExecute=false,RedirectStandardError=true,RedirectStandardOutput=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
  psi.EnvironmentVariables["PATH"]=String.Join(";",new[]{"ffmpeg","ffprobe","docker","ollama"}.Select(Find).Where(v=>v!="").Select(Path.GetDirectoryName))+";"+Environment.GetEnvironmentVariable("PATH");
  using(var proc=new Process{StartInfo=psi}){
   proc.OutputDataReceived+=(s,e)=>{if(e.Data!=null)Status(e.Data);};proc.ErrorDataReceived+=(s,e)=>{if(e.Data!=null)Status(e.Data);};
   proc.Start();proc.BeginErrorReadLine();proc.BeginOutputReadLine();proc.WaitForExit();return proc.ExitCode;
  }
 }
 void Shortcut(){
  string target=Path.Combine(root,"Launchroom.exe");
  if(!File.Exists(target))File.Copy(Application.ExecutablePath,target);
  string file=Path.Combine(Desktop,"Launchroom - "+appId+".lnk");
  dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
  dynamic lnk=shell.CreateShortcut(file);
  if(File.Exists(file)&&lnk.TargetPath!=target)throw new IOException("Shortcut already in use: "+file);
  lnk.TargetPath=target;lnk.Arguments="--open "+appId;lnk.WorkingDirectory=root;lnk.IconLocation=target+",0";lnk.Save();
 }
 async void Seed(){
  if(busy||MessageBox.Show(this,T("已在 n8n 建立本机管理员？将导入未激活的工作流。","Have you set up the local n8n owner? Import inactive workflows now?"),"Launchroom",MessageBoxButtons.OKCancel)!=DialogResult.OK)return;
  busy=true;stage=3;Render();try{
   int code=await Task.Run(()=>Run("workflows"));
   Alert(code==0?T("完成，请刷新 n8n。","Imported. Refresh n8n."):T("未完成，请检查是否已导入及 n8n 是否已就绪。","Check whether n8n is ready or already configured."));
  }catch(Exception ex){Alert(ex.Message);}finally{busy=false;stage=4;Render();}
 }
 async void Install(){
  busy=true;stage=3;Render();lang.Enabled=false;
  try{
   py=FindPython();
   if(docker.Checked){
    int state=await Task.Run(()=>DockerState());
    if(state!=0){Alert(DockerHint(state));stage=2;return;}
   }
   var j=new JavaScriptSerializer().Serialize(new {name=title.Text.Trim(),appid=appId,tagline=tagline.Text.Trim(),lang=en?"en":"zh",docker=docker.Checked,ai=ai.Checked});
   Directory.CreateDirectory(root);Extract(root);
   if(!File.Exists(Path.Combine(root,".env")))File.WriteAllText(Path.Combine(root,"setup.json"),j,Encoding.UTF8);
   if(en)File.WriteAllText(Path.Combine(root,".en"),"1");
   int code=await Task.Run(()=>Run("install --profile setup.json"));
   if(code!=0){
    if(docker.Checked){
     int state=await Task.Run(()=>DockerState());
     Alert(state!=0?DockerHint(state):T("Docker 正在运行，组件下载或启动未完成。请检查网络、磁盘空间和端口，保持 Docker 开启后重试。","Docker is running. Check your connection, disk space and ports before retrying.")+"\r\n"+Tail());
     stage=2;return;
    }
    throw new Exception(T("安装未完成，请检查网络和所选工具。","Check your network and selected tools."));
   }
   Shortcut();stage=4;
  }catch(Exception ex){Alert(ex.Message+"\r\n"+Tail());stage=2;}
  finally{busy=false;lang.Enabled=true;Render();}
 }
 string Tail(){return status.Text.Substring(Math.Max(0,status.Text.Length-510));}
 async void Launch(bool stop){
  busy=true;stage=3;Render();
  try{
   if(File.Exists(Path.Combine(root,".env"))&&File.ReadAllLines(Path.Combine(root,".env")).Contains("STUDIO_ENGINE=docker")){
    int state=await Task.Run(()=>DockerState());
    if(state!=0)throw new Exception(DockerHint(state));
   }
   py=FindPython();if(py==""||await Task.Run(()=>Run(stop?"stop":"open"))!=0)throw new Exception(T("请重新运行安装器检查环境。","Reopen the installer to check your tools.")+"\r\n"+Tail());
   stage=4;
  }catch(Exception ex){Alert(ex.Message);stop=true;}
  finally{busy=false;if(stop)Close();else Render();}
 }
 [STAThread]static void Main(string[] args){
  if(args.Length==2&&args[0]=="--extract"&&!Directory.Exists(args[1])){Extract(args[1]);return;}
  SetProcessDPIAware();Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
  Application.Run(new Setup(args));
 }
}
