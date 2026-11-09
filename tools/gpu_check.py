"""Detect GPU / RAM / disk and recommend a hardware profile.

Usage: python tools/gpu_check.py
"""
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def ram_gb() -> float:
    if platform.system() == "Windows":
        import ctypes

        class MEM(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MEM()
        m.dwLength = ctypes.sizeof(MEM)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.ullTotalPhys / 1024 ** 3
    with open("/proc/meminfo") as f:
        return int(f.readline().split()[1]) / 1024 ** 2


def gpus() -> list[tuple[str, float]]:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, check=True).stdout
        return [(n.strip(), float(m) / 1024) for n, m in (l.split(",") for l in out.strip().splitlines())]
    except (OSError, subprocess.CalledProcessError):
        return []


def pick_profile(vram: float, ram: float) -> str:
    profiles = json.loads((ROOT / "config" / "hardware_profiles.json").read_text(encoding="utf-8"))
    best = "laptop_6gb"
    for name, p in profiles.items():
        if name.startswith("_"):
            continue
        if vram >= p["min_vram_gb"] and ram >= p["min_ram_gb"] and \
                p["min_vram_gb"] >= profiles[best]["min_vram_gb"]:
            best = name
    return best


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ram = ram_gb()
    gs = gpus()
    disk = shutil.disk_usage(ROOT).free / 1024 ** 3
    print(f"OS:    {platform.system()} {platform.release()}  | Python {platform.python_version()}")
    print(f"RAM:   {ram:.0f} GB")
    print(f"Disk:  {disk:.0f} GB free on {ROOT.anchor or '/'}")
    if not gs:
        print("GPU:   no NVIDIA GPU found (nvidia-smi missing) — image/video generation will not work")
        return
    for i, (n, v) in enumerate(gs):
        print(f"GPU{i}:  {n}  ({v:.0f} GB VRAM)")
    vram = max(v for _, v in gs)
    prof = pick_profile(vram, ram)
    print(f"\n→ Recommended profile: {prof}")
    if prof in ("gpu_24gb", "gpu_48gb_plus") and disk < 150:
        print("  ⚠ Wan 2.2 A14B needs ~130 GB of model downloads — free up disk space.")
    elif disk < 60:
        print("  ⚠ Less than 60 GB free — model downloads may not fit.")
    try:
        import torch
        ok = torch.cuda.is_available()
        print(f"  PyTorch {torch.__version__}, CUDA available: {ok}")
    except ImportError:
        print("  PyTorch not installed yet — run the setup script.")
    Path(ROOT / ".profile").write_text(prof, encoding="utf-8")


if __name__ == "__main__":
    main()
