"""Studio Dashboard — one web page to run every channel (yours and trial clients').

    python -m ai.dashboard          # prints http://<LAN-IP>:8765/?pin=XXXXXX

Tabs: Overview (live YouTube stats) · Content (Shorts + approval) · Coach (AI report) · Assistant (chatbot).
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
    return prof


def content(key: str) -> list[dict]:
    out = []
    for pid, p in approve.posts():
        run = ROOT / "output" / "director" / p.get("made_from", "")
        ch = json.loads(run.read_text(encoding="utf-8")).get("channel") if run.exists() else None
        if ch == key:
            out.append({"id": pid, "title": p["seo"]["youtube_short"]["title"], "status": p["status"],
                        "duration": p.get("duration_s"), "source": p.get("source", ""),
                        "youtube": p.get("youtube", {}).get("video_id")})
    return out


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AI Studio</title><style>
:root{--bg:#f6f4ef;--card:#fff;--ink:#222;--muted:#666;--brand:#3b2a1a;--accent:#c46a1a}
body{margin:0;font-family:system-ui,'Nirmala UI',sans-serif;background:var(--bg);color:var(--ink)}
header{background:var(--brand);color:#fff;padding:10px 16px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
header b{font-size:18px;margin-right:auto}select,button,input,textarea{font:inherit}
select{padding:6px;border-radius:8px}button{padding:8px 14px;border:0;border-radius:8px;background:var(--accent);color:#fff;cursor:pointer}
button.ghost{background:#fff3;}nav{display:flex;gap:4px;padding:8px 16px;background:#eadfcf;flex-wrap:wrap}
nav button{background:transparent;color:var(--ink)}nav button.on{background:var(--card);font-weight:600}
main{max-width:900px;margin:auto;padding:12px 16px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.card{background:var(--card);border-radius:12px;padding:12px;margin-bottom:10px}.big{font-size:24px;font-weight:700}
.muted{color:var(--muted);font-size:13px}ul{padding-left:20px}li{margin:4px 0}
.st{font-size:12px;padding:2px 8px;border-radius:10px;background:#eee}.approved{background:#d6f5d6}
.waiting_for_approval{background:#fff3c4}.rejected{background:#f8d0d0}.posted,.scheduled{background:#cfe3ff}
#chatlog{height:50vh;overflow:auto;background:var(--card);border-radius:12px;padding:12px}
.msg{margin:8px 0;white-space:pre-wrap}.u{text-align:right}.u span{background:#ffe6c7}.a span{background:#eee}
.msg span{display:inline-block;padding:8px 12px;border-radius:12px;max-width:85%;text-align:left}
form.row,div.row{display:flex;gap:8px;margin-top:8px}form.row input{flex:1;padding:10px;border-radius:8px;border:1px solid #ccc}
dialog{border:0;border-radius:12px;max-width:420px;width:90%}dialog label{display:block;margin-top:8px;font-weight:600}
dialog input,dialog select{width:100%;box-sizing:border-box;padding:8px;border-radius:8px;border:1px solid #ccc}
a{color:var(--accent)}</style></head><body>
<header><b>🎬 AI Studio</b><select id="ch"></select><button class="ghost" onclick="addDlg.showModal()">+ Add channel</button></header>
<nav><button data-t="overview" class="on">Overview</button><button data-t="content">Content</button>
<button data-t="coach">Coach</button><button data-t="assistant">Assistant</button></nav>
<main><section id="overview"></section><section id="content" hidden></section><section id="coach" hidden></section>
<section id="assistant" hidden><div id="chatlog"></div><form class="row" id="chatf"><input id="q" placeholder="Ask about setup, or paste a YouTube channel (@handle)…" autocomplete="off"><button>Send</button></form>
<p class="muted">Runs on the local AI (Qwen3). Answers about setup come from our docs; numbers come from the channel's public YouTube data.</p></section></main>
<dialog id="addDlg"><form method="dialog" id="addf"><h3>Add a channel (trial)</h3>
<label>Channel name</label><input name="name" required><label>YouTube (@handle, URL or UC… id)</label><input name="youtube" required>
<label>Owner / client name</label><input name="owner"><label>Niche</label><select name="niche" id="nichesel"></select>
<label>Language</label><select name="language"><option value="hi">Hindi</option><option value="en">English</option></select>
<label>Main audience region</label><select name="region"><option>IN</option><option>US</option><option>GB</option><option>AE</option><option>AU</option></select>
<div class="row"><button value="ok">Add + analyse</button><button value="cancel" formnovalidate class="ghost" style="color:#333">Cancel</button></div>
<p class="muted" id="addmsg"></p></form></dialog>
<script>
const $=s=>document.querySelector(s), el=(t,txt,cls)=>{const e=document.createElement(t);if(txt!=null)e.textContent=txt;if(cls)e.className=cls;return e};
let CH=localStorage.getItem('ch')||'', chats={};
async function api(p,body){const r=await fetch(p,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
 const j=await r.json();if(!r.ok)throw new Error(j.error||r.status);return j}
async function loadChannels(){const d=await api('/api/channels');const s=$('#ch');s.innerHTML='';
 for(const[k,v]of Object.entries(d.channels)){const o=el('option',`${v.display_name||k} · ${v.status}`);o.value=k;s.append(o)}
 if(!d.channels[CH])CH=Object.keys(d.channels)[0];s.value=CH;
 const ns=$('#nichesel');ns.innerHTML='';for(const n of d.niches){const o=el('option',n);o.value=n;ns.append(o)}render()}
$('#ch').onchange=e=>{CH=e.target.value;localStorage.setItem('ch',CH);render()};
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{document.querySelectorAll('nav button').forEach(x=>x.classList.toggle('on',x===b));
 document.querySelectorAll('main section').forEach(s=>s.hidden=s.id!==b.dataset.t);render()});
function stat(label,val){const c=el('div',null,'card');c.append(el('div',label,'muted'),el('div',val??'—','big'));return c}
async function render(){const tab=document.querySelector('nav .on').dataset.t;
 if(tab==='overview')overview();if(tab==='content')contentTab();if(tab==='coach')coachTab();if(tab==='assistant')chatTab()}
async function overview(){const s=$('#overview');s.replaceChildren(el('p','Loading…','muted'));const d=await api('/api/channel/'+CH);
 const p=d.profile,m=p?.metrics||{},g=el('div',null,'grid');
 g.append(stat('Subscribers',p?.subscribers?.toLocaleString()),stat('Total views',p?.total_views?.toLocaleString()),
  stat('Videos',p?.video_count),stat('Uploads / week',m.uploads_per_week),stat('Median views / day',m.median_views_per_day?.toLocaleString()),
  stat('Shorts share',m.shorts_share!=null?Math.round(m.shorts_share*100)+'%':null));
 const info=el('div',null,'card');info.append(el('b',d.channel.display_name||CH),el('div',`${d.channel.status} · ${d.channel.language} · ${d.channel.region} · owner: ${d.channel.owner||'studio'}`,'muted'),
  el('div',p?`Last analysed: ${p.analysed_at} (${p.title} ${p.handle||''})`:'Not analysed yet.','muted'));
 const b=el('button','🔄 Refresh from YouTube');b.onclick=async()=>{b.disabled=true;b.textContent='Analysing… (about 1 min)';
  try{await api('/api/channel/'+CH+'/refresh',{});}catch(e){alert(e.message)}overview()};info.append(el('div'),b);
 const pipe=el('div',null,'card');pipe.append(el('b','Content pipeline'));const cnt={};for(const c of d.content)cnt[c.status]=(cnt[c.status]||0)+1;
 pipe.append(el('div',Object.keys(cnt).length?Object.entries(cnt).map(([k,v])=>`${k}: ${v}`).join(' · '):'No Shorts produced for this channel yet.','muted'));
 s.replaceChildren(info,g,pipe)}
async function contentTab(){const s=$('#content');const d=await api('/api/channel/'+CH);s.replaceChildren();
 if(!d.content.length)s.append(el('p','No Shorts for this channel yet. Run: Director → SEO → Producer.','muted'));
 for(const c of d.content){const card=el('div',null,'card');const a=el('a',c.title);a.href='/post/'+c.id;
  card.append(el('span',c.status,'st '+c.status),el('div'),a,el('div',`${c.duration||'?'} s · ${c.source}`,'muted'));
  if(c.youtube){const y=el('a','▶ on YouTube');y.href='https://youtu.be/'+c.youtube;y.target='_blank';card.append(y)}s.append(card)}
 const r=el('a','Open full review page →');r.href='/review';s.append(r)}
function list(title,items){const c=el('div',null,'card');c.append(el('b',title));const u=el('ul');for(const i of items||[])u.append(el('li',i));c.append(u);return c}
async function coachTab(){const s=$('#coach');const d=await api('/api/channel/'+CH);const r=d.profile?.report;
 if(!r){s.replaceChildren(el('p','No coach report yet — use Overview → Refresh from YouTube (needs at least one public video).','muted'));return}
 const sum=el('div',null,'card');sum.append(el('b','Summary'),el('p',r.summary));
 s.replaceChildren(sum,list('✅ Strengths',r.strengths),list('⚠️ Problems',r.problems),list('🎯 Next 30 days',r.actions),list('💡 Video ideas',r.video_ideas))}
function chatTab(){const log=$('#chatlog');log.replaceChildren();const h=chats[CH]||[];
 if(!h.length)log.append(msg('a','Namaste! I can help you install the studio, or analyse a YouTube channel — paste its @handle or link.'));
 for(const m of h)log.append(msg(m.role==='user'?'u':'a',m.content));log.scrollTop=1e9}
function msg(who,text){const d=el('div',null,'msg '+who);d.append(el('span',text));return d}
$('#chatf').onsubmit=async e=>{e.preventDefault();const q=$('#q').value.trim();if(!q)return;$('#q').value='';
 const h=chats[CH]=chats[CH]||[];const log=$('#chatlog');log.append(msg('u',q));const wait=msg('a','Thinking…');log.append(wait);log.scrollTop=1e9;
 try{const r=await api('/api/chat',{channel:CH,history:h,question:q});h.push({role:'user',content:q},{role:'assistant',content:r.reply});
  wait.replaceWith(msg('a',r.reply+(r.analysed?`\n\n(Saved analysis as “${r.analysed}”.)`:'')));if(r.analysed)loadChannels()}
 catch(err){wait.replaceWith(msg('a','Error: '+err.message))}log.scrollTop=1e9};
$('#addf').onsubmit=async e=>{if(e.submitter?.value!=='ok')return;e.preventDefault();const f=Object.fromEntries(new FormData(e.target));
 $('#addmsg').textContent='Adding and analysing… (about 1 min)';try{const r=await api('/api/channels',f);CH=r.key;localStorage.setItem('ch',CH);
 addDlg.close();e.target.reset();$('#addmsg').textContent='';loadChannels()}catch(err){$('#addmsg').textContent='Error: '+err.message}};
loadChannels();
</script></body></html>"""


class DashHandler(approve.Handler):
    def json(self, code: int, obj) -> None:
        self.send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):
        if not self.authed():
            return super().do_GET()  # shows the PIN message
        path = urlparse(self.path).path
        cookie = {"Set-Cookie": f"pin={approve.PIN}; HttpOnly; SameSite=Strict; Path=/"}
        if path == "/":
            return self.send(200, PAGE.encode("utf-8"), extra=cookie)
        if path == "/review":
            return self.send(200, approve.list_page(), extra=cookie)
        if path == "/api/channels":
            niches = [k for k in json.loads(NICHES.read_text(encoding="utf-8")) if not k.startswith("_")]
            return self.json(200, {"channels": channels(), "niches": niches})
        m = re.match(r"^/api/channel/([\w-]+)$", path)
        if m:
            key = m.group(1)
            if key not in channels():
                return self.json(404, {"error": "unknown channel"})
            return self.json(200, {"channel": channels()[key], "profile": load(key), "content": content(key)})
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
