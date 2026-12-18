"""Independent, continuous measurements by group. Common axes and one sample per ID."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import re

import numpy as np
from matplotlib.ticker import MaxNLocator
import layout_guard
import studio as S
from paired_plate import Marks
from palettes import palettes
from waterfall import font_width


class Layer(Marks):
    """Reuse the checked marks with per-layout origins, without changing global panel geometry."""
    def __init__(self, i, spec, rect, letter=''):
        super().__init__(i, spec)
        self.rect, self.letter = rect, letter
        if letter:
            spec['labels'][letter] += 1

    def xy(self, pt):
        return [float((self.rect[k] + pt[k]) * S.mm) for k in (0, 1)]

    def panel(self):
        return (self.letter, *self.rect, self.paint(True), self.paint(False))


def data(path):
    groups, ids = {}, set()
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        rows = csv.reader(f, strict=True)
        if next(rows, None) != ['id', 'group', 'value']:
            raise ValueError('Expected id,group,value')
        for j, row in enumerate(rows, 2):
            if len(row) != 3 or any(not s.strip() or s.strip() != s for s in row):
                raise ValueError(f'Incomplete or untrimmed record on line {j}')
            uid, label, raw = row
            if not re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?', raw):
                raise ValueError(f'Non-numeric measurement on line {j}')
            v = float(raw)
            if not v and any(k in '123456789' for k in raw.lower().split('e')[0]):
                raise ValueError('Rescale measurements to avoid underflow')
            if uid in ids or not math.isfinite(v) or abs(v) > 1e10 or (v and abs(v) < 1e-10):
                raise ValueError('Use unique independent IDs and finite measurements in practical units')
            if not label.isprintable() or font_width(label, 7.6, True) > 22:
                raise ValueError('Use a short printable group label (22 mm)')
            ids.add(uid)
            groups.setdefault(label, []).append((j, v))
    if not 1 <= len(groups) <= 6 or any(not 1 <= len(g) <= 250 for g in groups.values()):
        raise ValueError('Use 1–6 groups of at most 250 measurements each')
    return groups


def fmt(v):
    return f'{v:.5g}'.replace('-', '−')


def swarm(xs, sizes=(1.56, 1.37, 1.18, 1.02, .93)):
    # Search only perpendicular to the measurement axis, retaining ties.
    for diameter in sizes:
        taken = []
        for x in xs:
            step = diameter + .25
            offsets = [0.]
            for u, v in taken:
                if abs(x-u) < step:
                    dy = math.sqrt(step**2 - (x-u)**2)
                    offsets.extend([v-dy, v+dy])
            offsets.sort(key=abs)
            y = next((q for q in offsets if abs(q)+diameter/2 <= 4.9 and
                      all(math.hypot(x-u, q-v) > step-.001 for u, v in taken)), None)
            if y is None:
                break
            taken.append((x, y))
        else:
            return diameter, taken
    raise ValueError('Too many close values for raw points. Use hist or enlarge the panel.')


def axis(a, x, ticks, y, unit):
    a.line('axis', [(x(ticks[0]), y), (x(ticks[-1]), y)], .57)
    prev = -math.inf
    for i, t in enumerate(ticks):
        text = fmt(t)
        w = font_width(text, 7.2, False)
        if x(t)-w/2 < prev or w > 12:
            raise ValueError('Rescale units to shorten ticks')
        prev = x(t)+w/2+1
        a.line(f'tick{i}', [(x(t), y), (x(t), y+1.2)], .51)
        a.label(f'text{i}', x(t), y+3.8, text, 'center', size=7.2)
    a.label('unit', (x(ticks[0])+x(ticks[-1]))/2, y+9.2, unit, 'center', True, 7.7)


def layout(groups, unit, view, bw=None, limits=None, bins=None, palette='Porcelain'):
    if view not in ('ridge', 'rain', 'hist'):
        raise ValueError('Use ridge, rain or hist')
    if not unit.strip() or not unit.isprintable() or font_width(unit, 7.7, True) > 76:
        raise ValueError('Supply a short measurement with unit')
    if bins is not None and view != 'hist':
        raise ValueError('Use --bins only with hist')
    if bins is None:
        bins = 16
    samples = [np.array([v for _, v in g]) for g in groups.values()]
    pooled = np.concatenate(samples)
    if view == 'hist':
        if bw is not None or limits is not None or not 4 <= bins <= 40:
            raise ValueError('Histogram needs 4–40 bins, no bandwidth or limits')
        margin = 0
    else:
        if bw is None or not math.isfinite(bw) or bw <= 0:
            raise ValueError('Specify one positive kernel bandwidth in measurement units')
        if any(len(z) < 8 or len(set(z)) < 3 for z in samples):
            raise ValueError('Insufficient data for this smooth view. Use raw points or hist.')
        if (view == 'ridge') != (limits is not None):
            raise ValueError('Only ridge requires lower and upper specification limits')
        margin = 3*bw
    if limits is not None and (len(limits) != 2 or not all(map(math.isfinite, limits)) or not limits[0] < limits[1]):
        raise ValueError('Limits must be finite and increasing')
    low, high = min(pooled)-margin, max(pooled)+margin
    if limits is not None:
        low, high = min(low, limits[0]), max(high, limits[1])
    if not math.isfinite(high-low) or high-low <= 0:
        raise ValueError('Use a finite, nonzero measurement range')
    ticks = MaxNLocator(nbins=9, steps=[1, 2, 2.5, 5, 10]).tick_values(low, high)
    if len({fmt(t) for t in ticks}) != len(ticks) or ticks[0] > low or ticks[-1] < high:
        raise ValueError('Rescale the measurements before plotting')
    z0, z1 = map(float, ticks[[0, -1]])
    n = len(samples)
    if palette not in palettes or n > len(palettes[palette]):
        raise ValueError('Choose a palette with a distinct swatch for each group')
    card = palette
    spec = dict(palette=card, labels=Counter(), numbers=0, numeric_values=[],
                bindings={}, appearance={}, images=[])
    inks = [palettes[card][k] for k in np.rint(np.linspace(len(palettes[card])-1, 0, n)).astype(int)]
    pitch = dict(ridge=15.7, rain=26.5, hist=18.5)[view]
    top = 11.
    bottom = top+n*pitch+1.
    height = bottom+13
    side = view == 'ridge'
    left, right = 26., 105. if side else 148.
    x = lambda t: left+(right-left)*(float(t)-z0)/(z1-z0)
    a = Layer(0, spec, (0, 0, 112 if side else 180, height), 'a' if side else '')
    panels = [a]
    info = dict(view=view, unit=unit, palette=card, range=[z0, z1], bandwidth=bw, limits=limits, groups=[])
    if view == 'hist':
        edges = np.linspace(z0, z1, bins+1)
        counts = [np.histogram(z, bins=edges)[0] for z in samples]
        peak = max(int(v.max()) for v in counts)
        info.update(edges=edges.tolist(), peak_count=peak)
        a.label('freq', left, 3.4, 'Frequency', bold=True, size=7.8)
        a.label('scale', right, 3.4, f'{bins} bins', 'right', size=7.3)
        for k, edge in enumerate(edges[1:-1]):
            if min(abs(x(t)-x(edge)) for t in ticks) > .55:
                a.line(f'edge{k}', [(x(edge), bottom), (x(edge), bottom+.65)], .43)
    else:
        if bw < (z1-z0)/120:
            raise ValueError('Bandwidth too narrow for the displayed range')
        grid = np.linspace(z0, z1, 481)
        curves = [np.exp(-.5*((grid[:, None]-z)/bw)**2).mean(axis=1)/(math.sqrt(2*math.pi)*bw)
                  for z in samples]
        peak = max(float(c.max()) for c in curves)
        info['peak_density'] = peak
        a.label('density', 7, 3.4, 'Density', bold=True, size=7.8)
    if side:
        b = Layer(1, spec, (113, 0, 67, height), 'b')
        panels.append(b)
        b.label('lo', 17, 3.4, '< '+fmt(limits[0]), 'center', True, 7.4)
        b.label('hi', 44, 3.4, '> '+fmt(limits[1]), 'center', True, 7.4)
        b.label('n', 64, 3.4, 'In / n', 'right', True, 7.4)
        for j, center in enumerate((17, 44)):
            b.line(f'base{j}', [(center-10, bottom), (center+10, bottom)], .55)
            for k in range(3):
                u = center-10+10*k
                b.line(f't{j}-{k}', [(u, bottom), (u, bottom+1)])
                b.label(f'v{j}-{k}', u, bottom+3.8, k*50, 'center')
        b.label('tail', 30.5, bottom+9.2, 'Outside limits (%)', 'center', True, 7.7)
        for k, t in enumerate(limits):
            a.label(f'l{k}', x(t), 3.4, fmt(t), 'center', size=7.25)
            a.line(f'lead{k}', [(x(t), 5.7), (x(t), 8.4)], .57)
    else:
        a.label('number', 157, 3.4, 'n', 'center', True, 7.4)
        a.label('median', 171, 3.4, 'Median', 'center', True, 7.4)
    if view == 'rain':
        # Use a single diameter for all groups. The area of an observation has no numeric meaning.
        dot_size = min(swarm(sorted(map(x, z)))[0] for z in samples)
        info['dot_diameter_mm'] = dot_size
    for i, ((g, records), z, color) in enumerate(zip(groups.items(), samples, inks)):
        base = top+(i+1)*pitch-(14.5 if view == 'rain' else 3.75)
        mid = top+(i+.5)*pitch
        key = f'g{i}-'
        q1, med, q3 = np.quantile(z, [.25, .5, .75])
        row = dict(label=g, n=len(z), color=color, quartiles=[float(q1), float(med), float(q3)])
        info['groups'].append(row)
        a.label(key+'name', left-2.7, mid, g, 'right', True, 7.6)
        if not side:
            a.label(key+'n', 157, mid, len(z), 'center', size=7.3)
            a.label(key+'mid', 171, mid, fmt(med), 'center', True, 7.35)
        if view == 'hist':
            row['counts'] = counts[i].tolist()
            for j, v in enumerate(counts[i]):
                if v:
                    u, w = x(edges[j]), x(edges[j+1])-x(edges[j])
                    a.box(key+'bin'+str(j), u, base, w, -11.5*int(v)/peak, color, lw=.45)
                    if bins <= 22 and peak < 100:
                        a.label(key+'freq'+str(j), u+w/2, base-11.5*int(v)/peak-1.85,
                                int(v), 'center', size=7.)
            a.line(key+'base', [(left, base), (right, base)], .54)
            if bins > 22 or peak >= 100:
                a.line(key+'height', [(left, base), (left, base-11.5), (left-1, base-11.5)], .52)
                a.label(key+'max', left-2, base-11.5, peak, 'right', size=7.)
            continue
        y = base-11.4*curves[i]/peak
        a.path(key+'shape', [(left, base)]+[(x(t), v) for t, v in zip(grid, y)]+[(right, base)],
               color, lw=.51)
        if side:
            for j, t in enumerate(limits):
                a.line(key+'cut'+str(j), [(x(t), base-11.6), (x(t), base)], .51)
            for j, (v, freq) in enumerate(sorted(Counter(z).items())):
                a.line(key+'rug'+str(j), [(x(v), base+.15), (x(v), base+min(2.8, .86*freq))], .38)
            tails = [int(sum(z < limits[0])), int(sum(z > limits[1]))]
            row['outside'] = tails
            for j, (center, num) in enumerate(zip((17, 44), tails)):
                b.box(key+'track'+str(j), center-10, mid-1.4, 20, 2.8, '#FFFFFF', lw=.38)
                if num:
                    b.box(key+'tail'+str(j), center-10, mid-1.4, 20*num/len(z), 2.8, color, lw=.45)
                b.label(key+'count'+str(j), center, mid-4.2, f'{100*num/len(z):.1f}', 'center', size=7.15)
            b.label(key+'n', 65.4, mid, f'{len(z)-sum(tails)}/{len(z)}', 'right', True, 7.2)
        else:
            a.line(key+'quartiles', [(x(q1), base+1.68), (x(q3), base+1.68)], 1.2)
            a.line(key+'median', [(x(med), base+.58), (x(med), base+2.78)], .95)
            ordered = sorted(records, key=lambda p: p[1])
            diameter, coords = swarm([x(v) for _, v in ordered], (dot_size,))
            for (j, _), (cx, offset) in zip(ordered, coords):
                a.dot(key+'raw'+str(j), cx, base+8.74+offset, color, diameter, .38)
    axis(a, x, ticks, bottom, unit)
    return height, [p.panel() for p in panels], spec, info


def render(csv_path, name, **kwargs):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,39}', name):
        raise ValueError('Invalid filename stem')
    S.defaults()
    height, panels, spec, info = layout(data(csv_path), **kwargs)
    res = S.assemble_checked(name, 180, height, panels, rules=spec)
    root = Path('figures')/name
    report = layout_guard.check(root.with_suffix('.pdf'), root.with_suffix('.svg'), 180)
    info.update(layout=report, bindings=res['bindings_verified'], source_sha256=S.sha(csv_path),
                script_sha256=S.sha(__file__))
    Path(f'lab-notebook/{name}-review.json').write_text(json.dumps(info, indent=2, ensure_ascii=False), 'utf8')
    if not report['ok'] or report['review']:
        raise ValueError(str(report['errors']+report['review']))
    return info


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('csv_path', type=Path)
    cli.add_argument('--view', choices=('ridge', 'rain', 'hist'), required=True)
    cli.add_argument('--unit', required=True)
    cli.add_argument('--bw', type=float)
    cli.add_argument('--limits', nargs=2, type=float)
    cli.add_argument('--bins', type=int)
    cli.add_argument('--palette', choices=palettes, default='Porcelain')
    cli.add_argument('--name', default='Distribution')
    print(render(**vars(cli.parse_args()))['bindings'], 'verified')
