"""Linked views of a signed measurement matrix on a common scale.

UTF-8 CSV: one short identifier column and 2–6 numeric columns.
Use a blank for a missing observation. See references/profile-matrix.md.
"""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path, PureWindowsPath
import re

import numpy as np
from scipy.cluster.hierarchy import linkage, leaves_list
from scipy.spatial.distance import pdist

import layout_guard
from paired_plate import Marks, BLACK, WHITE
from palettes import palettes
import studio as S
from waterfall import plain, font_width


INK = tuple(reversed(palettes['Porcelain']))
WIDTH = 180
PITCH = 5.8


class Canvas(Marks):
    """Keep panel geometry local, with no dependence on the example's panel grid."""

    def __init__(self, i, spec, rect, letter=''):
        super().__init__(i, spec)
        self.rect = rect
        self.letter = letter

    def xy(self, point):
        x, y, w, h = self.rect
        if not 0 <= point[0] <= w or not 0 <= point[1] <= h:
            raise ValueError(f'Mark outside panel {self.letter}')
        return [float((x+point[0])*S.mm), float((y+point[1])*S.mm)]

    def panel(self):
        return self.letter, *self.rect, self.paint(True), self.paint(False)

    def cross(self, key, x, y):
        for sign in (-1, 1):
            self.line(f'{key}-{sign}', [(x-1, y-sign), (x+1, y+sign)], .58)


@dataclass
class Matrix:
    field: str
    labels: list
    sites: list
    values: list
    decimals: int
    step: Decimal

    def fmt(self, v):
        return f'{v:.{self.decimals}f}'.replace('-', '−')


def validate_label(s, width, size=7.7):
    if font_width(plain(s), size, True) > width:
        raise ValueError(f'Shorten {s!r} to fit {width:g} mm')
    return s


def read_matrix(path, unit='Value', step=None):
    S.defaults()
    with Path(path).open(encoding='utf-8-sig', newline='') as src:
        records = list(csv.reader(src, strict=True))
    if not 4 <= len(records) <= 31 or not 3 <= len(records[0]) <= 7:
        raise ValueError('Use one header, 3–30 rows and 2–6 numeric columns')
    header = records[0]
    if len(set(header)) != len(header):
        raise ValueError('Column names must be unique')
    validate_label(unit, 32, 8.1)
    validate_label(header[0], 18)
    sites = [validate_label(s, 80 / (len(header)-1)-1) for s in header[1:]]
    values, labels, measured = [], [], []
    for row in records[1:]:
        if len(row) != len(header) or row[0] in labels:
            raise ValueError('One record per identifier and exactly one cell per column')
        labels.append(validate_label(row[0], 18))
        current = []
        for token in row[1:]:
            if token == '':
                current.append(None)
                continue
            if not re.fullmatch(r'[+-]?(?:[0-9]{1,4}(?:\.[0-9]{1,3})?|\.[0-9]{1,3})', token):
                raise ValueError('Use decimals (at most 4 integral and 3 fractional digits) or a blank')
            value = Decimal(token)
            if unit.lower() == 'pearson r' and abs(value) > 1:
                raise ValueError('Pearson r must lie in [−1, 1]')
            measured.append(value)
            current.append(value or Decimal(0))
        if all(v is None for v in current):
            raise ValueError('Empty row')
        values.append(current)
    if any(all(v is None for v in col) for col in zip(*values)):
        raise ValueError('Empty column')
    digits = max(-v.as_tuple().exponent for v in measured)
    largest = max(map(abs, measured))
    if step is not None:
        if not re.fullmatch(r'(?:[0-9]{1,4}(?:\.[0-9]{1,3})?|\.[0-9]{1,3})', str(step)):
            raise ValueError('Supply a positive decimal step')
        step = Decimal(str(step))
        if step <= 0 or largest > 3*step:
            raise ValueError('Every signed value must be within ±3 steps')
    else:
        steps = [Decimal(k).scaleb(power) for power in range(-3, 4) for k in (1, 2, 3, 4, 5, 6, 8)]
        step = next(k for k in steps if largest <= 3*k) if largest else Decimal(1)
    return Matrix(header[0], labels, sites, values, digits, step)


def level(value, step):
    """Zero is unfilled. Thresholds belong to the smaller magnitude bin."""
    if not value:
        return WHITE
    band = int(abs(value) > step) + int(abs(value) > 2*step)
    return INK[3+band if value > 0 else 2-band]


def order_tree(a):
    # Explicit distances ensure that a square data matrix is not read as a distance matrix.
    merges = linkage(pdist(a, metric='euclidean'), method='average', optimal_ordering=True)
    return leaves_list(merges).tolist(), merges.tolist()


