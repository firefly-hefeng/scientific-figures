"""按类别比较数量、均值和有方向变化的柱状图。

CSV 必须有 category,value。可加 group、series、replicate 或 lower,upper。
python /path/to/scripts/bars.py sample.csv --name counts --unit "Count"
"""
import argparse
from collections import OrderedDict
import csv
import json
import math
from pathlib import Path, PureWindowsPath
import re
from statistics import fmean, stdev

import studio as S
import layout_guard
from palettes import foreground, group_colors, luminance, pool, resolve, signed_scale, signed_selection, tint
from waterfall import Artwork, font_width, plain


def number(raw):
    if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?', raw, re.ASCII):
        raise ValueError(f'Expected a finite number, got {raw!r}. Missing does not mean zero.')
    x = float(raw)
    if not math.isfinite(x) or abs(x) > 1e12 or (abs(x) < 1e-9 and any(
            c in '123456789' for c in raw.lower().split('e')[0])):
        raise ValueError('Rescale values to magnitudes between 1e-9 and 1e12 or exact zero')
    return x if x else 0.


def error_radius(values, error):
    return stdev(values) / (math.sqrt(len(values)) if error == 'sem' else 1)


def read_bars(path, error=None):
    with Path(path).open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle, strict=True)
        header = reader.fieldnames or []
        fields = set(header)
        required = {'category', 'value'}
        if (not required <= fields or fields - required - {'series', 'group', 'replicate', 'lower', 'upper'}
                or len(fields) != len(header)):
            raise ValueError('Expected category,value and optionally group,series,replicate or lower,upper')
        raw = 'replicate' in fields
        bounds = 'lower' in fields or 'upper' in fields
        if bounds and (raw or not {'lower', 'upper'} <= fields):
            raise ValueError('Supply both lower and upper, without replicate')
        if raw and error not in ('sd', 'sem', 'none'):
            raise ValueError('Independent raw observations require --error sd, sem or none')
        if not raw and error is not None:
            raise ValueError('--error requires replicate IDs. Summary intervals must be supplied directly.')
        cells, series, ids = OrderedDict(), [], set()
        for line, row in enumerate(reader, 2):
            if None in row or None in row.values():
                raise ValueError(f'Incorrect field count on row {line}')
            for key in fields - {'value', 'lower', 'upper'}:
                plain(row[key])
            cat = (row.get('group', ''), row['category'])
            name = row.get('series', '')
            if name not in series:
                series.append(name)
            items = cells.setdefault(cat, {}).setdefault(name, [])
            if items and not raw:
                raise ValueError(f'Duplicate summary at row {line}')
            value = number(row['value'])
            if raw:
                rid = row['replicate']
                if rid in ids:
                    raise ValueError('Use one globally unique ID per independent unit. Check repeated measures.')
                ids.add(rid)
            if bounds and not number(row['lower']) <= value <= number(row['upper']):
                raise ValueError(f'Expected lower <= value <= upper on row {line}')
            items.append((row, value))
    if not cells or len(cells) > 36 or len(series) > 4:
        raise ValueError('Use 1–36 categories and up to four series')
    records, blocks = [], {}
    for (group, category), item in cells.items():
        if group in blocks and group != next(reversed(blocks)):
            raise ValueError('Keep each block of group labels contiguous')
        blocks[group] = blocks.get(group, 0) + 1
        if set(item) != set(series):
            raise ValueError(f'Missing series in {category}. Show missing combinations separately.')
        for label in series:
            observations = item[label]
            row = observations[0][0]
            vals = [x for _, x in observations]
            value = fmean(vals) if raw else vals[0]
            points = [{'id': r['replicate'], 'value': v} for r, v in observations] if raw else []
            lo = hi = None
            if bounds:
                lo, hi = number(row['lower']), number(row['upper'])
            elif error in ('sd', 'sem'):
                if len(vals) < 2:
                    raise ValueError('A sample SD or SE requires at least two independent observations')
                radius = error_radius(vals, error)
                lo, hi = value - radius, value + radius
            records.append(dict(category=category, group=group, series=label,
                                value=value, lower=lo, upper=hi, points=points))
    return records, series, blocks


