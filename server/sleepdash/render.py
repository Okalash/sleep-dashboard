"""Draws the sleep screen with Pillow: no browser, four grey levels.

Layouts are written for a 480x800 (portrait) or 800x480 (landscape) base and
scaled by `s`, while horizontal splits use the real width, so the X3's
528x792 panel and other sizes come out evenly. Landscape layouts are drawn
upright and rotated to the panel's portrait frame at the end, because
CrossPoint always paints the sleep image in portrait.
"""

import json
import math
import os
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .i18n import Tr
from .store import BookState, Stats
from .weather import Forecast

BLACK, DARK, LIGHT, WHITE = 0, 85, 170, 255
HERE = os.path.dirname(__file__)
FONT_FILES = {
    "regular": "Inter-Regular.ttf",
    "medium": "Inter-Medium.ttf",
    "semibold": "Inter-SemiBold.ttf",
    "bold": "Inter-Bold.ttf",
}
with open(os.path.join(HERE, "icons.json"), encoding="utf-8") as _f:
    ICONS = {k: chr(int(v, 16)) for k, v in json.load(_f).items()}

ALL_BLOCKS = ("now", "hourly", "forecast", "calendar", "reading", "week", "updated")
MINUS = "−"


@lru_cache(maxsize=128)
def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(os.path.join(HERE, "fonts", FONT_FILES[weight]), max(6, size))


@lru_cache(maxsize=64)
def icon_font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(os.path.join(HERE, "fonts", "lucide-subset.ttf"), max(6, size))


@dataclass
class Screen:
    tr: Tr
    width: int  # physical panel width (portrait)
    height: int
    orient: str  # portrait | portrait_inv | landscape_cw | landscape_ccw
    blocks: set = field(default_factory=lambda: set(ALL_BLOCKS))
    city: str = ""
    forecast: Forecast | None = None
    now: datetime | None = None  # local time at the location
    book: BookState = field(default_factory=BookState)
    stats: Stats | None = None


def temp(v) -> str:
    if v is None:
        return "–"
    n = round(v)
    return (MINUS if n < 0 else "") + f"{abs(n)}°"


def weather_icon(code: int, is_day: bool) -> str:
    if code == 0:
        return "sun" if is_day else "moon"
    if code in (1, 2):
        return "cloud-sun" if is_day else "cloud-moon"
    if code == 3:
        return "cloud"
    if code in (45, 48):
        return "cloud-fog"
    if 51 <= code <= 57:
        return "cloud-drizzle"
    if 61 <= code <= 67:
        return "cloud-rain"
    if 71 <= code <= 77 or code in (85, 86):
        return "cloud-snow"
    if 80 <= code <= 82:
        return "cloud-sun-rain" if is_day else "cloud-moon-rain"
    if 95 <= code <= 99:
        return "cloud-lightning"
    return "cloud"


@dataclass
class Wx:
    """The parts of a forecast the layouts use."""

    temp: str
    code: int
    is_day: bool
    hi: str
    lo: str
    precip: int | None
    hourly: list  # (datetime, temp, code, is_day)
    daily: list  # (date, code, hi, lo)


def extract(fc: Forecast) -> Wx | None:
    try:
        d = fc.data
        cur, hourly, daily = d["current"], d["hourly"], d["daily"]
        times = hourly["time"]
        key = cur["time"][:13] + ":00"
        i = times.index(key) if key in times else 0
        hours = []
        for j in range(i + 1, min(i + 5, len(times))):
            hours.append((
                datetime.fromisoformat(times[j]),
                temp(hourly["temperature_2m"][j]),
                int(hourly["weather_code"][j] or 0),
                bool(hourly["is_day"][j]),
            ))
        days = []
        for j in range(1, min(4, len(daily["time"]))):
            days.append((
                date.fromisoformat(daily["time"][j]),
                int(daily["weather_code"][j] or 0),
                temp(daily["temperature_2m_max"][j]),
                temp(daily["temperature_2m_min"][j]),
            ))
        p = hourly.get("precipitation_probability", [None] * len(times))[i]
        return Wx(
            temp=temp(cur["temperature_2m"]),
            code=int(cur["weather_code"] or 0),
            is_day=bool(cur["is_day"]),
            hi=temp(daily["temperature_2m_max"][0]),
            lo=temp(daily["temperature_2m_min"][0]),
            precip=None if p is None else int(p),
            hourly=hours,
            daily=days,
        )
    except (KeyError, IndexError, TypeError, ValueError):
        return None


