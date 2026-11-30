"""罗盘 clock: concentric rings of Chinese time labels, after the 时钟 web wallpaper.

Geometry follows the wallpaper: one ring every 80 units (month, date, weekday,
hour, minute, second), 19-unit labels reading outward, and the current value of
every ring lined up along the radius that points right.

The clock is the bottom layer of the profile. The banner sits on top of it, so
nothing is drawn there; below the banner the README is a stack of image tiles
("canvas" rows) that butt together with align="top", each carrying its own
slice of the same clock with the profile's text and badges drawn over it.

Everything is plain SVG + CSS, so it renders inside a GitHub README <img> with
no scripts. The bright "now" row is a second copy of the current labels seen
through a thin fixed slit; CSS keyframes keep the hour, minute and second rings
turning after the image loads. Labels that can never be seen in a tile are not
drawn at all.
"""
from __future__ import annotations

import base64
import math
from datetime import datetime
from html import escape, unescape
from pathlib import Path
from zoneinfo import ZoneInfo

TZ_NAME = "America/Los_Angeles"
SPACING, FONT = 80, 19
FONT_FAMILY = "'Microsoft YaHei','PingFang SC','Hiragino Sans GB','Noto Sans CJK SC','Noto Sans SC',sans-serif"
UI_FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Consolas,'Liberation Mono',monospace"

# ------------------------------------------------------------------ layout
# Canvas units: the README content width is 1200. y = 0 is the bottom edge of the banner.
W = 1200
CENTER = (-22, 66)          # clock centre: just past the left edge, about where the README box edge sits
SCALE = 0.896               # 20% smaller than the first version (1.12); everything tied to the clock follows it
DIVIDER_X = 512             # the bright row ends before this line; the sparkline gets everything to its right
SPARK = (540, 31, 652, 78)  # x, y, width, height inside the strip

# Below the strip the page keeps the strip's two columns: text over the rings on the
# left, and links + the Orca card on the right, lined up with the sparkline's edges.
COL_X, COL_W = SPARK[0], SPARK[2]
BADGE_H = 26                # all six language badges fit on one row of the right column at this size
BADGE_GAP = 6
ABOUT_SIZE = 20             # description text, close to the clock's label size
LINKS = [("linkedin", "https://www.linkedin.com/in/chen778", "LinkedIn"),
         ("handshake", "https://ucsd.joinhandshake.com/profiles/uwu7a3", "Handshake")]
COMPANIONS = "EDITORS & AI COMPANIONS"   # the toolbox category shown under the description
ABOUT = "Desktop tools, web interfaces, and data experiments."
ORCA_ASPECT = 1200 / 190

# Every row is at least ~82 units tall: on a phone that is still taller than one
# 24 px text line, which is what keeps the stacked images from opening gaps.
ROW_STRIP = 132
ROW_INTRO = COL_W / ORCA_ASPECT   # the Orca card
ROW_STACK = 84                    # description and language badges, under the card
ROW_LINKS = 84                    # LinkedIn and Handshake tiles; tall enough to stay gap-free on phones

ASSETS = Path(__file__).resolve().parent.parent / "assets"

# One palette everywhere. Images can't see GitHub's theme (a light-mode phone viewing
# GitHub in dark would flip the colours), so the light text carries a thin dark halo
# instead: invisible on a dark page, and still readable on a white one.
HALO = "stroke:#0d1117;stroke-opacity:.85;stroke-linejoin:round;paint-order:stroke"
COLORS = (
    ".lp-dim{fill:#4a475f}.lp-cap{fill:#999cb5}"
    f".lp-lit{{fill:#f1ecfa;{HALO};stroke-width:2.6px}}.lp-txt{{fill:#e6edf3;{HALO};stroke-width:2.2px}}"
)

_CN = "零一二三四五六七八九十"