def fmt(value):
    return ('0' if not value else f'{value:.5g}').replace('-', '−')


def scale(data, symmetric=False):
    values = [0.]
    for r in data:
        values.append(r['value'])
        values.extend(p['value'] for p in r['points'])
        if r['lower'] is not None:
            values.extend([r['lower'], r['upper']])
    low, high = min(values), max(values)
    if symmetric and low < 0 < high:
        high = max(-low, high)
        low = -high
    step = (high - low or 1.) / (4 if symmetric and low < 0 < high else 5)
    power = 10 ** math.floor(math.log10(step))
    step = next(k * power for k in (1, 2, 2.5, 5, 10) if k * power >= step)
    first, last = math.floor(low / step), math.ceil(high / step)
    if first == last:
        last = 5
    return [k * step for k in range(first, last + 1)]


POINT_RADIUS = .72


class CrowdedPoints(ValueError):
    """仅在散点放不下时重排，其他输入错误直接报告。"""


def sample_ring(art, layer, key, x, y, ink=None, radius=POINT_RADIUS, background='#FFFFFF'):
    pts = [(x+radius*math.cos(k*math.pi/12), y+radius*math.sin(k*math.pi/12))
           for k in range(24)]
    edge = foreground(background) if ink else '#000000'
    art.shape(layer, key, pts, ink or '#FFFFFF', .45 if ink and edge == '#000000' else .56, stroke=edge)


def scatter(art, key, points, project, center, thickness, whiskers, ink=None, radius=POINT_RADIUS, column=None):
    """在类别方向逐个避让误差线和其他点，数值方向始终保留原坐标。"""
    offsets = [0.] + [sign * i * .10 for i in range(1, int(thickness / .20) + 1)
                      for sign in (-1, 1)]
    offsets = [x for x in offsets if abs(x) <= thickness/2-radius-.16]
    ordered = sorted(range(len(points)), key=lambda i: points[i]['value'])
    # Main plates have a thinner sample outline. Keep at least 0.17 mm of paper
    # between the edge of the sample and the painted whisker.
    clearance = .40 if ink else .91
    # 贪心避让可能在一端卡住，先反向试排，全组都能放下才绘制。
    for order in (ordered, reversed(ordered)):
        occupied = {}
        for i in order:
            y = project(points[i]['value'])
            choices = offsets
            if whiskers:
                a, b, cap = whiskers
                choices = [x for x in choices if abs(x) >= radius+clearance and
                           all(math.hypot(max(abs(x)-cap, 0), y-h) >= radius+clearance for h in (a, b))]
            direction = 1 if sum(x for x, _ in occupied.values()) > 0 else -1
            choices = sorted(choices, key=lambda x: (abs(x), direction*x))
            x = next((x for x in choices if all(math.hypot(x-u, y-v) >= 2*radius+.60
                                                for u, v in occupied.values())), None)
            if x is None:
                break
            occupied[i] = (x, y)
        else:
            break
    else:
        raise CrowdedPoints('Raw points overlap. Use a wider plot, fewer categories, or separate distributions.')
    for i in ordered:
        x, y = occupied[i]
        points[i].update(x_mm=center+x, y_mm=y)
        background = '#FFFFFF'
        if column and (y-column['zero_mm'])*(y-column['end_mm']) <= 0:
            background = column['fill']
        sample_ring(art, 'Observations', key+f'-rep-{i}', center+x, y, ink, radius, background)


