# Fic Narrator setup for Windows.
# Installs Git, uv, the pinned IndexTTS-2 runtime, CUDA PyTorch, ffmpeg,
# the IndexTTS-2 weights, and a desktop shortcut.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

# Includes the tail-fade fix for clipped endings (index-tts commit d9e41aa).
$IndexCommit = "d9e41aac89fd00b3d71497fddb287b7f24613712"
$Vendor = Join-Path $Root "vendor\index-tts"

function Refresh-Path {
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User") + ";" + (Join-Path $env:USERPROFILE ".local\bin")
}

function Find-Uv {
    Refresh-Path
    $cmd = Get-Command uv -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $local = Join-Path $env:USERPROFILE ".local\bin\uv.exe"
    if (Test-Path $local) { return $local }
    return $null
}

Write-Host "Fic Narrator setup"
Write-Host "Project: $Root"
Write-Host "Voice model: IndexTTS-2"

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "Git was not found. Trying winget..."
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install --id Git.Git -e --accept-source-agreements --accept-package-agreements
        Refresh-Path
    }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        Write-Host "Install Git from https://git-scm.com/download/win and re-run setup."
        exit 1
    }
}

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "ffmpeg was not found. Trying winget..."
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
        Refresh-Path
    }
    if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
        Write-Host "Install ffmpeg and make sure ffmpeg.exe is on PATH, then re-run setup."
        Write-Host "  winget install Gyan.FFmpeg"
        exit 1
    }
}
Write-Host "ffmpeg: $((Get-Command ffmpeg).Source)"

$uv = Find-Uv
if (-not $uv) {
    Write-Host "Installing uv..."
    irm https://astral.sh/uv/install.ps1 | iex
    $uv = Find-Uv
}
if (-not $uv) {
    Write-Host "uv did not install. See https://docs.astral.sh/uv/getting-started/installation/ and re-run setup."
    exit 1
}
Write-Host "uv: $uv"

New-Item -ItemType Directory -Force -Path (Join-Path $Root "vendor") | Out-Null
if (-not (Test-Path (Join-Path $Vendor ".git"))) {
    Write-Host "Cloning IndexTTS..."
    git clone https://github.com/index-tts/index-tts.git $Vendor
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Could not clone IndexTTS. Check the network connection and re-run setup."
        exit 1
    }
}
Write-Host "Checking out IndexTTS $IndexCommit..."
git -C $Vendor fetch --depth 1 origin $IndexCommit
if ($LASTEXITCODE -ne 0) {
    git -C $Vendor fetch origin
}
git -C $Vendor checkout --force $IndexCommit
if ($LASTEXITCODE -ne 0) {
    Write-Host "Could not check out the pinned IndexTTS revision."
    exit 1
}

Write-Host "Installing Python 3.11 and the IndexTTS environment. This can take several minutes..."
& $uv python install 3.11
Push-Location $Vendor
try {
    # No DeepSpeed, flash-attn, or torch.compile extras. Those change speed, not the quality path.
    & $uv sync --python 3.11
    if ($LASTEXITCODE -ne 0) {
        Write-Host "IndexTTS install failed. If a compiler error mentions Microsoft Visual C++, install the Visual Studio Build Tools and re-run setup."
        exit 1
    }
} finally {
    Pop-Location
}

$py = Join-Path $Vendor ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "IndexTTS virtual environment was not created."
    exit 1
}

Write-Host "Installing the Fic Narrator server packages..."
& $uv pip install --python $py -r (Join-Path $Root "requirements.txt")
if ($LASTEXITCODE -ne 0) {
    Write-Host "Server package install failed."
    exit 1
}

$cuda = $false
try {
    $smi = & nvidia-smi --query-gpu=name --format=csv,noheader 2>$null
    if ($LASTEXITCODE -eq 0 -and $smi) {
        $cuda = $true
        Write-Host "NVIDIA GPU: $smi"
    }
} catch { }
if (-not $cuda) {
    Write-Host "No NVIDIA GPU detected. IndexTTS-2 will run on the CPU and narration will be much slower."
}

Write-Host "Downloading IndexTTS-2 weights (first run can take several minutes)..."
& $py (Join-Path $Root "scripts\download_model.py")
if ($LASTEXITCODE -ne 0) {
    Write-Host "Model download failed. Check the network connection and re-run setup."
    exit 1
}

$desktop = [Environment]::GetFolderPath("Desktop")
$shortcutPath = Join-Path $desktop "Fic Narrator.lnk"
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = Join-Path $Root "start.bat"
$shortcut.WorkingDirectory = $Root
$shortcut.WindowStyle = 1
$shortcut.Description = "Open Fic Narrator"
$shortcut.Save()

try {
    if (-not (Get-NetFirewallRule -DisplayName "Fic Narrator" -ErrorAction SilentlyContinue)) {
        New-NetFirewallRule -DisplayName "Fic Narrator" -Direction Inbound -Protocol TCP -LocalPort 8787 -Action Allow | Out-Null
    }
} catch {
    Write-Host "Could not add the firewall rule automatically. If the phone cannot connect, run:"
    Write-Host "  New-NetFirewallRule -DisplayName 'Fic Narrator' -Direction Inbound -Protocol TCP -LocalPort 8787 -Action Allow"
}

Write-Host ""
Write-Host "Setup finished."
Write-Host "A desktop shortcut named Fic Narrator was created. Open it to start the program."
Write-Host "The window opens in your browser. Leave the console open while you listen."
