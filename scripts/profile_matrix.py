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
from palettes import foreground, signed_scale, signed_selection, tint
import studio as S
from waterfall import plain, font_width, paper_edge


WIDTH = 180
PITCH = 5.8


class Canvas(Marks):
    """Keep panel geometry local, with no dependence on the example's panel grid."""

    def __init__(self, i, spec, rect, letter=''):
        super().__init__(i, spec)
        self.rect = rect
        self.letter = letter
        self.inks = spec['inks']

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

    def cell_label(self, key, x, y, text, bold, reverse):
        self.label(key, x, y, text, 'center', bold, S.READOUT)
        if reverse:
            # Retain the original text anchor and inventory from Marks.label.
            self.spec['appearance'][self.uid+'1_'+key]['fill'] = WHITE
            draw = self.notes.pop()
            self.notes.append(lambda ax: draw(ax).set_color(WHITE))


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


def validate_label(s, width, size=S.LABEL):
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
    validate_label(unit, 32, S.HEADING)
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


def level(value, step, inks=None):
    """Zero is unfilled. Thresholds belong to the smaller magnitude bin."""
    if not value:
        return WHITE
    if inks is None:
        _, inks, _ = signed_scale(None)
    band = int(abs(value) > step) + int(abs(value) > 2*step)
    return inks[3+band if value > 0 else 2-band]


def order_tree(a):
    # Explicit distances ensure that a square data matrix is not read as a distance matrix.
    merges = linkage(pdist(a, metric='euclidean'), method='average', optimal_ordering=True)
    return leaves_list(merges).tolist(), merges.tolist()


def plan(matrix, view):
    if view not in ('heat', 'bars', 'cluster', 'atlas'):
        raise ValueError('Unknown view')
    rows = list(range(len(matrix.values)))
    cols = list(range(len(matrix.sites)))
    row_merges, col_merges = [], []
    complete = [i for i in rows if None not in matrix.values[i]]
    if view in ('cluster', 'atlas'):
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
    if unit is not None:
        p.label('unit', x-2, y+1.5, unit, 'right', True, S.LABEL)
    for i, c in enumerate(p.inks):
        p.box(f'bin{i}', x+i*cell, y, cell, 3.1, c, BLACK, lw=.38)
    for j in range(-3, 4):
        s = f'{j*matrix.step:f}'.replace('-', '−')
        if font_width(s, S.READOUT, False) > cell-.4:
            raise ValueError('Rescale numeric units for readable bin edges')
        p.label(f'boundary{j}', x+(j+3)*cell, y+5.8, s, 'center', size=S.READOUT)


def key(p, x, y, zero_dot=False):
    if zero_dot:
        p.dot('zero-sign', x, y, WHITE, 1.8, .55)
    else:
        p.box('zero-sign', x-1.5, y-1.5, 3, 3, WHITE, lw=.45)
    p.label('zero-text', x+3, y, 'Zero')
    p.cross('missing', x+15, y)
    p.label('missing-text', x+17, y, 'Missing')


