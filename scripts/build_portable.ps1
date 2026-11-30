<#
.SYNOPSIS
  Build the portable Kanga folder (and optionally a zip) - copy it to any USB drive and run Kanga.exe.

.DESCRIPTION
  Output layout (everything Kanga needs, nothing installed on the host):
    Kanga\
      Kanga.exe            launcher (C#, built with the csc.exe that ships with Windows)
      README.txt
      app\runtime\         embedded CPython + all Python dependencies
      app\kanga\           application code
      app\web\dist\        user interface
      app\bin\llama\       llama.cpp (Vulkan)       - text models
      app\bin\sd\          stable-diffusion.cpp     - image models
      app\bin\browser\     Chromium shared by you and the AI agent
      app\bin\ffmpeg\      ffmpeg for the video studio
      models\  data\       empty; filled by the app (or pre-filled with -Models)

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\build_portable.ps1 -Zip
  powershell -ExecutionPolicy Bypass -File scripts\build_portable.ps1 -Out E:\Kanga   # straight onto a USB drive
#>
param(
  [string]$Out = (Join-Path $env:LOCALAPPDATA "Kanga-build\Kanga"),
  [string]$PythonVersion = "3.12.10",
  [string]$LlamaBuild = "b12780",
  [string]$FfmpegBranch = "n9.0",
  [switch]$Zip,
  [switch]$SkipEngines
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Cache = Join-Path (Split-Path -Parent $Out) "cache"
$Version = (Select-String -Path "$Root\kanga\__init__.py" -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
function Step($t) { Write-Host "`n==> $t" -ForegroundColor Cyan }
function Fetch($url, $file) {
  if (-not (Test-Path $file)) { Invoke-WebRequest $url -OutFile "$file.part" -UseBasicParsing; Move-Item "$file.part" $file -Force }
}

Step "Kanga $Version -> $Out"
if (Test-Path $Out) { Remove-Item "\\?\$Out" -Recurse -Force }
New-Item -ItemType Directory -Force $Out, $Cache | Out-Null
$App = Join-Path $Out "app"

# --- UI ----------------------------------------------------------------------------
Step "Web UI"
$Npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $Npm) { throw "npm.cmd not found - install Node.js 20+" }
Push-Location "$Root\web"
& $Npm ci --no-audit --no-fund; if ($LASTEXITCODE) { throw "npm ci failed" }
& $Npm run build; if ($LASTEXITCODE) { throw "web build failed" }
Pop-Location

# --- Python ------------------------------------------------------------------------
Step "Embedded Python $PythonVersion"
$PyZip = Join-Path $Cache "python-$PythonVersion-embed-amd64.zip"
Fetch "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" $PyZip
$Runtime = Join-Path $App "runtime"
Expand-Archive $PyZip -DestinationPath $Runtime -Force
$Short = ($PythonVersion -split "\.")[0..1] -join ""
@("python$Short.zip", ".", "Lib\site-packages", "..", "import site") | Set-Content -Encoding ascii "$Runtime\python$Short._pth"

Step "Python dependencies"
$env:UV_LINK_MODE = "copy"
uv pip install --target "$Runtime\Lib\site-packages" --python-version ($PythonVersion -replace "\.\d+$", "") `
  --python-platform x86_64-pc-windows-msvc `
  "fastapi>=0.115" "uvicorn>=0.30" "requests>=2.31" "cryptography>=42" "numpy>=1.26" `
  "sherpa-onnx==1.12.40" "pypdf>=4" "pywebview>=5.0" "playwright==1.65.2"
if ($LASTEXITCODE) { throw "dependency install failed" }

# --- application -------------------------------------------------------------------
Step "Application"
Copy-Item "$Root\kanga" "$App\kanga" -Recurse
New-Item -ItemType Directory -Force "$App\web" | Out-Null
Copy-Item "$Root\web\dist" "$App\web\dist" -Recurse
Copy-Item "$Root\assets" "$App\assets" -Recurse
Get-ChildItem $App -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
& "$Runtime\python.exe" -m compileall -q "$App\kanga" | Out-Null

# --- native engines ----------------------------------------------------------------
function Install-Release($repo, $pattern, $dest, $tag) {
  $api = if ($tag) { "https://api.github.com/repos/$repo/releases/tags/$tag" } else { "https://api.github.com/repos/$repo/releases?per_page=5" }
  try {
    $data = Invoke-RestMethod $api -UseBasicParsing
  } catch {
    # GitHub API refused (rate limit, offline): use the newest matching download in the cache.
    $cached = Get-ChildItem $Cache -File | Where-Object { $_.Name -match $pattern -and (-not $tag -or $_.Name -like "*$tag*") } |
      Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $cached) { throw }
    Write-Host "    GitHub API unavailable - using cached $($cached.Name)"
    Expand-Archive $cached.FullName -DestinationPath $dest -Force
    $name = if ($tag) { $tag } else { $cached.BaseName }
    Set-Content -Path "$dest\BUILD" -Value $name -Encoding ascii
    return $name
  }
  $releases = @($data)
  foreach ($r in $releases) {
    $asset = $r.assets | Where-Object { $_.name -match $pattern } | Select-Object -First 1
    if ($asset) {
      $zip = Join-Path $Cache $asset.name
      Fetch $asset.browser_download_url $zip
      Expand-Archive $zip -DestinationPath $dest -Force
      Set-Content -Path "$dest\BUILD" -Value $r.tag_name -Encoding ascii
      return $r.tag_name
    }
  }
  throw "no asset matching $pattern in $repo"
}
if (-not $SkipEngines) {
  Step "llama.cpp $LlamaBuild (Vulkan)"
  Install-Release "ggml-org/llama.cpp" "bin-win-vulkan-x64\.zip$" "$App\bin\llama" $LlamaBuild | Out-Null
  Step "stable-diffusion.cpp (Vulkan)"
  Install-Release "leejet/stable-diffusion.cpp" "bin-win-vulkan-x64\.zip$" "$App\bin\sd" "" | Out-Null
}

# --- zero host dependencies --------------------------------------------------------
# The engines link against the Visual C++ runtime, which a clean Windows does not
# have. Microsoft allows app-local deployment of these redistributable DLLs, so
# ship them next to each engine (vulkan-1.dll comes with GPU drivers; without it
# the engines fall back to their CPU backends).
if (-not $SkipEngines) {
  Step "Visual C++ runtime (app-local)"
  $Crt = "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_atomic_wait.dll", "msvcp140_codecvt_ids.dll",
         "vcruntime140.dll", "vcruntime140_1.dll", "vcomp140.dll", "concrt140.dll"
  foreach ($dir in "$App\bin\llama", "$App\bin\sd") {
    foreach ($dll in $Crt) {
      $source = Join-Path "$env:WINDIR\System32" $dll
      if ((Test-Path $source) -and -not (Test-Path (Join-Path $dir $dll))) { Copy-Item $source $dir }
    }
  }
}

# --- ffmpeg (video studio) -----------------------------------------------------------
# Static GPL build from FFmpeg-Builds (the build ffmpeg.org links to for Windows).
# Only ffmpeg.exe and its licence are shipped; Kanga runs it as a separate program.
if (-not $SkipEngines) {
  Step "ffmpeg $FfmpegBranch"
  $FfZip = Join-Path $Cache "ffmpeg-$FfmpegBranch-win64-gpl.zip"
  Fetch "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/latest/ffmpeg-$FfmpegBranch-latest-win64-gpl-$($FfmpegBranch.TrimStart('n')).zip" $FfZip
  $FfTmp = Join-Path $Cache "ffmpeg-extract"
  if (Test-Path $FfTmp) { Remove-Item $FfTmp -Recurse -Force }
  Expand-Archive $FfZip -DestinationPath $FfTmp -Force
  New-Item -ItemType Directory -Force "$App\bin\ffmpeg" | Out-Null
  $FfRoot = Get-ChildItem $FfTmp -Directory | Select-Object -First 1
  Copy-Item "$($FfRoot.FullName)\bin\ffmpeg.exe" "$App\bin\ffmpeg\ffmpeg.exe"
  Copy-Item "$($FfRoot.FullName)\LICENSE.txt" "$App\bin\ffmpeg\LICENSE.txt"
  Remove-Item $FfTmp -Recurse -Force
}

# --- shared browser (Chromium for you and the agent) --------------------------------
# Playwright's own Chromium build, without the headless shell: the agent drives a
# normal visible window, so the user can watch and take over at any time.
if (-not $SkipEngines) {
  Step "Browser (Chromium)"
  $BrowserCache = Join-Path $Cache "pw-browsers"
  $env:PLAYWRIGHT_BROWSERS_PATH = $BrowserCache
  & "$Runtime\python.exe" -m playwright install --no-shell chromium
  if ($LASTEXITCODE) { throw "browser install failed" }
  Remove-Item Env:PLAYWRIGHT_BROWSERS_PATH
  New-Item -ItemType Directory -Force "$App\bin\browser" | Out-Null
  Get-ChildItem $BrowserCache -Directory | Where-Object { $_.Name -like "chromium-*" -or $_.Name -like "ffmpeg-*" } |
    ForEach-Object { Copy-Item $_.FullName "$App\bin\browser\$($_.Name)" -Recurse -Force }
}

# --- drive skeleton + launcher -----------------------------------------------------
Step "Launcher and folders"
foreach ($d in "models\llm", "models\voice", "models\stt", "models\image\diffusion_models", "models\image\checkpoints",
               "models\image\text_encoders", "models\image\vae", "models\image\loras", "data") {
  New-Item -ItemType Directory -Force (Join-Path $Out $d) | Out-Null
}
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe `
  /win32icon:"$Root\assets\icon.ico" /reference:System.Windows.Forms.dll /out:"$Out\Kanga.exe" "$Root\launcher\Kanga.cs" | Out-Null
if (-not (Test-Path "$Out\Kanga.exe")) { throw "launcher build failed" }
Copy-Item "$Root\LICENSE" "$Out\LICENSE.txt"
Copy-Item "$Root\docs\README-drive.txt" "$Out\README.txt"

Step "Smoke test"
$env:KANGA_ROOT = $Out
& "$Runtime\python.exe" -c "import kanga.api, sherpa_onnx, webview, playwright.sync_api; from kanga import paths, video; assert video.available() or '$SkipEngines' == 'True', 'ffmpeg missing'; print('ok', paths.ROOT, paths.WEB_DIR.is_dir())"
if ($LASTEXITCODE) { throw "smoke test failed" }
Remove-Item Env:\KANGA_ROOT
Remove-Item "$Out\data\*" -Recurse -Force -ErrorAction SilentlyContinue

$size = (Get-ChildItem $Out -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("`nPortable Kanga ready: {0}  ({1:N0} MB)" -f $Out, $size) -ForegroundColor Green

if ($Zip) {
  Step "Zip"
  $ZipFile = Join-Path (Split-Path -Parent $Out) "Kanga-$Version-portable-win64.zip"
  if (Test-Path $ZipFile) { Remove-Item $ZipFile }
  # .NET zip: faster than Compress-Archive and handles the large browser tree
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  [IO.Compression.ZipFile]::CreateFromDirectory($Out, $ZipFile, [IO.Compression.CompressionLevel]::Optimal, $true)
  Write-Host "Zip: $ZipFile" -ForegroundColor Green
}
