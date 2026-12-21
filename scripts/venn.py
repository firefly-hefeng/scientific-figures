"""Draw a two- or three-set Venn diagram and union coverage from id + 2 or 3 binary columns."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import hashlib
import io
import json
import math
from pathlib import Path
import platform
import re

from lxml import etree as ET
import layout_guard
from palettes import resolve_roles
import studio
import style_guard

# Coordinates in mm, origin at upper left. All circles have the same radius.
SPLIT = 84
CENTERS = {2: [(27, 32), (57, 32)],
           3: [(29, 28), (55, 28), (42, 28 + 13 * math.sqrt(3))]}
RADIUS = 22
RING_PT, EDGE_PT = 1.7, .4
REGIONS = {2: {'10': (17, 32), '01': (67, 32), '11': (42, 32)},
           3: {'100': (16, 27), '010': (68, 27), '001': (42, 61),
               '110': (42, 19), '101': (27.5, 44), '011': (56.5, 44), '111': (42, 35.5)}}
BLACK, WHITE = '#000000', '#FFFFFF'


@dataclass(frozen=True)
class Census:
    names: tuple
    counts: dict
    source_sha256: str

    @property
    def regions(self):
        return REGIONS[len(self.names)]

    @property
    def union(self):
        return sum(self.counts[m] for m in self.regions)

    def summary(self):
        records = []
        for i, label in enumerate(self.names):
            total = sum(self.counts[m] for m in self.regions if m[i] == '1')
            unique = self.counts['0'*i+'1'+'0'*(len(self.names)-i-1)]
            records.append(dict(name=label, total=total, exclusive=unique, shared=total-unique,
                                fraction_of_union=total/self.union))
        return records


def read_members(path):
    """Keep IDs local to validation. Reject missing values and duplicate observations."""
    raw = Path(path).read_bytes()
    reader = csv.reader(io.StringIO(raw.decode('utf-8-sig'), newline=''), strict=True)
    header = next(reader, [])
    if len(header) not in (3, 4) or header[0] != 'id':
        raise ValueError("Expected a header 'id' followed by two or three set names")
    if len({h.casefold() for h in header}) != len(header):
        raise ValueError('Column names must be distinct ignoring case')
    if not all(re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,6}', h) for h in header[1:]):
        raise ValueError('Set names need 1–7 ASCII characters, start with a letter, then letters, digits, _ or -')
    n = len(header)-1
    counts = dict.fromkeys([*REGIONS[n], '0'*n], 0)
    seen = set()
    for row in reader:
        if len(row) != len(header) or any(not v or v.strip() != v or not v.isprintable() for v in row):
            raise ValueError(f'Line {reader.line_num}: {len(header)} nonempty fields without outer whitespace required')
        if row[0] in seen:
            raise ValueError(f'Line {reader.line_num}: duplicate id')
        seen.add(row[0])
        if any(v not in ('0', '1') for v in row[1:]):
            raise ValueError(f'Line {reader.line_num}: membership must be literal 0 or 1')
        counts[''.join(row[1:])] += 1
    data = Census(tuple(header[1:]), counts, hashlib.sha256(raw).hexdigest())
    if not data.union:
        raise ValueError('Empty union: at least one member must be in at least one set')
    if data.union > 999999:
        raise ValueError('Union larger than 999999 requires a wider numeric layout')
    return data


def point(x, y):
    return [x * studio.mm, y * studio.mm]


class Panel(studio.Panel):
    def export(self, tag, notes):
        # Panel indices are regular named text with verifiable baselines.
        super().export('', notes)


class Plan:
    """Declare artwork and rules before handing either panel to the renderer."""
    def __init__(self, index, offset, spec):
        self.index, self.offset, self.spec = index, offset, spec
        self.paths, self.words = [], []
        self.label('index', .9, 4.6, 'ab'[index], 10, 'left', True)

    def key(self, layer, name):
        return f'item{self.index}_item{layer}_{name}'

    def label(self, name, x, y, value, size=studio.LABEL, align='center', bold=False):
        value = str(value)
        if style_guard.NUMBER.fullmatch(value):
            self.spec['numbers'] += 1
            self.spec['numeric_values'].append(value)
        else:
            self.spec['labels'][value] += 1
        key = self.key(1, name)
        self.spec['bindings'][key] = dict(text=value, at=point(x+self.offset, y))
        self.spec['appearance'][key] = {'font-size': size}
        self.words.append((name, x, y, value, size, align, bold))

    def ring(self, i, center, color):
        # All sets have the same weight. Keep the two strokes independently editable.
        for name, ink, width in ((f'set-{i}-base', BLACK, RING_PT+2*EDGE_PT),
                                 (f'set-{i}', color, RING_PT)):
            self.spec['appearance'][self.key(0, name)] = {
                'fill': 'none', 'stroke': ink, 'stroke-width': width}
            self.paths.append(('Set outlines', name, studio.Circle(center, RADIUS, facecolor='none',
                                                                  edgecolor=ink, linewidth=width)))

    def path(self, layer, name, pts, color='none', lw=.55):
        key = self.key(0, name)
        self.spec['bindings'][key] = dict(points=[point(x+self.offset, y) for x, y in pts])
        self.spec['appearance'][key] = {'fill': color, 'stroke': BLACK, 'stroke-width': lw}
        self.paths.append((layer, name, studio.Polygon(pts, closed=color != 'none', facecolor=color,
                          edgecolor=BLACK, linewidth=lw, joinstyle='miter', capstyle='butt')))

    def bar(self, layer, name, x, y, width, height, color):
        if width > 0:
            self.path(layer, name, [(x, y), (x+width, y), (x+width, y+height), (x, y+height)],
                      color, .45)

    def plot(self, panel):
        axes = {}
        for layer, name, patch in self.paths:
            if layer not in axes:
                axes[layer] = panel.layer(layer)
            patch.set_gid(name)
            axes[layer].add_patch(patch)

    def notes(self, panel):
        ax = panel.layer('Labels and counts')
        for name, x, y, value, size, align, bold in self.words:
            ax.text(x, y, value, gid=name, fontsize=size, ha=align, va='baseline',
                    fontweight='bold' if bold else 'normal', parse_math=False)

    def panel(self, width, height):
        return ('ab'[self.index], self.offset, 0, width, height, self.plot, self.notes)


def plan(data, palette=None, *, color_map=None):
    n = len(data.names)
    height = 78 if n == 3 else 61
    palette, inks, mapping = resolve_roles(palette, data.names, color_map)
    spec = dict(palette=palette, labels=Counter(), numbers=0, numeric_values=[],
                bindings={}, appearance={}, images=[])
    if mapping:
        spec['color_key'] = mapping
    a, b = Plan(0, 0, spec), Plan(1, SPLIT, spec)
    labels = [(26, 4.2), (58, 4.2), (42, 76.4)] if n == 3 else [(27, 7.6), (57, 7.6)]
    for i, (x, y) in enumerate(labels):
        a.ring(i, CENTERS[n][i], inks[i])
        a.label(f'name-{i}', x, y, data.names[i], studio.HEADING, bold=True)
    for mask, (x, y) in data.regions.items():
        a.label('region-'+mask, x, y+.94, data.counts[mask], studio.HEADING, bold=mask == '1'*n)

    b.label('union', 7, 4.6, f'Union (n = {data.union})', studio.HEADING, 'left', True)
    for i, ink in enumerate(inks):
        b.bar('Key', f'key-{i}', 44+6.6*i/n, 2.3, 6.6/n, 2.6, ink)
    b.label('single', 52.2, 4.6, 'Exclusive', align='left')
    b.bar('Key', 'key-shared', 72, 2.3, 6.6, 2.6, WHITE)
    b.label('shared', 80.3, 4.6, 'Shared', align='left')
    for x, name in [(11, 'Set'), (46, 'Share of union (%)'), (77, 'Total'), (89, 'Shared')]:
        b.label('heading-'+str(x), x, 14.7, name, studio.LABEL, bold=True)
    for i, y in enumerate([9, 18.3]):
        b.path('Scale', f'rule-{i}', [(1, y), (95, y)], lw=.53)
    for i, record in enumerate(data.summary()):
        y = 27+14.8*i
        b.label(f'row-{i}', 11, y+.94, record['name'], studio.LABEL, bold=True)
        b.label(f'total-{i}', 77, y+.94, record['total'], studio.LABEL, bold=True)
        b.label(f'shared-{i}', 89, y+.94, record['shared'], studio.LABEL)
        x = 24
        for kind, ink in [('exclusive', inks[i]), ('shared', WHITE)]:
            w = 44 * record[kind] / data.union
            b.bar('Coverage', f'bar-{kind}-{i}', x, y-2.7, w, 5.4, ink)
            x += w
    floor = 65.5 if n == 3 else 50.7
    b.path('Scale', 'axes', [(24, 21.5), (24, floor), (68, floor)], lw=.6)
    for j in range(5):
        x = 24+11*j
        b.path('Scale', f'tick-{j}', [(x, floor), (x, floor+1.2)])
        b.label(f'percent-{j}', x, floor+5.3, 25*j)
    return [a.panel(SPLIT, height), b.panel(180-SPLIT, height)], spec, height


def check_rings(svg, n):
    """Recover circles from their eight cubic segments and classify all region labels."""
    root = ET.parse(str(svg))
    rings = []
    for i, center in enumerate(CENTERS[n]):
        ring, = root.findall(f".//*[@id='item0_item0_set-{i}']")
        under, = root.findall(f".//*[@id='item0_item0_set-{i}-base']")
        path, = ring.findall('{*}path')
        base, = under.findall('{*}path')
        if (ring.getprevious() != under or base.get('d') != path.get('d')
                or base.get('transform') != path.get('transform')
                or under.get('transform') != ring.get('transform')):
            raise ValueError(f'Incorrect backing for set {i}')
        d = path.get('d').split()
        if d[0] != 'M' or d[-1] != 'z' or d.count('C') != 8:
            raise ValueError('Unexpected circle export')
        coords = [float(t)/studio.mm for t in d if t not in ('M', 'C', 'L', 'z')]
        x, y = coords[::2], coords[1::2]
        actual = [(min(x)+max(x))/2, (min(y)+max(y))/2]
        if math.dist(center, actual) > 1e-5 or any(
                abs(max(a)-min(a)-2*RADIUS) > 1e-5 for a in (x, y)):
            raise ValueError(f'Incorrect set geometry: {i}')
        rings.append(actual)
    for mask in REGIONS[n]:
        text, = root.findall(f".//*[@id='item0_item1_region-{mask}']/{{*}}text")
        anchor = (float(text.get('x'))/studio.mm, float(text.get('y'))/studio.mm-.94)
        if ''.join(str(int(math.dist(anchor, c) < RADIUS)) for c in rings) != mask:
            raise ValueError(f'Wrong label region: {mask}')
    return rings


def draw(path, name, palette=None, *, color_map=None):
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,47}', name) or re.fullmatch(
            r'(?i:con|aux|prn|nul|com[1-9]|lpt[1-9])', name):
        raise ValueError('Use a safe file stem (letters, digits, _ or -, maximum 48 characters)')
    data = read_members(path)
    panels, spec, height = plan(data, palette, color_map=color_map)
    style = studio.assemble_checked(name, 180, height, panels, Panel, rules=spec)
    master = Path('figures')/name
    svg = master.with_suffix('.svg')
    layout = layout_guard.check(master.with_suffix('.pdf'), svg, width_mm=180)
    book = Path('lab-notebook')
    (book/(name+'-layout.json')).write_text(json.dumps(layout, indent=2)+'\n', encoding='utf8')
    if not layout['ok']:
        raise ValueError(f"Layout check failed: {layout['errors']}")
    rings = check_rings(svg, len(data.names))
    summary = data.summary()
    thin = [f"{r['name']} {k}" for r in summary for k in ('exclusive', 'shared')
            if 0 < 44*r[k]/data.union < .2]
    report = dict(input_sha256=data.source_sha256, rows=sum(data.counts.values()),
                  mask_order=data.names, excluded_all_zero=data.counts['0'*len(data.names)], union=data.union,
                  disjoint_counts={m: data.counts[m] for m in data.regions}, sets=summary,
                  shared_definition='Members of this set in at least two sets, counted once per row',
                  segment_denominator='union', circle_areas='Schematic. A zero denotes an empty region even where circles overlap.',
                  centers_mm=rings,
                  radius_mm=RADIUS, palette=spec['palette'], thin_segments_under_0_2_mm=thin,
                  bindings=style['bindings_verified'], appearance=style['appearance_verified'],
                  layout_review=layout['review'], python=platform.python_version(),
                  matplotlib=studio.mpl.__version__, script_sha256=studio.sha(__file__),
                  png_sha256=studio.sha(master.with_suffix('.png')))
    if 'color_key' in spec:
        report['color_key'] = spec['color_key']
    (book/(name+'-counts.json')).write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path, help='UTF-8 CSV with unique id and two or three 0/1 columns')
    parser.add_argument('--name', default='venn', help='Output file stem in the working directory')
    parser.add_argument('--palette', help='Card name or comma-separated HEX values in set column order')
    parser.add_argument('--color-map', type=Path, help='JSON colour key by exact set name')
    args = parser.parse_args()
    try:
        report = draw(args.csv, args.name, args.palette, color_map=args.color_map)
    except (OSError, ValueError, csv.Error) as problem:
        parser.error(str(problem))
    print(f"figures/{args.name}.pdf | union {report['union']} | excluded all-zero: {report['excluded_all_zero']}")
    if report['thin_segments_under_0_2_mm']:
        print('Review thin bars:', report['thin_segments_under_0_2_mm'])
    if report['layout_review']:
        print('Review layout:', report['layout_review'])


if __name__ == '__main__':
    main()