def plan(matrix, view):
    if view not in ('heat', 'bars', 'cluster'):
        raise ValueError('Unknown view')
    rows = list(range(len(matrix.values)))
    cols = list(range(len(matrix.sites)))
    row_merges, col_merges = [], []
    complete = [i for i in rows if None not in matrix.values[i]]
    if view == 'cluster':
        if len(complete) < 3:
            raise ValueError('At least three complete rows are required to cluster both axes')
        a = np.array([matrix.values[i] for i in complete], dtype=float)
        permutation, row_merges = order_tree(a)
        cols, col_merges = order_tree(a.T)
        rows = [complete[k] for k in permutation] + [i for i in rows if i not in complete]
    stats = []
    for i in rows:
        vals = [v for v in matrix.values[i] if v is not None]
        stats.append(dict(id=matrix.labels[i], observed=len(vals), positive=sum(v>0 for v in vals),
                          low=min(vals), high=max(vals), span=max(vals)-min(vals),
                          minimum_in=[matrix.sites[j] for j in cols if matrix.values[i][j] == min(vals)]))
    return dict(view=view, rows=rows, cols=cols, complete=complete, row_merges=row_merges,
                col_merges=col_merges, stats=stats, step=matrix.step)


def tree(p, key, links, order, tips, axis, depth, rows=True):
    """Average linkage lengths in input units. All displayed branches share one scale."""
    loc = {i: (0, v) for i, v in zip(order, tips)}
    for j, (left, right, height, _) in enumerate(links):
        a, b = loc[int(left)], loc[int(right)]
        loc[j+len(order)] = (height, (a[1]+b[1])/2)
        points = [a, (height,a[1]), (height,b[1]), b]
        coords = [(axis-h*depth, y) for h, y in points]
        p.line(f'{key}-{j}', coords if rows else [(y, x) for x, y in coords], .56)


def scale(p, matrix, unit, x, y, cell=9):
    p.label('unit', x-2, y+1.5, unit, 'right', True, 7.7)
    for i, c in enumerate(INK):
        p.box(f'bin{i}', x+i*cell, y, cell, 3.1, c, lw=.38)
    for j in range(-3, 4):
        s = f'{j*matrix.step:f}'.replace('-', '−')
        if font_width(s, 7, False) > cell-.4:
            raise ValueError('Rescale numeric units for readable bin edges')
        p.label(f'boundary{j}', x+(j+3)*cell, y+5.8, s, 'center', size=7)


def key(p, x, y, zero_dot=False):
    if zero_dot:
        p.dot('zero-sign', x, y, WHITE, 1.8, .55)
    else:
        p.box('zero-sign', x-1.5, y-1.5, 3, 3, WHITE, lw=.45)
    p.label('zero-text', x+3, y, 'Zero')
    p.cross('missing', x+15, y)
    p.label('missing-text', x+17, y, 'Missing')


def tiles(p, matrix, spec, x, dy, cell, names, mark_min):
    for j, c in enumerate(spec['cols']):
        p.label(f'site{c}', x+(j+.5)*cell, dy[0]-5.6, matrix.sites[c], 'center', True, 7.7)
    p.label('item', names, dy[0]-5.6, matrix.field, 'right', True, 7.7)
    for i, (r, y) in enumerate(zip(spec['rows'], dy)):
        p.label(f'row{r}', names, y, matrix.labels[r], 'right', size=7.6)
        for j, c in enumerate(spec['cols']):
            value = matrix.values[r][c]
            name, cx = f'r{r}-c{c}', x+(j+.5)*cell
            inside = mark_min and value == spec['stats'][i]['low']
            p.box('tile-'+name, cx-cell/2+.19, y-PITCH/2+.18, cell-.38, PITCH-.36,
                  level(value, matrix.step), BLACK if inside or not value else WHITE,
                  .88 if inside else .38)
            if value is None:
                p.cross('missing-'+name, cx, y)
            else:
                s = matrix.fmt(value)
                if font_width(s,7.15,inside) > cell-1:
                    raise ValueError('Rescale or shorten measurements for this cell size')
                p.label('value-'+name, cx, y, s, 'center', inside, 7.15)