class Painter:
    def __init__(self, img: Image.Image, s: float):
        self.img = img
        self.d = ImageDraw.Draw(img)
        self.s = s

    def px(self, v: float) -> int:
        return max(1, round(v * self.s))

    def f(self, weight: str, size: float) -> ImageFont.FreeTypeFont:
        return font(weight, self.px(size))

    def text(self, xy, s, fnt, fill=BLACK, anchor="la"):
        self.d.text(xy, s, font=fnt, fill=fill, anchor=anchor)

    def width(self, s, fnt) -> float:
        return fnt.getlength(s)

    def fit(self, s: str, fnt, maxw: float) -> str:
        if self.width(s, fnt) <= maxw:
            return s
        while s and self.width(s + "…", fnt) > maxw:
            s = s[:-1]
        return s.rstrip() + "…"

    def shrink(self, s: str, weight: str, size: float, maxw: float, floor: float = 0.7):
        """Largest font from size down to size*floor that fits s in maxw (fit() cuts the rest)."""
        cur = size
        while cur > size * floor and self.width(s, self.f(weight, cur)) > maxw:
            cur -= 0.5
        return self.f(weight, cur)

    def wrap(self, s: str, fnt, maxw: float, max_lines: int) -> list[str]:
        words, lines, cur = s.split(), [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if self.width(t, fnt) <= maxw:
                cur = t
                continue
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) == max_lines:
                break
        if cur and len(lines) < max_lines:
            lines.append(cur)
        rest = " ".join(words)
        if lines and " ".join(lines) != rest:
            lines[-1] = self.fit(lines[-1] + "…", fnt, maxw)
        return [self.fit(l, fnt, maxw) for l in lines] or [""]

    def icon(self, name: str, x: float, y: float, size: float, fill=BLACK):
        """Icon with its top-left corner at (x, y); size in base units."""
        px = self.px(size)
        self.d.text((x + px / 2, y + px / 2), ICONS[name], font=icon_font(px), fill=fill, anchor="mm")

    def hline(self, x0, x1, y, fill=LIGHT, w=1):
        self.d.rectangle([x0, y, x1, y + max(1, w) - 1], fill=fill)

    def vline(self, x, y0, y1, fill=LIGHT, w=1):
        self.d.rectangle([x, y0, x + max(1, w) - 1, y1], fill=fill)


# ---------------------------------------------------------------- blocks


def header(p: Painter, sc: Screen, x0: float, x1: float, y: float) -> float:
    tr = sc.tr
    s = p.s
    fd, fc = p.f("bold", 22), p.f("semibold", 18)
    mid = y + 15 * s
    right = x1
    if sc.city:
        city = p.fit(sc.city, fc, (x1 - x0) * 0.45)
        cw = p.width(city, fc)
        p.text((x1, mid), city, fc, anchor="rm")
        p.icon("map-pin", x1 - cw - 22 * s, mid - 8 * s, 16)
        right = x1 - cw - 32 * s
    p.text((x0, mid), p.fit(tr.long_date(sc.now.date()), fd, right - x0), fd, anchor="lm")
    line_y = y + 32 * s
    p.hline(x0, x1, line_y, BLACK, p.px(2))
    return line_y + p.px(2) - y


def current(p: Painter, wx: Wx, sc: Screen, x0: float, x1: float, y: float, big: float) -> float:
    s = p.s
    icon = big * 0.94
    p.icon(weather_icon(wx.code, wx.is_day), x0, y + (big - icon) / 2 * s, icon)
    ft = p.f("semibold", big)
    tx = x0 + (icon + 12) * s
    p.text((tx, y + big / 2 * s), wx.temp, ft, anchor="lm")
    ix = tx + p.width(wx.temp, ft) + 18 * s
    maxw = x1 - ix
    tr = sc.tr
    p.text((ix, y + (big / 2 - 30) * s), p.fit(tr.condition(wx.code), p.f("semibold", 20), maxw), p.f("semibold", 20))
    p.text((ix, y + (big / 2 - 3) * s), p.fit(tr.t("high_low", hi=wx.hi, lo=wx.lo), p.f("regular", 15), maxw), p.f("regular", 15), DARK)
    if wx.precip is not None:
        p.icon("droplet", ix, y + (big / 2 + 19) * s, 14, DARK)
        p.text((ix + 19 * s, y + (big / 2 + 18) * s), tr.t("precip", p=wx.precip), p.f("regular", 15), DARK)
    return big * s


