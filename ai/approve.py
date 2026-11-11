"""Approval page — the human-in-the-loop step. Review every Short on your phone before it is posted.

    python -m ai.approve            # prints a link like http://192.168.1.20:8765/?pin=482913

Open the link on a phone in the same Wi-Fi. For each Short: watch it, edit the YouTube / Instagram /
Facebook texts if needed, then Approve or Reject (with a reason). Approve sets post.json status to
"approved" — the Publisher/Calendar (next step) only ever posts approved Shorts.

Why a human step: YouTube's inauthentic-content policy and our own safety lesson (Phase 4, v2) —
automation makes the video, a person decides what goes public.
Built on Python's standard library only (http.server): no framework, easy to read.
Security: a random 6-digit PIN per run (cookie after the first visit); only files inside
output/shorts/<id>/ from a fixed whitelist are served; all user text is HTML-escaped.
"""
from __future__ import annotations

import html
import json
import random
import re
import socket
import sys
from datetime import datetime
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
SHORTS = ROOT / "output" / "shorts"
PORT = 8765
PIN = f"{random.randint(0, 999999):06d}"
FILES = {"short.mp4": "video/mp4", "cover.jpg": "image/jpeg", "captions.srt": "text/plain; charset=utf-8"}
ID_RE = re.compile(r"^[\w-]+$")
ORDER = {"waiting_for_approval": 0, "approved": 1, "posted": 2, "rejected": 3}

CSS = """body{font-family:system-ui,'Nirmala UI',sans-serif;margin:0;background:#f6f4ef;color:#222}
header{background:#3b2a1a;color:#fff;padding:12px 16px;font-size:18px}main{padding:12px;max-width:720px;margin:auto}
.card{background:#fff;border-radius:12px;padding:12px;margin-bottom:12px;display:flex;gap:12px;text-decoration:none;color:inherit}
.card img{width:90px;border-radius:8px}.st{font-size:12px;padding:2px 8px;border-radius:10px;background:#eee}
.waiting_for_approval{background:#fff3c4}.approved{background:#d6f5d6}.rejected{background:#f8d0d0}.posted{background:#cfe3ff}
video{width:100%;max-height:70vh;border-radius:12px;background:#000}label{font-weight:600;display:block;margin-top:12px}
textarea,input{width:100%;box-sizing:border-box;font:inherit;padding:8px;border-radius:8px;border:1px solid #ccc}
.row{display:flex;gap:8px;margin-top:16px}button{flex:1;padding:14px;font-size:16px;border:0;border-radius:10px;color:#fff}
.ok{background:#2e7d32}.no{background:#c62828}small{color:#666}"""


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent; just picks the LAN interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def load(pid: str) -> dict:
    return json.loads((SHORTS / pid / "post.json").read_text(encoding="utf-8"))


def save(pid: str, post: dict):
    (SHORTS / pid / "post.json").write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")


def posts() -> list[tuple[str, dict]]:
    out = []
    for d in SHORTS.iterdir():
        if d.is_dir() and ID_RE.match(d.name) and (d / "post.json").exists():
            out.append((d.name, load(d.name)))
    return sorted(out, key=lambda x: (ORDER.get(x[1].get("status"), 9), x[0]), reverse=False)


def page(title: str, body: str) -> bytes:
    return (f"<!doctype html><html lang='hi'><head><meta charset='utf-8'><meta name='viewport' "
            f"content='width=device-width,initial-scale=1'><title>{html.escape(title)}</title><style>{CSS}</style>"
            f"</head><body><header>MythoLogic · Review</header><main>{body}</main></body></html>").encode("utf-8")


def list_page() -> bytes:
    cards = []
    for pid, p in posts():
        yt = p["seo"]["youtube_short"]
        cards.append(f"<a class='card' href='/post/{pid}'><img src='/media/{pid}/cover.jpg' alt=''><div>"
                     f"<span class='st {p['status']}'>{html.escape(p['status'])}</span>"
                     f"<p><b>{html.escape(yt['title'])}</b></p><small>{html.escape(p.get('source', ''))} · "
                     f"{p.get('duration_s', '?')} s</small></div></a>")
    return page("Review", "".join(cards) or "<p>No Shorts yet. Run the Producer first.</p>")