def _num(n: int) -> str:
    if n <= 10:
        return _CN[n]
    if n < 20:
        return "十" + (_CN[n % 10] if n % 10 else "")
    return _CN[n // 10] + "十" + (_CN[n % 10] if n % 10 else "")


RINGS = [
    ("month", [f"{_num(i + 1)}月" for i in range(12)]),
    ("day", [f"{_num(i + 1)}号" for i in range(31)]),
    ("week", ["星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六"]),
    ("hour", ["两点" if i == 2 else f"{_num(i)}点" for i in range(24)]),
    ("minute", [f"{_num(i)}分" for i in range(60)]),
    ("second", [f"{_num(i)}秒" for i in range(60)]),
]
MOVING = ("hour", "minute", "second")
OUTER = SPACING * len(RINGS) + 5 + FONT * 4.2


def now() -> datetime:
    return datetime.now(ZoneInfo(TZ_NAME))


def reading(t: datetime) -> dict[str, int]:
    return {
        "month": t.month - 1,
        "day": t.day - 1,
        "week": (t.weekday() + 1) % 7,      # Sunday first, as in the wallpaper
        "hour": t.hour,
        "minute": t.minute,
        "second": t.second,
    }


# ------------------------------------------------------------------ visibility

def _label_seen(radius: float, text: str, angle: float, view) -> bool:
    """Does a label at this final angle land inside the tile? view = (cx, cy, scale, width, height)."""
    cx, cy, s, w, h = view
    pad = FONT * s
    a = math.radians(angle)
    for k in range(5):
        rho = (radius + k / 4 * len(text) * FONT) * s
        x, y = cx + rho * math.cos(a), cy + rho * math.sin(a)
        if -pad <= x <= w + pad and -pad <= y <= h + pad:
            return True
    return False


def _annulus_seen(r_in: float, r_out: float, view) -> bool:
    """Does any part of a ring's band pass through the tile while it turns?"""
    cx, cy, s, w, h = view
    pad = FONT * s
    x0, y0, x1, y1 = -pad, -pad, w + pad, h + pad
    near = math.hypot(max(x0 - cx, 0, cx - x1), max(y0 - cy, 0, cy - y1))
    far = max(math.hypot(x - cx, y - cy) for x in (x0, x1) for y in (y0, y1))
    return near <= r_out * s and far >= r_in * s


# ------------------------------------------------------------------ rings

def _ring_markup(t: datetime, view, *, only_current: bool = False) -> str:
    """The rings visible in one tile, rotated so the current labels sit at angle 0.

    Turning rings keep every label once any part of their band can pass through
    the tile; still rings keep only the labels that land inside it (or just the
    current one for the bright copy).
    """
    r = reading(t)
    out = []
    for i, (key, labels) in enumerate(RINGS):
        n, step = len(labels), 360 / len(labels)
        radius = SPACING * (i + 1) + 5
        longest = max(len(x) for x in labels) * FONT
        if not _annulus_seen(radius, radius + longest, view):
            continue
        moving = key in MOVING
        if only_current:
            keep = range(n) if moving else [r[key]]
        elif moving:
            keep = range(n)
        else:
            keep = [j for j in range(n) if _label_seen(radius, labels[j], (j - r[key]) * step, view)]
        texts = "".join(f'<text x="{radius}" transform="rotate({j * step:.3f})">{escape(labels[j])}</text>' for j in keep)
        if not texts:
            continue
        if moving:
            out.append(f'<g class="lp-{key}">{texts}</g>')
        else:
            out.append(f'<g transform="rotate({-r[key] * step:.3f})">{texts}</g>')
    return "".join(out)


def _keyframes(t: datetime) -> str:
    """Hour/minute/second rings advance one label per tick with a 1 s ease, like the wallpaper.

    Each ring loops over its full cycle; a negative delay puts it at the current phase
    when the image loads. Every tile is drawn from the same moment, so they turn together.
    """
    css = []
    secs = t.second + t.microsecond / 1e6
    phase = {"second": secs, "minute": t.minute * 60 + secs, "hour": (t.hour * 60 + t.minute) * 60 + secs}
    for key, n, tick in (("second", 60, 1), ("minute", 60, 60), ("hour", 24, 3600)):
        period, step = n * tick, 360 / n
        frames = []
        for k in range(n):
            frames.append(f"{k * tick / period * 100:.5f}%{{transform:rotate({-k * step:.3f}deg)}}")
            if tick > 1:   # rest on label k, then turn to k+1 during the last second
                frames.append(f"{(k * tick + tick - 1) / period * 100:.5f}%{{transform:rotate({-k * step:.3f}deg)}}")
        frames.append("100%{transform:rotate(-360deg)}")
        css.append(f"@keyframes lp-{key}{{{''.join(frames)}}}")
        rest = -int(phase[key] // tick) * step
        css.append(
            f".lp-{key}{{transform-box:view-box;transform-origin:0 0;transform:rotate({rest:.3f}deg);"
            f"animation:lp-{key} {period}s ease infinite;animation-delay:-{phase[key]:.3f}s}}"
        )
    # still image for anyone who asks for reduced motion; it rests on the drawn time
    css.append("@media (prefers-reduced-motion:reduce){" + ",".join(f".lp-{k}" for k in MOVING) + "{animation:none}}")
    return "".join(css)


def _clock(t: datetime, view, *, highlight: bool, guide: bool, climber: bool = True) -> str:
    cx, cy, s = view[:3]
    parts = []
    rings = _ring_markup(t, view)
    if rings:
        parts.append(f'<g class="lp-dim">{rings}</g>')
    if highlight:
        parts.append(f'<g class="lp-lit" clip-path="url(#lp-slit)">{_ring_markup(t, view, only_current=True)}</g>')
    if climber:
        parts.append(_climber())
    if not parts:
        return ""
    return (f'<g transform="translate({cx:.2f} {cy:.2f}) scale({s})" font-size="{FONT}" '
            f'font-family="{FONT_FAMILY}" dominant-baseline="central">{"".join(parts)}</g>')


SLIT = f'<clipPath id="lp-slit"><rect x="0" y="{-FONT * 0.66:.2f}" width="{OUTER:.0f}" height="{FONT * 1.32:.2f}"/></clipPath>'


# ------------------------------------------------------------------ 节气 and 时辰 seal at the hub
# A real 罗盘 also reads the season and the double-hour. They sit in a small seal at the
# compass hub, just left of the bright row, so the six wallpaper rings stay as they are.

SEAL = (6, 46, 39, 40)      # x, y, width, height inside the strip (ends just before the bright row)
SOLAR_TERMS = [  # name, C for the 21st-century day formula  [Y·0.2422 + C] − L
    ("小寒", 5.4055), ("大寒", 20.12), ("立春", 3.87), ("雨水", 18.73), ("惊蛰", 5.63), ("春分", 20.646),
    ("清明", 4.81), ("谷雨", 20.1), ("立夏", 5.52), ("小满", 21.04), ("芒种", 5.678), ("夏至", 21.37),
    ("小暑", 7.108), ("大暑", 22.83), ("立秋", 7.5), ("处暑", 23.13), ("白露", 7.646), ("秋分", 23.042),
    ("寒露", 8.318), ("霜降", 23.438), ("立冬", 7.438), ("小雪", 22.36), ("大雪", 7.18), ("冬至", 21.94),
]
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"


def solar_term(t: datetime) -> str:
    """The 节气 in effect on t's date (the latest one that has begun)."""
    y = t.year % 100
    current = SOLAR_TERMS[-1][0]          # early January still sits in last year's 冬至
    for i, (name, c) in enumerate(SOLAR_TERMS):
        month = i // 2 + 1
        leap = (y - 1) // 4 if month <= 2 else y // 4
        if (month, int(y * 0.2422 + c) - leap) <= (t.month, t.day):
            current = name
    return current


def shichen(t: datetime) -> str:
    """The 时辰 (double-hour): 子 is 23:00–01:00, 丑 01:00–03:00, and so on."""
    return BRANCHES[(t.hour + 1) // 2 % 12] + "时"


def _seal(t: datetime) -> str:
    x, y, w, h = SEAL
    mid = x + w / 2
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="#b9a0e9" fill-opacity=".06" '
        f'stroke="#b9a0e9" stroke-opacity=".5"/>'
        f'<g class="lp-lit" font-size="15.6" font-family="{FONT_FAMILY}" text-anchor="middle" dominant-baseline="central">'
        f'<text x="{mid}" y="{y + h * .28:.1f}">{solar_term(t)}</text>'
        f'<text x="{mid}" y="{y + h * .74:.1f}">{shichen(t)}</text></g>'
    )


# ------------------------------------------------------------------ bubbles
# A few bubbles leave the tank floor and rise through the rings until the banner covers
# them. Each one is described once in canvas units; every tile it crosses draws its own
# copy with the same timing, so they pass from tile to tile without a jump.

def _bubble_set() -> list[tuple[float, float, float, float, float, float]]:
    from random import Random
    rng = Random(778)
    out = []
    for x in (48, 104, 166, 226, 290, 348, 410, 466):   # spread under the (smaller) clock
        out.append((x + rng.uniform(-14, 14), rng.uniform(1.7, 3.9), rng.uniform(17, 29),
                    rng.uniform(3, 7), rng.uniform(2.6, 4.4), rng.uniform(0, 60)))
    return out  # x, radius, rise seconds, sway, sway seconds, phase


BUBBLES = _bubble_set()


def _bubble_css(t: datetime, rise: float) -> str:
    ts = t.timestamp()
    css = []
    for i, (_, _, period, sway, sway_s, phase) in enumerate(BUBBLES):
        css.append(
            f"@keyframes bu{i}{{0%{{transform:translateY(0);opacity:0}}8%{{opacity:.75}}80%{{opacity:.55}}"
            f"100%{{transform:translateY(-{rise:.0f}px);opacity:0}}}}"
            f"@keyframes sw{i}{{from{{transform:translateX(-{sway:.1f}px)}}to{{transform:translateX({sway:.1f}px)}}}}"
            f".bu{i}{{animation:bu{i} {period:.2f}s linear infinite;animation-delay:-{(ts + phase) % period:.2f}s}}"
            f".sw{i}{{animation:sw{i} {sway_s:.2f}s ease-in-out infinite alternate;"
            f"animation-delay:-{(ts + phase) % (2 * sway_s):.2f}s}}"
        )
    css.append("@media (prefers-reduced-motion:reduce){" + ",".join(f".bu{i},.sw{i}" for i in range(len(BUBBLES)))
               + "{animation:none;opacity:0}}")
    return "".join(css)


def _bubbles(x0: float, y0: float, w: float, start_y: float) -> str:
    out = []
    for i, (x, r, *_rest) in enumerate(BUBBLES):
        if x + r + 8 < x0 or x - r - 8 > x0 + w:
            continue
        out.append(
            f'<g transform="translate({x - x0:.1f} {start_y - y0:.1f})"><g class="bu{i}"><circle class="sw{i}" r="{r:.1f}" '
            f'fill="#92d8cf" fill-opacity=".08" stroke="#92d8cf" stroke-opacity=".75" stroke-width=".9"/></g></g>'
        )
    return "".join(out)


# ------------------------------------------------------------------ tank floor
# The banner is the top of the tank; the floor closes it at the bottom. It fades in from
# nothing at its top edge to solid at the bottom, so the rings run into it and are
# gradually caught. A small frog hops along it inside the same fade, so each leap
# carries it up out of the solid floor and back down.

FLOOR_FADE = '<linearGradient id="fl-fade" x2="0" y2="1"><stop stop-color="#fff" stop-opacity="0"/>' \
             '<stop offset=".28" stop-color="#fff" stop-opacity=".3"/><stop offset=".52" stop-color="#fff"/></linearGradient>'


# Floor colours. The dark set matches the banner; the light set is for GitHub's light
# theme, where fading into dark navy reads as a grey smudge on the white page.
FLOOR_DARK = {"bg": ("#0c101d", "#111528", "#17132a"), "mint": ("#58dbca", .16), "violet": ("#8760e4", .2),
              "line": "#a890ee", "line2": "#79d7d0", "drift": "#97e8dc", "border": ("#a99bce", .14),
              "sediment": ["#b9a0e9", "#92d8cf", "#cfd9ff"], "sediment_alpha": (.12, .42)}
FLOOR_LIGHT = {"bg": ("#f3f0fa", "#eef1f8", "#ece7f7"), "mint": ("#5fcfbf", .22), "violet": ("#9a7ee6", .2),
               "line": "#8f78d6", "line2": "#4fb6aa", "drift": "#3fa89b", "border": ("#9a8fc4", .22),
               "sediment": ["#8f78d6", "#4fb6aa", "#7d8fc9"], "sediment_alpha": (.2, .5)}


def _floor(w: float, h: float, pal: dict = FLOOR_DARK) -> str:
    from random import Random
    rng = Random(1778)
    lo, hi = pal["sediment_alpha"]
    sediment = "".join(
        f'<circle cx="{rng.uniform(10, w - 10):.1f}" cy="{rng.uniform(h * .62, h - 7):.1f}" '
        f'r="{rng.uniform(.5, 1.6):.1f}" fill="{rng.choice(pal["sediment"])}" opacity="{rng.uniform(lo, hi):.2f}"/>'
        for _ in range(60)
    )
    wave = lambda y: f"M-80 {y:.0f}Q170 {y - 14:.0f} 410 {y - 2:.0f}T910 {y:.0f}T1320 {y - 10:.0f}"
    b0, b1, b2 = pal["bg"]
    return (
        f'<defs><linearGradient id="fl-bg" x2="1" y2="1"><stop stop-color="{b0}"/><stop offset=".55" stop-color="{b1}"/>'
        f'<stop offset="1" stop-color="{b2}"/></linearGradient>'
        f'<radialGradient id="fl-mint"><stop stop-color="{pal["mint"][0]}" stop-opacity="{pal["mint"][1]}"/><stop offset="1" stop-color="{pal["mint"][0]}" stop-opacity="0"/></radialGradient>'
        f'<radialGradient id="fl-violet"><stop stop-color="{pal["violet"][0]}" stop-opacity="{pal["violet"][1]}"/><stop offset="1" stop-color="{pal["violet"][0]}" stop-opacity="0"/></radialGradient>'
        f'<linearGradient id="fl-line"><stop stop-color="{pal["line"]}" stop-opacity="0"/><stop offset=".5" stop-color="{pal["line"]}" stop-opacity=".7"/>'
        f'<stop offset="1" stop-color="{pal["line2"]}" stop-opacity="0"/></linearGradient>'
        f'<clipPath id="fl-card"><rect width="{w}" height="{h}" rx="24"/></clipPath></defs>'
        '<style>@keyframes fl-drift{to{stroke-dashoffset:-100}}.fl-drift{animation:fl-drift 8s linear infinite}'
        '@media (prefers-reduced-motion:reduce){.fl-drift{animation:none}}</style>'
        f'<g clip-path="url(#fl-card)"><rect width="{w}" height="{h}" fill="url(#fl-bg)"/>'
        f'<ellipse cx="330" cy="{h + 10}" rx="520" ry="{h * .7:.0f}" fill="url(#fl-mint)"/>'
        f'<ellipse cx="930" cy="{h * .55:.0f}" rx="380" ry="{h * .6:.0f}" fill="url(#fl-violet)"/>'
        f'<g fill="none" stroke="url(#fl-line)"><path d="{wave(h * .66)}" opacity=".32"/><path d="{wave(h * .8)}" opacity=".2"/>'
        f'<path class="fl-drift" d="{wave(h * .66)}" stroke="{pal["drift"]}" stroke-dasharray="3 22" opacity=".22"/></g>'
        f"{sediment}</g>"
        f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="23.5" fill="none" stroke="{pal["border"][0]}" stroke-opacity="{pal["border"][1]}"/>'
    )


# Three hand-drawn frogs, side view, facing right, cut out of the drawing into
# assets/frogs/ by frog_cutout.py. Each one breathes while it sits, crouches before a
# hop, stretches out in the air, tips forward to land and squashes on touchdown.
# The brown toad also puffs out its striped throat now and then.

FROG_DIR = ASSETS / "frogs"
FROG_SCALE = 0.175    # canvas units per pixel of the cut-outs in assets/frogs
FROG_EMBED = 0.5      # the cut-outs are embedded at half size: still ~2x on a retina screen
TOADS = [("green", 11), ("brown", 23), ("tan", 37)]  # name, seed for its hopping habits
BREATH = {"green": 2.9, "brown": 3.4, "tan": 2.5}    # seconds per breath
# brown toad's throat, in cut-out pixels: the outline of the striped sac, and the point
# near the mouth corner it swells out from
THROAT = [(300, 34), (308, 40), (306, 110), (298, 140), (284, 163), (258, 179), (231, 175),
          (221, 150), (225, 129), (241, 97), (261, 58), (281, 42)]
THROAT_ANCHOR = (252, 66)
CROAK_EVERY = 7.0     # seconds between the brown toad's double croaks


def _frog_image(name: str) -> tuple[str, float, float]:
    """The cut-out as a PNG data URI, with its size in canvas units."""
    import io
    from PIL import Image
    im = Image.open(FROG_DIR / f"{name}.png")
    w, h = im.size
    small = im.resize((round(w * FROG_EMBED), round(h * FROG_EMBED)), Image.LANCZOS)
    buf = io.BytesIO()
    small.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(), w * FROG_SCALE, h * FROG_SCALE


def _frog_art(name: str) -> str:
    """The frog centred on x = 0 with its feet on y = 0; the brown toad gets a throat layer."""
    uri, w, h = _frog_image(name)
    x0, y0 = -w / 2, -h
    art = f'<image id="fr-{name}" x="{x0:.2f}" y="{y0:.2f}" width="{w:.2f}" height="{h:.2f}" href="{uri}"/>'
    if name == "brown":
        pts = " ".join(f"{x0 + x * FROG_SCALE:.2f},{y0 + y * FROG_SCALE:.2f}" for x, y in THROAT)
        ax, ay = x0 + THROAT_ANCHOR[0] * FROG_SCALE, y0 + THROAT_ANCHOR[1] * FROG_SCALE
        art += (f'<clipPath id="fr-throat"><polygon points="{pts}"/></clipPath>'
                f'<g class="fr-croak" style="transform-origin:{ax:.2f}px {ay:.2f}px">'
                f'<use href="#fr-{name}" clip-path="url(#fr-throat)"/></g>')
    return art


def _toad_track(seed: int, left: float, right: float):
    """A random but repeatable round trip: hop lengths, pauses, airtime and height all vary.
    Also returns each hop as (take-off time, airtime) for the crouch-stretch-land poses."""
    from random import Random
    rng = Random(seed)
    pace = rng.uniform(.8, 1.25)          # this frog's overall speed
    xs, ys, face, hops = [], [], [], []
    clock, x = 0.0, left
    for d in (1, -1):
        face.append((clock, d))
        goal = right if d > 0 else left
        while abs(goal - x) > 1:
            dist = min(rng.uniform(60, 150), abs(goal - x))
            rest = rng.choice([rng.uniform(.4, 1.1), rng.uniform(1.1, 2.6), rng.uniform(2.6, 5.5)])
            air = (.38 + dist / 300) / pace
            height = rng.uniform(44, 82) * (.6 + dist / 300)
            xs.append((clock, x)); ys.append((clock, 0, "rest"))
            clock += rest
            xs.append((clock, x)); ys.append((clock, 0, "up"))
            ys.append((clock + air / 2, -height, "down"))
            hops.append((clock, air))
            clock += air
            x += d * dist
        xs.append((clock, x)); ys.append((clock, 0, "rest"))
        clock += rng.uniform(1.5, 4.5)    # sit a while at the end before turning round
    return clock, xs, ys, face, hops, rng.uniform(0, clock)


SIT = "none"
CROUCH = "scale(1.07,.86)"
LAUNCH = "rotate(-16deg) scale(1.1,.93)"
APEX = "rotate(-3deg) scale(1.05,.97)"
DIVE = "rotate(11deg) scale(1.03,.98)"
SQUASH = "scale(1.08,.88)"


def _pose_frames(hops: list[tuple[float, float]], period: float) -> str:
    """Crouch just before take-off, stretch out rising, tip nose-down falling, squash on landing."""
    frames = [(0.0, SIT)]
    for t0, air in hops:
        land = t0 + air
        frames += [(t0 - .2, SIT), (t0 - .04, CROUCH), (t0 + .08, LAUNCH), (t0 + air / 2, APEX),
                   (land - .06, DIVE), (land + .03, SQUASH), (land + .2, SIT)]
    frames.append((period, SIT))
    out, last = [], -1.0
    for s, v in frames:
        s = min(max(s, last + .001), period)
        out.append(f"{s / period * 100:.4f}%{{transform:{v}}}")
        last = s
    return "".join(out)


def _toads(t: datetime, w: float, ground: float) -> tuple[str, str]:
    """Markup and CSS for the three frogs hopping along the floor, each in step with real time."""
    left, right = 50.0, w - 50.0
    ease = {"up": "cubic-bezier(.2,.62,.42,1)", "down": "cubic-bezier(.58,0,.8,.38)", "rest": "linear"}
    css, markup = [], []
    for name, seed in TOADS:
        # each frog turns round at its own spots, so they never pile up at the ends
        period, xs, ys, face, hops, phase = _toad_track(seed, left + (seed % 5) * 14, right - (seed % 7) * 11)
        pct = lambda s: f"{s / period * 100:.4f}%"
        k = f"td-{name}"
        css.append(
            f"@keyframes {k}-x{{{''.join(f'{pct(s)}{{transform:translateX({v:.1f}px)}}' for s, v in xs)}100%{{transform:translateX({left:.1f}px)}}}}"
            f"@keyframes {k}-y{{{''.join(f'{pct(s)}{{transform:translateY({v:.1f}px);animation-timing-function:{ease[e]}}}' for s, v, e in ys)}100%{{transform:translateY(0)}}}}"
            f"@keyframes {k}-f{{{''.join(f'{pct(s)}{{transform:scaleX({v})}}' for s, v in face)}100%{{transform:scaleX(1)}}}}"
            f"@keyframes {k}-p{{{_pose_frames(hops, period)}}}"
            f"@keyframes {k}-b{{50%{{transform:scale(1.012,1.04)}}}}"
        )
        delay = -((t.timestamp() + phase) % period)
        common = f"{period:.3f}s infinite;animation-delay:{delay:.3f}s"
        breath = BREATH[name]
        css.append(
            f".{k}-x{{animation:{k}-x linear {common}}}.{k}-y{{animation:{k}-y {common}}}"
            f".{k}-f{{transform-box:view-box;transform-origin:0 0;animation:{k}-f step-end {common}}}"
            f".{k}-p{{transform-box:view-box;transform-origin:0 0;animation:{k}-p ease-in-out {common}}}"
            f".{k}-b{{transform-box:view-box;transform-origin:0 0;animation:{k}-b {breath}s ease-in-out infinite;"
            f"animation-delay:{-((t.timestamp() + seed) % breath):.3f}s}}"
        )
        rest_x = left + (right - left) * (seed % 7) / 7      # where it sits if motion is turned off
        markup.append(
            f'<g transform="translate(0 {ground})"><g class="{k}-x" style="transform:translateX({rest_x:.1f}px)">'
            f'<g class="{k}-y"><g class="{k}-f"><g class="{k}-p"><g class="{k}-b">{_frog_art(name)}</g></g></g></g></g></g>'
        )
    # the brown toad's throat swells twice in quick succession, then rests
    c = CROAK_EVERY
    puff = lambda s: f"{s / c * 100:.3f}%"
    css.append(
        f"@keyframes fr-croak{{0%,{puff(.05)}{{transform:scale(1)}}{puff(.3)}{{transform:scale(1.12)}}{puff(.55)}{{transform:scale(1)}}"
        f"{puff(.8)}{{transform:scale(1.14)}}{puff(1.1)},100%{{transform:scale(1)}}}}"
        f".fr-croak{{transform-box:view-box;animation:fr-croak {c}s ease-in-out infinite;"
        f"animation-delay:{-(t.timestamp() % c):.3f}s}}"
    )
    names = ",".join(f".td-{n}-{p}" for n, *_ in TOADS for p in "xyfpb") + ",.fr-croak"
    css.append(f"@media (prefers-reduced-motion:reduce){{{names}{{animation:none}}}}")
    return "".join(markup), "".join(css)


# ------------------------------------------------------------------ the climber
# One small stick figure lives inside the clock, like a runner in a wheel. Gravity keeps
# it upright; it stands on the inside of the rings' lower-right curve, where the turning
# rings keep carrying it up, so it runs to keep its footing, hops back down when carried
# too high, drops to an inner ring, and now and then leaps up to hang from a ring above.
# Everything is drawn in the one clock image, so there is only ever one figure.

FIG_STROKE = "#f1ecfa"
FIG_SCALE = 1.3            # poses are drawn ~28 units tall; canvas units per pose unit
FLOORS = {                 # inner edge of each ring band, in clock units: the surface it stands on
    "s": SPACING * 6 + 5,  # seconds
    "m": SPACING * 5 + 5,  # minutes
    "h": SPACING * 4 + 5,  # hours
}
LEAP_UP = 34               # how high a leap rises above the straight line between take-off and landing


def _limbs(*segs) -> str:
    """Each segment is a polyline: x0, y0, x1, y1[, x2, y2]."""
    return "".join('<path d="M' + " L".join(f"{s[i]} {s[i + 1]}" for i in range(0, len(s), 2)) + '"/>' for s in segs)


def _poses() -> tuple[str, str, str, str]:
    """Stick-figure poses with the feet at (0, 0), facing +x, head up (-y)."""
    head = lambda x, y: f'<circle cx="{x}" cy="{y}" r="3.6" fill="{FIG_STROKE}" stroke="none"/>'
    run_a = head(2, -22) + _limbs((1.5, -18, 0, -9), (1, -15, 6, -12, 8, -15), (1, -15, -4, -12, -6, -8),
                                  (0, -9, 5, -5, 4, 0), (0, -9, -3, -5, -8, -3))
    run_b = head(2, -22) + _limbs((1.5, -18, 0, -9), (1, -15, -4, -12, -6, -15), (1, -15, 5, -11, 7, -8),
                                  (0, -9, -2, -4, -1, 0), (0, -9, 4, -6, 8, -5))
    jump = head(1, -23) + _limbs((1, -19, 0, -10), (1, -16, -5, -21), (1, -16, 6, -21),
                                 (0, -10, 5, -7, 2, -2), (0, -10, -3, -6, -6, -3))
    # hanging: hands on the ring at (0, 0), body dangling straight down (+y)
    hang = head(0, 7.5) + _limbs((-3, 0, -1.5, 5), (3, 0, 1.5, 5), (0, 11, 0, 20), (-1.5, 5, 0, 11), (1.5, 5, 0, 11),
                                 (0, 20, -2.5, 28), (0, 20, 2.5, 28))
    return run_a, run_b, jump, hang


# (seconds, angle°, ring, pose, facing). Angles grow clockwise from the bright row, so the
# rings' lower-right curve is around 50–75°. Facing -1 runs down the curve, against the
# rings that keep carrying it up. For "hang" the point is where its hands grip.
CLIMB = [
    (0.0, 64, "s", "run", -1), (3.0, 56, "s", "run", -1), (5.0, 64, "s", "run", -1),
    (7.0, 53, "s", "jump", -1),                                       # carried too high: hops down
    (7.8, 71, "m", "run", -1), (11.0, 64, "m", "run", 1),
    (13.0, 70, "m", "jump", 1),                                       # leaps up...
    (13.7, 56, "h", "hang", 1),                                       # ...grabs the hour ring and dangles
    (17.2, 56, "h", "jump", -1),                                      # lets go
    (18.0, 66, "s", "run", -1), (22.0, 57, "s", "run", -1),
    (24.0, 52, "s", "jump", -1),
    (24.8, 68, "s", "run", -1), (28.0, 61, "s", "run", -1),
    (30.0, 64, "s", "run", -1),
]
CLIMB_PERIOD = 30.0


def _spot(angle: float, ring: str) -> tuple[float, float]:
    a = math.radians(angle)
    r = FLOORS[ring] * SCALE
    return CENTER[0] + r * math.cos(a), CENTER[1] + r * math.sin(a)


def _track() -> list[tuple[float, float, float]]:
    """(seconds, x, y) for the figure's anchor point, with a rise at the middle of every leap."""
    pts = []
    for i, (s, a, ring, pose, _) in enumerate(CLIMB):
        x, y = _spot(a, ring)
        pts.append((s, x, y))
        if pose == "jump" and i + 1 < len(CLIMB):
            s1, a1, ring1 = CLIMB[i + 1][:3]
            x1, y1 = _spot(a1, ring1)
            pts.append(((s + s1) / 2, (x + x1) / 2, min(y, y1) - LEAP_UP))
    return sorted(pts)


def _check_climb() -> None:
    """Fail the build if the figure could leave the clock image at any point of its loop."""
    tall, half = 30 * FIG_SCALE, 10 * FIG_SCALE
    track = _track()
    for (s0, x0, y0), (s1, x1, y1) in zip(track, track[1:]):
        pose = next(p for s, _, _, p, _ in reversed(CLIMB) if s <= s0)
        for k in range(11):
            x, y = x0 + (x1 - x0) * k / 10, y0 + (y1 - y0) * k / 10
            top, bottom = (y, y + tall) if pose == "hang" else (y - tall, y)
            assert half < x < COL_X - half, f"climber leaves the clock sideways at {s0}s (x={x:.0f})"
            assert ROW_STRIP < top and bottom < CLOCK_H - 4, f"climber leaves the clock vertically at {s0}s"


def _climber_css(t: datetime) -> str:
    period = CLIMB_PERIOD
    pct = lambda s: f"{s / period * 100:.4f}%"
    move = [f"{pct(s)}{{transform:translate({x:.1f}px,{y:.1f}px)}}" for s, x, y in _track()]
    face, run, jmp, hng = [], [], [], []
    for s, _, _, pose, f in CLIMB:
        face.append(f"{pct(s)}{{transform:scaleX({f})}}")
        run.append(f"{pct(s)}{{opacity:{1 if pose == 'run' else 0}}}")
        jmp.append(f"{pct(s)}{{opacity:{1 if pose == 'jump' else 0}}}")
        hng.append(f"{pct(s)}{{opacity:{1 if pose == 'hang' else 0}}}")
    common = f"{period}s infinite;animation-delay:-{t.timestamp() % period:.3f}s"
    return (
        f"@keyframes fg-m{{{''.join(move)}}}@keyframes fg-f{{{''.join(face)}}}"
        f"@keyframes fg-run{{{''.join(run)}}}@keyframes fg-jmp{{{''.join(jmp)}}}@keyframes fg-hng{{{''.join(hng)}}}"
        "@keyframes fg-step{0%,49.9%{opacity:1}50%,100%{opacity:0}}@keyframes fg-step2{0%,49.9%{opacity:0}50%,100%{opacity:1}}"
        "@keyframes fg-swing{from{transform:rotate(-14deg)}to{transform:rotate(14deg)}}"
        f".fg-m{{animation:fg-m ease-in-out {common}}}"
        f".fg-f{{transform-box:view-box;transform-origin:0 0;animation:fg-f step-end {common}}}"
        f".fg-run{{animation:fg-run step-end {common}}}.fg-jmp{{animation:fg-jmp step-end {common}}}"
        f".fg-hng{{animation:fg-hng step-end {common}}}"
        ".fg-ra{animation:fg-step .3s infinite}.fg-rb{animation:fg-step2 .3s infinite}"
        ".fg-sw{transform-box:view-box;transform-origin:0 0;animation:fg-swing 1.2s ease-in-out infinite alternate}"
        "@media (prefers-reduced-motion:reduce){.fg-m,.fg-f,.fg-run,.fg-jmp,.fg-hng,.fg-ra,.fg-rb,.fg-sw{animation:none}"
        ".fg-jmp,.fg-hng,.fg-rb{opacity:0}}"
    )


def _climber() -> str:
    run_a, run_b, jump, hang = _poses()
    x0, y0 = _spot(*CLIMB[0][1:3])
    stroke = f'fill="none" stroke="{FIG_STROKE}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"'
    return (
        f'<g class="fg-m" style="transform:translate({x0:.1f}px,{y0:.1f}px)">'
        f'<g transform="scale({FIG_SCALE})" {stroke}>'
        f'<g class="fg-f"><g class="fg-run"><g class="fg-ra">{run_a}</g><g class="fg-rb" opacity="0">{run_b}</g></g>'
        f'<g class="fg-jmp" opacity="0">{jump}</g></g>'
        f'<g class="fg-hng" opacity="0"><g class="fg-sw">{hang}</g></g>'
        "</g></g>"
    )


# ------------------------------------------------------------------ sparkline

def _smooth(points: list[tuple[float, float]], floor: float) -> str:
    d = f"M{points[0][0]:.1f},{points[0][1]:.1f}"
    for i in range(len(points) - 1):
        p0 = points[i - 1] if i else points[i]
        p1, p2 = points[i], points[i + 1]
        p3 = points[i + 2] if i + 2 < len(points) else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, min(floor, p1[1] + (p2[1] - p0[1]) / 6))
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, min(floor, p2[1] - (p3[1] - p1[1]) / 6))
        d += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return d