def hourly(p: Painter, wx: Wx, sc: Screen, x0: float, x1: float, y: float) -> float:
    s = p.s
    p.hline(x0, x1, y)
    y0 = y + 10 * s
    n = max(1, len(wx.hourly))
    colw = (x1 - x0) / n
    for i, (t, tt, code, day) in enumerate(wx.hourly):
        cx = x0 + colw * (i + 0.5)
        p.text((cx, y0), sc.tr.hour(t), p.f("semibold", 14), DARK, anchor="mt")
        p.icon(weather_icon(code, day), cx - 14 * s, y0 + 22 * s, 28)
        p.text((cx, y0 + 56 * s), tt, p.f("semibold", 18), anchor="mt")
    yb = y0 + 80 * s
    p.hline(x0, x1, yb)
    return yb + 1 - y


def forecast_list(p: Painter, wx: Wx, sc: Screen, x0: float, x1: float, y: float) -> float:
    s = p.s
    p.text((x0, y), sc.tr.t("forecast"), p.f("bold", 16))
    fr, fd = p.f("medium", 15), p.f("semibold", 16)
    names = [sc.tr.weekday_short(d.weekday()) for d, *_ in wx.daily]
    ix = x0 + max([p.width(n, fd) for n in names] + [0]) + 8 * s
    for i, (d, code, hi, lo) in enumerate(wx.daily):
        cy = y + (28 + 42 * i + 17) * s
        p.text((x0, cy), names[i], fd, anchor="lm")
        p.icon(weather_icon(code, True), ix, cy - 11 * s, 22)
        tx = ix + 30 * s
        p.text((tx, cy), p.fit(f"{hi} / {lo}", fr, x1 - tx), fr, anchor="lm")
    return (28 + 42 * len(wx.daily)) * s


def forecast_row(p: Painter, wx: Wx, sc: Screen, x0: float, x1: float, y: float) -> float:
    s = p.s
    n = max(1, len(wx.daily))
    colw = (x1 - x0) / n
    for i, (d, code, hi, lo) in enumerate(wx.daily):
        cx = x0 + colw * (i + 0.5)
        p.text((cx, y), sc.tr.weekday_short(d.weekday()), p.f("semibold", 15), anchor="mt")
        p.icon(weather_icon(code, True), cx - 12 * s, y + 22 * s, 24)
        p.text((cx, y + 52 * s), f"{hi} / {lo}", p.f("medium", 15), anchor="mt")
    return 72 * s


def calendar(p: Painter, sc: Screen, x0: float, x1: float, y: float, cell: float) -> float:
    s = p.s
    tr = sc.tr
    today = sc.now.date()
    p.text((x0, y), tr.month_title(today), p.f("bold", 16))
    colw = (x1 - x0) / 7
    hy = y + 26 * s
    for c in range(7):
        wd = (tr.first_weekday + c) % 7
        p.text((x0 + colw * (c + 0.5), hy), tr.weekday_narrow(wd), p.f("semibold", 12), DARK if wd >= 5 else BLACK, anchor="mt")
    gy = hy + 20 * s
    first = date(today.year, today.month, 1)
    offset = (first.weekday() - tr.first_weekday) % 7
    days = monthrange(today.year, today.month)[1]
    rows = math.ceil((offset + days) / 7)
    ch = cell * s
    r_today = min(colw, ch) / 2 - 1
    fn, fb = p.f("medium", cell * 0.54), p.f("bold", cell * 0.54)
    for n in range(1, days + 1):
        k = offset + n - 1
        r, c = divmod(k, 7)
        cx, cy = x0 + colw * (c + 0.5), gy + ch * (r + 0.5)
        wd = (tr.first_weekday + c) % 7
        if n == today.day:
            p.d.ellipse([cx - r_today, cy - r_today, cx + r_today, cy + r_today], fill=BLACK)
            p.text((cx, cy), str(n), fb, WHITE, anchor="mm")
        else:
            p.text((cx, cy), str(n), fn, DARK if wd >= 5 else BLACK, anchor="mm")
    return gy + rows * ch - y


