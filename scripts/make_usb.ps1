<#
.SYNOPSIS
  Turn a USB drive into a Kanga drive (simple root layout).

.DESCRIPTION
  Result on the drive:
      Kanga.exe          <- double-click (also leaves a desktop shortcut on each PC)
      BENI OKU - README.txt
      models\  data\     (visible)
      app\  autorun.inf  (hidden: program files, drive icon)
  Re-running updates the program and adds missing models; data\ (chats, gallery,
  vault, settings) is never touched. Format the drive as exFAT or NTFS first.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\make_usb.ps1 -Drive D: -ModelsFrom .portable\models
#>
param(
  [Parameter(Mandatory = $true)][string]$Drive,
  [string]$Build = "",
  [string]$ModelsFrom = "",
  [string[]]$Llm = @()
)

if (-not $Build) { $Build = Join-Path (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)) "..\kanga-release\Kanga" }
$ErrorActionPreference = "Stop"
$letter = $Drive.TrimEnd("\", ":")
$Root = "${letter}:"
$volume = Get-Volume -DriveLetter $letter
if ($volume.FileSystem -eq "FAT32") { throw "FAT32 cannot hold model files over 4 GB - use exFAT or NTFS." }
$Build = (Resolve-Path $Build).Path
if (-not (Test-Path "$Build\Kanga.exe")) { throw "No portable build at $Build - run scripts\build_portable.ps1 first." }

Write-Host "==> Program -> $Root\" -ForegroundColor Cyan
if (Test-Path "$Root\app") { attrib -h -s "$Root\app" | Out-Null }
robocopy "$Build\app" "$Root\app" /MIR /R:2 /W:2 /NFL /NDL /NJH /NP | Out-Null
Copy-Item "$Build\Kanga.exe" "$Root\Kanga.exe" -Force
Copy-Item "$Build\README.txt" "$Root\BENI OKU - README.txt" -Force
Copy-Item "$Build\LICENSE.txt" "$Root\app\LICENSE.txt" -Force
foreach ($dir in "models\llm", "models\voice", "models\stt", "models\image\diffusion_models", "models\image\checkpoints",
                 "models\image\text_encoders", "models\image\vae", "models\image\loras", "data") {
  New-Item -ItemType Directory -Force (Join-Path $Root $dir) | Out-Null
}

if ($ModelsFrom) {
  $ModelsFrom = (Resolve-Path $ModelsFrom).Path
  Write-Host "==> Models from $ModelsFrom" -ForegroundColor Cyan
  foreach ($group in "image", "voice", "stt") {
    robocopy "$ModelsFrom\$group" "$Root\models\$group" /E /XO /R:2 /W:2 /NFL /NDL /NJH /NP /XF *.part | Out-Null
  }
  $folders = if ($Llm.Count) { $Llm } else { (Get-ChildItem "$ModelsFrom\llm" -Directory).Name }
  foreach ($folder in $folders) {
    robocopy "$ModelsFrom\llm\$folder" "$Root\models\llm\$folder" /E /XO /R:2 /W:2 /NFL /NDL /NJH /NP /XF *.part | Out-Null
  }
}

# Drive icon + name in Explorer (Windows still honours these for USB drives;
# it no longer auto-runs anything, by design).
if (Test-Path "$Root\autorun.inf") { attrib -h -s -r "$Root\autorun.inf" | Out-Null }
Set-Content -Path "$Root\autorun.inf" -Encoding ascii -Value "[autorun]`r`nicon=Kanga.exe,0`r`nlabel=Kanga`r`n"
attrib +h +s "$Root\autorun.inf" | Out-Null
attrib +h "$Root\app" | Out-Null
Remove-Item "$Root\Kanga.cmd" -Force -ErrorAction SilentlyContinue  # old layout helper (never touch user data)

$used = (Get-ChildItem $Root -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum / 1GB
$free = (Get-Volume -DriveLetter $letter).SizeRemaining / 1GB
Write-Host ("`nKanga drive ready: {0} ({1:N1} GB used, {2:N1} GB free). Start: {0}\Kanga.exe" -f $Root, $used, $free) -ForegroundColor Green