def tiles(p, matrix, spec, x, dy, cell, names, mark_min, main=False, pitch=PITCH):
    align = 'right' if spec['view'] == 'heat' or p.spec.get('legacy_cluster') else 'left'
    for j, c in enumerate(spec['cols']):
        p.label(f'site{c}', x+(j+.5)*cell, dy[0]-5.6, matrix.sites[c], 'center', True, S.LABEL)
    p.label('item', names, dy[0]-5.6, matrix.field, align, True, S.LABEL)
    for i, (r, y) in enumerate(zip(spec['rows'], dy)):
        p.label(f'row{r}', names, y, matrix.labels[r], align, bold=(matrix.labels[r] == spec.get('focus')), size=S.LABEL)
        if matrix.labels[r] == spec.get('focus'):
            cx = names + font_width(matrix.labels[r], S.LABEL, True) + 2.2
            p.path('selected', [(cx-1,y),(cx,y-1),(cx+1,y),(cx,y+1)], WHITE, BLACK, .81)
        for j, c in enumerate(spec['cols']):
            value = matrix.values[r][c]
            name, cx = f'r{r}-c{c}', x+(j+.5)*cell
            inside = mark_min and value == spec['stats'][i]['low']
            inset = .19 if not main or inside or not value else .055
            edge = BLACK if inside or not value else ('none' if main else WHITE)
            vertical = inset if main else .18
            if spec.get('annotations') == 'none':
                inset = vertical = .1
                edge = 'none'
            fill = level(value, matrix.step, p.inks)
            reverse = foreground(fill) == WHITE
            p.box('tile-'+name, cx-cell/2+inset, y-pitch/2+vertical, cell-2*inset, pitch-2*vertical,
                  fill, edge, .88 if inside else .38)
            if value is None:
                p.cross('missing-'+name, cx, y)
            elif inside or not main or value == 0:
                s = '0' if main and not value else matrix.fmt(value)
                if font_width(s,S.READOUT,inside) > cell-1:
                    raise ValueError('Rescale or shorten measurements for this cell size')
                p.cell_label('value-'+name, cx, y, s, inside, reverse)
            elif value < 0:
                # A minus is still legible when the opposite bins reproduce as equal grays.
                p.line('minus-'+name, [(cx-.72,y),(cx+.72,y)], .58,
                       WHITE if reverse else tint(p.spec, BLACK, 80))


def readout_heat(matrix, spec, unit, rules):
    """Keep the measured matrix in input order, without ranking or sign summaries."""
    x = 4 + max(font_width(s, S.LABEL, True) for s in matrix.labels + [matrix.field])
    readings = [matrix.fmt(v) for row in matrix.values for v in row if v is not None]
    cell = max(14, max(font_width(s, S.LABEL, True) for s in matrix.sites) + 2,
               max(font_width(s, S.READOUT, False) for s in readings) + 2)
    boundary = max(font_width(f'{i*matrix.step:f}'.replace('-', '−'), S.READOUT, False)
                   for i in range(-3, 4))
    n = len(matrix.sites)
    # Six equal bins plus a half-label and a paper margin at either end.
    width = max(89, x + n*cell + 2, 7*(boundary+1) + 4)
    spec['width_mm'] = width
    pitch = 6.4
    ys = [9.5+i*pitch for i in spec['rows']]
    legend = ys[-1] + 7
    h = legend + 12
    p = Canvas(0, rules, (0, 0, width, h))
    tiles(p, matrix, spec, x, ys, (width-x-2)/n, x-2, False, pitch=pitch)
    margin = 2 + boundary/2
    p.label('unit', margin, legend, unit, bold=True, size=S.LABEL)
    if any(None in row for row in matrix.values):
        p.cross('missing', width-margin-font_width('Missing', S.READOUT, False)-2, legend)
        p.label('missing-text', width-margin, legend, 'Missing', 'right')
    scale(p, matrix, None, margin, legend+2.7, (width-2*margin)/6)
    return h, [p.panel()]


def heat(matrix, spec, unit, rules):
    if spec.get('annotations') == 'none':
        return readout_heat(matrix, spec, unit, rules)
    ys = [9.5+i*PITCH for i in spec['rows']]
    h = ys[-1]+19
    p = Canvas(0, rules, (0, 0, WIDTH, h))
    n = len(matrix.sites)
    main = rules['edition'] == 'main'
    tiles(p, matrix, spec, 24, ys, 116/n, 21, True, main)
    p.label('summary', 159.5, ys[0]-5.6, 'Positive / observed', 'center', True, S.LABEL)
    for r, y, info in zip(spec['rows'], ys, spec['stats']):
        pos, total = info['positive'], info['observed']
        if not main:
            p.box(f'all-{r}', 144, y-1.25, 20, 2.5, WHITE)
        if pos:
            edge = paper_edge(p.inks[-1], 20*pos/total) if main else BLACK
            p.box(f'pos-{r}', 144, y-1.25, 20*pos/total, 2.5, p.inks[-1], edge)
        p.label(f'read-{r}', 178, y, f'{pos} / {total}', 'right', size=S.READOUT)
    if main:
        p.line('minus-key', [(109,ys[-1]+14.8),(110.5,ys[-1]+14.8)], .58)
        p.label('minus-key-text', 113, ys[-1]+14.8, 'Negative')
    scale(p, matrix, unit, 36, ys[-1]+8, 11)
    key(p, 112, ys[-1]+9.55)
    p.box('lowest', 146, ys[-1]+8, 5, 3.1, WHITE, lw=.88)
    p.label('min', 153, ys[-1]+9.55, 'Row minimum')
    return h, [p.panel()]


