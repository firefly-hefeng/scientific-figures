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
from palettes import foreground, group_colors, luminance, pool, resolve, tint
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
            if not label.isprintable() or font_width(label, S.LABEL, True) > 22:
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
        w = font_width(text, S.READOUT, False)
        if x(t)-w/2 < prev or w > 12:
            raise ValueError('Rescale units to shorten ticks')
        prev = x(t)+w/2+1
        a.line(f'tick{i}', [(x(t), y), (x(t), y+1.2)], .51)
        a.label(f'text{i}', x(t), y+3.8, text, 'center', size=S.READOUT)
    a.label('unit', (x(ticks[0])+x(ticks[-1]))/2, y+9.2, unit, 'center', True, S.LABEL)


def tail_scale(b, limits, top, bottom):
    """Distances from a shared origin are positive percentages on either side."""
    center, radius = 26.5, 17.5
    b.label('lo', center-radius/2, 3.4, '< '+fmt(limits[0]), 'center', True, S.LABEL)
    b.label('hi', center+radius/2, 3.4, '> '+fmt(limits[1]), 'center', True, S.LABEL)
    b.label('n', 65, 3.4, 'Within / n', 'right', True, S.LABEL)
    b.line('zero', [(center, top), (center, bottom)], .5, tint(b.spec, '#000000', 40))
    b.line('axis', [(center-radius, bottom), (center+radius, bottom)], .55)
    for k in range(-2, 3):
        u = center + radius*k/2
        b.line(f'tick{k}', [(u, bottom), (u, bottom+1.2)], .5)
        b.label(f'v{k}', u, bottom+3.8, abs(k)*50, 'center', size=S.READOUT)
    b.label('tail', center, bottom+9.2, 'Observed outside limits (%)', 'center', True, S.LABEL)
    return center, radius


def tail_bars(b, key, mid, scale, row):
    center, radius = scale
    n, tails = row['n'], row['outside']
    for j, num in enumerate(tails):
        if not num:
            continue
        sign = 1 if j else -1
        width = sign*radius*num/n
        b.box(key+'tail'+str(j), center, mid-1.45, width, 2.9, row['color'],
              edge=tint(b.spec, '#000000', 60), lw=.42)
        b.label(key+'count'+str(j), center+width+sign*1.05, mid, f'{100*num/n:.1f}',
                'left' if j else 'right', size=S.READOUT)
    if not sum(tails):
        b.dot(key+'none', center, mid, '#FFFFFF', 1.5, .62)
    b.label(key+'n', 65, mid, f'{n-sum(tails)}/{n}', 'right', size=S.LABEL)


def density(a, key, points, base, color):
    """Keep the smooth estimate visually separate from the raw data below it."""
    left, right = points[0][0], points[-1][0]
    a.path(key+'shape', [(left, base), *points, (right, base)], color, edge='none')
    a.line(key+'base', [(left, base), (right, base)], .4, tint(a.spec, '#000000', 25))
    # Keep the baseline light where the estimate falls below a hairline.
    active = [i for i, (_, y) in enumerate(points) if base-y > .06]
    if active:
        lo, hi = max(0, active[0]-1), min(len(points)-1, active[-1]+1)
        a.line(key+'profile', points[lo:hi+1], .56, tint(a.spec, '#000000', 80))


def histogram(a, key, x, base, edges, row, info):
    main = info['edition'] == 'main'
    peak, counts = info['peak_count'], row['counts']
    show_values = not main and len(counts) <= 22 and peak < 100
    left, right = x(edges[0]), x(edges[-1])
    for j, v in enumerate(counts):
        if not v:
            continue
        u, w = x(edges[j]), x(edges[j+1])-x(edges[j])
        h = 11.5*v/peak
        if main:
            a.box(key+'bin'+str(j), u, base, w, -h, row['color'], edge='none')
            a.line(key+f'top{j}', [(u, base-h), (u+w, base-h)], .46, tint(a.spec, '#000000', 60))
        else:
            a.box(key+'bin'+str(j), u, base, w, -h, row['color'], lw=.45)
            if show_values:
                a.label(key+'freq'+str(j), u+w/2, base-h-1.85, v, 'center', size=S.READOUT)
        if j and counts[j-1]:
            # Preserve the shared boundary on both very pale and very dark fills.
            y = base-11.5*min(v, counts[j-1])/peak
            split = foreground(row['color'])
            if main and split == '#000000':
                split = tint(a.spec, split, 60)
            a.line(key+f'split{j}', [(u, base), (u, y)], .53, split)
    if main:
        a.line(key+'base', [(left, base), (right, base)], .5, tint(a.spec, '#000000', 60))
        a.line(key+'height', [(left, base-11.5), (left, base)], .5)
        for j, v in enumerate(info['count_ticks']):
            y = base-11.5*v/peak
            a.line(key+f'tick{j}', [(left-1, y), (left, y)], .5)
            a.label(key+f'count{j}', left-1.7, y, v, 'right', size=S.READOUT)
    else:
        a.line(key+'base', [(left, base), (right, base)], .54)
        if not show_values:
            a.line(key+'height', [(left, base), (left, base-11.5), (left-1, base-11.5)], .52)
            a.label(key+'max', left-2, base-11.5, peak, 'right', size=S.READOUT)