def sparkline(days: list[dict], x: float, y: float, w: float, h: float) -> str:
    counts = [d["count"] for d in days]
    total, top, n = sum(counts), max(max(counts), 1), len(counts)
    X = lambda i: x + i * (w / (n - 1))
    Y = lambda v: y + h - v / top * h
    d = _smooth([(X(i), Y(v)) for i, v in enumerate(counts)], y + h)
    peak = counts.index(max(counts))
    mono = f'font-family="{MONO}" class="lp-cap"'
    day = lambda s: datetime.fromisoformat(s).strftime("%b %d").upper().replace(" 0", " ")
    return (
        '<defs><linearGradient id="sp-line"><stop stop-color="#92d8cf"/><stop offset="1" stop-color="#b9a0e9"/></linearGradient>'
        '<linearGradient id="sp-area" x2="0" y2="1"><stop stop-color="#b9a0e9" stop-opacity=".28"/>'
        '<stop offset="1" stop-color="#b9a0e9" stop-opacity="0"/></linearGradient></defs>'
        f'<path d="M{x} {y + h + .5:.1f}H{x + w}" stroke="#b9a0e9" stroke-opacity=".16"/>'
        f'<path d="{d} L{x + w:.1f},{y + h:.1f} L{x:.1f},{y + h:.1f} Z" fill="url(#sp-area)"/>'
        f'<path d="{d}" fill="none" stroke="url(#sp-line)" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round"/>'
        f'<circle cx="{X(peak):.1f}" cy="{Y(counts[peak]):.1f}" r="3" fill="#b9a0e9"/>'
        f'<circle cx="{X(n - 1):.1f}" cy="{Y(counts[-1]):.1f}" r="2.6" fill="#92d8cf"/>'
        f'<text {mono} x="{x}" y="{y - 13}" font-size="11" letter-spacing="1.5">{total} PUBLIC CONTRIBUTIONS · {n} DAYS</text>'
        f'<text {mono} x="{x}" y="{y + h + 15}" font-size="10.5" letter-spacing="1">{day(days[0]["date"])}</text>'
        f'<text {mono} x="{x + w}" y="{y + h + 15}" font-size="10.5" letter-spacing="1" text-anchor="end">{day(days[-1]["date"])}</text>'
    )