def bars(matrix, spec, unit, rules):
    ys = [17+i*PITCH for i in spec['rows']]
    h = ys[-1]+11
    p = Canvas(0, rules, (0, 0, WIDTH, h))
    main = rules['edition'] == 'main'
    # Repeating short identifiers at the far edge helps follow long rows across white gaps.
    mirror = main and len(matrix.sites) >= 4 and len(ys) >= 10 and max(
        font_width(s, S.LABEL, False) for s in matrix.labels) <= 10
    cell = (143 if mirror else 154)/len(spec['cols'])
    side = cell/2-3.6
    limit = matrix.step*3
    p.label('unit', 1.5, 3.6, unit, bold=True, size=S.HEADING)
    key(p, 145, 3.6, True)
    p.label('item', 20, 10, matrix.field, 'right', True, S.LABEL)
    for i, caption in enumerate(matrix.labels):
        p.label(f'row{i}', 20, ys[i], caption, 'right', size=S.LABEL)
        if mirror:
            p.label(f'echo{i}', 169, ys[i], caption, size=S.LABEL)
    for j, label in enumerate(matrix.sites):
        cx, bottom = 23+cell*(j+.5), ys[-1]+3.6
        p.label(f'site{j}', cx, 10, label, 'center', True, S.LABEL)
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
                if font_width(s, S.READOUT, False) > 6.7:
                    raise ValueError('Rescale the numeric limits for the bar axes')
                p.label(f'edge{j}-{k}', x, bottom+4, s, 'center', size=S.READOUT)
        for i, row in enumerate(matrix.values):
            y, value = ys[i], row[j]
            obj = f'r{i}-c{j}'
            if value is None:
                p.cross('missing-'+obj, cx, y)
            elif value == 0:
                p.dot('zero-'+obj, cx, y, WHITE, 1.8, .55)
            else:
                span = side*float(value/limit)
                ink = p.inks[0 if span<0 else -1]
                if main:
                    p.box('bar-'+obj, cx, y-1.48, span, 2.96, ink, paper_edge(ink, span))
                    if abs(span) >= .45:
                        continue
                else:
                    p.box('bar-'+obj, cx, y-1.85, span, 3.7, ink, lw=.42)
                # Overlay no bar text. Put the reading to the free side of the common zero.
                sign = 1 if span > 0 else -1
                text = ('+' if span > 0 else '') + matrix.fmt(value)
                if font_width(text, S.READOUT, False) > cell/2-2:
                    raise ValueError('Rescale the measurements for the bar labels')
                p.label('value-'+obj, cx-sign*1.32, y, text,
                        'right' if sign>0 else 'left', size=S.READOUT)
    return h, [p.panel()]