def layout(groups, unit, view, bw=None, limits=None, bins=None, palette=None,
           edition='detail', strict_colors=False, color_map=None, highlight=None, ordered=False):
    if edition not in ('detail', 'main'):
        raise ValueError('Use main or detail')
    main = edition == 'main'
    if view not in ('ridge', 'rain', 'hist'):
        raise ValueError('Use ridge, rain or hist')
    if not unit.strip() or not unit.isprintable() or font_width(unit, S.LABEL, True) > 76:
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
    if ordered and (highlight is not None or n < 2):
        raise ValueError('Use --ordered for two or more ordered groups without a highlight')
    mapping = group_colors(list(groups), palette, color_map, highlight)
    if mapping:
        card = mapping['palette']
        inks = [mapping['colors'][name] for name in groups]
    elif not ordered and palette is not None and len(pool(palette)) == 1:
        # Direct row labels already distinguish groups when colour has no separate meaning.
        card, single = resolve(palette, 1)
        inks = single*n
    else:
        card, inks = resolve(palette, n, role='ordered' if ordered else 'category', labels=list(groups))
    spec = dict(palette=card, strict_colors=strict_colors, labels=Counter(), numbers=0, numeric_values=[],
                bindings={}, appearance={}, images=[])
    if ordered:
        if any(luminance(x) <= luminance(y) for x,y in zip(inks, inks[1:])):
            raise ValueError('Ordered group colours must run from light to dark in data order')
        if not mapping:
            mapping = dict(palette=card, colors=dict(zip(groups, inks)))
        mapping['ordered'] = list(groups)
    if mapping:
        spec['color_key'] = mapping
    pitch = (dict(ridge=10.1, rain=21., hist=16.5) if main else
             dict(ridge=15.7, rain=26.5, hist=18.5))[view]
    top = 8. if main else 11.
    bottom = top+n*pitch+1.
    height = bottom+13
    side = view == 'ridge'
    left, right = 26., 105. if side else 148.
    if main:
        left = max(21., 10+max(font_width(g, S.LABEL, True) for g in groups))
        right = 105. if side else 164.
    x = lambda t: left+(right-left)*(float(t)-z0)/(z1-z0)
    a = Layer(0, spec, (0, 0, 112 if side else 180, height), 'a' if side else '')
    panels = [a]
    info = dict(view=view, unit=unit, palette=card, edition=edition, strict_colors=strict_colors,
                range=[z0, z1], bandwidth=bw, limits=limits, groups=[])
    if mapping:
        info['color_key'] = mapping
    if view == 'hist':
        edges = np.linspace(z0, z1, bins+1)
        counts = [np.histogram(z, bins=edges)[0] for z in samples]
        peak = max(int(v.max()) for v in counts)
        info.update(edges=edges.tolist(), peak_count=peak)
        a.label('freq', left, 3.4, 'Count per bin' if main else 'Frequency', bold=True, size=S.HEADING)
        a.label('scale', right, 3.4, f'{bins} bins', 'right', size=S.READOUT)
        if main:
            scale = MaxNLocator(nbins=3, integer=True, steps=[1, 2, 2.5, 5, 10])
            info['count_ticks'] = [int(v) for v in scale.tick_values(0, peak) if 0 <= v <= peak]
            stride = next((s for s in range(1, 6) if bins % s == 0 and bins/s <= 10), None)
            # Label regular bin boundaries only when they have exact, short tick labels.
            if stride and all(abs(t - float(f'{t:.5g}')) <= (z1-z0)*1e-12 for t in edges[::stride]):
                ticks = edges[::stride]
        else:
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
        if main and not side:
            a.line('key-range', [(left, 3.4), (left+9, 3.4)], 1.65)
            a.dot('key-mid', left+4.5, 3.4, '#FFFFFF', 1.7, .77)
            a.label('key-label', left+11, 3.4, 'Median and IQR', size=S.LABEL)
        else:
            a.label('density', 7, 3.4, 'Kernel density' if main else 'Density', bold=True, size=S.HEADING)
    if main and side:
        b = Layer(1, spec, (113, 0, 67, height), 'b')
        panels.append(b)
        if fmt(limits[0]) == fmt(limits[1]):
            raise ValueError('Limits must be distinct at five significant digits')
        scale = tail_scale(b, limits, top, bottom)
        # Panel b always states both limits. Repeat them over a only if they fit.
        w0, w1 = (font_width(fmt(t), S.LABEL, False)/2 for t in limits)
        if (x(limits[0])-w0 > 8+font_width('Kernel density', S.HEADING, True)
                and x(limits[1])-w1 > x(limits[0])+w0+1 and x(limits[1])+w1 < 112):
            for k, t in enumerate(limits):
                a.label(f'l{k}', x(t), 3.4, fmt(t), 'center', size=S.LABEL)
    elif side:
        b = Layer(1, spec, (113, 0, 67, height), 'b')
        panels.append(b)
        b.label('lo', 17, 3.4, '< '+fmt(limits[0]), 'center', True, S.LABEL)
        b.label('hi', 44, 3.4, '> '+fmt(limits[1]), 'center', True, S.LABEL)
        b.label('n', 64, 3.4, 'In / n', 'right', True, S.LABEL)
        for j, center in enumerate((17, 44)):
            b.line(f'base{j}', [(center-10, bottom), (center+10, bottom)], .55)
            for k in range(3):
                u = center-10+10*k
                b.line(f't{j}-{k}', [(u, bottom), (u, bottom+1)])
                b.label(f'v{j}-{k}', u, bottom+3.8, k*50, 'center')
        b.label('tail', 30.5, bottom+9.2, 'Outside limits (%)', 'center', True, S.LABEL)
        for k, t in enumerate(limits):
            a.label(f'l{k}', x(t), 3.4, fmt(t), 'center', size=S.READOUT)
            a.line(f'lead{k}', [(x(t), 5.7), (x(t), 8.4)], .57)
    elif main:
        a.label('number', 174, 3.4, 'n', 'center', True, S.LABEL)
    else:
        a.label('number', 157, 3.4, 'n', 'center', True, S.LABEL)
        a.label('median', 171, 3.4, 'Median', 'center', True, S.LABEL)
    if view == 'rain':
        # Use a single diameter for all groups. The area of an observation has no numeric meaning.
        dot_size = min(swarm(sorted(map(x, z)))[0] for z in samples)
        info['dot_diameter_mm'] = dot_size
    for i, ((g, records), z, color) in enumerate(zip(groups.items(), samples, inks)):
        base = top+(i+1)*pitch-(14.5 if view == 'rain' else 3.75)
        mid = top+(i+.5)*pitch
        if main:
            base = top+(i+1)*pitch-{'ridge': 1.85, 'rain': 13.5, 'hist': 2.6}[view]
            mid = base + {'ridge': -1.9, 'rain': 1.6, 'hist': -5.75}[view]
        key = f'g{i}-'
        q1, med, q3 = np.quantile(z, [.25, .5, .75])
        row = dict(label=g, n=len(z), color=color, quartiles=[float(q1), float(med), float(q3)])
        info['groups'].append(row)
        inset = 8.5 if main and view == 'hist' else 2.7
        a.label(key+'name', left-inset, mid, g, 'right', highlight is None or highlight == g, S.LABEL)
        if main and not side:
            a.label(key+'n', 174, mid, len(z), 'center', size=S.LABEL)
        elif not side:
            a.label(key+'n', 157, mid, len(z), 'center', size=S.READOUT)
            a.label(key+'mid', 171, mid, fmt(med), 'center', True, S.READOUT)
        if view == 'hist':
            row['counts'] = counts[i].tolist()
            histogram(a, key, x, base, edges, row, info)
            continue
        rise = (8. if side else 7.3) if main else 11.4
        y = base-rise*curves[i]/peak
        points = [(x(t), v) for t, v in zip(grid, y)]
        if main:
            density(a, key, points, base, color if side else tint(spec, color, 60))
        else:
            a.path(key+'shape', [(left, base)]+points+[(right, base)], color, lw=.51)
        if side:
            tails = [int(sum(z < limits[0])), int(sum(z > limits[1]))]
            row['outside'] = tails
            if main:
                # Tails are strictly empirical. A smoothed peak can cross a cut even for 0/n.
                for j, (v, freq) in enumerate(sorted(Counter(z).items())):
                    a.line(key+'rug'+str(j), [(x(v), base+.12), (x(v), base+min(1.65, .97*freq))],
                           .43, tint(spec, '#000000', 80))
                tail_bars(b, key, mid, scale, row)
                continue
            for j, t in enumerate(limits):
                cut = [(x(t), base-11.6), (x(t), base)]
                a.line(key+'under-cut'+str(j), cut, 1.1, '#FFFFFF')
                a.line(key+'cut'+str(j), cut, .51)
            for j, (v, freq) in enumerate(sorted(Counter(z).items())):
                a.line(key+'rug'+str(j), [(x(v), base+.15), (x(v), base+min(2.8, .86*freq))], .38)
            for j, (center, num) in enumerate(zip((17, 44), tails)):
                b.box(key+'track'+str(j), center-10, mid-1.4, 20, 2.8, '#FFFFFF', lw=.38)
                if num:
                    b.box(key+'tail'+str(j), center-10, mid-1.4, 20*num/len(z), 2.8, color, lw=.45)
                b.label(key+'count'+str(j), center, mid-4.2, f'{100*num/len(z):.1f}', 'center', size=S.READOUT)
            b.label(key+'n', 65.4, mid, f'{len(z)-sum(tails)}/{len(z)}', 'right', True, S.READOUT)
        else:
            if main:
                a.line(key+'quartiles', [(x(q1), mid), (x(q3), mid)], 1.65)
                a.dot(key+'median', x(med), mid, '#FFFFFF', 1.7, .77)
            else:
                a.line(key+'quartiles', [(x(q1), base+1.68), (x(q3), base+1.68)], 1.2)
                a.line(key+'median', [(x(med), base+.58), (x(med), base+2.78)], .95)
            ordered = sorted(records, key=lambda p: p[1])
            diameter, coords = swarm([x(v) for _, v in ordered], (dot_size,))
            for (j, _), (cx, offset) in zip(ordered, coords):
                a.dot(key+'raw'+str(j), cx, base+(7.85 if main else 8.74)+offset, color, diameter, .38)
    if main and side:
        for j, t in enumerate(limits):
            cut = [(x(t), top-1.7), (x(t), bottom)]
            a.line(f'under-cut{j}', cut, 1.1, '#FFFFFF')
            a.line(f'cut{j}', cut, .5, tint(spec, '#000000', 40))
    axis(a, x, ticks, bottom, unit)
    return height, [p.panel() for p in panels], spec, info


def render(csv_path, name, *, edition='main', **kwargs):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,39}', name):
        raise ValueError('Invalid filename stem')
    S.defaults()
    height, panels, spec, info = layout(data(csv_path), edition=edition, **kwargs)
    # Preserve every KDE vertex for the editable path and its coordinate checks.
    with S.mpl.rc_context({'path.simplify': False}):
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
    cli.add_argument('--palette', help='Card name, a shared HEX or comma-separated original HEX values')
    cli.add_argument('--color-map', type=Path, help='Project JSON mapping exact group names to original inks')
    cli.add_argument('--highlight', help='Emphasize one group. For explicit inks, specify background,accent')
    cli.add_argument('--ordered', action='store_true', help='Use light to dark in first-occurrence order')
    cli.add_argument('--edition', choices=('main', 'detail'), default=argparse.SUPPRESS,
                     help='Use main (default) for distribution shape or detail for annotations')
    cli.add_argument('--strict-colors', action='store_true')
    cli.add_argument('--name', default='Distribution')
    try:
        print(render(**vars(cli.parse_args()))['bindings'], 'verified')
    except (ValueError, OSError, csv.Error) as exc:
        cli.error(str(exc))
