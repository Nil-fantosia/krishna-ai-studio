"""Assembly: turn still images + narration into cinematic clips (Ken Burns camera moves),
join them, burn subtitles and mix optional background music. All via FFmpeg, free."""
from pathlib import Path

from .utils import run_ffmpeg, log, media_duration

MOVES = {
    # zoompan expressions; N = total frames
    "zoom_in":   ("min(1+0.18*on/{N},1.18)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    "zoom_out":  ("1.18-0.18*on/{N}",        "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    "pan_right": ("1.15", "(iw-iw/zoom)*on/{N}",     "ih/2-(ih/zoom/2)"),
    "pan_left":  ("1.15", "(iw-iw/zoom)*(1-on/{N})", "ih/2-(ih/zoom/2)"),
}


def scene_clip(image: Path, audio: Path, out: Path, duration: float, move: str,
               width: int, height: int, fps: int = 30) -> Path:
    """One scene: animated still + its narration, padded to `duration` seconds."""
    n = max(int(duration * fps), 1)
    z, x, y = (e.replace("{N}", str(n)) for e in MOVES.get(move, MOVES["zoom_in"]))
    # upscale first so the slow zoom doesn't jitter, cover-crop to target aspect
    sw, sh = width * 2, height * 2
    fade_out = max(duration - 0.4, 0)
    vf = (f"scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},"
          f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={width}x{height}:fps={fps},"
          f"fade=t=in:st=0:d=0.4,fade=t=out:st={fade_out:.2f}:d=0.4,format=yuv420p")
    run_ffmpeg(["-i", image, "-i", audio, "-vf", vf, "-af", "apad,aresample=44100",
                "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-r", fps, out])
    return out


def concat(clips: list[Path], out: Path) -> Path:
    listfile = out.with_suffix(".txt")
    listfile.write_text("".join(f"file '{c.resolve().as_posix()}'\n" for c in clips), encoding="utf-8")
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", listfile, "-c", "copy", out])
    listfile.unlink()
    return out


def finalize(video: Path, ass: Path, out: Path, music: Path | None = None,
             music_volume: float = 0.10) -> Path:
    """Burn subtitles; optionally mix looping background music under the narration."""
    workdir = video.parent  # run inside folder so the ass filter path has no drive colon
    args = ["-i", video.name]
    vf = f"ass={ass.name}"
    if music and music.exists():
        args += ["-stream_loop", "-1", "-i", str(music.resolve())]
        dur = media_duration(video)
        af = (f"[1:a]volume={music_volume},afade=t=out:st={max(dur - 3, 0):.2f}:d=3[m];"
              f"[0:a][m]amix=inputs=2:duration=first:normalize=0[a]")
        args += ["-filter_complex", af, "-map", "0:v", "-map", "[a]", "-vf", vf]
    else:
        args += ["-vf", vf, "-map", "0:v", "-map", "0:a"]
    args += ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
             "-color_range", "tv", "-c:a", "aac", "-b:a", "192k",
             "-movflags", "+faststart", out.resolve()]
    run_ffmpeg(args, cwd=workdir)
    log(f"final video: {out}")
    return out


def render_thumbnail(image: Path, ass: Path, out: Path) -> Path:
    workdir = ass.parent
    vf = ("scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
          "eq=contrast=1.12:saturation=1.25,"
          f"ass={ass.name}")
    run_ffmpeg(["-i", image.resolve(), "-vf", vf, "-frames:v", "1", "-q:v", "2", out.resolve()], cwd=workdir)
    return out
