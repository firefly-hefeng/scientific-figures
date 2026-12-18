"""Stacked counts, within-group percentages or matched adjacent transitions.

UTF-8 CSV formats (see references/composition.md):
  group,state1,state2,...   exclusive counts, one row per group
  id,stage1,stage2,...      one complete path per unique object
  count,stage1,stage2,...   multiplicity of each complete path
"""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import json
import math
from pathlib import Path, PureWindowsPath
import re

import studio as S
import layout_guard
from palettes import foreground, luminance, named_colors, palettes, tint
from waterfall import Artwork, font_width, plain

WIDTH = 180
SWATCHES = {'Estuary': (0, 2, 5, 3, 4), 'Lilac': (0, 2, 3, 4, 1),
            'Porcelain': (5, 3, 0, 1, 4, 2), 'Canopy': (2, 0, 3, 4, 1)}
MISSING = {'na', 'n/a', 'nan', 'null', 'none', '.', '?', '-'}


@dataclass
class Data:
    kind: str
    groups: list
    states: list
    counts: list
    transitions: list

    @property
    def totals(self):
        return list(map(sum, self.counts))


def label(text):
    if plain(text).casefold() in MISSING:
        raise ValueError('Missing entries need an explicit analysis decision')
    return text


def integer(text):
    if not re.fullmatch(r'[0-9]{1,6}', text):
        raise ValueError('Expected non-negative integer counts through 999999')
    return int(text)


def read_data(source):
    with Path(source).open(encoding='utf-8-sig', newline='') as file:
        reader = csv.reader(file, strict=True)
        header = next(reader, [])
        if len(header) < 3 or header[0] not in ('group', 'id', 'count'):
            raise ValueError('First column must be group, id or count, followed by at least two columns')
        if len(set(header)) != len(header):
            raise ValueError('Repeated column name')
        kind, columns = header[0], [label(x) for x in header[1:]]
        if len(columns) > 10:
            raise ValueError('Use at most ten groups or stages')
        observed, seen = [], set()
        states = {}
        paths = Counter()
        for line, row in enumerate(reader, 2):
            if len(row) != len(header):
                raise ValueError(f'Row {line} does not match header width')
            first, *rest = row
            if kind != 'count':
                if label(first) in seen:
                    raise ValueError(f'Duplicate {kind} on row {line}')
                seen.add(first)
            if kind == 'group':
                observed.append((first, [integer(x) for x in rest]))
            else:
                n = integer(first) if kind == 'count' else 1
                if n == 0:
                    raise ValueError('Path frequencies must be positive')
                for state in rest:
                    states.setdefault(label(state), len(states))
                paths[tuple(states[x] for x in rest)] += n
    links = []
    if kind == 'group':
        groups = [g for g, _ in observed]
        states = columns
        counts = [row for _, row in observed]
    else:
        groups, states = columns, list(states)
        counts = [[0] * len(states) for _ in groups]
        links = [[[0] * len(states) for _ in states] for _ in groups[:-1]]
        for path, n in paths.items():
            for j, state in enumerate(path):
                counts[j][state] += n
                if j:
                    links[j-1][path[j-1]][state] += n
        for j, matrix in enumerate(links):
            if list(map(sum, matrix)) != counts[j] or list(map(sum, zip(*matrix))) != counts[j+1]:
                raise ValueError('Adjacent counts do not balance')
    if not (2 <= len(groups) <= 10 and 2 <= len(states) <= 6):
        raise ValueError('Use 2–10 groups and 2–6 observed states')
    if any(not 0 < sum(row) <= 999999 for row in counts):
        raise ValueError('Each denominator must be between 1 and 999999')
    return Data(kind, groups, states, counts, links)


def ticks(maximum):
    target = max(1, maximum/6)
    power = 10 ** math.floor(math.log10(target))
    step = math.ceil(next(x * power for x in (1, 2, 2.5, 5, 10) if x * power >= target))
    return list(range(0, maximum + step, step))