# ------------------------------------------------------------------ badges

def _badge(name: str) -> tuple[float, str]:
    """An existing 20-unit badge SVG, scaled to BADGE_H; returns (width, data URI)."""
    src = (ASSETS / f"badge-{name}.svg").read_text(encoding="utf-8")
    w = float(src.split('width="', 1)[1].split('"', 1)[0]) * BADGE_H / 20
    return w, "data:image/svg+xml;base64," + base64.b64encode(src.encode()).decode()


def link_widths() -> list[float]:
    """Widths of the linked badge tiles (each badge plus the gap after it, except the last)."""
    widths = [_badge(name)[0] for name, _, _ in LINKS]
    return [w + (BADGE_GAP if i < len(widths) - 1 else 0) for i, w in enumerate(widths)]


# ------------------------------------------------------------------ tiles

def _svg(w: float, h: float, body: str, *, title: str, style: str = "", defs: str = "") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.2f}" height="{h:.2f}" viewBox="0 0 {w:.2f} {h:.2f}" role="img">'
        f"<title>{escape(title)}</title><style>{COLORS}{style}</style><defs>{SLIT}{defs}</defs>{body}</svg>\n"
    )


def _view(x0: float, y0: float, w: float, h: float):
    return (CENTER[0] - x0, CENTER[1] - y0, SCALE, w, h)


