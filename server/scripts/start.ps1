$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

$py = Join-Path $Root "vendor\index-tts\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "Run setup.bat first."
    exit 1
}

$env:PYTHONPATH = $Root
if (-not $env:FIC_NARRATOR_HOST) { $env:FIC_NARRATOR_HOST = "0.0.0.0" }
if (-not $env:FIC_NARRATOR_PORT) { $env:FIC_NARRATOR_PORT = "8787" }
if (-not $env:FIC_NARRATOR_OPEN_BROWSER) { $env:FIC_NARRATOR_OPEN_BROWSER = "1" }
if (-not $env:FIC_NARRATOR_TTS) { $env:FIC_NARRATOR_TTS = "indextts" }

Write-Host "Starting Fic Narrator. The desktop window opens at http://127.0.0.1:$($env:FIC_NARRATOR_PORT)"
& $py -m ficnarrator
