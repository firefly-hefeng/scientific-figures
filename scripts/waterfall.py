"""Ordered additive waterfall, in the original units, at 180 mm.

Run from the output directory:
    python /path/to/scripts/waterfall.py data.csv --name A03 --unit "Energy (Wh)"

UTF-8 CSV header: label,kind,value. Start, subtotal and end are signed levels,
not additions. Each change is a signed increment. Put subtotals only between
changes. Use 3–12 rows and short, plain labels. No inferred totals or missing
values. A small triangle marks direction at steps below 0.7 mm. A hollow
diamond marks zero change and a filled diamond marks a zero level. A leading
≈ flags rounded readouts. The ledger preserves exact decimal values.
"""
import argparse
import csv
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from decimal import Decimal, localcontext, ROUND_FLOOR, ROUND_CEILING
from pathlib import Path, PureWindowsPath

from matplotlib.textpath import TextToPath

import studio as S
import layout_guard
from palettes import luminance, resolve_roles
from style_guard import NUMBER

WIDTH, HEIGHT = 180, 84
LEFT, RIGHT, TOP, BOTTOM = 18, 179, 12, 64
BLACK = '#000000'
ZERO = Decimal(0)


@dataclass(frozen=True)
class Step:
    label: str
    kind: str
    value: Decimal
    base: Decimal
    total: Decimal


def plain(text):
    # Single-line, plain editable text. No TeX, invisible controls or padding.
    if not text or text != ' '.join(text.split()) or not text.isprintable() or '$' in text:
        raise ValueError('Use short plain labels without math markup or repeated spaces')
    return text


def read_steps(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        reader = csv.reader(f, strict=True)
        if next(reader, None) != ['label', 'kind', 'value']:
            raise ValueError('Expected CSV header label,kind,value')
        rows = list(reader)
    if not 3 <= len(rows) <= 12 or any(len(r) != 3 for r in rows):
        raise ValueError('Use 3–12 rows, exactly three fields each, no empty records')
    kinds = ' '.join(row[1] for row in rows)
    if not re.fullmatch(r'start change(?: (?:subtotal )?change)* end', kinds):
        raise ValueError('Expected start, one or more changes, end. Put subtotal only between changes')
    steps = []
    # Each input lies between 10^-100 and 10^100 in resolution / magnitude.
    # At most 12 such terms have fewer than 204 significant digits in their sum.
    with localcontext() as ctx:
        ctx.prec = 220
        total = ZERO
        for n, (label, kind, raw) in enumerate(rows, 2):
            if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,3})?', raw, re.ASCII):
                raise ValueError(f'Row {n}: use a finite decimal without thousands separators')
            value = Decimal(raw)
            if len(value.as_tuple().digits) > 40 or value.as_tuple().exponent < -100 or value.adjusted() > 100:
                raise ValueError(f'Row {n}: rescale to at most 40 digits, powers −100 through 100')
            value = value or ZERO
            base = total if kind == 'change' else ZERO
            if kind in ('subtotal', 'end') and total != value:
                raise ValueError(f'Row {n}: {kind} {value} differs from running total {total}')
            total = base + value
            steps.append(Step(plain(label), kind, value, base, total))
    return steps


def scale(steps):
    levels = [ZERO] + [s.total for s in steps]
    low, high = min(levels), max(levels)
    if high == low:
        low, high = Decimal(-1), Decimal(1)
    target = (high - low) / 6
    power = Decimal(1).scaleb(target.adjusted())
    tick = next(power * x for x in (1, 2, Decimal('2.5'), 5, 10) if power * x >= target)
    first = int((low / tick).to_integral_value(rounding=ROUND_FLOOR))
    last = int((high / tick).to_integral_value(rounding=ROUND_CEILING))
    ticks = [tick * i for i in range(first, last + 1)]

    def y(level):
        return BOTTOM - (BOTTOM - TOP) * float((level - ticks[0]) / (ticks[-1] - ticks[0]))
    return ticks, y


def font_width(label, size, bold):
    prop = S.mpl.font_manager.FontProperties(size=size, weight='bold' if bold else 'normal')
    font = S.mpl.font_manager.get_font(S.mpl.font_manager.findfont(prop))
    if any(not font.get_char_index(ord(c)) for c in label):
        raise ValueError(f'Font cannot display {label!r}. Use labels supported by the local sans font')
    # Match vector advances. Screen hinting at 72 dpi distorts small labels.
    return TextToPath().get_text_width_height_descent(label, prop, False)[0] / S.mm