def clustered(matrix, spec, unit, rules):
    count = len(spec['complete'])
    main = rules['edition'] == 'main'
    pitch = 5.05 if main else PITCH
    ys = [34+i*pitch+(2.4 if i>=count else 0) for i in range(len(spec['rows']))]
    h = ys[-1]+17
    widest = max(font_width(k, S.LABEL, True)+(3.8 if k==spec.get('focus') else 0)
                 for k in matrix.labels+[matrix.field])
    split = max(117, 107+widest) if main else 128
    a = Canvas(0, rules, (0, 0, split-1, h), 'a')
    b = Canvas(1, rules, (split, 0, WIDTH-split, h), 'b')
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
    names = 125 if rules.get('legacy_cluster') else 104.7
    tiles(a, matrix, spec, x, ys, cell, names, False, main, pitch)
    if len(ys) > count:
        a.label('incomplete', 18.3, (ys[count]+ys[-1])/2, 'Partial', 'right', True)
        y1, y2 = ys[count]-2, ys[-1]+2
        a.line('partial-rows', [(22,y1),(20.4,y1),(20.4,y2),(22,y2)], .55)
    scale(a, matrix, unit, 36, ys[-1]+7, 10.4)
    if main:
        compact_ranges(b, matrix, spec, ys, pitch)
        return h, [a.panel(), b.panel()]
    # Signed envelopes share the same units, class boundaries and row centers.
    b.label('min', 6.4, 28.4, 'Min.', 'center', True, S.LABEL)
    b.label('range', 26.4, 28.4, 'Observed range', 'center', True, S.LABEL)
    b.label('max', 47, 28.4, 'Max.', 'center', True, S.LABEL)
    key(b, 13.7, 11.8)
    xpos = lambda v: 26.4+14.1*float(v/(3*matrix.step))
    for row, y, stat in zip(spec['rows'], ys, spec['stats']):
        lo, hi = stat['low'], stat['high']
        if any(font_width(matrix.fmt(v), S.READOUT, False) > 9.3 for v in (lo,hi)):
            raise ValueError('Rescale the measurements for readable range limits')
        b.label(f'min{row}', 10.8, y, matrix.fmt(lo), 'right', size=S.READOUT)
        b.label(f'max{row}', 42, y, matrix.fmt(hi), 'left', size=S.READOUT)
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
                          b.inks[i+3], lw=.38)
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


def compact_ranges(p, matrix, spec, ys, pitch):
    """A single axis keeps the rows comparable. Counts use observed denominators."""
    width = p.rect[2]
    mid = (width-16)/2
    key(p, 6, 11.8)
    p.line('minus-key', [(5.25,17.2),(6.75,17.2)], .58)
    p.label('minus-key-text', 9, 17.2, 'Negative')
    p.label('range', mid, 28.4, 'Observed range', 'center', True, S.LABEL)
    p.label('positive', width-8, 28.4, 'n(>0) / n', 'center', True, S.LABEL)
    xpos = lambda v: mid + (mid-3)*float(v/(3*matrix.step))
    for row, y, stat in zip(spec['rows'], ys, spec['stats']):
        lo, hi = stat['low'], stat['high']
        active = matrix.labels[row] == spec.get('focus')
        p.label(f'pos{row}', width-8, y, f"{stat['positive']} / {stat['observed']}", 'center', active, S.READOUT)
        if stat['observed'] == 1:
            p.cross(f'unavailable{row}', mid, y)
            continue
        if lo != hi:
            p.line(f'span{row}', [(xpos(lo),y),(xpos(hi),y)], .95 if active else .6)
        p.line(f'reference{row}', [(mid,y-pitch/2),(mid,y+pitch/2)], .5, tint(p.spec, BLACK, 40))
        for j, val in enumerate(sorted({lo, hi})):
            if 0 < xpos(hi)-xpos(lo) < 1.9:
                p.line(f'end{row}-{j}', [(xpos(val),y-1),(xpos(val),y+1)], .55)
            else:
                p.dot(f'end{row}-{j}', xpos(val), y, level(val, matrix.step, p.inks), 1.8, .7 if active else .42)
    z = ys[-1]+4.6
    p.line('baseline', [(3,z), (2*mid-3,z)], .56)
    widest = max(font_width(f'{matrix.step*j:f}'.replace('-', '−'), S.READOUT, False) for j in (-3,3))
    for j in range(-3, 4):
        v = xpos(matrix.step*j)
        p.line(f'tick{j}', [(v,z), (v,z+1)], .53)
        text = f'{matrix.step*j:f}'.replace('-', '−') if j else '0'
        if not j or abs(j) == 3 or widest+1 < (mid-3)/3:
            p.label(f'edge{j}', v, z+4, text, 'center')


