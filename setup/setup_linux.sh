#!/usr/bin/env bash
# Krishna AI Studio — one-time setup on Linux (NVIDIA GPU)
#   bash setup/setup_linux.sh [profile] [--skip-video]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BASE="$(dirname "$ROOT")"
cd "$ROOT"
PROFILE="${1:-}"
SKIP=""; [[ "${*}" == *"--skip-video"* ]] && SKIP="--skip-video"
[[ "$PROFILE" == "--skip-video" ]] && PROFILE=""

echo "== 1/5 Checking Python and GPU =="
python3 --version
nvidia-smi --query-gpu=name,memory.total --format=csv || { echo "NVIDIA driver missing"; exit 1; }
command -v git >/dev/null || { echo "install git"; exit 1; }
command -v ffmpeg >/dev/null || echo "(optional) apt install ffmpeg — bundled ffmpeg is used otherwise"

echo "== 2/5 Virtual environment in $BASE/venv =="
[[ -d "$BASE/venv" ]] || python3 -m venv "$BASE/venv"
PY="$BASE/venv/bin/python"
export PIP_CACHE_DIR="$BASE/.cache/pip" HF_HOME="$BASE/.cache/hf"
"$PY" -m pip install --upgrade pip

echo "== 3/5 PyTorch (CUDA 12.8) + libraries =="
"$PY" -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
"$PY" -m pip install -r requirements.txt
"$PY" -c "import torch; assert torch.cuda.is_available(); print('GPU OK:', torch.cuda.get_device_name(0))"

echo "== 4/5 Hardware profile =="
"$PY" tools/gpu_check.py
[[ -n "$PROFILE" ]] && printf "%s" "$PROFILE" > "$ROOT/.profile"
PROFILE="$(cat "$ROOT/.profile")"
echo "Using profile: $PROFILE"

echo "== 5/5 Downloading models =="
"$PY" tools/download_models.py --profile "$PROFILE" $SKIP

echo
echo "Setup complete. Next:"
echo "  $PY tools/character_sheets.py"
echo "  $PY tools/test_shots.py"
