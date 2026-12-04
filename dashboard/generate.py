#!/usr/bin/env python3
"""
Kindle-dashboard for Holmefjord: kalender, Yr-varsel og NRK-overskrifter
tegnet som ett gråtone-PNG tilpasset e-ink.

Miljøvariabler (alle valgfrie):
  DASH_SIZE      Oppløsning, f.eks. 1072x1448 (Paperwhite 3/Voyage/Oasis) eller 600x800 (Kindle 7/8). Standard 1072x1448.
  DASH_LAT/LON   Posisjon for værvarsel. Standard Holmefjord (60.289, 5.669).
  DASH_PLACE     Stedsnavn i overskriften. Standard "Holmefjord".
  CAL_ICS_URLS   En eller flere hemmelige iCal-adresser, skilt med mellomrom eller komma.
  CAL_ICS_FILE   Lokal .ics-fil (brukes til forhåndsvisning/testing).
  NEWS_FEEDS     RSS-adresser skilt med mellomrom eller komma. Standard NRK toppsaker.
  NEWS_COUNT     Høyeste antall overskrifter. Standard 12; så mange som får plass vises.
  NEWS_MIN       Minste antall overskrifter, også når kalenderen er full. Standard 3.
  DASH_OUT       Filnavn for bildet. Standard dash.png.
  DASH_ROTATE    0 eller 90/270 hvis Kindle viser bildet liggende.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import feedparser
import requests
from PIL import Image, ImageDraw, ImageFont

TZ = ZoneInfo("Europe/Oslo")
HERE = Path(__file__).resolve().parent
FONTS = HERE / "fonts"
UA = "kindle-dashboard/1.0 (personlig e-ink-dashboard; github.com)"

WEEKDAYS = ["mandag", "tirsdag", "onsdag", "torsdag", "fredag", "lørdag", "søndag"]
WD_SHORT = ["man", "tir", "ons", "tor", "fre", "lør", "søn"]
MONTHS = ["januar", "februar", "mars", "april", "mai", "juni", "juli",
          "august", "september", "oktober", "november", "desember"]

BLACK, DARK, MID, LIGHT, PALE, WHITE = 0, 51, 119, 170, 221, 255


def env_list(name: str, default: str = "") -> list[str]:
    raw = os.environ.get(name) or default
    return [p for p in re.split(r"[\s,]+", raw) if p]


def num(x: float, decimals: int = 1) -> str:
    """Norsk desimalkomma, dropper ,0."""
    s = f"{x:.{decimals}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(".", ",")


# --------------------------------------------------------------------------- data

def fetch_weather(lat: float, lon: float) -> dict | None:
    try:
        r = requests.get(
            "https://api.met.no/weatherapi/locationforecast/2.0/compact",
            params={"lat": f"{lat:.4f}", "lon": f"{lon:.4f}"},
            headers={"User-Agent": UA}, timeout=20)
        r.raise_for_status()
        return r.json()
    except Exception as e:  # noqa: BLE001
        print(f"[vær] feilet: {e}", file=sys.stderr)
        return None


def fetch_sun(lat: float, lon: float, day: dt.date) -> tuple[dt.datetime, dt.datetime] | None:
    try:
        r = requests.get(
            "https://api.met.no/weatherapi/sunrise/3.0/sun",
            params={"lat": f"{lat:.4f}", "lon": f"{lon:.4f}", "date": day.isoformat(), "offset": "+01:00"},
            headers={"User-Agent": UA}, timeout=20)
        r.raise_for_status()
        p = r.json()["properties"]
        rise = dt.datetime.fromisoformat(p["sunrise"]["time"]).astimezone(TZ)
        sset = dt.datetime.fromisoformat(p["sunset"]["time"]).astimezone(TZ)
        return rise, sset
    except Exception as e:  # noqa: BLE001
        print(f"[sol] feilet: {e}", file=sys.stderr)
        return None


def fetch_news(feeds: list[str], count: int) -> list[str]:
    titles: list[str] = []
    seen: set[str] = set()
    per_feed: list[list[str]] = []
    for url in feeds:
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=20)
            r.raise_for_status()
            f = feedparser.parse(r.content)
            clean = lambda t: re.sub(r"[\u00ad\u200b\u200c\u200d\u2060\ufeff]", "", t).strip()
            per_feed.append([clean(e.title) for e in f.entries if clean(getattr(e, "title", ""))])
        except Exception as e:  # noqa: BLE001
            print(f"[nyheter] {url} feilet: {e}", file=sys.stderr)
    # Fletter feedene annenhver, så flere kilder blir blandet.
    i = 0
    while len(titles) < count and any(i < len(p) for p in per_feed):
        for p in per_feed:
            if i < len(p) and p[i] not in seen and len(titles) < count:
                titles.append(p[i]); seen.add(p[i])
        i += 1
    return titles


def fetch_calendar(urls: list[str], ics_file: str | None, now: dt.datetime, days: int = 7) -> list[dict] | None:
    """Returnerer hendelser fra nå og `days` dager fram, eller None hvis ingen kalender er satt opp."""
    import icalendar
    import recurring_ical_events

    sources: list[bytes] = []
    failed = 0
    for u in urls:
        u = re.sub(r"^webcal://", "https://", u)
        try:
            r = requests.get(u, headers={"User-Agent": UA}, timeout=30)
            r.raise_for_status()
            sources.append(r.content)
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"[kalender] en kalender feilet: {type(e).__name__}", file=sys.stderr)
    if ics_file:
        sources.append(Path(ics_file).read_bytes())
    if not urls and not ics_file:
        return None
    if urls and failed == len(urls) and not ics_file:
        return "feil"  # type: ignore[return-value]

    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + dt.timedelta(days=days)
    events: list[dict] = []
    for raw in sources:
        try:
            cal = icalendar.Calendar.from_ical(raw)
            for ev in recurring_ical_events.of(cal).between(start, end):
                if str(ev.get("STATUS", "")).upper() == "CANCELLED":
                    continue
                s = ev.get("DTSTART").dt
                e_ = ev.get("DTEND").dt if ev.get("DTEND") else None
                title = str(ev.get("SUMMARY", "(uten tittel)")).strip()
                if isinstance(s, dt.datetime):
                    s = (s if s.tzinfo else s.replace(tzinfo=TZ)).astimezone(TZ)
                    if e_ is not None and isinstance(e_, dt.datetime):
                        e_ = (e_ if e_.tzinfo else e_.replace(tzinfo=TZ)).astimezone(TZ)
                    if e_ is not None and e_ <= now:
                        continue  # ferdig i dag
                    events.append({"day": s.date(), "start": s, "allday": False, "title": title})
                else:
                    # Heldagshendelse; kan strekke seg over flere dager.
                    last = (e_ - dt.timedelta(days=1)) if isinstance(e_, dt.date) else s
                    d = max(s, start.date())
                    while d <= last and d < end.date():
                        events.append({"day": d, "start": None, "allday": True, "title": title})
                        d += dt.timedelta(days=1)
        except Exception as e:  # noqa: BLE001
            print(f"[kalender] kunne ikke lese: {e}", file=sys.stderr)
    # Dedupliser (samme avtale i flere kalendere) og sorter.
    uniq = {(e["day"], e["start"], e["title"]): e for e in events}
    return sorted(uniq.values(), key=lambda e: (e["day"], not e["allday"], e["start"] or now, e["title"]))


# ----------------------------------------------------------------- vær-tolkning

SYMBOL_TEXT = {
    "clearsky": "Klarvær", "fair": "Lettskyet", "partlycloudy": "Delvis skyet", "cloudy": "Skyet",
    "fog": "Tåke",
    "lightrain": "Lett regn", "rain": "Regn", "heavyrain": "Kraftig regn",
    "lightrainshowers": "Lette regnbyger", "rainshowers": "Regnbyger", "heavyrainshowers": "Kraftige regnbyger",
    "lightsleet": "Lett sludd", "sleet": "Sludd", "heavysleet": "Kraftig sludd",
    "lightsleetshowers": "Lette sluddbyger", "sleetshowers": "Sluddbyger", "heavysleetshowers": "Kraftige sluddbyger",
    "lightsnow": "Lett snø", "snow": "Snø", "heavysnow": "Kraftig snø",
    "lightsnowshowers": "Lette snøbyger", "snowshowers": "Snøbyger", "heavysnowshowers": "Kraftige snøbyger",
}


def split_symbol(code: str) -> tuple[str, str]:
    base, _, variant = code.partition("_")
    return base, variant or "day"


def symbol_text(code: str) -> str:
    base, _ = split_symbol(code)
    thunder = base.endswith("andthunder")
    base = base.replace("andthunder", "")
    t = SYMBOL_TEXT.get(base, base)
    return t + (" og torden" if thunder else "")


def compass(deg: float) -> str:
    dirs = ["nord", "nordøst", "øst", "sørøst", "sør", "sørvest", "vest", "nordvest"]
    return dirs[int((deg % 360) / 45 + 0.5) % 8]


def parse_weather(raw: dict, now: dt.datetime) -> dict:
    ts = []
    for t in raw["properties"]["timeseries"]:
        when = dt.datetime.fromisoformat(t["time"].replace("Z", "+00:00")).astimezone(TZ)
        ts.append((when, t["data"]))
    # Nåværende time = siste tidssteg som ikke er i framtiden.
    cur_i = max((i for i, (w, _) in enumerate(ts) if w <= now), default=0)
    cur_t, cur = ts[cur_i]
    inst = cur["instant"]["details"]
    sym_now = (cur.get("next_1_hours") or cur.get("next_6_hours"))["summary"]["symbol_code"]
    p6 = (cur.get("next_6_hours") or {}).get("details", {}).get("precipitation_amount")

    today = now.date()
    temps_today = [d["instant"]["details"]["air_temperature"] for w, d in ts[cur_i:] if w.date() == today]

    # Timestripe: hver 2. time de neste 14 timene.
    hours = []
    for k in range(1, 8):
        i = cur_i + 2 * k
        if i + 1 >= len(ts) or "next_1_hours" not in ts[i][1]:
            break
        w, d = ts[i]
        pr = sum((ts[j][1].get("next_1_hours") or {}).get("details", {}).get("precipitation_amount", 0.0)
                 for j in (i, i + 1) if j < len(ts))
        hours.append({"time": w, "temp": d["instant"]["details"]["air_temperature"],
                      "symbol": d["next_1_hours"]["summary"]["symbol_code"], "precip": pr})

    # Dagsvarsel for de neste tre dagene.
    days = []
    for off in (1, 2, 3):
        day = today + dt.timedelta(days=off)
        pts = [(w, d) for w, d in ts if w.date() == day]
        if not pts:
            continue
        tmin = min(d["instant"]["details"]["air_temperature"] for _, d in pts)
        tmax = max(d["instant"]["details"]["air_temperature"] for _, d in pts)
        six = [(w, d) for w, d in pts if "next_6_hours" in d and w.hour % 6 == 1]  # 01/07/13/19 lokal ≈ 00/06/12/18 UTC
        if not six:
            six = [(w, d) for w, d in pts if "next_6_hours" in d]
        noon = min(six, key=lambda x: abs(x[0].hour - 12)) if six else pts[len(pts) // 2]
        sym = (noon[1].get("next_6_hours") or noon[1].get("next_12_hours") or {}).get("summary", {}).get("symbol_code", "cloudy")
        precip = sum(d["next_6_hours"]["details"].get("precipitation_amount", 0.0) for _, d in six)
        days.append({"date": day, "min": tmin, "max": tmax, "symbol": sym, "precip": precip})

    return {
        "temp": inst["air_temperature"], "wind": inst.get("wind_speed", 0.0),
        "wind_dir": inst.get("wind_from_direction", 0.0), "symbol": sym_now,
        "precip6": p6, "today_min": min(temps_today) if temps_today else None,
        "today_max": max(temps_today) if temps_today else None,
        "hours": hours, "days": days,
        "updated": dt.datetime.fromisoformat(raw["properties"]["meta"]["updated_at"].replace("Z", "+00:00")).astimezone(TZ),
    }


# ------------------------------------------------------------------- tegning

class Canvas:
    """Tegner i 2x oppløsning og skalerer ned til slutt, for glatte kanter på e-ink."""
    DESIGN_W = 1072
    SS = 2

    def __init__(self, w: int, h: int, design_w: int | None = None):
        self.w, self.h = w, h
        if design_w:
            self.DESIGN_W = design_w
        self.f = w / self.DESIGN_W * self.SS
        self.img = Image.new("L", (w * self.SS, h * self.SS), WHITE)
        self.d = ImageDraw.Draw(self.img)
        self.H = h / (w / self.DESIGN_W)  # høyde i designenheter
        self.small = self.DESIGN_W < 1000
        self._fonts: dict = {}

    def p(self, v: float) -> int:
        return int(round(v * self.f))

    def font(self, name: str, size: float) -> ImageFont.FreeTypeFont:
        key = (name, size)
        if key not in self._fonts:
            self._fonts[key] = ImageFont.truetype(str(FONTS / f"{name}.otf"), self.p(size))
        return self._fonts[key]

    def text(self, x, y, s, name="Inter-Regular", size=30, fill=BLACK, anchor="la"):
        self.d.text((self.p(x), self.p(y)), s, font=self.font(name, size), fill=fill, anchor=anchor)

    def tw(self, s, name, size) -> float:
        return self.font(name, size).getlength(s) / self.f

    def ellipsize(self, s, name, size, maxw) -> str:
        if self.tw(s, name, size) <= maxw:
            return s
        while s and self.tw(s + "…", name, size) > maxw:
            s = s[:-1]
        return s.rstrip(" ,.:;–-") + "…"

    def wrap(self, s, name, size, maxw, max_lines) -> list[str]:
        words, lines, cur = s.split(), [], ""
        for wd in words:
            t = (cur + " " + wd).strip()
            if self.tw(t, name, size) <= maxw:
                cur = t
            else:
                if cur:
                    lines.append(cur)
                cur = wd
            if len(lines) == max_lines:
                break
        if len(lines) < max_lines and cur:
            lines.append(cur)
        rest = " ".join(words)
        if " ".join(lines) != rest and lines:
            lines[-1] = self.ellipsize(lines[-1] + " " + rest[len(" ".join(lines)):].strip(), name, size, maxw)
        return lines[:max_lines]

    def line(self, x1, y1, x2, y2, width=2, fill=BLACK):
        self.d.line((self.p(x1), self.p(y1), self.p(x2), self.p(y2)), fill=fill, width=max(1, self.p(width)))

    def finish(self, rotate: int = 0) -> Image.Image:
        out = self.img.resize((self.w, self.h), Image.LANCZOS)
        # Kindle har 16 gråtoner; kvantiser for å unngå dithering-støy.
        out = out.point(lambda v: int(round(v / 17)) * 17)
        if rotate:
            out = out.rotate(rotate, expand=True)
        return out


# ---- værikoner (egne, enkle strektegninger)

def _circle(d, cx, cy, r, fill):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill)


def _cloud(c: Canvas, cx, cy, w, stroke, fill=WHITE):
    p = c.p
    parts = [(-0.24, 0.06, 0.20), (0.0, -0.10, 0.27), (0.25, 0.04, 0.21)]
    base = (-0.44, 0.04, 0.46, 0.27, 0.12)
    for grow, col in ((stroke, BLACK), (0, fill)):
        for dx, dy, r in parts:
            _circle(c.d, p(cx + dx * w), p(cy + dy * w), p(r * w + grow), col)
        x1, y1, x2, y2, rr = base
        c.d.rounded_rectangle((p(cx + x1 * w - grow), p(cy + y1 * w - grow), p(cx + x2 * w + grow), p(cy + y2 * w + grow)),
                              radius=p(rr * w + grow), fill=col)


def _sun(c: Canvas, cx, cy, r, stroke):
    import math
    p = c.p
    for k in range(8):
        a = k * math.pi / 4
        c.line(cx + math.cos(a) * r * 1.45, cy + math.sin(a) * r * 1.45,
               cx + math.cos(a) * r * 1.95, cy + math.sin(a) * r * 1.95, width=stroke, fill=BLACK)
    _circle(c.d, p(cx), p(cy), p(r + stroke / 2), BLACK)
    _circle(c.d, p(cx), p(cy), p(r - stroke / 2), PALE)


def _moon(c: Canvas, cx, cy, r, stroke):
    p = c.p
    _circle(c.d, p(cx), p(cy), p(r + stroke / 2), BLACK)
    _circle(c.d, p(cx), p(cy), p(r - stroke / 2), PALE)
    _circle(c.d, p(cx + r * 0.55), p(cy - r * 0.45), p(r * 0.85 + stroke / 2), BLACK)
    _circle(c.d, p(cx + r * 0.55), p(cy - r * 0.45), p(r * 0.85 - stroke / 2), WHITE)
    # Klipp bort den indre kanten så bare månesigden står igjen.
    _circle(c.d, p(cx + r * 0.62), p(cy - r * 0.52), p(r * 0.8), WHITE)


def draw_icon(c: Canvas, cx, cy, size, code: str):
    base, variant = split_symbol(code)
    thunder = "andthunder" in base
    base = base.replace("andthunder", "")
    s = size
    st = max(2.2, s * 0.045)
    night = variant in ("night", "polartwilight")

    precip_kind = None
    for k in ("rain", "sleet", "snow"):
        if k in base:
            precip_kind = k
    intensity = 1 if base.startswith("light") else 3 if base.startswith("heavy") else 2
    showers = "showers" in base

    if base == "clearsky":
        (_moon if night else _sun)(c, cx, cy, s * 0.24, st)
        return
    if base in ("fair", "partlycloudy") or showers:
        ox, oy = cx - s * 0.17, cy - s * 0.20
        (_moon if night else _sun)(c, ox, oy, s * 0.17, st)
        if base == "fair":
            _cloud(c, cx + s * 0.12, cy + s * 0.12, s * 0.55, st)
            return
    if base == "fog":
        _cloud(c, cx, cy - s * 0.12, s * 0.72, st)
        for k in range(3):
            y = cy + s * (0.20 + k * 0.1)
            c.line(cx - s * 0.36 + k * s * 0.05, y, cx + s * 0.36 - k * s * 0.05, y, width=st, fill=MID)
        return

    cy_cloud = cy - (s * 0.10 if precip_kind or thunder else -s * 0.02)
    cw = s * (0.74 if not showers else 0.66)
    ccx = cx + (s * 0.06 if showers or base == "partlycloudy" else 0)
    _cloud(c, ccx, cy_cloud, cw, st, fill=LIGHT if (base == "cloudy" or intensity == 3) and precip_kind else WHITE)

    y0 = cy_cloud + cw * 0.36
    if precip_kind:
        n = {1: 2, 2: 3, 3: 4}[intensity]
        span = s * 0.46
        for k in range(n):
            x = ccx - span / 2 + span * (k + 0.5) / n
            kind = precip_kind
            if kind == "sleet":
                kind = "rain" if k % 2 == 0 else "snow"
            if kind == "rain":
                c.line(x + s * 0.03, y0, x - s * 0.04, y0 + s * 0.17, width=st * 1.05)
            else:
                r = s * 0.045
                yy = y0 + s * 0.09
                for a in (0, 60, 120):
                    import math
                    ra = math.radians(a)
                    c.line(x - math.cos(ra) * r, yy - math.sin(ra) * r, x + math.cos(ra) * r, yy + math.sin(ra) * r,
                           width=st * 0.8)
    if thunder:
        bx, by = ccx + s * 0.02, y0 - s * 0.02
        pts = [(bx + s * 0.06, by), (bx - s * 0.04, by + s * 0.12), (bx + s * 0.03, by + s * 0.12), (bx - s * 0.06, by + s * 0.27)]
        c.d.line([(c.p(x), c.p(y)) for x, y in pts], fill=BLACK, width=c.p(st * 1.1), joint="curve")


# ---- seksjoner

def section_title(c: Canvas, x, y, label, right=None):
    c.text(x, y, label.upper(), "Inter-Bold", 21, fill=DARK)
    if right:
        c.text(c.DESIGN_W - x, y, right, "Inter-Medium", 21, fill=MID, anchor="ra")
    return y + 38


def render(now: dt.datetime, weather: dict | None, sun, events: list[dict] | None, news: list[str],
           size=(1072, 1448), place="Holmefjord") -> Image.Image:
    # Små skjermer (Kindle 7/8, 167 ppi) tegnes med større tekst og færre elementer.
    small = size[0] <= 600
    c = Canvas(*size, design_w=900 if small else None)
    M = 44 if small else 56
    W = c.DESIGN_W
    H = c.H

    # Topp: dato
    c.text(M, 40, WEEKDAYS[now.weekday()].upper(), "Inter-SemiBold", 24, fill=MID)
    c.text(M, 70, f"{now.day}. {MONTHS[now.month - 1]}", "InterDisplay-Bold", 68)
    c.text(W - M, 44, f"Uke {now.isocalendar().week}", "Inter-SemiBold", 28, anchor="ra")
    c.text(W - M, 84, f"Oppdatert {now:%H:%M}", "Inter-Regular", 22, fill=MID, anchor="ra")
    if sun:
        c.text(W - M, 116, f"Sol {sun[0]:%H:%M}–{sun[1]:%H:%M}", "Inter-Regular", 22, fill=MID, anchor="ra")
    y = 168
    c.line(M, y, W - M, y, width=3)

    # Vær nå
    y += 22
    y = section_title(c, M, y, f"Været på {place}")
    if weather:
        draw_icon(c, M + 78, y + 72, 160, weather["symbol"])
        tx = M + 186
        temp = round(weather["temp"])
        c.text(tx, y - 10, f"{temp}°", "InterDisplay-Bold", 124)
        tx2 = tx + c.tw(f"{temp}°", "InterDisplay-Bold", 124) + 30
        c.text(tx2, y + 4, symbol_text(weather["symbol"]), "Inter-SemiBold", 32)
        lines = [f"Vind {num(weather['wind'], 0)} m/s fra {compass(weather['wind_dir'])}"]
        if weather["today_min"] is not None and weather["today_max"] is not None and \
                round(weather["today_min"]) != round(weather["today_max"]):
            lines.append(f"Resten av dagen {round(weather['today_min'])}° til {round(weather['today_max'])}°")
        if weather["precip6"] is not None:
            lines.append(f"Nedbør neste 6 t: {num(weather['precip6'])} mm")
        for k, s in enumerate(lines):
            c.text(tx2, y + 48 + k * 33, c.ellipsize(s, "Inter-Regular", 25, W - M - tx2), "Inter-Regular", 25, fill=DARK)
        y += 162

        # Timestripe: klokkeslett, ikon, temperatur, nedbørsøyle
        hrs = weather["hours"][:5] if c.small else weather["hours"]
        if hrs:
            colw = (W - 2 * M) / len(hrs)
            pmax = max(2.0, max(h["precip"] for h in hrs))
            base = y + (146 if c.small else 160)
            c.line(M, base, W - M, base, width=1.5, fill=LIGHT)
            for k, h in enumerate(hrs):
                cx = M + colw * (k + 0.5)
                c.text(cx, y, f"{h['time']:%H}", "Inter-SemiBold", 23, fill=MID, anchor="ma")
                isz = 54 if c.small else 62
                draw_icon(c, cx, y + 56, isz, h["symbol"])
                c.text(cx, y + (90 if c.small else 100), f"{round(h['temp'])}°", "Inter-Bold", 29, anchor="ma")
                if h["precip"] >= 0.05:
                    bh = max(3, 24 * min(1.0, h["precip"] / pmax))
                    c.d.rectangle((c.p(cx - colw * 0.28), c.p(base - bh), c.p(cx + colw * 0.28), c.p(base)), fill=MID)
                    c.text(cx, base + 6, num(h["precip"]), "Inter-Regular", 20, fill=DARK, anchor="ma")
            c.text(W - M, base + 6, "mm", "Inter-Regular", 17, fill=MID, anchor="ra")
            y = base + 38

        # Neste dager
        if weather["days"]:
            colw = (W - 2 * M) / len(weather["days"])
            for k, dday in enumerate(weather["days"]):
                x0 = M + colw * k
                draw_icon(c, x0 + 38, y + 38, 66, dday["symbol"])
                label = WEEKDAYS[dday["date"].weekday()].capitalize()
                c.text(x0 + 84, y + 4, label, "Inter-SemiBold", 25)
                t = f"{round(dday['min'])}° / {round(dday['max'])}°"
                c.text(x0 + 84, y + 38, t, "Inter-Bold", 25)
                if dday["precip"] >= 0.05:
                    c.text(x0 + 84 + c.tw(t, "Inter-Bold", 25) + 12, y + 41, f"{num(dday['precip'])} mm",
                           "Inter-Regular", 21, fill=MID)
            y += 80 if c.small else 88
    else:
        c.text(M, y + 10, "Fikk ikke hentet værvarselet.", "Inter-Regular", 30, fill=MID)
        y += 70

    c.line(M, y, W - M, y, width=3)
    y += 26

    # Plassering nedenfra: kilder og nyheter.
    foot_y = H - 46
    c.text(M, foot_y, "Vær: MET Norway / Yr  ·  Nyheter: NRK", "Inter-Regular", 18, fill=MID)

    # Plassfordeling: kalenderen får det den trenger, nyhetene fyller resten
    # (men alltid minst NEWS_MIN overskrifter).
    news_size, lh, row_h = 27, 36, 41
    news_min = int(os.environ.get("NEWS_MIN") or 3)
    all_news = [c.wrap(t, "Inter-Medium", news_size, W - 2 * M - 30, 1 if c.small else 2) for t in news]
    item_h = [len(l) * lh + 14 for l in all_news]

    if events and events != "feil":
        cal_body, cur = 0, None
        for ev in events:
            cal_body += row_h + (10 if cur is not None and ev["day"] != cur else 0)
            cur = ev["day"]
    else:
        cal_body = 44
    cal_need = 38 + cal_body + 26                  # tittel + innhold + luft før nyhetene
    space = (foot_y - 18) - y                       # fra kalenderens topp til bunnteksten
    news_head = 38 + 6
    min_items = min(news_min, len(all_news))
    news_min_h = news_head + sum(item_h[:min_items])
    news_space = max(space - cal_need, news_min_h)  # kalenderen må vike for minimum
    news_lines: list[list[str]] = []
    used = news_head
    for lines, hh in zip(all_news, item_h):
        if used + hh > news_space and len(news_lines) >= min_items:
            break
        news_lines.append(lines)
        used += hh
    news_h = used - 6
    news_top = foot_y - 18 - news_h

    # Kalender i plassen som er igjen
    y = section_title(c, M, y, "Kalender", "neste 7 dager")
    cal_bottom = news_top - 26
    if events is None:
        c.text(M, y + 4, "Ingen kalender koblet til ennå.", "Inter-Regular", 28, fill=MID)
    elif events == "feil":
        c.text(M, y + 4, "Fikk ikke hentet kalenderen.", "Inter-Regular", 28, fill=MID)
    elif not events:
        c.text(M, y + 4, "Ingen avtaler de neste 7 dagene.", "Inter-Regular", 28, fill=MID)
    else:
        today = now.date()
        row_h = 41
        lab_w, time_w = 172, 150
        cur_day = None
        for i, ev in enumerate(events):
            remaining = len(events) - i
            new_day = ev["day"] != cur_day
            gap = 10 if new_day and cur_day is not None else 0
            if y + gap + row_h > cal_bottom - (34 if remaining > 1 else 0):
                c.text(M + lab_w, y + 4, f"+ {remaining} til", "Inter-SemiBold", 24, fill=MID)
                break
            if new_day:
                if cur_day is not None:
                    y += gap
                    c.line(M, y - 6, W - M, y - 6, width=1, fill=PALE)
                cur_day = ev["day"]
                if cur_day == today:
                    lab = "I dag"
                elif cur_day == today + dt.timedelta(days=1):
                    lab = "I morgen"
                else:
                    lab = f"{WD_SHORT[cur_day.weekday()].capitalize()} {cur_day.day}."
                c.text(M, y + 1, lab, "Inter-Bold", 27, fill=BLACK)
            x = M + lab_w
            if ev["allday"]:
                c.text(x, y + 4, "hele dagen", "Inter-Medium", 23, fill=MID)
            else:
                c.text(x, y, f"{ev['start']:%H:%M}", "Inter-SemiBold", 28)
            tx = x + time_w
            c.text(tx, y, c.ellipsize(ev["title"], "Inter-Regular", 28, W - M - tx), "Inter-Regular", 28)
            y += row_h

    # Nyheter
    y = news_top
    c.line(M, y - 14, W - M, y - 14, width=3)
    y = section_title(c, M, y + 6, "Siste nytt", "NRK")
    for lines in news_lines:
        c.d.rectangle((c.p(M), c.p(y + 12), c.p(M + 9), c.p(y + 21)), fill=BLACK)
        for k, l in enumerate(lines):
            c.text(M + 30, y, l, "Inter-Medium", news_size)
            y += lh
        y += 14
    if not news:
        c.text(M, y, "Fikk ikke hentet nyheter.", "Inter-Regular", 28, fill=MID)

    return c.finish(int(os.environ.get("DASH_ROTATE", "0")))


def build_image():
    """Henter alle data og tegner dashboardet. Returnerer (bilde, oppsummering)."""
    w, h = (int(v) for v in (os.environ.get("DASH_SIZE") or "600x800").lower().split("x"))
    lat = float(os.environ.get("DASH_LAT") or "60.289")
    lon = float(os.environ.get("DASH_LON") or "5.669")
    place = os.environ.get("DASH_PLACE") or "Holmefjord"
    now = dt.datetime.now(TZ)
    if os.environ.get("DASH_NOW"):
        now = dt.datetime.fromisoformat(os.environ["DASH_NOW"]).astimezone(TZ)

    raw = fetch_weather(lat, lon)
    weather = parse_weather(raw, now) if raw else None
    sun = fetch_sun(lat, lon, now.date())
    events = fetch_calendar(env_list("CAL_ICS_URLS"), os.environ.get("CAL_ICS_FILE"), now)
    # Henter flere overskrifter enn det er plass til; tegningen bruker så mange som får plass.
    news = fetch_news(env_list("NEWS_FEEDS", "https://www.nrk.no/toppsaker.rss"),
                      int(os.environ.get("NEWS_COUNT") or 12))

    img = render(now, weather, sun, events, news, (w, h), place)
    n_ev = "ingen kalender" if events is None else ("feil" if events == "feil" else f"{len(events)} hendelser")
    summary = f"{img.width}x{img.height}; kalender: {n_ev}; nyheter: {len(news)}; vær: {'ok' if weather else 'feil'}"
    return img, summary


def main() -> int:
    img, summary = build_image()
    out = Path(os.environ.get("DASH_OUT", "dash.png"))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, optimize=True)
    print(f"Lagret {out} ({summary})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
