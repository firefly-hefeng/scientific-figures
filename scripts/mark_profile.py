"""Conservative geometry clues from a final vector PDF, independent of text and SVG IDs.

These signals describe marks, not the scientific question. Raster data, arbitrary
illustrations and ambiguous layouts are deliberately allowed to remain unknown.
"""
from collections import defaultdict
from typing import NamedTuple

import pymupdf as pdf


class Box(NamedTuple):
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def w(self):
        return self.x1 - self.x0

    @property
    def h(self):
        return self.y1 - self.y0

    @property
    def x(self):
        return (self.x0 + self.x1) / 2

    @property
    def y(self):
        return (self.y0 + self.y1) / 2

    def flip(self):
        return Box(self.y0, self.x0, self.y1, self.x1)


def _box(rect):
    # Quantize PDF conversion noise, not positions on a particular template.
    return Box(*(round(v, 2) for v in rect))


def _extent(boxes):
    return Box(min(r.x0 for r in boxes), min(r.y0 for r in boxes),
               max(r.x1 for r in boxes), max(r.y1 for r in boxes))


def _bands(values, tolerance=.08):
    """Collapse device rounding even when equal cell widths straddle a decimal boundary."""
    bands = {}
    start = None
    for v in sorted(set(values)):
        if start is None or v-start > tolerance:
            start = v
        bands[v] = start
    return bands


def _ribbons(paths, nodes):
    """Look for preserved thickness at both ends, anchored on two column nodes."""
    result = []
    for r, edges in paths:
        heights = []
        for x in (r.x0, r.x1):
            ys = [p.y for segment in edges for p in segment if abs(p.x-x) < .02]
            if not ys or max(ys)-min(ys) < .5:
                break
            mid = (max(ys)+min(ys))/2
            if not any(n.w < r.w and n.y0 <= mid <= n.y1 and
                       min(abs(x-n.x0), abs(x-n.x1)) < .2 for n in nodes):
                break
            heights.append(max(ys)-min(ys))
        if len(heights) == 2 and abs(heights[0]-heights[1]) < .1:
            result.append(r)
    return result


def _primitives(page):
    rects, filled, marks = set(), set(), set()
    horizontal, vertical, lines, density = set(), set(), set(), set()
    bands = []
    # Scale gates in page units so an embedded copy retains the same evidence.
    short = min(page.rect.width, page.rect.height)
    for d in page.get_drawings():
        items = d['items']
        fill = d.get('fill') if d.get('fill_opacity', 1) else None
        stroke = d.get('color') if d.get('stroke_opacity', 1) else None
        if not items or (fill is None and stroke is None):
            continue
        r = _box(d['rect'])
        if not page.rect.intersects(d['rect'] + (-.1, -.1, .1, .1)):
            continue
        if all(i[0] == 're' for i in items):
            rectangles = [_box(i[1]) for i in items]
        else:
            rectangles = []
        edges = [(i[1], i[2]) for i in items if i[0] == 'l']
        square = all(abs(a.x-b.x) < .02 or abs(a.y-b.y) < .02 for a,b in edges)
        if (len(edges) == len(items) == 4 and square and edges[-1][1] == edges[0][0]
                and all(a == b for (_,a),(b,_) in zip(edges, edges[1:]))):
            rectangles = [r]
        if len(items) == 1 and items[0][0] == 'qu' and items[0][1].is_rectangular:
            rectangles = [r]
        if rectangles:
            for q in rectangles:
                if min(q.w, q.h) <= .05 or (q.w > page.rect.width*.85 and q.h > page.rect.height*.85):
                    continue
                # Four white subplot backgrounds must not become a 2-by-2 heat map.
                if (not stroke and fill and min(fill) > .995 and min(q.w,q.h) > short*.14):
                    continue
                rects.add(q)
                if fill is not None and min(fill) < .995:
                    filled.add(q)
            continue
        # Circle, triangle, diamond or polygon marker. Ignore single diagonal lines.
        if (len(items) >= 2 and .55*r.h <= r.w <= 1.8*r.h and 0 < max(r.w, r.h) <= short*.16
                and (fill or any(i[0] == 'c' for i in items) or d.get('closePath'))):
            marks.add(r)
        elif fill and len(items) >= 12 and max(r.w,r.h) >= short*.1:
            density.add(r)
            if r.w >= short*.1 and len(edges) == len(items):
                bands.append((r,edges))
        elif len(edges) == len(items) and square:
            for a, b in edges:
                seg = _box(pdf.Rect(a, b).normalize())
                if seg.w > .1:
                    horizontal.add(seg)
                elif seg.h > .1:
                    vertical.add(seg)
        elif stroke and len(items) >= 2 and max(r.w,r.h) >= short*.1 and min(r.w,r.h) > .1:
            lines.add(r)
    ribbons = _ribbons(bands, filled)
    return rects, filled, marks, horizontal, vertical, lines, density-set(ribbons), ribbons


