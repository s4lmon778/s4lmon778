"""Compact public-contribution chart for the profile's right column.

The input is the same anonymous public calendar used by build_canvas.py.
No API credentials, private repositories, or local activity are consulted.
"""
from __future__ import annotations

from datetime import date
from html import escape

# Drawn at the size it shows on a desktop profile (the right column is 440 px there), so
# its text is real-size; the height makes the right column end level with the clock.
WIDTH, HEIGHT = 440, 147.72


def _curve(points: list[tuple[float, float]]) -> str:
    """Monotone cubic interpolation: keep daily peaks and zeroes in bounds."""
    if len(points) == 1:
        return f'M{points[0][0]:.2f},{points[0][1]:.2f}'
    slopes = [b[1] - a[1] for a, b in zip(points, points[1:])]
    tangents = [slopes[0]]
    for a, b in zip(slopes, slopes[1:]):
        tangents.append(2 * a * b / (a + b) if a * b > 0 else 0)
    tangents.append(slopes[-1])
    path = f'M{points[0][0]:.2f},{points[0][1]:.2f}'
    for i, (a, b) in enumerate(zip(points, points[1:])):
        third = (b[0] - a[0]) / 3
        path += f' C{a[0]+third:.2f},{a[1]+tangents[i]/3:.2f} {b[0]-third:.2f},{b[1]-tangents[i+1]/3:.2f} {b[0]:.2f},{b[1]:.2f}'
    return path


def render(days: list[dict]) -> str:
    days = sorted(days, key=lambda day: day['date'])
    counts = [max(0, int(day['count'])) for day in days]
    total, active, peak = sum(counts), sum(value > 0 for value in counts), max(counts, default=0)
    n = len(days)
    # the figures take the top 40% (to y = 55), the chart and its dates the other 60%
    x0, x1, top, floor = 2, WIDTH - 2, 60, 108
    x = lambda i: x0 + (x1-x0)*i/max(1, n-1)
    y = lambda value: floor - value/max(1, peak)*(floor-top)
    points = [(x(i), y(value)) for i, value in enumerate(counts)]
    if len(points) < 2:
        points = [(x0,y(peak)), (x1,y(peak))]
    line = _curve(points)
    area = line + f' L{x1},{floor} L{x0},{floor} Z'
    labels, guides = [], []
    for level in (top, (top+floor)/2, floor):
        guides.append(f'<line x1="{x0}" x2="{x1}" y1="{level}" y2="{level}" stroke="#c0b3df" stroke-opacity=".09"/>')
    if days:
        for i, day in enumerate(days):
            stamp = date.fromisoformat(day['date'])
            if stamp.day == 1 and 66 < x(i) < WIDTH-66:
                guides.append(f'<line x1="{x(i):.2f}" x2="{x(i):.2f}" y1="{top}" y2="{floor}" stroke="#c0b3df" stroke-opacity=".09" stroke-dasharray="2 5"/>')
                labels.append(f'<text x="{x(i):.2f}" y="136" text-anchor="middle">{stamp:%b}</text>')
        first, last = (date.fromisoformat(days[i]['date']) for i in (0,-1))
        labels.extend([f'<text x="1" y="136">{first:%b} {first.day}</text>', f'<text x="{WIDTH - 1}" y="136" text-anchor="end">{last:%b} {last.day}</text>'])
    markers = []
    selected = []
    for i in sorted(range(n), key=lambda i: counts[i], reverse=True):
        if counts[i] < max(1, peak*.5) or any(abs(i-j) < 9 for j in selected):
            continue
        selected.append(i)
        cx, cy = x(i), y(counts[i])
        markers.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="7" fill="#bca4ec" fill-opacity=".13"/><circle cx="{cx:.2f}" cy="{cy:.2f}" r="3.1" fill="#cbb8ef" stroke="#0d1117" stroke-width="1.2"/>')
        if len(selected) == 2:
            break
    # One small cell per day, with its height and opacity encoding the same count.
    rhythm = []
    cell_w = max(1, (x1-x0)/max(1,n)-2)
    for i, value in enumerate(counts):
        height = 2 + (value/max(1,peak))**.5*7
        rhythm.append(f'<rect x="{x0+i*(x1-x0)/max(1,n):.2f}" y="{121-height:.2f}" width="{cell_w:.2f}" height="{height:.2f}" rx="1" fill="url(#rhythm)" opacity="{.12 if value == 0 else .38+.6*(value/max(1,peak))**.5:.2f}"/>')
    title = f'{total} public contributions over {n} days; {active} active days; peak {peak} contributions in a day'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title desc">
<title id="title">{escape(title)}</title>
<desc id="desc">A daily public GitHub contribution chart with an area fill, two highlighted peaks, and a daily activity strip. Counts use a linear scale; no private activity is included.</desc>
<defs>
<linearGradient id="line"><stop stop-color="#8edbd0"/><stop offset=".55" stop-color="#b1badf"/><stop offset="1" stop-color="#c7a8ef"/></linearGradient>
<linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#b1a6ed" stop-opacity=".34"/><stop offset=".65" stop-color="#82cec9" stop-opacity=".13"/><stop offset="1" stop-color="#82cec9" stop-opacity=".025"/></linearGradient>
<linearGradient id="rhythm"><stop stop-color="#8edbd0"/><stop offset="1" stop-color="#bea3e8"/></linearGradient>
</defs>
<g font-family="ui-monospace,Consolas,monospace" fill="#a3a8c2" font-size="11" letter-spacing="1.3"><text x="1" y="11">PUBLIC ACTIVITY</text><text x="{WIDTH - 1}" y="11" text-anchor="end">{n} DAYS</text></g>
<text x="0" y="40" fill="#edeafa" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif" font-size="27" font-weight="500">{total}<tspan dx="8" fill="#a9acc3" font-size="14" font-weight="400">contributions</tspan></text>
<text x="{WIDTH - 1}" y="39" text-anchor="end" fill="#b4adc8" font-family="ui-monospace,Consolas,monospace" font-size="12">{active} active days · peak {peak}</text>
{''.join(guides)}
<path d="{area}" fill="url(#area)"/>
<path d="{line}" fill="none" stroke="url(#line)" stroke-width="6" stroke-opacity=".08" stroke-linecap="round" stroke-linejoin="round"/>
<path d="{line}" fill="none" stroke="url(#line)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
{''.join(markers)}
<g aria-label="Daily activity rhythm">{''.join(rhythm)}</g>
<g font-family="ui-monospace,Consolas,monospace" fill="#a3a8c2" font-size="11.5" letter-spacing=".6">{''.join(labels)}</g>
</svg>'''
