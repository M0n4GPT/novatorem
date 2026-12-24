"""Last.fm listening metadata for the GitHub README. No playback or audio."""
import base64
import logging
import os
import re
import unicodedata
from html import escape
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

import requests

# Public profile service: https://github.com/biancarosa/lastfm-last-played
API = "https://lastfm-last-played.biancarosa.com.br/{}/latest-song"
AGENT = {"User-Agent": "M0n4GPT-Profile/1.0 (+https://github.com/M0n4GPT/novatorem)"}
MAX_ART = 350_000
FALLBACK = """<svg xmlns="http://www.w3.org/2000/svg" width="270" height="54" viewBox="0 0 270 54">
<title>Find me on Spotify</title><rect width="270" height="54" rx="12" fill="#17171e"/>
<path d="M20 24v6m6-12v18m6-22v26m6-19v12m6-8v4" stroke="#1ed760" stroke-width="3.5" stroke-linecap="round"/>
<text x="61" y="33" font-family="Arial,sans-serif" font-size="17" font-weight="bold" fill="white">Find me on Spotify</text>
<path d="M237 33l12-12m-11 0h11v11" stroke="#1ed760" stroke-width="2" fill="none"/></svg>"""


def clean(value):
    if not isinstance(value, str):
        return ""
    return " ".join("".join(c for c in value if c.isprintable()).split())


def label(value, budget):
    # Truncate before XML escaping, including for wide CJK text.
    width = 0
    for pos, c in enumerate(value):
        width += 2 if unicodedata.east_asian_width(c) in "WF" else 1.4 if c in "MW@" else 1
        if width > budget:
            return escape(value[:pos].rstrip() + "…")
    return escape(value)


def get_track(user):
    r = requests.get(API.format(user), headers=AGENT, timeout=5, allow_redirects=False)
    if r.status_code != 200:
        logging.warning("Last.fm profile service HTTP %d", r.status_code)
        return None
    data = r.json()
    row = data.get("track") if isinstance(data, dict) else None
    if not isinstance(row, dict):
        return None
    artist = row.get("artist", {})
    artist = clean(artist.get("#text") if isinstance(artist, dict) else artist)
    name = clean(row.get("name"))
    if not artist or not name:
        return None
    attrs = row.get("@attr")
    active = isinstance(attrs, dict) and str(attrs.get("nowplaying")).lower() == "true"
    return name, artist, active, row.get("image")


def artwork(images):
    if not isinstance(images, list):
        return ""
    by_size = {i.get("size"): i.get("#text") for i in images if isinstance(i, dict)}
    for size in ("large", "extralarge", "medium"):
        url = by_size.get(size)
        if not isinstance(url, str) or not url:
            continue
        try:
            parts = urlsplit(url)
        except ValueError:
            continue
        if (parts.scheme != "https" or parts.netloc not in (
                "lastfm.freetls.fastly.net", "lastfm-img.freetls.fastly.net")
                or not re.fullmatch(r"/i/u/[A-Za-z0-9]+/[A-Fa-f0-9]+\.(?:jpg|png|jpeg|webp)", parts.path)
                or "2a96cbd8b46e442fc41c2b86b821562f" in url):
            continue
        try:
            with requests.get(url, stream=True, headers=AGENT, timeout=3, allow_redirects=False) as r:
                mime = r.headers.get("Content-Type", "").split(";")[0]
                if r.status_code != 200 or mime not in ("image/png", "image/jpeg", "image/webp"):
                    return ""
                buf = bytearray()
                for chunk in r.iter_content(16384):
                    buf.extend(chunk)
                    if len(buf) > MAX_ART:
                        return ""
                if (buf.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n"))
                        or (buf.startswith(b"RIFF") and buf[8:12] == b"WEBP")):
                    return "data:" + mime + ";base64," + base64.b64encode(buf).decode("ascii")
        except requests.RequestException:
            return ""
    return ""


def render(name, artist, active, cover=""):
    state = "NOW PLAYING" if active else "LAST PLAYED"
    accent = "#ff918c" if active else "#c0bbed"
    bars = "".join(
        f'<rect x="{139 + i*5}" y="{32-h/2}" width="3" height="{h}" rx="1.5" '
        f'style="animation-delay:-{i*.28:.2f}s"/>' for i,h in enumerate((7,14,10,5)))
    icon = (f'<g fill="{accent}" class="eq">{bars}</g>' if active else
            f'<g fill="none" stroke="{accent}" stroke-width="1.6"><circle cx="147" cy="32" r="7"/>'
            '<path d="M147 27v5l3 2"/></g>')
    art = (f'<image x="16" y="16" width="100" height="100" preserveAspectRatio="xMidYMid slice" '
           f'xlink:href="{escape(cover)}"/>' if cover else
           '<rect x="16" y="16" width="100" height="100" fill="url(#sky)"/>'
           '<circle cx="66" cy="66" r="40" fill="#171425"/>'
           '<circle cx="66" cy="66" r="30" stroke="#393448" stroke-width="10" stroke-dasharray="1 2" fill="none"/>'
           '<circle cx="66" cy="66" r="14" fill="#ff9890"/><circle cx="66" cy="66" r="3" fill="#201a31"/>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
 width="500" height="132" viewBox="0 0 500 132" font-family="Segoe UI, Arial, sans-serif">
<title>{state} · {escape(name)} — {escape(artist)} via Last.fm</title>
<defs>
<linearGradient id="panel" x2="1" y2=".4"><stop stop-color="#302236"/><stop offset=".76" stop-color="#171722"/></linearGradient>
<linearGradient id="sky" x2="0.3" y2="1"><stop stop-color="#ffc593"/><stop offset=".62" stop-color="#de747f"/><stop offset="1" stop-color="#47326d"/></linearGradient>
<clipPath id="art"><rect x="16" y="16" width="100" height="100" rx="9"/></clipPath>
<clipPath id="words"><rect x="134" y="46" width="349" height="72"/></clipPath>
<style>@media (prefers-reduced-motion:no-preference) {{.eq rect {{transform-origin:center;transform-box:fill-box;animation:beat .75s ease-in-out infinite alternate}}}}
@keyframes beat {{from {{transform:scaleY(.42)}} to {{transform:scaleY(1.18)}}}}</style>
</defs>
<rect width="500" height="132" rx="16" fill="url(#panel)"/>
<g clip-path="url(#art)">{art}</g>
{icon}<text x="165" y="36" fill="{accent}" font-weight="700" font-size="11" letter-spacing="1.65">{state}</text>
<text x="478" y="37" text-anchor="end" font-size="14" font-weight="600" fill="#cabfd1">Last.fm</text>
<g clip-path="url(#words)"><text x="137" y="73" font-size="24" font-weight="700" fill="#fff">{label(name,25)}</text>
<text x="138" y="101" font-size="17" fill="#d1cbda">{label(artist,36)}</text></g></svg>"""


def card():
    username = os.getenv("LASTFM_USERNAME", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", username):
        return FALLBACK
    try:
        track = get_track(username)
        if track:
            name, artist, active, images = track
            return render(name, artist, active, artwork(images))
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        logging.warning("Cannot load Last.fm metadata")
    return FALLBACK


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = card().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
        self.send_header("Cache-Control", "public, max-age=0, s-maxage=45")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
