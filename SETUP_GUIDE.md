# Setup Guide — run Krishna AI Studio on any NVIDIA PC

Everything is free and open source. Models download once (to `../.cache/hf`) and run locally.

## 0. What you need

| | Minimum | Recommended (full animation) |
|---|---|---|
| GPU | NVIDIA 6 GB (stills + voices only) | **24 GB+** (RTX 3090/4090/5090, A5000/A6000, A100) |
| RAM | 16 GB | 64 GB |
| Disk | 40 GB free | 200 GB free (Wan 2.2 A14B ≈ 125 GB) |
| Software | Python 3.11+, Git, latest NVIDIA driver | same |

## 1. Get the code

```bash
mkdir krishna-ai && cd krishna-ai
git clone https://github.com/Nil-fantosia/krishna-ai-studio.git
cd krishna-ai-studio
```

## 2. One-command setup

**Windows (PowerShell):**
```powershell
powershell -ExecutionPolicy Bypass -File setup\setup_windows.ps1
```
**Linux:**
```bash
bash setup/setup_linux.sh
```

It checks the GPU, creates `../venv`, installs PyTorch (CUDA 12.8) + libraries, picks a
hardware profile (`config/hardware_profiles.json`) and downloads the right models.
Add `-SkipVideoModel` / `--skip-video` to skip the huge video model on a first try.

| Profile | GPU | Video model |
|---|---|---|
| `laptop_6gb` | 6–8 GB | none (camera motion + effects) |
| `gpu_12_16gb` | 12–16 GB | Wan 2.2 TI2V-5B, 720p 24fps |
| `gpu_24gb` | 24 GB | Wan 2.2 I2V-A14B, 480p |
| `gpu_48gb_plus` | 40 GB+ | Wan 2.2 I2V-A14B, 720p |

## 3. Morning test plan (on the big machine)

Activate the venv first: `..\venv\Scripts\activate` (Windows) or `source ../venv/bin/activate`.

1. **Hardware check** — `python tools/gpu_check.py`
2. **Character designs** — `python tools/character_sheets.py`
   → open `output/characters/*_sheet.jpg`, pick the best option per character and copy it to
   `output/characters/<NAME>/chosen.png` (e.g. `KANSA/option3.png` → `KANSA/chosen.png`).
3. **Hero-shot benchmark** — `python tools/test_shots.py`
   Renders shots 21 (Akashvani), 57 (baby Krishna), 68 (Sheshnag): voices → stills → animation.
   Results + timing in `output/benchmark/<profile>/` and `report.json`
   (includes an estimate for the whole 102-shot episode).
4. Compare the clips with the reference video. Tune `config/hardware_profiles.json`
   (`steps`, `num_frames`, `max_area`) or prompts in `episodes/ep01_screenplay.json`.

## 4. Project map

```
config/        series_bible.json · characters.json · voices.json · hardware_profiles.json
episodes/      ep01_screenplay.json · ep02_screenplay.json · SCREENPLAY_EP0N.md (readable)
studio/        stills.py (SDXL+IP-Adapter) · animate.py (Wan 2.2) · voices.py (Indic Parler-TTS)
               assemble.py · subtitles.py · shorts.py · seo.py   (v1 pipeline, FFmpeg)
tools/         gpu_check · download_models · character_sheets · test_shots · screenplay_report
setup/         setup_windows.ps1 · setup_linux.sh
```

## Troubleshooting

- **CUDA not available** → update the NVIDIA driver; reinstall torch with the cu128 index URL.
- **Out of memory** → use a smaller profile (`--profile gpu_12_16gb`) or lower `max_area`/`num_frames`.
- **Windows "path too long"** → keep the project in a short folder like `D:\krishna-ai`.
- **parler-tts install fails** → make sure Git is installed and on PATH.
