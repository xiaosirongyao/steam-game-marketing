param([Parameter(Mandatory=$true)][string]$Source,[string]$Chapter='*')
$ErrorActionPreference='Stop'
$target=[IO.Directory]::CreateDirectory((Join-Path $PSScriptRoot '..\docs\start\media')).FullName
$exe=(Get-Command ffmpeg.exe).Source
$chapters=@('install','clip','manual','buffer','api','steam','docker','n8n','ai','discord')
foreach($id in $chapters){
 if($id -notlike $Chapter){continue}
 $folder=Join-Path $Source $id
 $seq=Join-Path $folder 'movie.ffconcat'
 if(!(Test-Path -LiteralPath $seq)){throw "Missing $id frames"}
 $seconds=7*((Get-Content -LiteralPath $seq | Where-Object {$_ -eq 'duration 6.28'}).Count)
 if(!$seconds){throw "Empty timeline"}
 $dest=Join-Path $target "$id.mp4"
 & $exe -hide_banner -loglevel error -y -f concat -safe 1 -i $seq -t $seconds -an -vf 'fps=25,format=yuv420p' -c:v libx264 -preset veryfast -threads 4 -crf 17 -movflags +faststart $dest
 if($LASTEXITCODE){throw "Video encoding failed: $id"}
 & $exe -hide_banner -loglevel error -y -i (Join-Path $folder 's0-9.png') -frames:v 1 -q:v 3 -vf 'scale=960:-2' (Join-Path $target "$id.jpg")
 if($LASTEXITCODE){throw "Poster failed: $id"}
 if($id -eq 'api'){
  & $exe -hide_banner -loglevel error -y -f concat -safe 1 -i (Join-Path $folder 'gif.ffconcat') -filter_complex '[0:v]scale=920:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=192[p];[b][p]paletteuse=dither=bayer:bayer_scale=3' -fps_mode vfr -loop 0 (Join-Path $target 'buffer-api.gif')
  if($LASTEXITCODE){throw 'GIF encoding failed'}
 }
 Write-Output "$id $((Get-Item $dest).Length)"
}
