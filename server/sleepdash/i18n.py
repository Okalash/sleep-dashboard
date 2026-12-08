"""Translations: labels from locales/*.json, dates, weekdays and plurals from Babel (CLDR)."""

import json
import os
import re
from datetime import date, datetime
from functools import lru_cache

from babel import Locale, UnknownLocaleError
from babel.dates import format_date, format_skeleton, format_time, get_day_names

LOCALES_DIR = os.path.join(os.path.dirname(__file__), "locales")


def _load_all() -> dict[str, dict]:
    out = {}
    for name in sorted(os.listdir(LOCALES_DIR)):
        if name.endswith(".json"):
            with open(os.path.join(LOCALES_DIR, name), encoding="utf-8") as f:
                out[name[:-5]] = json.load(f)
    return out


STRINGS = _load_all()
LANGUAGES = sorted(STRINGS)


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


class Tr:
    """All language-dependent text for one render."""

    def __init__(self, lang: str, country: str = "", time_format: str = "auto", week_start: str = "auto"):
        self.lang = lang if lang in STRINGS else "en"
        self.strings = STRINGS[self.lang]
        self.fallback = STRINGS["en"]
        self.locale = _locale(self.lang, country)
        if time_format in ("12", "24"):
            self.h24 = time_format == "24"
        else:
            self.h24 = "H" in self.locale.time_formats["short"].pattern
        if week_start == "mon":
            self.first_weekday = 0
        elif week_start == "sun":
            self.first_weekday = 6
        else:
            self.first_weekday = self.locale.first_week_day

    def t(self, key: str, **kw) -> str:
        s = self.strings.get(key, self.fallback.get(key, key))
        if isinstance(s, dict):
            s = s.get(self.locale.plural_form(kw.get("n", 0)), s.get("other", ""))
        return s.format(**kw) if kw else s

    def condition(self, code: int) -> str:
        group = condition_group(code)
        return self.strings.get("conditions", {}).get(group) or self.fallback["conditions"][group]

    def long_date(self, d: date) -> str:
        """Full weekday, day and month in the locale's order, e.g. 'Вівторок, 8 грудня'."""
        skel = self.locale.datetime_skeletons.get("MMMMEd")
        if skel is None:
            return _cap(format_skeleton("MMMMEd", d, locale=self.locale))
        pattern = re.sub(r"E+", "EEEE", skel.pattern)
        return _cap(format_date(d, pattern, locale=self.locale))

    def month_title(self, d: date) -> str:
        return _cap(format_date(d, "LLLL y", locale=self.locale))

    def weekday_short(self, weekday: int) -> str:
        """Short stand-alone weekday name; 0 = Monday."""
        return _cap(get_day_names("abbreviated", context="stand-alone", locale=self.locale)[weekday]).rstrip(".")

    def weekday_narrow(self, weekday: int) -> str:
        names = get_day_names("short", context="stand-alone", locale=self.locale)
        return _cap(names[weekday].lower()).rstrip(".")

    def time(self, dt: datetime) -> str:
        return format_time(dt, "HH:mm" if self.h24 else "h:mm a", locale=self.locale)

    def hour(self, dt: datetime) -> str:
        return format_time(dt, "HH:mm" if self.h24 else "h a", locale=self.locale)

    def duration(self, secs: int) -> str:
        mins = round(secs / 60)
        h, m = divmod(mins, 60)
        if h:
            return self.t("dur_h_m", h=h, m=m) if m else self.t("dur_h", h=h)
        return self.t("dur_m", m=m)


@lru_cache(maxsize=64)
def _locale(lang: str, country: str) -> Locale:
    if country:
        try:
            return Locale(lang, territory=country.upper())
        except (UnknownLocaleError, ValueError):
            pass
    try:
        return Locale.parse(lang)
    except (UnknownLocaleError, ValueError):
        return Locale("en")


def condition_group(code: int) -> str:
    if code == 0:
        return "clear"
    if code == 1:
        return "mainly_clear"
    if code == 2:
        return "partly_cloudy"
    if code == 3:
        return "overcast"
    if code in (45, 48):
        return "fog"
    if 51 <= code <= 57:
        return "drizzle"
    if code in (66, 67):
        return "freezing_rain"
    if 61 <= code <= 65:
        return "rain"
    if 71 <= code <= 77:
        return "snow"
    if 80 <= code <= 82:
        return "showers"
    if code in (85, 86):
        return "snow_showers"
    if 95 <= code <= 99:
        return "thunder"
    return "overcast"
