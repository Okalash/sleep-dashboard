"""HTTP API used by the CrossPoint plugin.

GET  /v1/sleep.bmp    the sleep image (sleep.enter download)
POST /v1/session      one reader.session event
GET  /v1/preview.png  the same image as PNG, for the settings page
GET  /v1/ping         auth check for the settings page
GET  /healthz         liveness, no auth
"""

import hashlib
import hmac
import io
import json
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import __version__
from .bmp import encode_2bpp, quantize
from .config import Settings
from .i18n import LANGUAGES, Tr
from .render import ALL_BLOCKS, Screen, render
from .store import BookState, Stats, Store
from .weather import WeatherCache

log = logging.getLogger("http")

PANELS = {"X4": (480, 800), "X3": (528, 792)}
READER_ORIENT = {"0": "portrait", "1": "landscape_cw", "2": "portrait_inv", "3": "landscape_ccw"}
ORIENTS = {"portrait", "portrait_inv", "landscape_cw", "landscape_ccw"}
MAX_BODY = 4096


def header(h, name: str) -> str:
    """A header value, UTF-8 decoded; empty for unresolved templates like {event.book}."""
    v = h.get(name)
    if not v:
        return ""
    try:
        v = v.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    v = v.strip()
    if v.startswith("{") and v.endswith("}"):
        return ""
    return v[:300]


def title_from_path(path: str) -> tuple[str, str]:
    stem = os.path.splitext(os.path.basename(path))[0].replace("_", " ").strip()
    if " - " in stem:
        author, title = stem.split(" - ", 1)
        return title.strip(), author.strip()
    return stem, ""


def as_int(v, default=None):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