# The whole clock is ONE image, floated left; the right column (sparkline, Orca card,
# description and badges, links) stacks beside it. One image means one timeline: every
# ring, the seal, the bubbles and the climber always agree, and there are no seams.
CLOCK_H = round(CENTER[1] + OUTER * SCALE + 8)     # down to the bottom of the clock's circle
WIDE_W = round(CENTER[0] + OUTER * SCALE + 8)      # the same clock cropped to its rings, shown full width when the column wraps
CLIMBER = False            # the stick figure is switched off for now; its code stays below
BUBBLES = False            # the rising bubbles are switched off; their code stays below
# Window widths where GitHub's README is too narrow for the right column beside the clock
# (measured on the live profile): the one-column layout under ~750 px, and the sidebar
# layout from 768 px until ~1100 px. There the README shows the clock full width instead.
WRAP_MEDIA = "(max-width: 750px), (min-width: 768px) and (max-width: 1100px)"
# The clock itself is drawn live, per view, by api/clock.py on Vercel (GitHub runs the
# scheduled redraw too rarely to keep the time right). After changing the drawing code,
# redeploy it with:  npx vercel deploy --prod
LIVE_CLOCK = "https://s4lmon778.vercel.app/api/clock"
ROW_FLOOR = 172
TOAD_GROUND = ROW_FLOOR - 14      # the toads sit in the solid lower part of the floor
BUBBLE_START = CLOCK_H - 10                # bubbles rise from the foot of the clock...
BUBBLE_RISE = BUBBLE_START + 12            # ...until the banner covers them
ABOUT_BASELINE = 30         # description text in the about tile
LANGS_Y = 44                # editor & AI badges under it
LINKS_Y = 8                 # link badges near the top of their row


