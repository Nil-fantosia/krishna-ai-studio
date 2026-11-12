"""Studio Dashboard — one web page to run every channel (yours and trial clients').

    python -m ai.dashboard          # prints http://<LAN-IP>:8765/?pin=XXXXXX

Pages: All channels (portfolio) · Overview (KPIs + every video) · Analytics (when to post, hits, rhythm) ·
Content (Shorts + approval) · Coach (AI report) · Assistant (chatbot). UI lives in ai/static/dashboard.html.
"+ Add channel" registers a creator's channel (handle/URL) in config/channels.json as a trial and runs the
Channel Coach on it. Built on the approval server (same PIN, same /post and /media pages) + a small JSON
API; the page is plain HTML + vanilla JS (all text inserted with textContent → no HTML injection).
"""
from __future__ import annotations

import json
import re
import sys
import threading
from pathlib import Path
from urllib.parse import urlparse

from . import approve
from .coach import analyse, coach, load, save

ROOT = Path(__file__).resolve().parents[1]
CHANNELS = ROOT / "config" / "channels.json"
NICHES = ROOT / "config" / "niches.json"
_lock = threading.Lock()
_assistant = None


def assistant():
    global _assistant
    if _assistant is None:
        from .assistant import Assistant
        _assistant = Assistant()
    return _assistant


def channels() -> dict:
    return {k: v for k, v in json.loads(CHANNELS.read_text(encoding="utf-8")).items() if not k.startswith("_")}


def add_channel(form: dict) -> str:
    name = form.get("name", "").strip()
    ref = form.get("youtube", "").strip()
    if not name or not ref:
        raise ValueError("name and YouTube channel are required")
    key = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:30] or "channel"
    lang = form.get("language", "hi")
    with _lock:
        data = json.loads(CHANNELS.read_text(encoding="utf-8"))
        if key in data:
            key += "_2"
        data[key] = {"display_name": name, "owner": form.get("owner", "client").strip() or "client",
                     "youtube_ref": ref, "status": "trial", "niche": form.get("niche", "hindu_mythology"),
                     "language": lang, "language_name": "Hindi (Devanagari)" if lang == "hi" else "English",
                     "region": form.get("region", "IN"), "timezone": "Asia/Kolkata" if form.get("region", "IN") == "IN"
                     else "America/New_York", "audience": form.get("audience", ""), "shorts_per_day": 1,
                     "long_videos_per_week": 2}
        if lang == "hi":
            data[key]["translator"] = "indictrans2-1B+postedit"
        CHANNELS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return key


def register_lead(key: str) -> None:
    prof = load(key)
    if not prof:
        return
    with _lock:
        data = json.loads(CHANNELS.read_text(encoding="utf-8"))
        data[key] = {"display_name": prof["title"], "owner": "prospect", "youtube_channel_id": prof["channel_id"],
                     "status": "lead", "niche": "hindu_mythology", "language": "hi",
                     "language_name": "Hindi (Devanagari)", "region": prof.get("country") or "IN",
                     "timezone": "Asia/Kolkata", "audience": ""}
        CHANNELS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def refresh(key: str) -> dict:
    ch = channels()[key]
    ref = ch.get("youtube_channel_id") or ch.get("youtube_ref")
    if not ref:
        raise ValueError("this channel has no YouTube link yet")
    prof = analyse(ref, ch.get("timezone", "Asia/Kolkata"))
    if prof["recent"]:
        prof["report"] = coach(prof)
    save(key, prof)
    snapshot(key, prof)
    return prof


def history_file(key: str) -> Path:
    return ROOT / "data" / "channels" / key / "history.jsonl"


def snapshot(key: str, prof: dict) -> None:
    """One line per refresh → the growth chart (subscribers / views over time)."""
    f = history_file(key)
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"at": prof["analysed_at"], "subscribers": prof["subscribers"],
                             "views": prof["total_views"], "videos": prof["video_count"]}) + "\n")


def history(key: str, prof: dict | None) -> list[dict]:
    f = history_file(key)
    rows = [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()] if f.exists() else []
    if not rows and prof:  # analysed before history existed → its one snapshot
        rows = [{"at": prof["analysed_at"], "subscribers": prof["subscribers"], "views": prof["total_views"],
                 "videos": prof["video_count"]}]
    return rows


