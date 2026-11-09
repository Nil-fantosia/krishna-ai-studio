"""Voice engine: free Hindi neural narration via Microsoft Edge TTS (edge-tts)."""
import asyncio
from pathlib import Path

import edge_tts

from .utils import log


async def _speak(text: str, out: Path, voice: str, rate: str, pitch: str) -> None:
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(out))


def synthesize(text: str, out: Path, voice: str, rate: str = "-8%", pitch: str = "+0Hz",
               retries: int = 3) -> Path:
    if out.exists() and out.stat().st_size > 1000:
        log(f"voice cached: {out.name}")
        return out
    for attempt in range(1, retries + 1):
        try:
            asyncio.run(_speak(text, out, voice, rate, pitch))
            log(f"voice ok: {out.name}")
            return out
        except Exception as e:  # network hiccups from the TTS service
            log(f"voice attempt {attempt} failed: {e}")
    raise RuntimeError(f"TTS failed for {out.name}")
