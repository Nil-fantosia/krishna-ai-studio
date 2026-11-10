# Krishna AI Studio — one-time setup on Windows (NVIDIA GPU)
# Run from the project folder in PowerShell:
#     powershell -ExecutionPolicy Bypass -File setup\setup_windows.ps1
# Optional: -Profile gpu_24gb   to force a hardware profile
#           -SkipVideoModel     to skip the large Wan 2.2 download

param([string]$Profile = "", [switch]$SkipVideoModel)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Base = Split-Path -Parent $Root           # venv + model cache live next to the project
Set-Location $Root

Write-Host "== 1/5 Checking Python and GPU ==" -ForegroundColor Yellow
python --version
if ($LASTEXITCODE -ne 0) { throw "Install Python 3.11+ from python.org first (tick 'Add to PATH')." }
nvidia-smi --query-gpu=name,memory.total --format=csv
if ($LASTEXITCODE -ne 0) { throw "NVIDIA driver not found. Install the latest driver from nvidia.com." }
git --version
if ($LASTEXITCODE -ne 0) { throw "Install Git from git-scm.com (needed for parler-tts)." }

Write-Host "== 2/5 Creating virtual environment in $Base\venv ==" -ForegroundColor Yellow
# Prefer Python 3.12 (parler-tts / torch wheels lag behind the newest Python). Install it with: py install 3.12
if (-not (Test-Path "$Base\venv")) {
    $has312 = $false
    try { py -3.12 --version *> $null; $has312 = ($LASTEXITCODE -eq 0) } catch { }
    if ($has312) { py -3.12 -m venv "$Base\venv" } else { python -m venv "$Base\venv" }
}
$Py = "$Base\venv\Scripts\python.exe"
$env:PIP_CACHE_DIR = "$Base\.cache\pip"
$env:HF_HOME = "$Base\.cache\hf"
& $Py -m pip install --upgrade pip

Write-Host "== 3/5 Installing PyTorch (CUDA 12.8) + libraries ==" -ForegroundColor Yellow
& $Py -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
& $Py -m pip install -r requirements.txt
& $Py -c "import torch; assert torch.cuda.is_available(), 'CUDA not available'; print('GPU OK:', torch.cuda.get_device_name(0))"

Write-Host "== 4/5 Detecting hardware profile ==" -ForegroundColor Yellow
& $Py tools\gpu_check.py
if ($Profile -ne "") { Set-Content -Path "$Root\.profile" -Value $Profile -NoNewline }
$Profile = (Get-Content "$Root\.profile" -Raw).Trim()
Write-Host "Using profile: $Profile"

Write-Host "== 5/5 Downloading models (to $Base\.cache\hf) ==" -ForegroundColor Yellow
$skip = ""; if ($SkipVideoModel) { $skip = "--skip-video" }
& $Py tools\download_models.py --profile $Profile $skip

Write-Host ""
Write-Host "Setup complete. Next:" -ForegroundColor Green
Write-Host "  $Py tools\character_sheets.py          # design options per character"
Write-Host "  $Py tools\test_shots.py                # benchmark 3 hero shots"