def rows() -> list[tuple[str, float, float, float, float]]:
    """(name, x0, y0, width, height) of every live tile, in canvas units."""
    return [
        ("clock", 0, 0, COL_X, CLOCK_H),
        ("clock-wide", 0, 0, WIDE_W, CLOCK_H),
        ("spark", COL_X, 0, COL_W, ROW_STRIP),
        ("floor", 0, CLOCK_H, W, ROW_FLOOR),
        ("floor-light", 0, CLOCK_H, W, ROW_FLOOR),
    ]


# Every label is centred on its line. Set on each <text>, not only on the group: Safari and
# the iPhone GitHub app don't pass dominant-baseline down from a <g>, so there the labels sat
# on their baseline instead, higher than the bright row, which clipped their tops.
TEXT_CENTRED = "text{dominant-baseline:central}"


def clock_svg(t: datetime, wide: bool = False) -> str:
    """The clock image for moment t. The live endpoint (api/clock.py) calls this on every
    profile view, so the clock shows the real California time when the page loads."""
    w = WIDE_W if wide else COL_X
    view = _view(0, 0, w, CLOCK_H)
    style = TEXT_CENTRED + _keyframes(t) + (_bubble_css(t, BUBBLE_RISE) if BUBBLES else "") + (_climber_css(t) if CLIMBER else "")
    body = (_clock(t, view, highlight=True, guide=False, climber=False) + (_bubbles(0, 0, w, BUBBLE_START) if BUBBLES else "")
            + _seal(t) + (_climber() if CLIMBER else ""))
    title = f"罗盘 clock in Pacific time, drawn {t:%Y-%m-%d %H:%M:%S %Z} ({solar_term(t)}, {shichen(t)})"
    return _svg(w, CLOCK_H, body, title=title, style=style)