def heat(matrix, spec, unit, rules):
    ys = [9.5+i*PITCH for i in spec['rows']]
    h = ys[-1]+19
    p = Canvas(0, rules, (0, 0, WIDTH, h))
    n = len(matrix.sites)
    tiles(p, matrix, spec, 24, ys, 116/n, 21, True)
    p.label('summary', 159.5, ys[0]-5.6, 'Positive / observed', 'center', True, 7.6)
    for r, y, info in zip(spec['rows'], ys, spec['stats']):
        pos, total = info['positive'], info['observed']
        p.box(f'all-{r}', 144, y-1.25, 20, 2.5, WHITE)
        if pos:
            p.box(f'pos-{r}', 144, y-1.25, 20*pos/total, 2.5, INK[5])
        p.label(f'read-{r}', 178, y, f'{pos} / {total}', 'right', size=7.3)
    scale(p, matrix, unit, 36, ys[-1]+8, 11)
    key(p, 112, ys[-1]+9.55)
    p.box('lowest', 146, ys[-1]+8, 5, 3.1, WHITE, lw=.88)
    p.label('min', 153, ys[-1]+9.55, 'Row minimum')
    return h, [p.panel()]


def bars(matrix, spec, unit, rules):
    ys = [17+i*PITCH for i in spec['rows']]
    h = ys[-1]+11
    p = Canvas(0, rules, (0, 0, WIDTH, h))
    cell = 154/len(spec['cols'])
    side = cell/2-3.6
    limit = matrix.step*3
    p.label('unit', 1.5, 3.6, unit, bold=True, size=8)
    key(p, 145, 3.6, True)
    p.label('item', 20, 10, matrix.field, 'right', True, 7.7)
    for i, caption in enumerate(matrix.labels):
        p.label(f'row{i}', 20, ys[i], caption, 'right', size=7.5)
    for j, label in enumerate(matrix.sites):
        cx, bottom = 23+cell*(j+.5), ys[-1]+3.6
        p.label(f'site{j}', cx, 10, label, 'center', True, 7.7)
        p.line(f'axis{j}', [(cx-side, bottom), (cx+side, bottom)], .56)
        start = 13.6
        for i, row in enumerate(matrix.values):
            if row[j] is None:
                p.line(f'base{j}-gap{i}', [(cx, start), (cx, ys[i]-1.62)], .57)
                start = ys[i]+1.62
        p.line(f'base{j}', [(cx, start), (cx, bottom)], .57)
        for k in range(-3, 4):
            x = cx+k*side/3
            p.line(f'tick{j}-{k}', [(x,bottom),(x,bottom+1)], .53)
            if k in (-3, 0, 3):
                s = '0' if k == 0 else f'{matrix.step*k:f}'.replace('-', '−')
                if font_width(s, 7.1, False) > 6.7:
                    raise ValueError('Rescale the numeric limits for the bar axes')
                p.label(f'edge{j}-{k}', x, bottom+4, s, 'center', size=7.1)
        for i, row in enumerate(matrix.values):
            y, value = ys[i], row[j]
            obj = f'r{i}-c{j}'
            if value is None:
                p.cross('missing-'+obj, cx, y)
            elif value == 0:
                p.dot('zero-'+obj, cx, y, WHITE, 1.8, .55)
            else:
                span = side*float(value/limit)
                p.box('bar-'+obj, cx, y-1.85, span, 3.7, INK[0 if span<0 else 5], lw=.42)
                # Overlay no bar text. Put the reading to the free side of the common zero.
                sign = 1 if span > 0 else -1
                text = ('+' if span > 0 else '') + matrix.fmt(value)
                if font_width(text, 7, False) > cell/2-2:
                    raise ValueError('Rescale the measurements for the bar labels')
                p.label('value-'+obj, cx-sign*1.32, y, text,
                        'right' if sign>0 else 'left', size=7)
    return h, [p.panel()]