def reading(p: Painter, sc: Screen, x0: float, x1: float, y: float, max_h: float, compact: bool) -> float:
    """The 'now reading' card. Drops the week chart if it does not fit in max_h."""
    s = p.s
    tr = sc.tr
    bk = sc.book
    st = sc.stats
    padx, pady = (14 if compact else 16) * s, (12 if compact else 14) * s
    ix0, ix1 = x0 + padx, x1 - padx
    yy = y + pady
    p.icon("book-open", ix0, yy, 15 if compact else 16, DARK)
    p.text((ix0 + 22 * s, yy + 8 * s), tr.t("reading_now"), p.f("bold", 12), DARK, anchor="lm")
    yy += 26 * s
    if bk.book:
        ft = p.f("bold", 18 if compact else 20)
        lh = (23 if compact else 25) * s
        for line in p.wrap(bk.title, ft, ix1 - ix0, 2):
            p.text((ix0, yy), line, ft)
            yy += lh
        if bk.author:
            fa = p.f("regular", 13 if compact else 14)
            p.text((ix0, yy + 1 * s), p.fit(bk.author, fa, ix1 - ix0), fa, DARK)
            yy += 19 * s
        yy += 8 * s
        pct = max(0, min(100, bk.percent or 0))
        fp = p.f("bold", 20 if compact else 22)
        label = f"{pct}%"
        lw = p.width(label, fp)
        bh = (12 if compact else 14) * s
        bx1 = ix1 - lw - 12 * s
        by = yy + 4 * s
        r = bh / 2
        p.d.rounded_rectangle([ix0, by, bx1, by + bh], radius=r, outline=BLACK, width=p.px(2))
        fill_w = (bx1 - ix0) * pct / 100
        if fill_w > 2:
            p.d.rounded_rectangle([ix0, by, ix0 + fill_w, by + bh], radius=r, fill=BLACK)
        p.text((ix1, by + bh / 2), label, fp, anchor="rm")
        yy += 26 * s
    else:
        p.text((ix0, yy), p.fit(tr.t("no_book"), p.f("regular", 15), ix1 - ix0), p.f("regular", 15), DARK)
        yy += 24 * s
    if st is not None:
        yy += 8 * s
        p.hline(ix0, ix1, yy)
        yy += 10 * s
        vals = [
            (tr.duration(st.today_secs), tr.t("today"), False),
            (tr.duration(st.week_secs), tr.t("last7"), False),
            (tr.t("days", n=st.streak_days), tr.t("in_a_row"), True),
        ]
        colw = (ix1 - ix0) / 3
        vsize = 15 if compact else 18
        lsize = 11 if compact else 12
        for i, (v, lab, flame) in enumerate(vals):
            cx = ix0 + colw * i
            tx = cx
            if flame and st.streak_days:
                p.icon("flame", cx, yy + 1 * s, 15 if compact else 16)
                tx = cx + 20 * s
            maxw = colw - 6 * s - (tx - cx)
            fv = p.shrink(v, "bold", vsize, maxw)
            p.text((tx, yy), p.fit(v, fv, maxw), fv)
            fl = p.shrink(lab, "regular", lsize, colw - 6 * s, 0.85)
            p.text((cx, yy + (20 if compact else 24) * s), p.fit(lab, fl, colw - 6 * s), fl, DARK)
        yy += (36 if compact else 40) * s
        chart_h = 58 * s
        if "week" in sc.blocks and not compact and yy + chart_h + pady <= y + max_h:
            yy += 8 * s
            week = st.week
            mx = max([v for _, v in week] + [1])
            colw = (ix1 - ix0) / 7
            bw = colw - 8 * s
            base = yy + 30 * s
            for i, (d, v) in enumerate(week):
                bx = ix0 + colw * i + 4 * s
                is_today = i == len(week) - 1
                h = 2 * s if v == 0 else max(4 * s, 30 * s * v / mx)
                p.d.rectangle([bx, base - h, bx + bw, base], fill=BLACK if is_today else DARK)
                p.text((bx + bw / 2, base + 4 * s), tr.weekday_narrow(d.weekday()),
                       p.f("bold" if is_today else "medium", 11), DARK, anchor="mt")
            yy = base + 18 * s
    yy += pady
    p.d.rounded_rectangle([x0, y, x1, yy], radius=12 * s, outline=BLACK, width=p.px(2))
    return yy - y