def category_lines(label, space):
    """在词边界拆成均衡的两行，保留全部文字。"""
    if font_width(label, S.LABEL, False) <= space:
        return [label]
    words = label.split()
    pairs = [(' '.join(words[:i]), ' '.join(words[i:])) for i in range(1, len(words))]
    longest = lambda pair: max(font_width(line, S.LABEL, False) for line in pair)
    if pairs and longest(best := min(pairs, key=longest)) <= space:
        return best
    raise ValueError('Category label needs more room. Shorten it, use --horizontal or --width 180.')


def estimate_label(row, error, digits):
    """从原始重复值求误差，避免从绝对端点相减时损失精度。"""
    values = [p['value'] for p in row['points']]
    radius = error_radius(values, error)
    parts = []
    for value in (row['value'], radius):
        text = f'{value:.{digits}f}'
        if value and not float(text):
            raise ValueError('A nonzero estimate would read as zero. Increase --estimate-digits or rescale.')
        parts.append(text.replace('-', '−'))
    # 放在最远的原始观测和端帽之外。均值为零时读数置于上方。
    limit = (max(row['upper'], max(values)) if row['value'] >= 0 else
             min(row['lower'], min(values)))
    row.update(n=len(values), error_radius=radius, estimate=' ± '.join(parts), estimate_limit=limit)
    return font_width(row['estimate'], S.READOUT, False)


def _color_roles(data, series, mapping=None):
    if series != ['']:
        return series, False
    labels = list(dict.fromkeys(r['category'] for r in data))
    if not data[0]['points']:
        # A category key remains valid when a value crosses zero. A direction key
        # remains valid when filtering leaves observations on only one side.
        directional = (not set(labels).issubset(mapping['colors']) if mapping
                       else any(r['value'] < 0 for r in data))
        if directional:
            return ['negative', 'positive'], True
    return labels, False


def plan(data, series, blocks, unit, palette, width, horizontal, error, interval, estimate_digits=None,
         edition='detail', strict_colors=False, *, mapping=None):
    categories_only = series == ['']
    labels, signed = _color_roles(data, series, mapping)
    if signed and (mapping or palette is None or len(pool(palette)) != 1):
        if mapping:
            palette, _ = signed_selection(mapping=mapping)
        palette, shades, _ = signed_scale(palette, strict=strict_colors, bars=True)
    elif mapping:
        palette = mapping['palette']
        shades = [mapping['colors'][label] for label in labels]
    elif categories_only and palette is not None and len(pool(palette)) == 1:
        palette, shades = resolve(palette, 1)
    elif categories_only and (palette is None or ',' not in palette):
        palette, shades = resolve(palette, 1, labels=[unit])
    else:
        palette, shades = resolve(palette, len(labels), labels=labels)
    if categories_only and not signed and not mapping and len(shades) > 1:
        mapping = dict(palette=palette, colors=dict(zip(labels, shades, strict=True)))
    # 全图与图例共用同一半径。密集的小样本先重排，再考虑分面。
    radii = (1., .9, .8, POINT_RADIUS, .62, .56) if edition == 'main' else (POINT_RADIUS, .62, .56)
    for radius in radii:
        try:
            return _plan(data, series, blocks, unit, palette, width, horizontal, error, interval,
                         estimate_digits, edition, strict_colors, radius, mapping, shades, signed)
        except CrowdedPoints:
            if radius == .56:
                raise


