"""Phone link: a tiny web page on your Wi-Fi to swap clips with your phone.

Open the QR code's address on the phone (same network). The page shows your
latest clips to copy, and a box to send text to the PC. Every request must
carry the random token from the QR code; nothing is reachable without it.
"""

from __future__ import annotations

import hmac
import json
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlparse

MAX_BODY = 200_000
MAX_IMAGE = 20_000_000


DEFAULT_TEXTS = {
    "lang": "en", "placeholder": "Type or paste here to send it to your PC", "send": "Send to PC",
    "paste": "Paste from phone", "photo": "Send a photo or screenshot",
    "js": {"copied": "Copied", "longpress": "Long-press the box and choose Paste", "sent": "Sent to your PC",
           "failed": "Failed", "copy": "Copy", "photo_ok": "Photo is on your PC's clipboard"},
}


FALLBACK_COLORS = {"BG": "#202020", "PANEL": "#272727", "RAISED": "#2f2f2f", "LINE": "#3a3a3a", "FG": "#ffffff",
                   "MUTED": "#b5b5b5", "ACCENT": "#4cc2ff", "ON_ACCENT": "#000000"}


def html_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def lan_ip() -> str:
    """The PC's address on the local network (no packets are sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def lan_ips() -> list[str]:
    """Every IPv4 address of this PC that a phone could reach, most likely first.

    Virtual adapters (VirtualBox 192.168.56.x, Hyper-V/WSL 172.16-31.x) go last,
    because a phone on the Wi-Fi can't reach them.
    """
    found = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(info[4][0])
    except OSError:
        pass
    main = lan_ip()
    ips = []
    for ip in [main] + found:
        if ip not in ips and not ip.startswith(("127.", "169.254.", "0.")):
            ips.append(ip)

    def rank(ip: str) -> int:
        a, b, c = (int(x) for x in ip.split(".")[:3])
        if (a, b, c) == (192, 168, 56):
            return 3
        if a == 172 and 16 <= b <= 31:
            return 2
        return 0 if ip == main else 1
    return sorted(ips, key=rank) or ["127.0.0.1"]


PAGE = """<!doctype html><html lang="%(t_lang)s"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>ClipVault</title><style>
:root{--bg:%(BG)s;--panel:%(PANEL)s;--raised:%(RAISED)s;--line:%(LINE)s;--fg:%(FG)s;--muted:%(MUTED)s;
--accent:%(ACCENT)s;--on:%(ON_ACCENT)s}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:16px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;padding:18px 16px 40px}
h1{font-size:20px;margin:4px 0 16px;display:flex;align-items:center;gap:10px}
h1 i{width:14px;height:18px;border-radius:4px;background:var(--accent);display:inline-block}
textarea{width:100%%;min-height:96px;background:var(--panel);color:var(--fg);border:1px solid var(--line);
border-radius:12px;padding:12px;font:inherit;resize:vertical}
textarea:focus{outline:none;border-color:var(--accent)}
button{font:inherit;border:0;border-radius:10px;padding:11px 16px;background:var(--accent);color:var(--on);
font-weight:600}
.row{display:flex;gap:10px;margin:10px 0 22px}.row button{flex:1}
.ghost{background:var(--raised);color:var(--fg);font-weight:500}
ul{list-style:none;margin:0;padding:0}
li{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px;margin-bottom:10px;
animation:in .3s ease both}
li p{margin:0 0 8px;white-space:pre-wrap;word-break:break-word;max-height:8.4em;overflow:hidden}
li small{color:var(--muted)}li .bar{display:flex;align-items:center;justify-content:space-between}
li button{padding:7px 14px;font-size:14px}
.photo{display:block;margin:-8px 0 22px}.photo input{display:none}
.photo span{display:block;text-align:center;border:1px dashed var(--line);border-radius:10px;padding:12px;
color:var(--muted)}#bar{height:3px;background:var(--raised);border-radius:2px;margin:-14px 0 20px;display:none}
#bar i{display:block;height:100%%;width:0;background:var(--accent);border-radius:2px;transition:width .2s}
#toast{position:fixed;left:50%%;bottom:24px;transform:translateX(-50%%);background:var(--fg);color:var(--bg);
padding:10px 16px;border-radius:20px;opacity:0;transition:opacity .2s}
@keyframes in{from{opacity:0;transform:translateY(8px)}}
</style></head><body>
<h1><i></i>ClipVault</h1>
<textarea id="t" placeholder="%(t_placeholder)s"></textarea>
<div class="row"><button onclick="send()">%(t_send)s</button>
<button class="ghost" onclick="pasteIn()">%(t_paste)s</button></div>
<label class="photo"><input id="f" type="file" accept="image/*" onchange="sendPhoto(this)">
<span>%(t_photo)s</span></label>
<div id="bar"><i></i></div>
<ul id="list"></ul><div id="toast"></div>
<script>
const T=new URLSearchParams(location.search).get("t");
const L=%(t_js)s;
function toast(m){const e=document.getElementById("toast");e.textContent=m;e.style.opacity=1;
setTimeout(()=>e.style.opacity=0,1600)}
function copy(text){if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(text)
.then(()=>toast(L.copied));return}const a=document.createElement("textarea");a.value=text;
document.body.appendChild(a);a.select();document.execCommand("copy");a.remove();toast(L.copied)}
async function pasteIn(){try{document.getElementById("t").value=await navigator.clipboard.readText()}
catch(e){toast(L.longpress)}}
function sendPhoto(input){const f=input.files[0];if(!f)return;const bar=document.getElementById("bar");
bar.style.display="block";const x=new XMLHttpRequest();x.open("POST","api/image?t="+T);
x.upload.onprogress=e=>{if(e.lengthComputable)bar.firstChild.style.width=(100*e.loaded/e.total)+"%%"};
x.onload=()=>{bar.style.display="none";bar.firstChild.style.width=0;input.value="";
toast(x.status==200?L.photo_ok:L.failed)};x.onerror=()=>{bar.style.display="none";toast(L.failed)};
x.setRequestHeader("content-type",f.type||"application/octet-stream");x.send(f)}
async function send(){const el=document.getElementById("t");if(!el.value.trim())return;
const r=await fetch("api/send?t="+T,{method:"POST",headers:{"content-type":"application/json"},
body:JSON.stringify({text:el.value})});if(r.ok){el.value="";toast(L.sent);load()}else toast(L.failed)}
let last="";async function load(){const r=await fetch("api/clips?t="+T);if(!r.ok)return;
const d=await r.json();const key=JSON.stringify(d);if(key===last)return;last=key;
const ul=document.getElementById("list");ul.innerHTML="";d.clips.forEach(c=>{const li=document.createElement("li");
const p=document.createElement("p");p.textContent=c.text;const bar=document.createElement("div");bar.className="bar";
const s=document.createElement("small");s.textContent=c.meta;const b=document.createElement("button");
b.textContent=L.copy;b.onclick=()=>copy(c.text);bar.append(s,b);li.append(p,bar);ul.append(li)})}
load();setInterval(load,3000);
</script></body></html>"""


class PhoneServer:
    def __init__(self, get_clips: Callable[[], list], on_send: Callable[[str], None], palette: dict,
                 port: int = 8787, host: str = "0.0.0.0", token: str | None = None,
                 on_image: Callable[[bytes], None] | None = None, texts: dict | None = None):
        self.get_clips = get_clips
        self.on_send = on_send
        self.on_image = on_image
        self.texts = {**DEFAULT_TEXTS, **(texts or {})}
        self.palette = palette
        self.token = token or secrets.token_urlsafe(18)
        self.host, self.port = host, port
        self.public_host: str | None = None  # the address shown in the QR code
        self.httpd: ThreadingHTTPServer | None = None

    @property
    def url(self) -> str:
        host = self.public_host or (lan_ip() if self.host == "0.0.0.0" else self.host)
        return f"http://{host}:{self.port}/?t={self.token}"

    def start(self) -> str:
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _ok_token(self) -> bool:
                q = parse_qs(urlparse(self.path).query)
                given = (q.get("t") or [""])[0]
                return hmac.compare_digest(given.encode(), server.token.encode())

            def _send(self, code: int, body: bytes, ctype: str):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if not self._ok_token():
                    return self._send(403, b"Forbidden", "text/plain")
                path = urlparse(self.path).path
                if path == "/":
                    values = {**FALLBACK_COLORS,
                              **{k: v for k, v in server.palette.items() if isinstance(v, str)}}
                    values.update({f"t_{k}": html_escape(v) for k, v in server.texts.items() if k != "js"})
                    values["t_js"] = json.dumps(server.texts["js"]).replace("<", "\\u003c")
                    page = PAGE % values
                    return self._send(200, page.encode(), "text/html; charset=utf-8")
                if path == "/api/clips":
                    data = json.dumps({"clips": server.get_clips()}).encode()
                    return self._send(200, data, "application/json")
                self._send(404, b"Not found", "text/plain")

            def do_POST(self):
                path = urlparse(self.path).path
                if self._ok_token() and path == "/api/image" and server.on_image is not None:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n <= 0 or n > MAX_IMAGE:
                        return self._send(413, b"Too large", "text/plain")
                    data = self.rfile.read(n)
                    server.on_image(data)
                    return self._send(200, b'{"ok":true}', "application/json")
                if not self._ok_token() or path != "/api/send":
                    return self._send(403, b"Forbidden", "text/plain")
                n = int(self.headers.get("Content-Length") or 0)
                if n <= 0 or n > MAX_BODY:
                    return self._send(413, b"Too large", "text/plain")
                try:
                    text = json.loads(self.rfile.read(n).decode("utf-8"))["text"]
                    if not isinstance(text, str) or not text.strip():
                        raise ValueError
                except (ValueError, KeyError, TypeError):
                    return self._send(400, b"Bad request", "text/plain")
                server.on_send(text)
                self._send(200, b'{"ok":true}', "application/json")

        self.httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, name="ClipVault-phone", daemon=True).start()
        return self.url

    def stop(self) -> None:
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None

    @property
    def running(self) -> bool:
        return self.httpd is not None