def tiles(t: datetime, days: list[dict]) -> dict[str, str]:
    """Every live tile for one moment, keyed by file stem."""
    if CLIMBER:
        _check_climb()
    style = _keyframes(t) + (_bubble_css(t, BUBBLE_RISE) if BUBBLES else "") + (_climber_css(t) if CLIMBER else "")
    out = {}
    for name, x0, y0, w, h in rows():
        if name in ("clock", "clock-wide"):
            out[name] = clock_svg(t, wide=name == "clock-wide")
        elif name == "spark":
            title = f"{sum(d['count'] for d in days)} public contributions over the last {len(days)} days"
            out[name] = _svg(w, h, sparkline(days, 0, SPARK[1], SPARK[2], SPARK[3]), title=title)
        else:
            # the floor follows the toolbox, apart from the clock; it fades in top to bottom
            frog, frog_css = _toads(t, w, TOAD_GROUND)
            defs = (FLOOR_FADE + f'<mask id="fl-mask" maskUnits="userSpaceOnUse" x="-40" y="-40" width="{w + 80}" height="{h + 80}">'
                    f'<rect width="{w}" height="{h}" fill="url(#fl-fade)"/></mask>')
            pal = FLOOR_LIGHT if name == "floor-light" else FLOOR_DARK
            body = f'<g mask="url(#fl-mask)">{_floor(w, h, pal)}{frog}</g>'
            out[name] = _svg(w, h, body, title="", style=style + frog_css, defs=defs)
    return out


def link_tile(name: str) -> str:
    """Static tile for one linked badge in the right column (no rings reach it)."""
    widths = dict(zip([n for n, _, _ in LINKS], link_widths()))
    label = {n: l for n, _, l in LINKS}[name]
    bw, uri = _badge(name)
    body = f'<image x="0" y="{LINKS_Y}" width="{bw:.1f}" height="{BADGE_H}" href="{uri}"/>'
    return _svg(widths[name], ROW_LINKS, body, title=label)


def _companions() -> list[str]:
    import toolbox
    return next([n for n, _ in tools] for cat, tools in toolbox.CATALOG if cat == COMPANIONS)