def display(value, width, signed=False, bold=False):
    """Retain the exact number if possible. Flag shortened numbers explicitly."""
    prefix = '+' if signed and value > 0 else ''
    number = value.normalize() if value else ZERO
    forms = [format(number, 'f'), format(number, 'E')]
    for precision in (6, 5, 4, 3, 2):
        forms.append(format(number, f'.{precision}g'))
    for form in forms:
        mark = '' if Decimal(form) == value else '≈'
        label = (mark + prefix + form.lower().replace('e+', 'e')).replace('-', '−')
        if font_width(label, S.LABEL, bold) <= width:
            return label
    raise ValueError(f'Rescale the data or reduce the number of rows to fit {value}')


def paper_edge(fill, span_mm, default='none'):
    """Outline pale faces on paper. Leave sub-0.45 mm marks at their true extent."""
    # 2:1 is a drawing cue for broad fills, never a reason to discard an ink.
    return BLACK if abs(span_mm) >= .45 and 1.05/(luminance(fill)+.05) < 2 else default


class Artwork:
    """Plan all text, paths and their physical anchors before rendering."""
    def __init__(self, palette):
        self.layers = [{}, {}]
        self.rules = dict(palette=palette, labels=Counter(), numbers=0, numeric_values=[],
                          bindings={}, appearance={}, images=[])

    def add(self, part, group, key, binding, style, draw):
        uid = f'item0_item{part}_{key}'
        self.rules['bindings'][uid] = binding
        self.rules['appearance'][uid] = style
        self.layers[part].setdefault(group, []).append(draw)

    def paint(self, part):
        def render(panel):
            for name, objects in self.layers[part].items():
                layer = panel.layer(name)
                for draw in objects:
                    draw(layer)
        return render

    def text(self, key, x, y, label, width, bold=False, ha='center', size=S.LABEL, *, ink=BLACK):
        if font_width(label, size, bold) > width:
            raise ValueError(f'Shorten {label!r} or reduce the number of rows')
        if NUMBER.fullmatch(label):
            self.rules['numbers'] += 1
            self.rules['numeric_values'].append(label)
        else:
            self.rules['labels'][label] += 1
        style = {'font-size': size}
        if ink != BLACK:  # Matplotlib omits the default black fill in SVG.
            style['fill'] = ink
        self.add(1, 'Labels and values', key, dict(text=label, at=[x*S.mm, y*S.mm]),
                 style, lambda a: a.text(x, y, label, ha=ha, va='baseline', color=ink,
                 fontsize=size, weight='bold' if bold else 'normal', gid=key, parse_math=False))

    def shape(self, group, key, pts, fill=None, lw=.45, stroke=BLACK):
        pen = {'stroke': stroke}
        if stroke != 'none':
            pen['stroke-width'] = lw
        if fill:
            pen['fill'] = fill
            def draw(ax):
                # Polygon drops the last corner if two levels become identical
                # at float precision. Always specify all corners and CLOSEPOLY.
                outline = S.Path2(pts + [pts[0]], closed=True)
                ax.add_patch(S.PathPatch(outline, facecolor=fill, edgecolor=stroke,
                                         linewidth=lw, gid=key, zorder=3))
        else:
            def draw(ax):
                ax.plot(*zip(*pts), lw=lw, color=stroke, solid_capstyle='butt', gid=key)
        self.add(0, group, key, dict(points=[[x*S.mm, y*S.mm] for x, y in pts]), pen, draw)

    def box(self, group, key, x, width, first, last, color):
        a, b = x - width/2, x + width/2
        self.shape(group, key, [(a, first), (b, first), (b, last), (a, last)], color)


