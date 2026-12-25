# Capture the packaged WinForms installer with a fictional profile. Never run its install action.
param([Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$folder=[IO.Directory]::CreateDirectory($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)).FullName
$assembly=[Reflection.Assembly]::LoadFile((Resolve-Path "$PSScriptRoot\..\dist\Launchroom-Setup.exe").Path)
$type=$assembly.GetType('Setup')
$flags=[System.Reflection.BindingFlags]'Instance,NonPublic,Public'
$form=$type.GetConstructors()[0].Invoke([object[]](,([string[]]@())))
function Set-LessonField([string]$key,$value){$type.GetField($key,$flags).SetValue($form,$value)}
function Get-LessonField([string]$key){$type.GetField($key,$flags).GetValue($form)}
try{
  $form.Opacity=0
  $form.ShowInTaskbar=$false
  $form.Show()
  Set-LessonField 'root' '…\Launchroom\123456'
  (Get-LessonField 'title').Text='Ember Coast'
  (Get-LessonField 'steam').Text='https://store.steampowered.com/app/123456/'
  foreach($name in 'profile','basic','advanced','tools','ready','finish'){
    $stage=@{profile=0;basic=1;advanced=1;tools=2;ready=2;finish=4}[$name]
    Set-LessonField 'stage' $stage
    (Get-LessonField 'docker').Checked=$name -in 'advanced','ready'
    $type.GetMethod('Render',$flags).Invoke($form,@())
    [System.Windows.Forms.Application]::DoEvents()
    if($name -eq 'ready'){
      for($k=0;$k -lt 70;$k++){
        [System.Windows.Forms.Application]::DoEvents()
        if(((Get-LessonField 'body').Controls.Text -join '') -match 'Docker 引擎运行中'){break}
        Start-Sleep -Milliseconds 150
      }
      if($k -eq 70){throw 'Docker is not running'}
    }
    $b=[Drawing.Bitmap]::new($form.Width,$form.Height)
    try{
      $form.DrawToBitmap($b,[Drawing.Rectangle]::new(0,0,$b.Width,$b.Height))
      $b.Save((Join-Path $folder "$name.png"),[Drawing.Imaging.ImageFormat]::Png)
    }finally{$b.Dispose()}
  }
}finally{$form.Dispose()}