def _plan(data, series, blocks, unit, palette, width, horizontal, error, interval,
          estimate_digits, edition, strict_colors, radius, mapping, shades, signed):
    if edition not in ('main', 'detail') or type(strict_colors) is not bool:
        raise ValueError('Use --edition main or detail, optionally with --strict-colors')
    main = edition == 'main'
    art = Artwork(palette)
    if strict_colors:
        art.rules['strict_colors'] = True
    k = len(series)
    categories = len(data) // k
    raw = bool(data[0]['points'])
    bounds = not raw and data[0]['lower'] is not None
    estimates = estimate_digits is not None
    if estimates and (type(estimate_digits) is not int or estimate_digits not in range(5)
                      or not raw or horizontal or error not in ('sd', 'sem') or interval is not None):
        raise ValueError('--estimate-digits 0–4 requires vertical replicate bars and --error sd or sem')
    if bool(interval) != bounds:
        raise ValueError('For lower,upper supply --interval with the interval definition, e.g. "95% CI"')
    if raw and horizontal:
        raise ValueError('Use vertical bars for raw observations')
    categories_only = series == ['']
    if mapping:
        art.rules['color_key'] = mapping
    art.rules['inks'] = shades
    context = {}
    if mapping and 'highlight' in mapping and not categories_only:
        others = [s for s in series if s != mapping['highlight']]
        if len(others) > 1 and strict_colors:
            raise ValueError('Several background series need different tints. Use a distinct --color-map with strict colours')
        # Equal swatches would leave the legend ambiguous. Reuse the same levels in the key.
        levels = {1: (60,), 2: (40, 80), 3: (25, 60, 100)}[len(others)]
        context = dict(zip(others, levels))

    def column_ink(ink, label):
        if mapping and 'highlight' in mapping:
            if label != mapping['highlight']:
                part = context.get(label, 60)
                return ink if part == 100 else tint(art.rules, ink, part)
            return tint(art.rules, ink, 80) if raw and main else ink
        if not main:
            return ink
        return tint(art.rules, ink, 40 if raw else 80)

    have_groups = bool(next(iter(blocks)))
    ticks = scale(data, symmetric=horizontal)
    # Fit the data first. An explicit column width always wins.
    if width is None and main and not horizontal and not estimates and len(data) > 6:
        if raw:
            width = min(180, max(89, math.ceil(12 + (k*10.5 + k-1 + 5.25) * categories
                                                + 8 * (len(blocks)-1))))
        else:
            width = min(180, max(132, math.ceil(12 + len(data) * 4.25)))
    width = width or (89 if horizontal or len(data) <= 6 else 180)
    counts = {len(r['points']) for r in data}
    shared_n = raw and len(counts) == 1
    labels = series if series != [''] else []
    if main and raw and not categories_only:
        # 每个系列跨类别的样本量都固定时，读者只需在图例核对一次。
        by_series = [{len(r['points']) for r in data if r['series'] == label} for label in series]
        shared_n = all(len(ns) == 1 for ns in by_series)
        if shared_n:
            labels = [f'{label} (n = {next(iter(ns))})' for label, ns in zip(labels, by_series)]
    title = plain(unit)
    if raw:
        title += {'sd': ' · Mean ± SD', 'sem': ' · Mean ± SEM', 'none': ' · Mean'}[error]
        if shared_n and not main:
            title += f" (n = {next(iter(counts))} per bar)"
    if bounds:
        title += ' · ' + plain(interval)
    bottom_unit = main and horizontal and font_width(title, S.HEADING, False) < width * .58
    if not bottom_unit:
        art.text('unit', 2., 5., title, width - 4., True, ha='left', size=S.HEADING)
    top = 2. if bottom_unit and not labels else 10.
    if main and categories_only and shared_n:
        # No series is encoded. Keep the denominator without inventing a legend entry.
        count = f"n = {next(iter(counts))} per bar"
        span = font_width(count, S.LABEL, False)
        if width - span < 8 + font_width(title, S.HEADING, True):
            top += 6.
        art.text('shared-n', width-2., top-5.1, count, span+1., ha='right')
    if labels or (estimates and not main):
        sizes = [font_width(label, S.LABEL, False) + 10. for label in labels]
        sample_width = font_width('Sample', S.LABEL, False) + 8. if estimates and not main else 0.
        start = width - sum(sizes) - sample_width
        if start < 2:
            raise ValueError('Shorten the series labels or increase --width')
        if not bottom_unit and start < 8 + font_width(title, S.HEADING, True):
            top += 6.
        y = top - 5.1
        if sample_width:
            sample_ring(art, 'Legend', 'sample-key', start+1., y-1., radius=radius)
            art.text('sample-label', start+3.2, y, 'Sample', sample_width-4., ha='left')
            start += sample_width
        for i, label in enumerate(labels):
            if main or context:
                key_box = [(start, y-2.45), (start+4.6, y-2.45), (start+4.6, y+.45), (start, y+.45)]
                key_fill = column_ink(shades[i], series[i])
                art.shape('Legend', f'key-{i}', key_box, key_fill, stroke='none')
                if raw and main:
                    sample_ring(art, 'Legend', f'sample-key-{i}', start+2.3, y-1., shades[i], radius, key_fill)
            else:
                art.box('Legend', f'key-{i}', start+2.3, 4.6, y-2.35, y+.3, shades[i])
            art.text(f'series-{i}', start+6., y, label, sizes[i]-8., ha='left')
            start += sizes[i]
    # Reserve fixed physical space for end labels outside the numeric scale.
    numeric_width = max(font_width(fmt(x), S.LABEL, False) for x in ticks)
    category_width = max(font_width(r['category'], S.LABEL, False) for r in data)
    block_gap = .75 / (k + .5) if main else .32
    show_sign = signed or (categories_only and not raw and any(r['value'] < 0 for r in data))
    readout = lambda v: ('+' if main and show_sign and horizontal and v > 0 else '') + fmt(v)
    names = {r['category']: [r['category']] for r in data}
    if main:
        space = .34*width if horizontal else (width-5.8-numeric_width)/(categories+block_gap*(len(blocks)-1))-1.
        names = {name: category_lines(name, space) for name in names}
        category_width = max(font_width(line, S.LABEL, False) for lines in names.values() for line in lines)
    # 按最终字号量宽，双行标签保留基线净距。
    extra = 4.3 if any(len(lines) > 1 for lines in names.values()) else 0.
    if horizontal:
        label_pad = max(font_width(readout(r['value']), S.LABEL, False) for r in data) + 3
        if have_groups:
            raise ValueError('Use vertical columns for multiple category blocks')
        left = category_width + 4 + (label_pad if ticks[0] < 0 else numeric_width/2)
        right = width - (label_pad if ticks[-1] > 0 or any(r['value'] == 0 for r in data)
                         else numeric_width/2 + 2)
        if (right-left)/(len(ticks)-1) < numeric_width+1.:
            raise ValueError('Increase --width for long labels or tick marks')
        pitch = max(6.45+extra, 4.4*k+1.7) if main else max(8., 5.*k+2.)
        bottom = top + pitch * categories
        height = bottom + (13.5 if bottom_unit else 8.)
        if bottom_unit:
            art.text('unit', (left+right)/2, bottom+10.6, title, min(left+right, 2*width-left-right)-4,
                     size=S.HEADING)
        if height > 240:
            raise ValueError('Too many rows. Split into smaller figures.')
        start, end = left, right
        origin = top
    else:
        left, right = numeric_width + 4., width - 1.8
        pitch = (right-left) / (categories + block_gap * (len(blocks)-1))
        if category_width > pitch-1:
            raise ValueError('Use shorter category labels, --horizontal or --width 180')
        top += .5 if raw or main else 2.1
        depth = 43 if width == 89 else (60 if raw else 53)
        if main:
            depth = (43 if raw else 39) if width == 89 else (76 if raw and not estimates else 58 if raw else 43)
        if main and raw and not estimates and width == 89 and k == 1 and radius <= .8:
            # Give dense observations a little more height before shrinking the dots again.
            depth = 51
        if estimates:
            widest = max(estimate_label(r, error, estimate_digits) for r in data)
            high = max(r['estimate_limit'] for r in data)
            headroom = depth * (ticks[-1]-high) / (ticks[-1]-ticks[0])
            top += max(0., 2. - headroom)
        bottom = top + depth
        height = bottom + (12 if ticks[0] < 0 else 8) + 7 * have_groups + 5 * (raw and not shared_n) + extra
        start, end = bottom, top
        origin = left
    project = lambda x: start + (end-start) * ((x-ticks[0])/(ticks[-1]-ticks[0]))
    xy = (lambda c, v: (v, c)) if horizontal else (lambda c, v: (c, v))
    zero = project(0.)
    edge = [(left, bottom), (right, bottom)] if horizontal else [(left, top), (left, bottom)]
    art.shape('Scale', 'axis', edge, lw=.6)
    for i, tick in enumerate(ticks):
        pos = project(tick)
        if horizontal:
            pts = [(pos, bottom), (pos, bottom + 1.)]
            art.text(f'lab-{i}', pos, bottom+5., fmt(tick), numeric_width+.5)
        else:
            pts = [(left - 1.1, pos), (left, pos)]
            art.text(f'lab-{i}', left - 2.3, pos+.95, fmt(tick), numeric_width+.5, ha='right')
        art.shape('Scale', f'tick-{i}', pts, lw=.53)
    thickness = min(13., pitch/(k+.45)*.91)
    sparse = main and not horizontal and width == 89 and 2 <= len(data) <= 4 and categories <= 3
    if main:
        # 单栏少量柱按总数设 16、15、14 mm 上限。优先为逐柱读数和相邻误差线留位。
        limit = 12.5 if raw else 10.
        if sparse:
            room = 18. - len(data)
            if estimates and k > 1:
                room = min(room, pitch/k-2.)
            limit = max(limit, room)
        thickness = (min(3.35, pitch/(k+.45)*.80) if horizontal else
                     min(limit, pitch/(k+.5+.095*(k-1))))
    if main and raw and width == 89 and k == 1 and categories >= 4 and not estimates:
        thickness = min(15., pitch*.75)
    if thickness < 2.3:
        raise ValueError('Bars would be too narrow. Use a wider plot or split the categories.')
    if main:
        spacing = thickness + min(1., thickness*.095)
    if estimates:
        spacing = max(thickness+2., widest+1.6)
        if pitch - (k-1)*spacing < max(widest, thickness)+1.8:
            raise ValueError('Estimate labels would overlap. Increase --width, reduce --estimate-digits '
                             'or split the categories.')
    # 单系列仅向内移动少量空隙，保留整条横轴、长类名和统计标注。
    inset_centers = 0.
    if sparse and k == 1 and not have_groups:
        occupied = max(thickness, category_width+1., widest+1.8 if estimates else 0.)
        inset_centers = min(2., max(0., pitch-occupied)*.12)
    pending = []
    if not horizontal and have_groups:
        u = left
        inset = (pitch - (k-1)*spacing - thickness)/2 if main else 1.3
        for idx, (group, count) in enumerate(blocks.items()):
            v = u+count*pitch
            art.shape('Category blocks', f'block-{idx}', [(u+inset, height-6.9), (v-inset, height-6.9)], lw=.55)
            art.text(f'group-{idx}', (u+v)/2, height-2.4, group, v-u-3, True)
            u = v+block_gap*pitch
    small = []
    for i, r in enumerate(data):
        row, j = divmod(i, k)
        key = f'bar-{row}-{j}'
        offset = block_gap*list(blocks).index(r['group'])
        middle = origin + pitch * (row + .5 + offset)
        if inset_centers:
            middle += inset_centers * (1 - 2 * row/(categories-1))
        delta = j - (k-1)/2
        center = middle + (delta * spacing if estimates or main else delta * thickness/.91)
        value = r['value']
        at = project(value)
        if signed:
            ink = shades[0 if value < 0 else -1]
        elif mapping and categories_only:
            ink = mapping['colors'][r['category']]
        else:
            ink = shades[j]
        color = column_ink(ink, r['category'] if categories_only else r['series'])
        r.update(key=key, center_mm=center, zero_mm=zero, end_mm=at, width_mm=thickness, fill=color)
        if main and raw:
            r.update(n=len(r['points']), point_fill=ink)
        if raw and (main or radius != POINT_RADIUS):
            r['point_radius_mm'] = radius
        if j == 0:
            lines = names[r['category']]
            for line_no, label in enumerate(lines):
                tag = f'cat-{row}' + ('-continued' if line_no else '')
                if horizontal:
                    y = middle+.95 + (line_no-(len(lines)-1)/2)*extra
                    art.text(tag, category_width+1.8, y, label, category_width+.5, ha='right')
                else:
                    y = height-3.-7*have_groups-extra+line_no*extra
                    art.text(tag, middle, y, label, pitch-.6)
        if value != 0:
            a, b = center - thickness / 2, center + thickness / 2
            art.shape('Columns', key, [xy(a,zero), xy(b,zero), xy(b,at), xy(a,at)], color, .50,
                      stroke='none' if main else '#000000')
            if abs(at-zero) < .55:
                small.append(key)
        whiskers = None
        side = 1 if value >= 0 else -1
        tip = at
        if r['lower'] is not None:
            lo, hi = project(r['lower']), project(r['upper'])
            cap = min(1.25 if raw else 1.65, thickness*.23)
            if main:
                cap = thickness*.25
            whiskers = (lo, hi, cap)
            tip = hi if side > 0 else lo
            if lo != hi:
                pen = .68 if main else .62
                art.shape('Intervals', key+'-range', [xy(center,lo), xy(center,hi)], lw=pen)
                # A whisker may cross either end of the bar. Reverse only the covered segment.
                bar_lo, bar_hi = sorted((at, zero))
                inner_lo, inner_hi = max(bar_lo, min(lo,hi)), min(bar_hi, max(lo,hi))
                contrast = foreground(color)
                if contrast == '#FFFFFF' and inner_lo < inner_hi:
                    art.shape('Intervals', key+'-range-inside', [xy(center,inner_lo), xy(center,inner_hi)],
                              lw=pen, stroke=contrast)
                for sub, v in [('lo',lo), ('hi',hi)]:
                    art.shape('Intervals', key+'-'+sub, [xy(center-cap,v),xy(center+cap,v)],
                              lw=.65 if main else .6, stroke=contrast if bar_lo < v < bar_hi else '#000000')
        if raw:
            if estimates:
                y = project(r['estimate_limit']) + (-2.5 if side > 0 else 4.4)
                r['estimate_y_mm'] = y
                art.text(key+'-estimate', center, y, r['estimate'], widest, size=S.READOUT)
            if estimates or main:
                pending.append((r, None if r['lower'] == r['upper'] else whiskers))
            else:
                scatter(art, key, r['points'], project, center, thickness, whiskers, radius=radius)
            if not shared_n:
                art.text(key+'-n', center, height-8.-7*have_groups-extra, f"n={len(r['points'])}", thickness, size=S.READOUT)
        elif horizontal:
            # Label only on white, and retain explicit signs. Light series inks stay off small type.
            text_ink = (ink if main and signed and value and 1.05/(luminance(ink)+.05) >= 4.5
                        else '#000000')
            art.text(key+'-number', tip+1.4*side, center+.95, readout(value), label_pad-2.,
                     ha='left' if side > 0 else 'right', ink=text_ink)
        elif not main or not value:
            art.text(key+'-number', center, tip-1.6 if side > 0 else tip+3.65,
                     fmt(value), min(pitch,thickness/.91)-.3, size=S.READOUT)
    art.shape('Baseline', 'zero', [xy(origin,zero), xy(bottom if horizontal else right,zero)], lw=.65)
    # 首柱可能为零。所有柱与基线绘完后再叠点，避免后绘的柱或基线盖住圆点。
    for r, whiskers in pending:
        scatter(art, r['key'], r['points'], project, r['center_mm'], thickness, whiskers,
                r.get('point_fill') if main else None, radius, column=r)
    return art, width, height, ticks, small