def _grid(rectangles):
    """A repeated two-dimensional lattice, not just a row of equal-height bars."""
    groups = defaultdict(list)
    # Heat maps sometimes inset highlighted or white tiles by a fraction of a point.
    widths = _bands((r.w for r in rectangles), .85)
    heights = _bands((r.h for r in rectangles), .85)
    for r in rectangles:
        groups[widths[r.w],heights[r.h]].append(r)
    cells = set()
    for group in groups.values():
        xs = sorted(set(round(r.x,1) for r in group))
        ys = sorted(set(round(r.y,1) for r in group))
        if min(len(xs), len(ys)) < 2 or len(group) < max(4, len(xs)*len(ys)*.65):
            continue
        # Avoid calling widely separated square scatter markers a matrix.
        if ((xs[-1]-xs[0]) <= 1.7*(len(xs)-1)*group[0].w
                and (ys[-1]-ys[0]) <= 1.7*(len(ys)-1)*group[0].h):
            cells.update(group)
    return cells


def _columns(rectangles):
    """Parallel fills of similar thickness sharing a baseline, including signed bars."""
    groups = defaultdict(list)
    widths = _bands(r.w for r in rectangles)
    positions = _bands(edge for r in rectangles for edge in (r.y0,r.y1))
    for r in rectangles:
        for edge in (r.y0, r.y1):
            groups[positions[edge],widths[r.w]].append(r)
    columns = set()
    for group in groups.values():
        if len({round(r.x,1) for r in group}) < 2:
            continue
        if all(.72 < r.w/r.h < 1.4 for r in group):
            continue
        # The touching swatches of a colour key have no varying data length.
        if (max(r.h for r in group)-min(r.h for r in group) < .1
                and _extent(group).w < sum(r.w for r in group)*1.04):
            continue
        columns.update(group)
    return columns


def _stacks(solids):
    """Repeated full-length bars with moving seams, independent of the chosen inks."""
    edges = _bands(x for r in solids for x in (r.x0, r.x1))
    levels = _bands(y for r in solids for y in (r.y0, r.y1))
    heights = _bands(r.h for r in solids)
    rows, groups = defaultdict(list), defaultdict(list)
    for r in solids:
        rows[levels[r.y0], levels[r.y1]].append(r)
    for row in rows.values():
        row.sort(key=lambda r: r.x0)
        if len(row) < 2 or any(abs(a.x1-b.x0) > .08 for a,b in zip(row, row[1:])):
            continue
        groups[edges[row[0].x0], edges[row[-1].x1], heights[row[0].h]].append(row)
    segments = set()
    for group in groups.values():
        # Aligned tile grids and repeated colour keys have fixed internal divisions.
        if len(group) >= 3 and len({tuple(edges[r.x1] for r in row[:-1]) for row in group}) > 1:
            segments.update(r for row in group for r in row)
    return segments


def _boxes(rectangles, strokes):
    # A median spans the box interior, unlike a whisker on a bar.
    spans = defaultdict(list)
    for s in strokes:
        spans[round(s.x0,1),round(s.x1,1)].append(s.y)
    return {r for r in rectangles if any(r.y0 < y < r.y1
            for y in spans.get((round(r.x0,1),round(r.x1,1)), ()))}