def clustered(matrix, spec, unit, rules):
    count = len(spec['complete'])
    ys = [34+i*PITCH+(2.4 if i>=count else 0) for i in range(len(spec['rows']))]
    h = ys[-1]+17
    a = Canvas(0, rules, (0, 0, 126, h), 'a')
    b = Canvas(1, rules, (128, 0, 52, h), 'b')
    cell, x = 80/len(spec['cols']), 23
    tips = [x+(j+.5)*cell for j in range(len(spec['cols']))]
    high = max(spec['row_merges'][-1][2], spec['col_merges'][-1][2])
    depth = 20/high if high else 1
    tree(a, 'treeR', spec['row_merges'], [spec['complete'].index(i) for i in spec['rows'][:count]],
         ys[:count], x-1, depth)
    tree(a, 'treeC', spec['col_merges'], spec['cols'], tips, 25, depth, False)
    # Use a short round distance, then map the displayed value to an exact length.
    distance = float(f'{11/depth:.1g}')
    a.line('distance', [(2,18),(2,16.6),(2+distance*depth,16.6),(2+distance*depth,18)], .63)
    a.label('branch-length', 2+distance*depth/2, 13.6, f'{distance:g}', 'center')
    tiles(a, matrix, spec, x, ys, cell, 125, False)
    if len(ys) > count:
        a.label('incomplete', 18.3, (ys[count]+ys[-1])/2, 'Partial', 'right', True)
        y1, y2 = ys[count]-2, ys[-1]+2
        a.line('partial-rows', [(22,y1),(20.4,y1),(20.4,y2),(22,y2)], .55)
    scale(a, matrix, unit, 36, ys[-1]+7, 10.4)
    # Signed envelopes share the same units, class boundaries and row centers.
    b.label('min', 6.4, 28.4, 'Min.', 'center', True, 7.7)
    b.label('range', 26.4, 28.4, 'Observed range', 'center', True, 7.7)
    b.label('max', 47, 28.4, 'Max.', 'center', True, 7.7)
    key(b, 13.7, 11.8)
    xpos = lambda v: 26.4+14.1*float(v/(3*matrix.step))
    for row, y, stat in zip(spec['rows'], ys, spec['stats']):
        lo, hi = stat['low'], stat['high']
        if any(font_width(matrix.fmt(v), 7.2, False) > 9.3 for v in (lo,hi)):
            raise ValueError('Rescale the measurements for readable range limits')
        b.label(f'min{row}', 10.8, y, matrix.fmt(lo), 'right', size=7.2)
        b.label(f'max{row}', 42, y, matrix.fmt(hi), 'left', size=7.2)
        if stat['observed'] < 2:
            b.cross(f'unavailable{row}', 26.4, y)
        elif lo == hi:
            b.line(f'flat{row}', [(xpos(lo),y-1.5),(xpos(lo),y+1.5)], .83)
        else:
            for i in range(-3,3):
                x0 = max(lo, matrix.step*i)
                x1 = min(hi, matrix.step*(i+1))
                if x0 < x1:
                    b.box(f'span{row}-{i}', xpos(x0), y-1.64, xpos(x1)-xpos(x0), 3.28,
                          INK[i+3], lw=.38)
        if stat['observed'] >= 2:
            b.line(f'reference{row}', [(26.4,y-PITCH/2),(26.4,y+PITCH/2)], .52)
    z = ys[-1]+4.6
    b.line('baseline', [(12.3,z),(40.5,z)], .56)
    for j in range(-3,4):
        v = xpos(matrix.step*j)
        b.line(f'tick{j}', [(v,z),(v,z+1)], .53)
        if not j or abs(j) == 3:
            text = f'{matrix.step*j:f}'.replace('-', '−') if j else '0'
            b.label(f'edge{j}', v, z+4, text, 'center')
    return h, [a.panel(), b.panel()]


def render(source, name, view='heat', unit='Value', step=None):
    if not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_-]{0,39}', name) or PureWindowsPath(name).is_reserved():
        raise ValueError('Use a short filename stem')
    matrix = read_matrix(source, unit, step)
    spec = plan(matrix, view)
    if view == 'cluster' and (not spec['row_merges'][-1][2] or not spec['col_merges'][-1][2]):
        raise ValueError('All profiles on one axis coincide. Use heat or bars instead.')
    rules = dict(palette='Porcelain', labels=Counter('ab' if view=='cluster' else ''),
                 numbers=0, numeric_values=[], bindings={}, appearance={}, images=[])
    h, panels = {'heat':heat, 'bars':bars, 'cluster':clustered}[view](matrix, spec, unit, rules)
    book = Path('lab-notebook')
    book.mkdir(exist_ok=True)
    record = dict(**spec, source_sha256=S.sha(source), script_sha256=S.sha(__file__),
                  labels=matrix.labels, sites=matrix.sites, unit=unit, values=matrix.values)
    (book/f'{name}-matrix.json').write_text(json.dumps(record, indent=2, default=str), 'utf8')
    report = S.assemble_checked(name, WIDTH, h, panels, rules=rules)
    root = Path('figures')/name
    layout = layout_guard.check(root.with_suffix('.pdf'), root.with_suffix('.svg'), WIDTH)
    (book/f'{name}-layout.json').write_text(json.dumps(layout, indent=2, ensure_ascii=False), 'utf8')
    if not layout['ok'] or layout['review']:
        raise ValueError(f"Inspect layout before delivery: {layout['errors'] + layout['review']}")
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('csv', type=Path)
    cli.add_argument('--view', choices=['heat', 'bars', 'cluster'], default='heat')
    cli.add_argument('--unit', default='Value')
    cli.add_argument('--step', help='Positive bin width, also sets symmetric range to ±3 steps')
    cli.add_argument('--name', default='Profile')
    args = cli.parse_args()
    try:
        result = render(args.csv, args.name, args.view, args.unit, args.step)
    except (OSError, ValueError, csv.Error) as exc:
        cli.error(str(exc))
    print(args.name, 'bindings', result['bindings_verified'], 'appearance', result['appearance_verified'])