def post_page(pid: str) -> bytes:
    p = load(pid)
    yt, ig, fb = p["seo"]["youtube_short"], p["seo"]["instagram_reel"], p["seo"]["facebook_reel"]
    e = html.escape
    safety = ", ".join(f"shot {s['shot']}: {s['nsfw']}" for s in p.get("safety", [])) or "not logged (older video)"
    review = p.get("review", {})
    body = f"""<p><a href='/'>← all Shorts</a> · <span class='st {p['status']}'>{e(p['status'])}</span></p>
<video src='/media/{pid}/short.mp4' controls playsinline preload='metadata' poster='/media/{pid}/cover.jpg'></video>
<p><small>📖 {e(p.get('source', ''))} · {p.get('duration_s', '?')} s · safety (NSFW score per image): {e(safety)}</small></p>
{f"<p><small>Last review: {e(review.get('decision', ''))} {e(review.get('at', ''))} {e(review.get('reason', ''))}</small></p>" if review else ""}
<form method='post' action='/post/{pid}'>
<label>YouTube title</label><input name='yt_title' maxlength='100' value='{e(yt['title'])}'>
<label>YouTube description</label><textarea name='yt_description' rows='7'>{e(yt['description'])}</textarea>
<label>YouTube tags <small>(comma separated)</small></label><input name='yt_tags' value='{e(", ".join(yt['tags']))}'>
<label>Instagram caption</label><textarea name='ig_caption' rows='6'>{e(ig['caption'])}</textarea>
<label>Facebook caption</label><textarea name='fb_caption' rows='6'>{e(fb['caption'])}</textarea>
<label>Reason <small>(needed for Reject — the Analyst learns from it)</small></label><input name='reason'>
<div class='row'><button class='ok' name='action' value='approve'>✅ Approve</button>
<button class='no' name='action' value='reject'>❌ Reject</button></div></form>"""
    return page(yt["title"], body)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # keep the console quiet except our own lines
        pass

    def authed(self) -> bool:
        q = parse_qs(urlparse(self.path).query)
        if q.get("pin", [""])[0] == PIN:
            return True
        c = SimpleCookie(self.headers.get("Cookie", ""))
        return "pin" in c and c["pin"].value == PIN

    def send(self, code: int, body: bytes, ctype: str = "text/html; charset=utf-8", extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.authed():
            return self.send(403, page("PIN", "<p>Open the link with <code>?pin=</code> shown in the console.</p>"))
        cookie = {"Set-Cookie": f"pin={PIN}; HttpOnly; SameSite=Strict; Path=/"}
        path = urlparse(self.path).path
        if path == "/":
            return self.send(200, list_page(), extra=cookie)
        m = re.match(r"^/post/([\w-]+)$", path)
        if m and (SHORTS / m.group(1) / "post.json").exists():
            return self.send(200, post_page(m.group(1)), extra=cookie)
        m = re.match(r"^/media/([\w-]+)/([\w.]+)$", path)
        if m and m.group(2) in FILES and (SHORTS / m.group(1) / m.group(2)).exists():
            return self.media(SHORTS / m.group(1) / m.group(2), FILES[m.group(2)])
        self.send(404, page("Not found", "<p>Not found</p>"))

    def media(self, f: Path, ctype: str):
        """Serve a file with HTTP Range support — phones need it to play and seek video."""
        size = f.stat().st_size
        rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        start, end = 0, size - 1
        if rng:
            start = int(rng.group(1) or 0)
            end = min(int(rng.group(2) or size - 1), size - 1)
        length = end - start + 1
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with open(f, "rb") as fh:
            fh.seek(start)
            remaining = length
            while remaining > 0:
                chunk = fh.read(min(1 << 16, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (ConnectionResetError, BrokenPipeError):
                    return  # the phone stopped this request (normal while seeking)
                remaining -= len(chunk)

    def do_POST(self):
        if not self.authed():
            return self.send(403, b"forbidden", "text/plain")
        m = re.match(r"^/post/([\w-]+)$", urlparse(self.path).path)
        if not m or not (SHORTS / m.group(1) / "post.json").exists():
            return self.send(404, b"not found", "text/plain")
        pid = m.group(1)
        n = int(self.headers.get("Content-Length", 0))
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(n).decode("utf-8")).items()}
        p = load(pid)
        seo = p["seo"]
        seo["youtube_short"]["title"] = form.get("yt_title", seo["youtube_short"]["title"])[:100]
        seo["youtube_short"]["description"] = form.get("yt_description", seo["youtube_short"]["description"])
        seo["youtube_short"]["tags"] = [t.strip() for t in form.get("yt_tags", "").split(",") if t.strip()]
        seo["instagram_reel"]["caption"] = form.get("ig_caption", seo["instagram_reel"]["caption"])
        seo["facebook_reel"]["caption"] = form.get("fb_caption", seo["facebook_reel"]["caption"])
        action, reason = form.get("action"), form.get("reason", "").strip()
        if action == "reject" and not reason:
            return self.send(400, page("Reason needed", f"<p>Please give a reason for rejecting. "
                                       f"<a href='/post/{pid}'>Back</a></p>"))
        if action in ("approve", "reject"):
            p["status"] = "approved" if action == "approve" else "rejected"
            p["review"] = {"decision": p["status"], "reason": reason,
                           "at": datetime.now().isoformat(timespec="seconds")}
            p.setdefault("review_history", []).append(p["review"])
            print(f"[approve] {pid}: {p['status']} {reason}", flush=True)
        save(pid, p)
        self.send(303, b"", extra={"Location": "/"})


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    SHORTS.mkdir(parents=True, exist_ok=True)
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    waiting = sum(1 for _, p in posts() if p.get("status") == "waiting_for_approval")
    print(f"[approve] {waiting} Short(s) waiting. Open on your phone (same Wi-Fi):\n"
          f"          http://{lan_ip()}:{PORT}/?pin={PIN}\n"
          f"          (on this PC: http://localhost:{PORT}/?pin={PIN})  — Ctrl+C to stop", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