def _intervals(horizontal, vertical, marks, bars, boxes, density, short):
    # Find collinear point + interval pairs, with or without end caps. End caps
    # alone count only in pairs. Do not promote an overlaid bar error to a forest.
    points, caps, ends = defaultdict(list), defaultdict(list), defaultdict(list)
    for p in marks:
        points[round(p.y)].append(p)
    for line in vertical:
        if line.h < short*.12:
            caps[round(line.y)].append(line.x)
    for bar in bars:
        ends[round(bar.y)].extend((bar.x0,bar.x1))
    medians = {(r.x0,r.x1) for r in boxes}
    frames = {(round(s.x,1), s.y0, s.y1) for s in vertical if s.h > short*.15}
    repeated = defaultdict(int)
    for s in horizontal:
        repeated[s.x0,s.x1] += 1
    matched, centered = set(), {}
    for line in horizontal:
        if line.w < short*.015 or (line.x0,line.x1) in medians:
            continue
        row = round(line.y)
        if any(line.x0 < end < line.x1 for end in ends.get(row, ())):
            continue
        cap = caps.get(row, ())
        capped = all(any(abs(x-end)<.3 for x in cap) for end in (line.x0,line.x1))
        if not capped:
            if (repeated[line.x0,line.x1] >= 2 and line.w > short*.3
                    and any(x == round(line.x0,1) and low <= line.y <= high for x,low,high in frames)):
                continue
            # A raincloud's median and quartiles belong to the density immediately above.
            if any(r.x0 <= line.x0 and line.x1 <= r.x1 and r.y0 <= line.y <= r.y1+r.h
                   for r in density):
                continue
        mid = [p for p in points.get(row, ()) if abs(p.y-line.y) < .35 and line.x0 < p.x < line.x1]
        if capped:
            matched.add(line)
        if len(mid) == 1 and (capped or line.w >= mid[0].w):
            # A grid line may also cross the point. Keep its local interval.
            point = mid[0]
            if point not in centered or line.w < centered[point].w:
                centered[point] = line
    matched.update(centered.values())
    # A single horizontal row of legend samples is not an interval panel.
    if len({round(line.y,1) for line in matched}) < 2:
        return set(), set()
    return matched, set(centered)


def _separate(a,b):
    return a.x1 < b.x0 or b.x1 < a.x0 or a.y1 < b.y0 or b.y1 < a.y0


def profile(pdf_path):
    """Return JSON-compatible, nonsemantic evidence. Counts are geometric estimates."""
    with pdf.open(pdf_path) as doc:
        if not doc.is_pdf or len(doc) != 1 or doc.needs_pass:
            raise ValueError('Use an unencrypted single-page PDF')
        page = doc[0]
        short = min(page.rect.width, page.rect.height)
        rects, filled, marks, h, v, lines, density, ribbons = _primitives(page)
    cells = _grid(rects)
    rest = rects - cells
    boxes = _boxes(rest, h) | {r.flip() for r in _boxes([r.flip() for r in rest], [s.flip() for s in v])}
    solids = filled - cells - boxes
    flipped = [r.flip() for r in solids]
    stacks = _stacks(solids) | {r.flip() for r in _stacks(flipped)}
    bars = stacks | _columns(solids) | {r.flip() for r in _columns(flipped)}
    marks.update(r for r in rest-bars-boxes if .72 < r.w/r.h < 1.4 and max(r.w,r.h) < short*.105)
    intervals, centers = _intervals(h, v, marks, bars, boxes, density, short)
    cloud = marks - centers
    # Only promote independent regions: e.g. raw points on bars are not a second panel.
    regions = {}
    for kind, evidence, enough in [
        ('flow', ribbons, len(ribbons)>=2),
        ('matrix', cells, len(cells)>=4),
        ('distribution', boxes | density, len(boxes)>=2 or bool(density)),
        ('stack', stacks, bool(stacks)),
        ('bar', bars-stacks, len(bars-stacks)>=2),
        ('interval', intervals, len(intervals)>=2),
        ('line', lines, bool(lines)),
        ('scatter', cloud, len(cloud)>=5),
    ]:
        if enough:
            extent = _extent(evidence)
            if all(_separate(extent, r) for r in regions.values()):
                regions[kind] = extent
    return dict(family=next(iter(regions),'other'), horizontal_intervals=len(intervals),
                bars=len(bars), markers=len(marks), matrix_cells=len(cells),
                boxes=len(boxes), curves=len(lines), density_shapes=len(density), ribbons=len(ribbons),
                components=list(regions))


def different(a,b):
    """Positive evidence of another mark family or a separate new data panel."""
    known = {'interval', 'bar', 'stack', 'matrix', 'scatter', 'line', 'distribution', 'flow'}
    if not {a.get('family'),b.get('family')} <= known:
        return False
    first = {a['family'], *a.get('components', ())}
    second = {b['family'], *b.get('components', ())}
    return (first & known) != (second & known)