def atlas(matrix, spec, unit, rules):
    """A shared row order in a–b and identical column centres in a–c."""
    top, panels = clustered(matrix, spec, unit, rules)
    p = Canvas(2, rules, (0, top+1, WIDTH, 51), 'c')
    cell = 80/len(spec['cols'])
    p.label('unit', 23, 3.8, unit, bold=True, size=S.LABEL)
    p.label('measure', 119, 3.8, 'Observed values', bold=True, size=S.LABEL)
    axis = lambda v: 24 - 16*float(v/(3*matrix.step))
    p.line('axis', [(23,8), (23,40)], .55)
    p.line('reference', [(23,24), (103,24)], .52, tint(rules, BLACK, 60))
    for i in range(-3, 4):
        y = axis(i*matrix.step)
        p.line(f'tick{i}', [(22,y),(23,y)], .52)
        if abs(i) in (0,3):
            text = f'{matrix.step*i:f}'.replace('-', '−') if i else '0'
            p.label(f'value{i}', 20.5, y, text, 'right')
    # Fit the same point diameter in every swarm without modifying measured y.
    for diameter in (1.65, 1.45, 1.25, 1.05):
        gap = diameter + (.43 if 'focus' in spec else .23)
        groups = []
        for col in spec['cols']:
            ordered = sorted((matrix.values[r][col], r) for r in spec['rows']
                             if matrix.values[r][col] is not None)
            offsets = [0.] + [sign*j*gap for j in range(1, len(ordered))
                               for sign in (-1, 1) if j*gap <= cell/2-diameter*.65]
            placed = []
            for value, row in ordered:
                y = axis(value)
                dx = next((d for d in offsets if all((d-x)**2+(y-b)**2 >= (gap-.01)**2
                                                      for x, b, *_ in placed)), None)
                if dx is None:
                    break
                placed.append((dx, y, value, row))
            if len(placed) < len(ordered):
                break
            groups.append(placed)
        if len(groups) == len(spec['cols']):
            break
    else:
        raise ValueError('Too many coincident observations for the available width. Use cluster.')
    def diamond(key, x, y, fill):
        d = diameter*.6
        p.path(key, [(x-d,y),(x,y-d),(x+d,y),(x,y+d)], fill, BLACK, .81)
    if 'focus' in spec:
        diamond('focus', 76, 3.8, WHITE)
        p.label('focus-name', 78.5, 3.8, spec['focus'], bold=True, size=S.LABEL)
    spec['columns'] = []
    p.label('missing-head', 113, 13, 'Site', bold=True)
    p.label('n', 143, 13, 'n', 'right', True)
    p.label('median', 175, 13, 'Median', 'right', True)
    digits = max(matrix.decimals, max(-((v[(len(v)-1)//2][2]+v[len(v)//2][2])/2).as_tuple().exponent
                                      for v in groups))
    for j, (col, points) in enumerate(zip(spec['cols'], groups)):
        x = 23+(j+.5)*cell
        for dx, y, value, row in points:
            selected = matrix.labels[row] == spec.get('focus')
            args = (f'obs-r{row}-c{col}', x+dx, y, level(value, matrix.step, p.inks))
            if selected:
                diamond(*args)
            else:
                p.dot(*args, diameter, .45)
        n = len(points)
        median = (points[(n-1)//2][2]+points[n//2][2])/2
        spec['columns'].append(dict(site=matrix.sites[col], observed=n, median=median))
        p.label(f'col{col}', x, 46, matrix.sites[col], 'center', True, S.LABEL)
        y = 19+j*5.15
        if font_width(matrix.sites[col], S.READOUT, False) > 23:
            raise ValueError('Shorten the site identifier for the atlas legend')
        p.label(f'site{col}', 113, y, matrix.sites[col])
        p.label(f'count{col}', 143, y, n, 'right')
        p.label(f'median{col}', 175, y, f'{median:.{digits}f}'.replace('-', '−'), 'right')
    return top+52, panels+[p.panel()]


def render(source, name, view='heat', unit='Value', step=None, edition='main', strict_colors=False,
           focus=None, palette=None, color_map=None, annotations=None, *, allow_tints=False):
    if annotations is not None and (view != 'heat' or annotations != 'none'):
        raise ValueError('Use --annotations none only with --view heat')
    if edition not in (None, 'main', 'detail'):
        raise ValueError('Choose main or detail')
    if not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_-]{0,39}', name) or PureWindowsPath(name).is_reserved():
        raise ValueError('Use a short filename stem')
    matrix = read_matrix(source, unit, step)
    spec = plan(matrix, view)
    if annotations:
        spec['annotations'] = annotations
    if focus is not None:
        if view != 'atlas' or focus not in matrix.labels:
            raise ValueError('Use --focus with a measured row identifier in atlas')
        spec['focus'] = focus
    if view in ('cluster', 'atlas') and (not spec['row_merges'][-1][2] or not spec['col_merges'][-1][2]):
        raise ValueError('All profiles on one axis coincide. Use heat or bars instead.')
    letters = {'cluster': 'ab', 'atlas': 'abc'}.get(view, '')
    palette, mapping = signed_selection(palette, color_map)
    palette, inks, tints = signed_scale(palette, strict=strict_colors, bars=view == 'bars',
                                       allow_tints=allow_tints)
    rules = dict(palette=palette, inks=inks, tints=tints, labels=Counter(letters), edition=edition or 'detail',
                 legacy_cluster=edition is None and view == 'cluster', strict_colors=strict_colors,
                 numbers=0, numeric_values=[], bindings={}, appearance={}, images=[])
    if mapping:
        rules['color_key'] = mapping
    h, panels = {'heat':heat, 'bars':bars, 'cluster':clustered, 'atlas':atlas}[view](matrix, spec, unit, rules)
    width = spec.get('width_mm', WIDTH)
    book = Path('lab-notebook')
    book.mkdir(exist_ok=True)
    record = dict(**spec, source_sha256=S.sha(source), script_sha256=S.sha(__file__),
                  edition=rules['edition'], legacy_cluster=rules['legacy_cluster'],
                  palette=palette, inks=rules['inks'], strict_colors=strict_colors, tints=rules.get('tints', {}),
                  labels=matrix.labels, sites=matrix.sites, unit=unit, values=matrix.values)
    if mapping:
        record['color_key'] = mapping
    (book/f'{name}-matrix.json').write_text(json.dumps(record, indent=2, default=str), 'utf8')
    report = S.assemble_checked(name, width, h, panels, rules=rules)
    root = Path('figures')/name
    layout = layout_guard.check(root.with_suffix('.pdf'), root.with_suffix('.svg'), width)
    (book/f'{name}-layout.json').write_text(json.dumps(layout, indent=2, ensure_ascii=False), 'utf8')
    if not layout['ok']:
        raise ValueError(f"Inspect layout before delivery: {layout['errors'] + layout['review']}")
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('csv', type=Path)
    cli.add_argument('--view', choices=['heat', 'bars', 'cluster', 'atlas'], default='heat')
    cli.add_argument('--annotations', choices=['none'],
                     help='Heat only: show every measurement without minima or a positive-count column')
    cli.add_argument('--unit', default='Value')
    cli.add_argument('--step', help='Positive bin width, also sets symmetric range to ±3 steps')
    cli.add_argument('--name', default='Profile')
    cli.add_argument('--edition', choices=['main', 'detail'], default=argparse.SUPPRESS,
                     help='Use main (default) for structure or detail for values')
    cli.add_argument('--strict-colors', action='store_true')
    cli.add_argument('--allow-tints', action='store_true', help='Derive signed bins only from two explicit endpoints')
    cli.add_argument('--palette', help='Card name, two endpoints or six HEX inks from negative to positive')
    cli.add_argument('--color-map', type=Path, help='Project JSON with negative/positive or -3,-2,-1,1,2,3 keys')
    cli.add_argument('--focus', help='Trace one named atlas row into the site swarms')
    args = vars(cli.parse_args())
    source = args.pop('csv')
    try:
        result = render(source, **args)
    except (OSError, ValueError, csv.Error) as exc:
        cli.error(str(exc))
    print(args['name'], 'bindings', result['bindings_verified'], 'appearance', result['appearance_verified'])