def summary(key: str) -> dict | None:
    """Small per-channel numbers for the 'All channels' page."""
    prof = load(key)
    if not prof:
        return None
    m = prof.get("metrics", {})
    return {"title": prof["title"], "handle": prof.get("handle"), "subscribers": prof["subscribers"],
            "views": prof["total_views"], "videos": prof["video_count"], "analysed_at": prof["analysed_at"],
            "median_views_per_day": m.get("median_views_per_day"), "uploads_per_week": m.get("uploads_per_week"),
            "engagement_per_1k": m.get("median_engagement_per_1k"), "shorts_share": m.get("shorts_share")}


def content(key: str) -> list[dict]:
    out = []
    for pid, p in approve.posts():
        run = ROOT / "output" / "director" / p.get("made_from", "")
        ch = json.loads(run.read_text(encoding="utf-8")).get("channel") if run.exists() else None
        if ch == key:
            out.append({"id": pid, "title": p["seo"]["youtube_short"]["title"], "status": p["status"],
                        "duration": p.get("duration_s"), "source": p.get("source", ""),
                        "youtube": p.get("youtube", {}).get("video_id"),
                        "cover": (approve.SHORTS / pid / "cover.jpg").exists()})
    return out


PAGE_FILE = Path(__file__).resolve().parent / "static" / "dashboard.html"  # the whole UI (HTML + CSS + JS)


class DashHandler(approve.Handler):
    def json(self, code: int, obj) -> None:
        self.send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):
        if not self.authed():
            return super().do_GET()  # shows the PIN message
        path = urlparse(self.path).path
        cookie = {"Set-Cookie": f"pin={approve.PIN}; HttpOnly; SameSite=Strict; Path=/"}
        if path == "/":
            return self.send(200, PAGE_FILE.read_bytes(), extra=cookie)
        if path == "/review":
            return self.send(200, approve.list_page(), extra=cookie)
        if path == "/api/channels":
            niches = [k for k in json.loads(NICHES.read_text(encoding="utf-8")) if not k.startswith("_")]
            chs = channels()
            return self.json(200, {"channels": chs, "niches": niches, "summary": {k: summary(k) for k in chs}})
        m = re.match(r"^/api/channel/([\w-]+)$", path)
        if m:
            key = m.group(1)
            if key not in channels():
                return self.json(404, {"error": "unknown channel"})
            prof = load(key)
            return self.json(200, {"channel": channels()[key], "profile": prof, "content": content(key),
                                   "history": history(key, prof)})
        return super().do_GET()

    def do_POST(self):
        path = urlparse(self.path).path
        if not path.startswith("/api/"):
            return super().do_POST()
        if not self.authed():
            return self.json(403, {"error": "forbidden"})
        n = int(self.headers.get("Content-Length", 0) or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        try:
            if path == "/api/channels":
                key = add_channel(body)
                try:
                    refresh(key)
                except (ValueError, SystemExit) as e:
                    return self.json(200, {"key": key, "warning": str(e)})
                return self.json(200, {"key": key})
            m = re.match(r"^/api/channel/([\w-]+)/refresh$", path)
            if m and m.group(1) in channels():
                return self.json(200, {"profile": refresh(m.group(1))})
            if path == "/api/chat":
                q = str(body.get("question", ""))[:2000]
                hist = [h for h in body.get("history", []) if h.get("role") in ("user", "assistant")][-6:]
                res = assistant().answer(body.get("channel"), hist, q)
                if res.get("analysed") and res["analysed"] not in channels():
                    register_lead(res["analysed"])  # a channel pasted in chat becomes a "lead" in the switcher
                return self.json(200, res)
        except (ValueError, SystemExit) as e:
            return self.json(400, {"error": str(e)})
        return self.json(404, {"error": "not found"})


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    srv = approve.ThreadingHTTPServer(("0.0.0.0", approve.PORT), DashHandler)
    print(f"[dashboard] Open (same Wi-Fi):  http://{approve.lan_ip()}:{approve.PORT}/?pin={approve.PIN}\n"
          f"            On this PC:        http://localhost:{approve.PORT}/?pin={approve.PIN}   — Ctrl+C to stop",
          flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
