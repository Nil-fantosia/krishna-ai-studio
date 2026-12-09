"""Wikimedia Commons helper: search files, read licence metadata, download an image.

Only public-domain / CC0 artworks are accepted by the documentary engine (old paintings, maps).
Commons asks automated clients for a User-Agent; we send a generic one (no personal data).
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import requests

API = "https://commons.wikimedia.org/w/api.php"
FREE = {"Public domain", "CC0", "PD", "No restrictions"}
_s = requests.Session()
_s.headers["User-Agent"] = "AIStudio-Documentary/0.1 (open-source research tool)"


def _get(params: dict) -> dict:
    for _ in range(6):  # the API sometimes returns an empty body under load → retry
        try:
            r = _s.get(API, params={**params, "format": "json"}, timeout=30)
            if r.ok and r.text.startswith("{"):
                return r.json()
        except requests.RequestException:
            pass
        time.sleep(4)
    raise RuntimeError("Wikimedia Commons API not reachable")


def search(query: str, n: int = 10) -> list[str]:
    q = _get({"action": "query", "list": "search", "srsearch": query, "srnamespace": 6, "srlimit": n})
    return [x["title"] for x in q["query"]["search"]]


def info(title: str, width: int | None = None) -> dict:
    p = {"action": "query", "titles": title, "prop": "imageinfo", "iiprop": "url|size|extmetadata"}
    if width:
        p["iiurlwidth"] = width
    page = next(iter(_get(p)["query"]["pages"].values()))
    ii = page["imageinfo"][0]
    meta = ii.get("extmetadata", {})
    clean = lambda k: re.sub(r"<[^>]+>", "", meta.get(k, {}).get("value", "")).strip()  # noqa: E731
    return {"title": page["title"], "width": ii["width"], "height": ii["height"],
            "license": clean("LicenseShortName"), "artist": clean("Artist")[:120],
            "date": clean("DateTimeOriginal")[:60], "credit": clean("Credit")[:200],
            "url": ii.get("thumburl") or ii["url"], "page": ii.get("descriptionurl")}


def download(title: str, out: Path, width: int | None = None) -> dict:
    """Save the image (resized server-side when `width` is given) and return its licence info."""
    meta = info(title, width)
    if not any(meta["license"].startswith(f) for f in FREE):
        raise ValueError(f"{title}: licence '{meta['license']}' is not public domain / CC0 — not used")
    if not out.exists():
        for _ in range(5):
            r = _s.get(meta["url"], timeout=120)
            if r.ok and r.headers.get("content-type", "").startswith("image"):
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(r.content)
                break
            time.sleep(5)
        else:
            raise RuntimeError(f"could not download {title}")
    return meta