def percent(n, total):
    if n == 0 or n == total:
        return str(100 * (n // total))
    tenths = (2000*n + total)//(2*total)
    val = f'{tenths//10}.{tenths%10}'
    return {'0.0': '<0.1', '100.0': '>99.9'}.get(val, val)


def block(art, layer, key, x, width, top, bottom, ink):
    """A fill without an outline, so narrow segments keep their true extent."""
    art.shape(layer, key, [(x, top), (x+width, top), (x+width, bottom), (x, bottom)],
              ink, stroke='none')


def count_summary(art, data, inks, left, step, bw, base, scale):
    # The five original Lilac tones have very similar grayscale luminance.
    # Separate their lightness in the stack and its key, keeping small readouts at full ink.
    fills = list(inks)
    if art.rules['palette'] == 'Lilac' and 'color_key' not in art.rules:
        for i, part in ((0, 60), (2, 40)):
            if i < len(fills):
                fills[i] = tint(art.rules, inks[i], part)
    # Match the vertical order of the stack. Use one common 0–100% scale in every cell.
    pitch, row0 = 5.65, base + 12.9
    readout = max(font_width(percent(n, total), S.READOUT, False)
                  for row, total in zip(data.counts, data.totals) for n in row)
    track = min(12, step/2 - 1.8)
    if readout > step/2 - 1 or track < 4:
        track = 0
    art.text('share', 1, base+5.8, 'Share (%)', left-2, True, 'left')
    art.shape('Axes', 'divider', [(1, base+8.3), (179, base+8.3)], lw=.5,
              stroke=tint(art.rules, '#000000', 40))
    for i, state in enumerate(data.states):
        y = row0 + (len(data.states)-1-i)*pitch
        block(art, 'Key', f'key-{i}', 1, 4.3, y-1.25, y+1.25, fills[i])
        art.text(f'state-{i}', 7, y+.9, state, left-8, ha='left')
    for j, (group, total) in enumerate(zip(data.groups, data.totals)):
        x = left + step*(j+.5)
        art.text(f'group-{j}', x, base+5.8, group, step-1, True)
        art.text(f'total-{j}', x, base-total*scale-2.1, str(total), step-1, True, size=S.HEADING)
        y = base
        previous = 0
        for i, n in enumerate(data.counts[j]):
            key = f'g{j}-s{i}'
            if n:
                block(art, 'Counts', key, x-bw/2, bw, y-n*scale, y, fills[i])
                if min(n, previous)*scale > 1:
                    art.shape('Separators', key+'-line', [(x-bw/2, y), (x+bw/2, y)],
                              lw=.55, stroke='#FFFFFF')
                previous = n
            y -= n*scale
            row = row0 + (len(data.states)-1-i)*pitch
            label_x = x-.65 if track else x+readout/2
            art.text(key+'-share', label_x, row+.86, percent(n, total), readout,
                     ha='right', size=S.READOUT)
            if track and not art.rules.get('strict_colors'):
                # A single pale track must recede even behind the lightest mapped state.
                track_ink = max(inks, key=luminance) if 'color_key' in art.rules else inks[i]
                block(art, 'Share scale', key+'-track', x+.65, track,
                      row-.52, row+.52, tint(art.rules, track_ink, 25))
            if n and track:
                block(art, 'Share', key+'-bar', x+.65,
                      track*n/total, row-.7, row+.7, inks[i])
    return row0 + (len(data.states)-1)*pitch+3.4, track


def absolute(art, data, inks, unit, main=False):
    left = max(27, 8.4 + max(font_width(s, S.LABEL, False) for s in data.states))
    end, base = 179, 77 if main else 90
    if end-left < 115:
        raise ValueError('Shorten the state labels to fit a 180 mm chart')
    step = (end-left)/len(data.groups)
    bw = min(24, step*(.66 if main else .69))
    levels = ticks(max(data.totals))
    scale = (base-12) / levels[-1]
    art.text('unit', left, 5.2, unit + ' (n)', end-left, True, 'left', S.HEADING)
    art.shape('Axes', 'axis', [(left, 12), (left, base), (end, base)], lw=.59)
    for i, n in enumerate(levels):
        y = base - n*scale
        art.shape('Axes', f'tick-{i}', [(left-1.35, y), (left, y)], lw=.53)
        art.text(f'level-{i}', left-2.7, y+.88, str(n), 22, ha='right')
    if main:
        height, track = count_summary(art, data, inks, left, step, bw, base, scale)
        return height, dict(ticks=levels, mm_per_count=scale, share_scale_mm=track,
                            readout='totals and within-group percentages')
    # If any segment cannot contain its count, give all counts the same external position.
    external = any(n and (n*scale < 3.05 or font_width(str(n), S.READOUT, False) >= bw-1)
                   for row in data.counts for n in row)
    art.text('share', 1, base+5.8, 'n / Share' if external else 'Share (%)', 25, True, 'left')
    art.shape('Axes', 'divider', [(1, base+8.3), (179, base+8.3)], lw=.5)
    for i, state in enumerate(data.states):
        row = base + 13 + (len(data.states)-1-i) * 7.6
        art.box('Key', f'key-{i}', 3.4, 4.3, row-1.42, row+1.42, inks[i])
        art.text(f'state-{i}', 7.2, row+.9, state, left-8.25, ha='left')
    for j, (group, total) in enumerate(zip(data.groups, data.totals)):
        x = left + step*(j+.5)
        art.text(f'group-{j}', x, base+5.8, group, step-1, True)
        art.text(f'total-{j}', x, base-total*scale-2.1, str(total), step-1, True, size=S.HEADING)
        y = base
        for i, n in enumerate(data.counts[j]):
            dy = n*scale
            key = f'g{j}-s{i}'
            if n:
                art.box('Counts', key, x, bw, y-dy, y, inks[i])
                if not external:
                    art.text(key+'-n', x, y-dy/2+.84, str(n), bw-1, size=S.READOUT, ink=foreground(inks[i]))
            y -= dy
            row = base + 13 + (len(data.states)-1-i) * 7.6
            art.text(key+('-n' if external else '-share'), x, row,
                     str(n) if external else percent(n, total), step-1, size=S.READOUT)
            width = bw * n/total
            art.box('Share', key+'-frame', x, bw, row+1.1, row+2.25, '#FFFFFF')
            if n:
                art.box('Share', key+'-bar', x-bw/2+width/2, width, row+1.1, row+2.25, inks[i])
    return base + 10 + len(data.states)*7.6, dict(ticks=levels, mm_per_count=scale,
                                              share_scale_mm=bw, external_counts=external)


def percent_summary(art, data, inks, unit, left):
    # A shared denominator is justified only for complete trajectories.
    paths = data.kind != 'group'
    inks = [tint(art.rules, ink, 80) for ink in inks]
    title = unit + (f' (n = {data.totals[0]})' if paths else ' (%)')
    reserve = 0 if paths else max(13, font_width(str(max(data.totals)), S.LABEL, True)+4)
    end = 175-reserve
    labels = [[percent(n, total)+'%' for n in row]
              for row, total in zip(data.counts, data.totals)]
    # Zeroes also need unambiguous labels, even when their segments have no width.
    external = any(font_width(s, S.HEADING, False)+2 > (end-left)*n/total
                   for row, total, values in zip(data.counts, data.totals, labels)
                   for n, s in zip(row, values))
    widths = [max(font_width(state, S.LABEL, True)+2.8,
                  max(font_width(s[i], S.HEADING, False) for s in labels)+2)
              for i, state in enumerate(data.states)]
    if external:
        end -= sum(widths)+3
    if end-left < 65:
        raise ValueError('Shorten group or state labels to leave 65 mm for the bars')
    full = end-left
    step = max(8.8, min(14, 55/len(data.groups)))
    height = min(9, .65*step)
    head = 5.5
    cursor = end+6 if external else 179-sum(w+6 for w in widths)
    if not external and cursor < 5+font_width(title, S.HEADING, True):
        if sum(w+6 for w in widths) > 178:
            raise ValueError('Shorten the state labels to fit the colour key')
        cursor = 1
        head += 6
    art.text('unit', 1, 5.5, title, end-1 if external else 178, True, 'left', S.HEADING)
    axis = head+8
    centres = []
    for i, (state, w) in enumerate(zip(data.states, widths)):
        if external:
            centres.append(cursor+w/2)
            art.text(f'state-{i}', cursor+w/2, axis-2.8, state, w-1, True, size=S.LABEL)
            block(art, 'Key', f'key-{i}', cursor+.75, w-1.5, axis-1.3, axis, inks[i])
            cursor += w
        else:
            block(art, 'Key', f'key-{i}', cursor, 4.3, head-2.4, head+.3, inks[i])
            art.text(f'state-{i}', cursor+6, head, state, w, ha='left', size=S.LABEL)
            cursor += w+6
    if not paths:
        art.text('total', 179-reserve/2, axis-1.9, 'n', reserve, True, size=S.HEADING)
    for tick in [0, 25, 50, 75, 100]:
        x = left + full*tick/100
        art.text(f'tick-{tick}', x, axis-2.35, str(tick)+'%', 9, size=S.READOUT)
        art.shape('Axes', f'line-{tick}', [(x, axis-1.4), (x, axis)], lw=.5)
    art.shape('Axes', 'axis', [(left, axis), (end, axis)], lw=.55)
    for j, (group, total) in enumerate(zip(data.groups, data.totals)):
        y = axis + (j+.5)*step + .8
        art.text(f'group-{j}', left-2.6, y+.91, group, left-3.5, True, 'right')
        if not paths:
            art.text(f'total-{j}', 179-reserve/2, y+.91, str(total), reserve-1, True)
        x, previous = left, 0
        for i, n in enumerate(data.counts[j]):
            key = f'g{j}-s{i}'
            width = full*n/total
            if n:
                block(art, 'Shares', key, x, width, y-height/2, y+height/2, inks[i])
                if min(width, previous) > 1:
                    art.shape('Separators', key+'-line', [(x, y-height/2), (x, y+height/2)],
                              lw=.65, stroke='#FFFFFF')
                previous = width
            art.text(key+'-pct', centres[i] if external else x+width/2, y+1.16,
                     labels[j][i], widths[i]-1 if external else width-1, size=S.HEADING,
                     ink='#000000' if external else foreground(inks[i]))
            x += width
    return axis+step*len(data.groups)+1.4, dict(full_width_mm=full,
        shared_denominator=paths, external_percentages=external)


def relative(art, data, inks, unit, main=False):
    left = max(18, max(font_width(k, S.LABEL, True) for k in data.groups)+4)
    if main:
        return percent_summary(art, data, inks, unit, left)
    columns = [max(10, font_width(s, S.LABEL, True)+2, font_width(str(max(col)), S.LABEL, False)+2)
               for s, col in zip(data.states, zip(*data.counts))]
    total_w = max(12, font_width(str(max(data.totals)), S.LABEL, True)+1.6)
    end = WIDTH - sum(columns) - total_w - 6
    if end-left < 65:
        raise ValueError('Shorten group or state labels to leave 65 mm for the bars')
    full = end-left
    step = max(8.8, min(15, 57/len(data.groups)))
    height = min(9, .65*step)
    art.text('unit', left, 6, unit + ' (%)', full, True, 'left', S.HEADING)
    for tick in [0, 25, 50, 75, 100]:
        x = left+full*tick/100
        art.text(f'tick-{tick}', x, 11.0, str(tick), 9, size=S.READOUT)
        art.shape('Axes', f'line-{tick}', [(x, 11.75), (x, 13.05)], lw=.5)
    art.shape('Axes', 'axis', [(left, 13.05), (end, 13.05)], lw=.55)
    for i, (state, w) in enumerate(zip(data.states, columns)):
        x = end + 5 + sum(columns[:i])+w/2
        art.text(f'state-{i}', x, 8.35, state, w-1, True, size=S.LABEL)
        art.box('Key', f'key-{i}', x, w-1.35, 10.65, 13.05, inks[i])
    art.text('total', WIDTH-1-total_w/2, 8.35, 'Total', total_w, True, size=S.HEADING)
    art.text('count-key', end+5+sum(columns)/2, 3.95, unit + ' (n)', sum(columns), True, size=S.HEADING)
    art.shape('Axes', 'divider', [(WIDTH-1-total_w, 13.05), (WIDTH-1, 13.05)], lw=.55)
    for j, (group, total) in enumerate(zip(data.groups, data.totals)):
        y = 13.7 + (j+.5)*step
        art.text(f'group-{j}', left-2.6, y+.91, group, left-3.5, True, 'right')
        art.text(f'total-{j}', WIDTH-1-total_w/2, y+.91, str(total), total_w, True)
        x = left
        for i, n in enumerate(data.counts[j]):
            key = f'g{j}-s{i}'
            width = full*n/total
            if n:
                art.box('Shares', key, x+width/2, width, y-height/2, y+height/2, inks[i])
                s = percent(n, total)
                if font_width(s, S.LABEL, False) < width-1.4:
                    art.text(key+'-pct', x+width/2, y+.89, s, width-1, size=S.LABEL, ink=foreground(inks[i]))
            x += width
            cx = end + 5 + sum(columns[:i]) + columns[i]/2
            art.text(key+'-n', cx, y+.91, str(n), columns[i]-1, size=S.LABEL)
    return 14.7+step*len(data.groups), dict(full_width_mm=full)


def transfer_counts(art, data, inks, left, step, floor, rates=False):
    """All strips beneath the ribbons share one count scale across pairs and states."""
    size = len(data.states)
    cell = min(30, (step-5)/size)
    peak = max(v for table in data.transitions for row in table for v in row)
    stride = (cell-2.2)/peak
    short = any(font_width(s, S.READOUT, False) > cell-1 for s in data.states)
    top = floor+16
    pitch = 11.6 if rates else 7.4
    for j, matrix in enumerate(data.transitions):
        mid = left + (j+.5)*step
        edge = mid-cell*size/2
        pair = data.groups[j] + ' → ' + data.groups[j+1]
        art.text(f'pair-{j}', mid, floor+6.1, pair, step-2, True, size=S.HEADING)
        if not j:
            metric = 'Bar length (n)' if rates else 'Count (n)'
            art.text('metric', edge-3, floor+6.1, metric, edge-4, True, 'right', S.HEADING)
            art.text('from', edge-3, top-4.1, 'From ↓ To →', edge-4, False, 'right', S.READOUT)
        for k in range(size):
            x = edge+(k+.5)*cell
            block(art, 'Destination', f'col-{j}-{k}', x-cell/2+.55,
                  cell-1.1, top-2.65, top-1.6, inks[k])
            art.text(f'dest-{j}-{k}', x, top-4.1, str(k+1) if short else data.states[k],
                     cell-1, size=S.READOUT)
        for i, row in enumerate(matrix):
            y = top+pitch*i+1.9
            total = sum(row)
            if not j:
                name = f'{i+1} {data.states[i]}' if short else data.states[i]
                art.text(f'from-{i}', edge-3, y+.8, name, edge-4, True, 'right', S.LABEL)
                block(art, 'Source', f'row-{i}', edge-1.55, .9, y-2.1, y+2.6, inks[i])
                if rates:
                    art.text(f'rate-{i}', edge-3, y+5.95, 'Row %', edge-4, False, 'right', S.READOUT)
            for k, count in enumerate(row):
                x = edge+(k+.5)*cell
                key = f'cell-{j}-{i}-{k}'
                art.text(key+'-n', x, y+.25, str(count), cell-1, i == k, size=S.LABEL)
                if count:
                    block(art, 'Transfer counts', key, x-cell/2+1.1,
                          count*stride, y+1.25, y+2.4, inks[i])
                if rates:
                    label = percent(count, total)+'%' if total else '–'
                    art.text(key+'-pct', x, y+5.95, label, cell-.6, size=S.READOUT)
    return top + size*pitch-1.2, stride


def transitions(art, data, inks, unit, main=False, rates=False):
    if not data.transitions:
        raise ValueError('Cannot infer transitions from margins. Supply id or count paths')
    stages, size = len(data.groups), len(data.states)
    if size > 4 or stages > 5:
        raise ValueError('Use at most 5 stages and 4 states. Split larger displays without discarding paths')
    n = data.totals[0]
    gap = 5
    minimum = min(x for row in data.counts for x in row if x)
    scale = min(94/n, max(66/n, 3.5/minimum))
    node_w = max(11, font_width(str(n), S.LABEL, True) + 2.3)
    head_w = max(font_width(unit, S.LABEL, True), font_width(f'n = {n}', S.LABEL, False))
    left = max(26, max(font_width(x, S.LABEL, True) for x in data.states)+node_w/2+6,
               head_w + max(node_w, font_width(data.groups[0], S.HEADING, True))/2 + 5)
    right = 179 - max(node_w/2, font_width(data.groups[-1], S.HEADING, True)/2)
    step = (right-left)/(stages-1)
    if step-node_w < 20:
        raise ValueError('Use fewer phases or shorter labels')
    floor = 12 + n*scale + (size-1)*gap
    art.text('unit', 1, 5.4, unit, head_w+1, True, 'left', S.LABEL)
    art.text('total', 1, 9.8, f'n = {n}', head_w+1, False, 'left', S.LABEL)
    origins = []
    for j, col in enumerate(data.counts):
        x = left+j*step
        art.text(f'stage-{j}', x, 5.4, data.groups[j], step-3, True, size=S.HEADING)
        offset = 12
        bases = []
        for i, value in enumerate(col):
            h = value * scale
            if 0 < h < 3.4:
                raise ValueError('Small state at a stage. Use a composition bar or a larger canvas')
            bases.append(offset)
            cy = offset+h/2
            if j == 0:
                art.text(f'origin-{i}', left-node_w/2-2, cy+.91, data.states[i],
                         left-node_w/2-3, True, 'right', S.LABEL)
            if value:
                if main:
                    block(art, 'Nodes', f'node-{j}-{i}', x-node_w/2, node_w, offset, offset+h, inks[i])
                else:
                    art.box('Nodes', f'node-{j}-{i}', x, node_w, offset, offset+h, inks[i])
            art.text(f'count-{j}-{i}', x, cy+.9, str(value), node_w-1, True, size=S.LABEL,
                     ink=foreground(inks[i]) if value else '#000000')
            offset += h+gap
        origins.append(bases)
    bands = []
    for j, matrix in enumerate(data.transitions):
        x = left + j*step + node_w/2
        for i, row in enumerate(matrix):
            for k, amount in enumerate(row):
                if not amount:
                    continue
                h = amount*scale
                if h < .42:
                    raise ValueError('A flow is too thin for print. Enlarge the canvas or show counts in matrices')
                y0 = origins[j][i] + scale*sum(row[:k])
                y1 = origins[j+1][k] + scale*sum(a[k] for a in matrix[:i])
                bands.append(dict(stage=j, source=i, destination=k, count=amount,
                                  x_mm=x, start_mm=y0, end_mm=y1, height_mm=h))
    # Smaller strands remain visible where opposite transfers cross.
    for band in sorted(bands, key=lambda b: -b['count']):
        x, y0, y1, h = (band[key] for key in ('x_mm', 'start_mm', 'end_mm', 'height_mm'))
        top = [(x + (step-node_w)*t, y0+(y1-y0)*t*t*(3-2*t)) for t in (p/48 for p in range(49))]
        key = 'flow-{stage}-{source}-{destination}'.format(**band)
        ink = inks[band['source']]
        art.shape('Transfers', key, top + [(a, b+h) for a, b in reversed(top)],
                  tint(art.rules, ink, 60) if main else ink, .5 if main else .35,
                  stroke='#FFFFFF' if main else '#000000')
    if main or rates:
        height, stride = transfer_counts(art, data, inks, left, step, floor, rates)
        return height, dict(mm_per_unit=scale, node_width_mm=node_w, stage_spacing_mm=step,
                            bands=bands, matrix_mm_per_count=stride, matrix_measure='count',
                            row_percentages=rates)
    # Each small matrix is centred under its own transition, with matching row and column swatches.
    row_w = min(30, (step-4)/size)
    matrix_w = row_w*size
    top = floor+17
    short = any(font_width(s, S.READOUT, False) > row_w-1.35 for s in data.states)
    for j, matrix in enumerate(data.transitions):
        mid = left + (j+.5)*step
        edge = mid-matrix_w/2
        title = data.groups[j] + ' → ' + data.groups[j+1]
        art.text(f'pair-{j}', mid, floor+7.1, title, step-2, True, size=S.LABEL)
        if not j:
            art.text('from', edge-3.6, top-4.0, 'From', edge-4.7, True, 'right', S.LABEL)
        for k in range(size):
            x = edge+(k+.5)*row_w
            art.box('Keys', f'col-{j}-{k}', x, row_w-.85, top-7.4, top-2.7, inks[k])
            art.text(f'dest-{j}-{k}', x, top-4.2, str(k+1) if short else data.states[k],
                     row_w-1.35, size=S.READOUT)
        for i, row in enumerate(matrix):
            cy = top+8.8*i+1
            art.box('Keys', f'row-{j}-{i}', edge-1.15, 1.8, cy-2.6, cy+4.2, inks[i])
            if not j:
                title = f'{i+1} {data.states[i]}' if short else data.states[i]
                art.text(f'from-{i}', edge-3.6, cy+1.48, title, edge-4.7, True, 'right', S.LABEL)
            for k, count in enumerate(row):
                x = edge+(k+.5)*row_w
                key = f'cell-{j}-{i}-{k}'
                art.text(key+'-n', x, cy+1, str(count), row_w-1, i == k, size=S.LABEL)
                width = row_w - 1.55
                if sum(row):
                    art.box('Row shares', key+'-bg', x, width, cy+2.15, cy+3.83, '#FFFFFF')
                    if count:
                        fill = width*count/sum(row)
                        art.box('Row shares', key, x-width/2+fill/2, fill, cy+2.15, cy+3.83, inks[i])
                else:
                    art.text(key+'-undefined', x, cy+5.38, '–', row_w-1, size=S.READOUT)
    return top + size*8.8-.8, dict(mm_per_unit=scale, node_width_mm=node_w,
                                     stage_spacing_mm=step, bands=bands,
                                     matrix_measure='count labels and conditional row shares')


MODES = {'count': absolute, 'percent': relative, 'flow': transitions}


def render(source, name, mode, unit='Units', palette=None, edition=None, strict_colors=False, color_map=None):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,59}', name) or PureWindowsPath(name).is_reserved():
        raise ValueError('Choose a plain output stem')
    data = read_data(source)
    mapping = named_colors(color_map, data.states, palette) if color_map is not None else None
    palette = mapping['palette'] if mapping else palette or ('Porcelain' if len(data.states) == 6 else 'Estuary')
    if not mapping and (palette not in SWATCHES or len(data.states) > len(SWATCHES[palette])):
        raise ValueError('Use Porcelain for six states')
    if edition not in (None, 'main', 'detail'):
        raise ValueError('Choose main or detail')
    S.defaults()
    art = Artwork(palette)
    if strict_colors:
        art.rules['strict_colors'] = True
    if mapping:
        art.rules['color_key'] = mapping
        inks = [mapping['colors'][name] for name in data.states]
    else:
        inks = [palettes[palette][i] for i in SWATCHES[palette][:len(data.states)]]
    # Omitted edition reproduces the original flow with conditional row strips.
    options = dict(main=edition == 'main')
    if mode == 'flow':
        options['rates'] = edition == 'detail'
    height, design = MODES[mode](art, data, inks, plain(unit), **options)
    panel = ('', 0, 0, WIDTH, height, art.paint(0), art.paint(1))
    report = S.assemble_checked(name, WIDTH, height, [panel], rules=art.rules)
    pdf = Path('figures') / (name+'.pdf')
    layout = layout_guard.check(pdf, pdf.with_suffix('.svg'), WIDTH)
    record = dict(mode=mode, edition=edition or 'detail', legacy_flow=mode == 'flow' and edition is None,
                  strict_colors=strict_colors,
                  palette=palette, inks=inks, tints=art.rules.get('tints', {}),
                  unit=unit, totals=data.totals, **vars(data),
                  design=design, source_sha256=S.sha(source), script_sha256=S.sha(__file__),
                  figure_sha256={ext: S.sha(pdf.with_suffix(ext)) for ext in ['.pdf', '.svg', '.png']},
                  matplotlib=S.mpl.__version__)
    if mapping:
        record['color_key'] = mapping
    for tag, payload in [('layout', layout), ('composition', record)]:
        (Path('lab-notebook')/f'{name}-{tag}.json').write_text(
            json.dumps(payload, indent=2, ensure_ascii=False)+'\n', encoding='utf8')
    if not layout['ok'] or layout['review']:
        raise ValueError(f'Inspect lab-notebook/{name}-layout.json and adjust the labels or dimensions')
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('csv', type=Path)
    cli.add_argument('--name', required=True)
    cli.add_argument('--mode', choices=MODES, required=True)
    cli.add_argument('--unit', default='Units')
    cli.add_argument('--palette', choices=palettes)
    cli.add_argument('--color-map', type=Path, help='Project JSON mapping state names to card swatches')
    cli.add_argument('--edition', choices=('main', 'detail'),
                     help='Use main for a compact readout, detail for annotations, omit for legacy output')
    cli.add_argument('--strict-colors', action='store_true', help='Use only the original palette and black/white')
    args = cli.parse_args()
    try:
        result = render(args.csv, args.name, args.mode, args.unit, args.palette,
                        args.edition, args.strict_colors, args.color_map)
    except (ValueError, OSError, csv.Error) as exc:
        cli.error(str(exc))
    print(args.name, 'bindings', result['bindings_verified'], 'appearance', result['appearance_verified'])