class App:
    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self.store = Store(cfg.data_dir)
        self.weather = WeatherCache(cfg.weather_ttl)
        self._cache_lock = threading.Lock()
        self._cache: dict[str, tuple[str, bytes]] = {}

    def authorized(self, handler, query) -> bool:
        given = handler.headers.get("X-Key") or (query.get("key") or [""])[0]
        return hmac.compare_digest(given.encode(), self.cfg.key.encode())

    def screen(self, q: dict, device: str, sample: bool = False) -> Screen:
        g = lambda k, d="": (q.get(k) or [d])[0].strip()  # noqa: E731
        lang = g("lang", "en")
        tr = Tr(lang, g("cc"), g("tf", "auto"), g("ws", "auto"))
        w, h = PANELS.get(g("dev", "X4").upper(), PANELS["X4"])
        orient = g("orient", "auto")
        if orient not in ORIENTS:
            orient = READER_ORIENT.get(g("ro", "0"), "portrait")
        blocks = {b for b in g("blocks", ",".join(ALL_BLOCKS)).split(",") if b in ALL_BLOCKS}
        fc = None
        lat, lon = g("lat"), g("lon")
        try:
            lat_f, lon_f = float(lat), float(lon)
            if -90 <= lat_f <= 90 and -180 <= lon_f <= 180:
                fc = self.weather.get(lat_f, lon_f, "f" if g("unit") == "f" else "c")
        except ValueError:
            pass
        offset = fc.utc_offset if fc else 0
        now = datetime.now(timezone(timedelta(seconds=offset))).replace(tzinfo=None)
        book = self.store.get_state(device)
        stats = self.store.stats(device, now.date(), offset)
        if sample and not book.book:
            book = BookState("sample.epub", "Tini zabutykh predkiv" if lang != "uk" else "Тіні забутих предків",
                             "Mykhailo Kotsiubynsky" if lang != "uk" else "Михайло Коцюбинський", 64)
            week = [(now.date() - timedelta(days=6 - i), m * 60) for i, m in enumerate([25, 40, 0, 55, 70, 30, 42])]
            stats = Stats(42 * 60, sum(v for _, v in week), 4, week)
        return Screen(tr=tr, width=w, height=h, orient=orient, blocks=blocks, city=g("city")[:40],
                      forecast=fc, now=now, book=book, stats=stats)

    def update_book(self, handler, device: str) -> None:
        path = header(handler.headers, "X-Book")
        if not path:
            return  # slept from outside a book: keep the last one
        st = self.store.get_state(device)
        pct = as_int(header(handler.headers, "X-Percent"))
        end_pct = as_int(header(handler.headers, "X-End-Percent"))
        if end_pct == 100:
            pct = 100
        title = header(handler.headers, "X-Title")
        author = header(handler.headers, "X-Author")
        if not title:
            title, guessed = title_from_path(path)
            author = author or guessed
        st = BookState(path, title, author, pct if pct is not None else (st.percent if st.book == path else None))
        self.store.save_state(device, st)

    def image(self, sc: Screen, device: str) -> bytes:
        key_src = repr((
            sc.tr.lang, sc.tr.locale, sc.tr.h24, sc.tr.first_weekday, sc.width, sc.height, sc.orient,
            sorted(sc.blocks), sc.city, sc.forecast.fetched if sc.forecast else 0,
            sc.now.strftime("%Y-%m-%d %H:%M"), sc.book, sc.stats,
        ))
        key = hashlib.sha256(key_src.encode()).hexdigest()
        with self._cache_lock:
            hit = self._cache.get(device)
        if hit and hit[0] == key:
            return hit[1]
        t0 = time.perf_counter()
        data = encode_2bpp(render(sc))
        log.info("rendered %s %dx%d %s in %.0f ms", device[:8], sc.width, sc.height, sc.orient,
                 (time.perf_counter() - t0) * 1000)
        with self._cache_lock:
            self._cache[device] = (key, data)
        return data


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"sleep-dashboard/{__version__}"
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):  # no query strings: they may carry the key
            log.debug("%s %s", self.command, urlsplit(self.path).path)

        def send(self, code: int, body: bytes, ctype: str = "text/plain; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def device(self) -> str:
            d = header(self.headers, "X-Device")
            return "".join(c for c in d if c.isalnum())[:64] or "default"

        def do_GET(self):
            url = urlsplit(self.path)
            q = parse_qs(url.query)
            if url.path == "/healthz":
                return self.send(200, b"ok")
            if url.path not in ("/v1/sleep.bmp", "/v1/preview.png", "/v1/ping"):
                return self.send(404, b"not found")
            if not app.authorized(self, q):
                return self.send(401, b"bad key")
            if url.path == "/v1/ping":
                body = json.dumps({"ok": True, "version": __version__, "languages": LANGUAGES}).encode()
                return self.send(200, body, "application/json")
            try:
                dev = self.device() if url.path == "/v1/sleep.bmp" else \
                    "".join(c for c in (q.get("device") or ["default"])[0] if c.isalnum())[:64] or "default"
                if url.path == "/v1/sleep.bmp":
                    app.update_book(self, dev)
                    sc = app.screen(q, dev)
                    return self.send(200, app.image(sc, dev), "image/bmp")
                sc = app.screen(q, dev, sample=(q.get("sample") or ["0"])[0] == "1")
                buf = io.BytesIO()
                quantize(render(sc)).save(buf, "PNG", optimize=True)
                return self.send(200, buf.getvalue(), "image/png")
            except Exception:
                log.exception("render failed")
                return self.send(500, b"render failed")

        def do_POST(self):
            url = urlsplit(self.path)
            if url.path != "/v1/session":
                return self.send(404, b"not found")
            length = as_int(self.headers.get("Content-Length"), 0)
            body = self.rfile.read(min(length, MAX_BODY)) if length > 0 else b""
            if not app.authorized(self, {}):
                return self.send(401, b"bad key")
            try:
                ev = json.loads(body.decode("utf-8"))
                stored = app.store.add_session(
                    self.device(), str(ev.get("id", ""))[:80], as_int(ev.get("start"), 0),
                    as_int(ev.get("secs"), 0), header(self.headers, "X-Book"),
                )
                log.info("session %s (%s s)%s", self.device()[:8], ev.get("secs"), "" if stored else " ignored")
            except (ValueError, AttributeError):
                # Answer 2xx anyway: a non-2xx would block the plugin's event queue on the reader.
                log.warning("unreadable session body ignored")
            return self.send(200, b"ok")

    return Handler


def serve(cfg: Settings) -> None:
    app = App(cfg)
    httpd = ThreadingHTTPServer((cfg.host, cfg.port), make_handler(app))
    httpd.daemon_threads = True
    log.info("sleep-dashboard %s listening on %s:%d", __version__, cfg.host, cfg.port)
    httpd.serve_forever()