def about_tile() -> str:
    """Static right-column tile under the Orca card: the description and the editor & AI badges
    (the toolbox's own badges), scaled down together if the row is wider than the column."""
    import toolbox
    badges = []
    for name in _companions():
        src = toolbox.file_for(name).read_text(encoding="utf-8")
        badges.append((float(src.split('width="', 1)[1].split('"', 1)[0]) * BADGE_H / 20,
                       "data:image/svg+xml;base64," + base64.b64encode(src.encode()).decode()))
    total = sum(w for w, _ in badges) + BADGE_GAP * (len(badges) - 1)
    k = min(1.0, COL_W / total)
    x, row = 0.0, []
    for w, uri in badges:
        row.append(f'<image x="{x:.1f}" y="{LANGS_Y}" width="{w * k:.1f}" height="{BADGE_H * k:.1f}" href="{uri}"/>')
        x += (w + BADGE_GAP) * k
    body = (f'<text class="lp-txt" x="0" y="{ABOUT_BASELINE}" font-size="{ABOUT_SIZE}" font-family="{UI_FONT}">{escape(ABOUT)}</text>'
            + "".join(row))
    return _svg(COL_W, ROW_STACK, body, title=_about_alt())


def _about_alt() -> str:
    return f"{ABOUT} {', '.join(_companions())}."


def toolbox_tiles() -> list[tuple[str, str]]:
    """Static rows for the opened toolbox, one per category, across the full README width.
    """
    import toolbox
    out = []
    gap_y = 8
    for i, (category, tools) in enumerate(toolbox.CATALOG):
        x, y = 0, 30
        images = []
        for name, _ in tools:
            path = toolbox.file_for(name)
            src = path.read_text(encoding="utf-8")
            w = float(src.split('width="', 1)[1].split('"', 1)[0]) * BADGE_H / 20
            if x + w > W:
                x, y = 0, y + BADGE_H + gap_y
            uri = "data:image/svg+xml;base64," + base64.b64encode(src.encode()).decode()
            images.append(f'<image x="{x:.1f}" y="{y}" width="{w:.1f}" height="{BADGE_H}" href="{uri}"/>')
            x += w + BADGE_GAP
        h = max(y + BADGE_H + 14, 84)        # never shorter than one text line on a phone
        title = (f'<text class="lp-cap" x="0" y="18" font-size="11" letter-spacing="1.5" '
                 f'font-family="{MONO}">{escape(category)}</text>')
        out.append((f"toolbox-{i + 1}.svg", _svg(W, h, title + "".join(images), title=category + ": " + ", ".join(n for n, _ in tools))))
    return out


def spacer() -> str:
    """An invisible, 1-unit-tall image that pushes the toolbox label over to the right column."""
    return '<svg xmlns="http://www.w3.org/2000/svg" width="520" height="1" viewBox="0 0 520 1"></svg>\n'


RIGHT_COLUMN = "52%"       # beside the floated clock: GitHub pads floated images 20 px, so leave room


def _v(path: str) -> str:
    """assets/x.svg -> assets/x.svg?v=<content hash>: a changed file gets a new URL, so no stale cache."""
    import hashlib
    digest = hashlib.sha1((ASSETS.parent / path).read_bytes()).hexdigest()[:8]
    return f"{path}?v={digest}"


def _code_version() -> str:
    """Short hash of the drawing code. The live tiles are published in a folder named after it,
    so a code change (not the half-hourly redraw) gives them new paths: GitHub's file CDN
    ignores query strings, so only a new path guarantees nobody sees an old design."""
    import hashlib
    here = Path(__file__).resolve().parent
    digest = hashlib.sha1()
    for name in ("luopan.py", "toolbox.py"):
        digest.update((here / name).read_bytes().replace(b"\r\n", b"\n"))
    for png in sorted(FROG_DIR.glob("*.png")):     # the frogs are drawn into the floor tiles
        digest.update(png.read_bytes())
    return digest.hexdigest()[:8]


def readme_block(base: str) -> str:
    """The README top, as one HTML block (no blank lines, so GitHub adds no paragraph gaps).

    The clock is one image floated left; the right column stacks beside it. A full-width
    sliver then drops below the clock, and everything after it is full width: the toolbox
    line at the left edge, its categories across the page when opened, then the floor
    and toads, which move down when the toolbox opens.
    """
    def pct(width: float) -> str:   # truncate so a row never adds up to more than 100%
        return f"{math.floor(width / W * 1e6) / 1e4:g}%"

    def column(src: str, alt: str, width: str, wrapped: str) -> str:
        """A right-column image: its column width beside the clock, `wrapped` when it drops below."""
        return (f'<picture><source media="{WRAP_MEDIA}" srcset="{src}" width="{wrapped}">'
                f'<img src="{src}" alt="{alt}" width="{width}" align="top" /></picture>')

    grow = 100 / float(RIGHT_COLUMN.rstrip("%"))       # column width → full width when wrapped
    links = "".join(
        f'<a href="{url}">'
        + column(_v(f"assets/link-{name}.svg"), label, pct(w), f"{math.floor(w / W * grow * 1e6) / 1e4:g}%")
        + "</a>"
        for (name, url, label), w in zip(LINKS, link_widths())
    )
    right = RIGHT_COLUMN
    live = _code_version()
    toolbox_rows = "<br>\n".join(
        f'<img src="{_v(f"assets/{name}")}" alt="{escape(unescape(svg.split("<title>", 1)[1].split("</title>", 1)[0]))}" width="100%" align="top" />'
        for name, svg in toolbox_tiles()
    )
    return (
        '<div>\n'
        '<img src="assets/banner.svg?v=11" alt="s4lmon778 — an ASCII salmon and Mobius ribbon" width="100%" align="top" /><br>\n'
        f'<picture><source media="{WRAP_MEDIA}" srcset="{LIVE_CLOCK}?wide=1" width="100%">'
        f'<img src="{LIVE_CLOCK}" alt="罗盘 clock in Pacific time" width="{pct(COL_X)}" align="left" /></picture>'
        + column(f"{base}/{live}/spark.svg", "90 days of public GitHub activity", right, "100%") + '<br>\n'
        + '<a href="https://github.com/stablyai/orca">'
        + column(_v("assets/orca-contributor.svg"), "Contributor to Orca · 135k+ GitHub stars", right, "100%") + '</a><br>\n'
        + column(_v("assets/about.svg"), _about_alt(), right, "100%") + '<br>\n'
        f'{links}<br>\n'
        f'<img src="{_v("assets/spacer.svg")}" alt="" width="100%" />\n'
        '<details>\n'
        '<summary><sub>Full toolbox</sub></summary>\n'
        f'{toolbox_rows}\n'
        '</details>\n'
        # GitHub matches <picture> theme sources to the viewer's GitHub theme (or their system theme
        # when logged out), so each viewer gets the floor that fits their page. Both sources are
        # listed so the choice never falls back to the dark default on a light page.
        f'<picture><source media="(prefers-color-scheme: dark)" srcset="{base}/{live}/floor.svg">'
        f'<source media="(prefers-color-scheme: light)" srcset="{base}/{live}/floor-light.svg">'
        f'<img src="{base}/{live}/floor.svg" alt="" width="100%" align="top" /></picture>\n'
        '</div>\n'
    )