def render(path, name, unit, *, palette=None, width=None, horizontal=False, error=None, interval=None,
           estimate_digits=None, edition='main', strict_colors=False, color_map=None, highlight=None):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,59}', name) or PureWindowsPath(name).is_reserved():
        raise ValueError('Choose a simple file stem without path separators')
    source_digest = S.sha(path)
    data, series, blocks = read_bars(path, error)
    if S.sha(path) != source_digest:
        raise ValueError('Input changed during reading. Use a stable copy.')
    labels, signed = _color_roles(data, series)
    if signed and highlight is not None:
        raise ValueError('Use negative/positive direction inks for signed summaries without a highlight')
    if color_map is not None and series == [''] and not data[0]['points']:
        labels = []  # plan() resolves either category names or signed roles from the same file.
    mapping = group_colors(labels, palette, color_map, highlight)
    if width not in (None, 89, 180):
        raise ValueError('Use an 89 or 180 mm width')
    S.defaults()
    art, w, h, ticks, tiny = plan(data, series, blocks, unit, palette, width, horizontal, error,
                                  interval, estimate_digits, edition, strict_colors, mapping=mapping)
    panel = ('', 0, 0, w, h, art.paint(0), art.paint(1))
    report = S.assemble_checked(name,w,h,[panel],rules=art.rules)
    pdf = Path('figures')/(name+'.pdf')
    layout = layout_guard.check(pdf,pdf.with_suffix('.svg'),w)
    audit = dict(source_sha256=source_digest, script_sha256=S.sha(__file__), size_mm=[w,h],
                 unit=unit, palette=art.rules['palette'], inks=art.rules['inks'],
                 horizontal=horizontal, error=error, interval=interval,
                 ticks=ticks, short_bars=tiny, series=series, rows=data,
                 figures={ext:S.sha(pdf.with_suffix('.'+ext)) for ext in ('pdf','svg','png')})
    if estimate_digits is not None:
        audit['estimate_digits'] = estimate_digits
    if 'color_key' in art.rules:
        audit['color_key'] = art.rules['color_key']
    audit.update(edition=edition, strict_colors=strict_colors, tints=art.rules.get('tints', {}))
    for suffix, obj in [('layout',layout), ('bars',audit)]:
        (Path('lab-notebook')/f'{name}-{suffix}.json').write_text(
            json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n',encoding='utf8')
    if not layout['ok'] or layout['review']:
        raise ValueError(f'Review lab-notebook/{name}-layout.json and adjust labels or width')
    if tiny:
        print('Inspect sub-0.55 mm bars at final size:', ', '.join(tiny))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--name', default='bars')
    parser.add_argument('--unit', required=True)
    parser.add_argument('--palette', help='Card name or original HEX values separated by commas')
    parser.add_argument('--color-map', type=Path, help='Map series, categories or negative/positive directions')
    parser.add_argument('--highlight', help='Emphasize one series or category. Explicit inks are background,accent')
    parser.add_argument('--width', type=int, choices=(89,180))
    parser.add_argument('--horizontal',action='store_true')
    parser.add_argument('--edition', choices=('main', 'detail'), default=argparse.SUPPRESS,
                        help='默认 main 侧重比较，detail 保留逐项读数与原版布局')
    parser.add_argument('--strict-colors', action='store_true', help='仅使用指定色卡原色及黑白')
    parser.add_argument('--interval',help='Label for supplied lower and upper endpoints')
    parser.add_argument('--error',choices=('sd','sem','none'),help='Required only for raw replicate IDs')
    parser.add_argument('--estimate-digits', type=int, choices=range(5),
                        help='标注逐柱均值 ± SD 或 SEM 的小数位数，并加入原始点图例')
    args = vars(parser.parse_args())
    source = args.pop('csv')
    try:
        report = render(source, **args)
    except (OSError, csv.Error, ValueError) as exc:
        parser.error(str(exc))
    print(args['name'], report['bindings_verified'], 'verified')


if __name__ == '__main__':
    main()