def plan(steps, unit, palette=None, *, color_map=None):
    palette, (total, plus, minus), mapping = resolve_roles(palette, ('balance', 'increase', 'decrease'), color_map)
    art = Artwork(palette)
    if mapping:
        art.rules['color_key'] = mapping
    ticks, y = scale(steps)
    pitch = (RIGHT - LEFT) / len(steps)
    width = min(pitch * .65, 19)
    available = pitch - 1.8
    art.text('unit', 2, 5.8, plain(unit), 78, True, 'left', S.HEADING)
    keys = [('Balance', total)]
    for name, ink, sign in [('Increase', plus, 1), ('Decrease', minus, -1)]:
        if any(s.kind == 'change' and s.value * sign > 0 for s in steps):
            keys.append((name, ink))
    for j, (name, ink) in enumerate(keys):
        x = 178 - (len(keys) - j) * 24
        art.box('Key', 'key-' + name, x, 4.5, 3.1, 5.9, ink)
        art.text('key-label-' + name, x+3.8, 5.5, name, 18, ha='left')
    art.shape('Scale', 'axis', [(LEFT, TOP), (LEFT, BOTTOM)], lw=.58)
    art.shape('Scale', 'zero', [(LEFT, y(ZERO)), (RIGHT, y(ZERO))], lw=.58)
    for i, val in enumerate(ticks):
        art.shape('Scale', f'tick-{i}', [(LEFT-1, y(val)), (LEFT, y(val))], lw=.52)
        art.text(f'tick-label-{i}', LEFT-2.3, y(val)+.95, display(val, 14), 14, ha='right')
    art.shape('Ledger', 'divider', [(1.7, 72.5), (RIGHT, 72.5)], lw=.5)
    art.text('delta-label', 1.9, 77.1, 'Change', 15, ha='left')
    art.text('balance-label', 1.9, 82, 'Balance', 15, True, 'left')
    records = []
    for i, row in enumerate(steps):
        x = LEFT + pitch * (i+.5)
        key = f'step-{i+1:02}'
        a, b = y(row.base), y(row.total)
        level = row.kind != 'change'
        ink = total if level else plus if row.value > 0 else minus
        if i:
            at = y(steps[i-1].total)
            art.shape('Links', key+'-link', [(x-pitch+width/2, at), (x-width/2, at)], lw=.46)
        marker = None
        if row.value:
            art.box('Balances' if level else 'Changes', key+'-bar', x, width, a, b, ink)
            if abs(a-b) < .7:
                # Apex points away from the step. Size is in mm, never in data units.
                d = 1 if row.value > 0 else -1
                art.shape('Markers', key+'-direction',
                          [(x-1, b-d*.7), (x+1, b-d*.7), (x, b-d*2.3)], ink)
                marker = 'up' if d > 0 else 'down'
        else:
            art.shape('Markers', key+'-level', [(x-width/2, b), (x+width/2, b)], lw=.6)
            art.shape('Markers', key+'-zero', [(x-1, b), (x, b-1), (x+1, b), (x, b+1)],
                      total if level else '#FFFFFF')
            marker = 'zero'
        art.text(key+'-label', x, 70.4, row.label, available, level)
        change = '–' if level else display(row.value, available, signed=True)
        balance = display(row.total, available, bold=level)
        art.text(key+'-change', x, 77.1, change, available)
        art.text(key+'-balance', x, 82, balance, available, level)
        records.append(dict(**asdict(row), x_mm=x, start_y_mm=a, end_y_mm=b,
                            marker=marker, change_text=change, balance_text=balance))
    return art, records


def waterfall(path, name, unit, palette=None, *, color_map=None):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,59}', name) or PureWindowsPath(name).is_reserved():
        raise ValueError('Choose a simple file stem without path separators')
    steps = read_steps(path)
    S.defaults()
    with localcontext() as ctx:
        ctx.prec = 220
        art, ledger = plan(steps, unit, palette, color_map=color_map)
    panel = ('', 0, 0, WIDTH, HEIGHT, art.paint(0), art.paint(1))
    report = S.assemble_checked(name, WIDTH, HEIGHT, [panel], rules=art.rules)
    pdf = Path('figures') / (name + '.pdf')
    layout = layout_guard.check(pdf, pdf.with_suffix('.svg'), WIDTH)
    evidence = dict(unit=unit, palette=art.rules['palette'], source_sha256=S.sha(path), script_sha256=S.sha(__file__),
                    figure_sha256={ext: S.sha(pdf.with_suffix(ext)) for ext in ['.pdf', '.svg', '.png']},
                    matplotlib=S.mpl.__version__, rows=ledger)
    if 'color_key' in art.rules:
        evidence['color_key'] = art.rules['color_key']
    for suffix, data in [('layout', layout), ('ledger', evidence)]:
        (Path('lab-notebook') / f'{name}-{suffix}.json').write_text(
            json.dumps(data, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf8')
    if not layout['ok']:
        raise ValueError(f'Inspect lab-notebook/{name}-layout.json and shorten labels or rescale the data')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--name', required=True)
    parser.add_argument('--unit', required=True)
    parser.add_argument('--palette', help='Card name or comma-separated HEX values for balance, increase, decrease')
    parser.add_argument('--color-map', type=Path, help='JSON colour key for balance, increase and decrease')
    args = parser.parse_args()
    try:
        report = waterfall(args.csv, args.name, args.unit, args.palette, color_map=args.color_map)
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
    print(args.name, 'bindings', report['bindings_verified'], 'appearance', report['appearance_verified'])


if __name__ == '__main__':
    main()