def footer(p: Painter, sc: Screen, x0: float, x1: float, y_base: float):
    f = p.f("regular", 11)
    if "updated" in sc.blocks:
        p.text((x0, y_base), sc.tr.t("updated", time=sc.tr.time(sc.now)), f, DARK, anchor="ls")
    if sc.forecast is not None:
        p.text((x1, y_base), sc.tr.t("credit"), f, DARK, anchor="rs")


# ---------------------------------------------------------------- layouts


def portrait(img: Image.Image, sc: Screen):
    W, H = img.size
    s = min(W / 480, H / 800)
    p = Painter(img, s)
    pad = 26 * s
    x0, x1 = pad, W - pad
    y = 22 * s
    y += header(p, sc, x0, x1, y) + 14 * s
    wx = extract(sc.forecast) if sc.forecast else None
    b = sc.blocks
    if wx is None and b & {"now", "hourly", "forecast"}:
        p.text((x0, y), sc.tr.t("no_weather"), p.f("regular", 16), DARK)
        y += 30 * s
    if wx and "now" in b:
        y += current(p, wx, sc, x0, x1, y, 72) + 14 * s
    if wx and "hourly" in b:
        y += hourly(p, wx, sc, x0, x1, y) + 14 * s
    cal_on, fc_on = "calendar" in b, bool(wx) and "forecast" in b
    if cal_on and fc_on:
        fw = 152 * s
        cw = x1 - x0 - fw - 33 * s
        h1 = calendar(p, sc, x0, x0 + cw, y, 28)
        h2 = forecast_list(p, wx, sc, x1 - fw, x1, y)
        p.vline(x0 + cw + 16 * s, y, y + max(h1, h2))
        y += max(h1, h2) + 14 * s
    elif cal_on:
        y += calendar(p, sc, x0, x1, y, 32) + 14 * s
    elif fc_on:
        y += forecast_row(p, wx, sc, x0, x1, y) + 14 * s
    foot = H - 14 * s
    if "reading" in b:
        reading(p, sc, x0, x1, y, foot - 18 * s - y, compact=False)
    footer(p, sc, x0, x1, foot)


def landscape(img: Image.Image, sc: Screen):
    W, H = img.size
    s = min(W / 800, H / 480)
    p = Painter(img, s)
    pad = 26 * s
    x0, x1 = pad, W - pad
    y = 20 * s
    y += header(p, sc, x0, x1, y) + 12 * s
    foot = H - 14 * s
    wx = extract(sc.forecast) if sc.forecast else None
    b = sc.blocks
    left_on = bool(b & {"now", "hourly", "forecast"})
    rx = x0
    if left_on:
        lw = 420 * s
        ly = y
        if wx is None:
            p.text((x0, ly), sc.tr.t("no_weather"), p.f("regular", 16), DARK)
        else:
            if "now" in b:
                ly += current(p, wx, sc, x0, x0 + lw, ly, 64) + 12 * s
            if "hourly" in b:
                ly += hourly(p, wx, sc, x0, x0 + lw, ly) + 12 * s
            if "forecast" in b:
                forecast_row(p, wx, sc, x0, x0 + lw, ly)
        p.vline(x0 + lw + 22 * s, y, foot - 18 * s)
        rx = x0 + lw + 45 * s
    ry = y
    if "calendar" in b:
        ry += calendar(p, sc, rx, x1, ry, 24) + 12 * s
    if "reading" in b:
        reading(p, sc, rx, x1, ry, foot - 18 * s - ry, compact=True)
    footer(p, sc, x0, x1, foot)


def render(sc: Screen) -> Image.Image:
    """Returns the final L-mode image at the physical (portrait) panel size."""
    landscape_mode = sc.orient in ("landscape_cw", "landscape_ccw")
    w, h = (sc.height, sc.width) if landscape_mode else (sc.width, sc.height)
    img = Image.new("L", (w, h), WHITE)
    (landscape if landscape_mode else portrait)(img, sc)
    if sc.orient == "landscape_cw":
        img = img.transpose(Image.Transpose.ROTATE_270)
    elif sc.orient == "landscape_ccw":
        img = img.transpose(Image.Transpose.ROTATE_90)
    elif sc.orient == "portrait_inv":
        img = img.transpose(Image.Transpose.ROTATE_180)
    return img
