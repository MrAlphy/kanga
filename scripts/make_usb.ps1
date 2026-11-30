<#
.SYNOPSIS
  Put Kanga (and optionally models) onto a USB drive - Ventoy friendly.

.DESCRIPTION
  Copies a portable Kanga build into <Drive>\Kanga and adds "Kanga.cmd" to the
  drive root so it can be started with one double-click next to your ISOs.
  Ventoy's boot partition (VTOYEFI) and any ISO files are never touched.
  Re-running updates the app and adds missing models; chats, gallery, vault and
  settings in Kanga\data are always preserved.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\make_usb.ps1 -Drive D: -ModelsFrom .portable\models
#>
param(
  [Parameter(Mandatory = $true)][string]$Drive,
  [string]$Build = (Join-Path (Split-Path -Parent $PSScriptRoot) "..\kanga-release\Kanga"),
  [string]$ModelsFrom = "",
  [string[]]$Llm = @()
)

$ErrorActionPreference = "Stop"
$Drive = $Drive.TrimEnd("\", ":") + ":"
$volume = Get-Volume -DriveLetter $Drive.TrimEnd(":")
if ($volume.FileSystemLabel -eq "VTOYEFI") { throw "That is Ventoy's boot partition - use the large data partition instead." }
if ($volume.FileSystem -eq "FAT32") { throw "FAT32 cannot hold model files over 4 GB - use exFAT or NTFS." }
$Target = "$Drive\Kanga"
$Build = (Resolve-Path $Build).Path
if (-not (Test-Path "$Build\Kanga.exe")) { throw "No portable build at $Build - run scripts\build_portable.ps1 first." }

Write-Host "==> App  $Build -> $Target" -ForegroundColor Cyan
New-Item -ItemType Directory -Force $Target | Out-Null
# app\ is mirrored (old files removed); data\ and models\ are never deleted.
robocopy "$Build\app" "$Target\app" /MIR /R:2 /W:2 /NFL /NDL /NJH /NP | Out-Null
foreach ($file in "Kanga.exe", "README.txt", "LICENSE.txt") { Copy-Item "$Build\$file" $Target -Force }
foreach ($dir in "models\llm", "models\voice", "models\stt", "models\image\diffusion_models", "models\image\checkpoints",
                 "models\image\text_encoders", "models\image\vae", "models\image\loras", "data") {
  New-Item -ItemType Directory -Force (Join-Path $Target $dir) | Out-Null
}

if ($ModelsFrom) {
  $ModelsFrom = (Resolve-Path $ModelsFrom).Path
  Write-Host "==> Models from $ModelsFrom" -ForegroundColor Cyan
  foreach ($group in "image", "voice", "stt") {
    robocopy "$ModelsFrom\$group" "$Target\models\$group" /E /XO /R:2 /W:2 /NFL /NDL /NJH /NP /XF *.part | Out-Null
  }
  $folders = if ($Llm.Count) { $Llm } else { (Get-ChildItem "$ModelsFrom\llm" -Directory).Name }
  foreach ($folder in $folders) {
    robocopy "$ModelsFrom\llm\$folder" "$Target\models\llm\$folder" /E /XO /R:2 /W:2 /NFL /NDL /NJH /NP /XF *.part | Out-Null
  }
}

# One double-click from the drive root, next to the ISOs.
Set-Content -Path "$Drive\Kanga.cmd" -Encoding ascii -Value "@echo off`r`nstart `"`" `"%~dp0Kanga\Kanga.exe`" %*`r`n"

$used = (Get-ChildItem $Target -Recurse -File | Measure-Object Length -Sum).Sum / 1GB
$free = (Get-Volume -DriveLetter $Drive.TrimEnd(":")).SizeRemaining / 1GB
Write-Host ("`nKanga is on {0} ({1:N1} GB). Free space left: {2:N1} GB." -f $Target, $used, $free) -ForegroundColor Green
Write-Host "Start it with $Drive\Kanga.cmd or $Target\Kanga.exe"
