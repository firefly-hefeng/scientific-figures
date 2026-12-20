"""Conservative geometry clues from a final vector PDF, independent of text and SVG IDs.

These signals describe marks, not the scientific question. Raster data, arbitrary
illustrations and ambiguous layouts are deliberately allowed to remain unknown.
"""
from collections import defaultdict
from hashlib import sha256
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
    steps, vertices, segments = set(), set(), set()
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
                if (not stroke and fill and min(fill) > .995 and
                        (min(q.w,q.h) > short*.14 or max(q.w,q.h) > short*.25)):
                    continue
                rects.add(q)
                if fill is not None and min(fill) < .995:
                    filled.add(q)
            continue
        # Closed cubic ribbons can have only two curves and two end caps.
        # Reuse the node and thickness checks, even for nearly square links.
        if (fill and r.w >= short*.1 and len(items) in (3,4)
                and len(edges) == len(items)-2 and square
                and sum(i[0] == 'c' and abs(abs(i[-1].x-i[1].x)-r.w) < .02
                        for i in items) == 2):
            caps = [(i[1],i[-1]) for i in items]
            bands.append((r,caps))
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
            # An orthogonal connected trace is not a collection of whiskers.
            # Its shape alone cannot identify a survival or cumulative estimator.
            if (stroke and len(edges) >= 5 and min(r.w,r.h) > short*.04
                    and max(r.w,r.h) > short*.15 and edges[0][0] != edges[-1][1]
                    and all(a == b for (_,a),(b,_) in zip(edges,edges[1:]))
                    and all(a.x <= b.x for a,b in edges)
                    and sum(abs(a.y-b.y) > .02 for a,b in edges) >= 2
                    and sum(abs(a.x-b.x) > .02 for a,b in edges) >= 2):
                steps.add(r)
                lines.add(r)
                continue
            for a, b in edges:
                seg = _box(pdf.Rect(a, b).normalize())
                if seg.w > .1:
                    horizontal.add(seg)
                elif seg.h > .1:
                    vertical.add(seg)
        elif stroke and len(edges) == len(items) == 1 and max(r.w,r.h) >= short*.1:
            a, b = edges[0]
            segments.add((a.x, a.y, b.x, b.y))
        elif stroke and len(items) >= 2 and max(r.w,r.h) >= short*.1 and min(r.w,r.h) > .1:
            lines.add(r)
            vertices.update((round(p.x,1),round(p.y,1)) for edge in edges for p in edge)
    ribbons = _ribbons(bands, filled)
    return rects, filled, marks, horizontal, vertical, lines, density-set(ribbons), ribbons, steps, vertices, segments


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


def _columns(rectangles, short):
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
        # Compact legend samples and touching swatches have no varying length.
        if (max(r.h for r in group)-min(r.h for r in group) < .1
                and (max(group[0].w,group[0].h) < short*.10
                     or _extent(group).w < sum(r.w for r in group)*1.04)):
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


def _membership(columns, marks, joins):
    """Look for a dot matrix aligned to counts, with links ending on matrix dots."""
    if len(columns) < 3 or len(marks) < 6 or len(joins) < 2:
        return False
    xs = _bands(p.x for group in (columns,marks,joins) for p in group)
    ys = _bands(y for group in (columns,marks,joins) for p in group for y in (p.y,p.y0,p.y1))
    dots, links = defaultdict(set), defaultdict(set)
    for p in marks:
        dots[xs[p.x]].add(ys[p.y])
    for s in joins:
        links[xs[s.x]].add((ys[s.y0],ys[s.y1]))
    aligned = defaultdict(set)
    for col in columns:
        x = xs[col.x]
        for base, sign in ((col.y1,1),(col.y0,-1)):
            rows = frozenset(y for y in dots[x] if (y-base)*sign > .1)
            if len(rows) >= 2:
                aligned[ys[base],rows].add(x)
    for (_,rows), group in aligned.items():
        if len(group) >= 3 and sum(any(a in rows and b in rows for a,b in links[x])
                                   for x in group) >= 2:
            return True
    return False


def _margin(evidence, main):
    """A thin detached strip sharing a substantial span of the central point cloud."""
    if not evidence:
        return False
    r = _extent(evidence)
    for a,b in ((r,main),(r.flip(),main.flip())):
        overlap = min(a.x1,b.x1)-max(a.x0,b.x0)
        if ((a.y1 < b.y0 or a.y0 > b.y1) and a.h < b.h*.4
                and overlap >= .55*b.w and overlap >= .55*a.w):
            return True
    return False


def _encloses(band, trace):
    """A filled envelope follows a line's span and contains its entire trace."""
    return (abs(band.x0-trace.x0) < .1 and abs(band.x1-trace.x1) < .1
            and band.y0 <= trace.y0+.1 and band.y1 >= trace.y1-.1)


def _paired(segments, points, short):
    """Independent slopes joining marked endpoints at two common positions."""
    if len(segments) < 4 or len(points) < 8:
        return 0
    # Conversion noise is much smaller than the marker radius. A line merely
    # passing through a point, a fit or a pair of axes does not qualify.
    x = _bands([p.x for p in points] + [u for s in segments for u in s[::2]])
    y = _bands([p.y for p in points] + [v for s in segments for v in s[1::2]])
    dots = {(x[p.x], y[p.y]) for p in points}
    links = defaultdict(set)
    for x0, y0, x1, y1 in segments:
        a, b = sorted(((x[x0], y[y0]), (x[x1], y[y1])))
        if a not in dots or b not in dots:
            continue
        for axis in (0, 1):
            if abs(a[axis]-b[axis]) >= short*.1:
                low, high = sorted((a[axis], b[axis]))
                links[axis, low, high].add((a,b))
    for axis in (0,1):
        count, matched = 0, set()
        for (direction, low, high), group in links.items():
            if direction != axis or len(group) < 4:
                continue
            ends = {p for edge in group for p in edge}
            if all(sum(p[axis] == pos for p in ends) >= max(4, .8*len(group)) for pos in (low,high)):
                count += len(group)
                matched.update(ends)
        if len(matched) >= .75*len(dots) and len(matched) >= 1.6*count:
            return count
    return 0


def _facets(h, v, points, short):
    """Compare pooled locations in repeated coordinate frames, ignoring facet order."""
    if not 24 <= len(points) <= 4096:
        return None
    # Require visible perpendicular axes sharing a corner. Do not guess
    # separate panels from gaps between categories or the colour legend.
    corners = defaultdict(list)
    for side in v:
        if side.h >= short*.12:
            corners[side.x0,side.y1].append(side)
    frames = {Box(bottom.x0,side.y0,bottom.x1,side.y1)
              for bottom in h if bottom.w >= short*.12
              for side in corners.get((bottom.x0,bottom.y0), ())}
    if not frames or len(frames) > 64:
        return None
    widths, heights = _bands(r.w for r in frames), _bands(r.h for r in frames)
    groups = defaultdict(list)
    for r in frames:
        groups[widths[r.w],heights[r.h]].append(r)
    candidates = []
    for group in groups.values():
        if any(not _separate(a,b) for i,a in enumerate(group) for b in group[:i]):
            continue
        pooled = []
        for r in group:
            local = [((p.x-r.x0)/r.w, (p.y-r.y0)/r.h) for p in points
                     if r.x0 <= p.x <= r.x1 and r.y0 <= p.y <= r.y1]
            if len(local) < 6:
                break
            pooled.extend(local)
        else:
            # A separate enlargement can repeat some points. Require one
            # dominant, equally sized set of frames in each artwork.
            if len(pooled) >= max(24,.75*len(points)):
                candidates.append((len(group),pooled))
    if len(candidates) != 1:
        return None
    count, pooled = candidates[0]
    # Multiple shifted grids absorb PDF rounding at bin boundaries. Each hash
    # must cover the entire multiset, not just its range or its two marginals.
    hashes = []
    for shift in (0,.25,.5,.75):
        bins = sorted((int(x*64+shift), int(y*64+shift)) for x,y in pooled)
        hashes.append(sha256(bytes(n for pair in bins for n in pair)).hexdigest())
    return dict(frames=count, points=len(pooled), grids=hashes)


def profile(pdf_path):
    """Return JSON-compatible, nonsemantic evidence. Counts are geometric estimates."""
    with pdf.open(pdf_path) as doc:
        if not doc.is_pdf or len(doc) != 1 or doc.needs_pass:
            raise ValueError('Use an unencrypted single-page PDF')
        page = doc[0]
        short = min(page.rect.width, page.rect.height)
        rects, filled, marks, h, v, lines, density, ribbons, steps, vertices, segments = _primitives(page)
    # A confidence envelope alone should not turn a trace into a distribution.
    density = {r for r in density if not any(_encloses(r,line) for line in lines)}
    cells = _grid(rects)
    rest = rects - cells
    boxes = _boxes(rest, h) | {r.flip() for r in _boxes([r.flip() for r in rest], [s.flip() for s in v])}
    solids = filled - cells - boxes
    flipped = [r.flip() for r in solids]
    hstack, vstack = _stacks(solids), {r.flip() for r in _stacks(flipped)}
    stacks = hstack | vstack
    cols = _columns(solids, short)-stacks
    rows = {r.flip() for r in _columns(flipped, short)}-stacks
    bars = stacks | cols | rows
    direction = None
    if cols or vstack:
        direction = 'vertical'
    if rows or hstack:
        direction = 'mixed' if direction else 'horizontal'
    marks.update(r for r in rest-bars-boxes if .72 < r.w/r.h < 1.4 and max(r.w,r.h) < short*.105)
    membership = (_membership(cols, marks, v) or
                  (len(rows) >= 3 and _membership([r.flip() for r in rows],
                     [p.flip() for p in marks], [s.flip() for s in h])))
    intervals, centers = _intervals(h, v, marks, bars, boxes, density, short)
    # A keyed step plot may have a vertical legend of short equal-length
    # strokes, each with a single marker at its centre. Capped limits, varied
    # intervals and rows within a step frame still count as interval evidence.
    if steps and intervals and len(intervals) == len(centers):
        span = {(r.x0,r.x1) for r in intervals}
        beside = all(any((r.x0 > s.x1 or r.x1 < s.x0) and s.y0 <= r.y <= s.y1
                         for s in steps) for r in intervals)
        if (len(span)==1 and beside and all(r.w <= short*.15 for r in intervals)
                and all(any(abs(p.x-r.x)<.3 and abs(p.y-r.y)<.35 for p in centers) for r in intervals)
                and not any(abs(cap.y-r.y)<.35 and min(abs(cap.x-end) for end in (r.x0,r.x1))<.3
                            for cap in v for r in intervals)):
            intervals, centers = set(), set()
    if membership:
        # A connector through an empty membership dot can resemble a forest row.
        intervals, centers = set(), set()
    cloud = marks - centers
    paired = _paired(segments, cloud, short) if not membership else 0
    marginal = set()
    overlay = False
    if len(cloud) >= 12 and not membership:
        main = _extent(cloud)
        if min(main.w,main.h) >= short*.25:
            if (cols or rows) and all(_margin(group, main) for group in (cols,rows) if group):
                marginal.add('bar')
            if density and not boxes and all(_margin([r], main) for r in density):
                marginal.add('distribution')
            # Point sequences connected by a line have many markers at vertices.
            # A smooth fitted trace across independent points usually has very few.
            if lines and vertices and not steps and all(not _separate(r,main) for r in lines):
                linked = sum((round(r.x,1),round(r.y,1)) in vertices for r in cloud)
                overlay = linked < .15*len(cloud)
    # Only promote independent regions: e.g. raw points on bars are not a second panel.
    regions = {}
    for kind, evidence, enough in [
        ('upset', bars | marks, membership),
        ('flow', ribbons, len(ribbons)>=2),
        ('matrix', cells, len(cells)>=4),
        ('distribution', boxes | density, len(boxes)>=2 or bool(density)),
        ('stack', stacks, bool(stacks)),
        ('bar', bars-stacks, len(bars-stacks)>=2),
        ('interval', intervals, len(intervals)>=2),
        ('line', lines, bool(lines) and not overlay),
        ('paired', cloud, bool(paired)),
        ('scatter', cloud, len(cloud)>=5),
    ]:
        if enough and kind not in marginal:
            extent = _extent(evidence)
            if all(_separate(extent, r) for r in regions.values()):
                regions[kind] = extent
    facets = _facets(h,v,cloud,short) if list(regions) == ['scatter'] else None
    return dict(family=next(iter(regions),'other'), horizontal_intervals=len(intervals),
                bars=len(bars), markers=len(marks), matrix_cells=len(cells),
                boxes=len(boxes), curves=len(lines), density_shapes=len(density), ribbons=len(ribbons),
                bar_orientation=direction, step_paths=len(steps), marginals=sorted(marginal),
                paired_links=paired, sloped_segments=len(segments), facets=facets, components=list(regions))


def different(a,b):
    """Positive evidence of another mark family or a separate new data panel."""
    known = {'interval', 'bar', 'stack', 'matrix', 'scatter', 'line', 'distribution', 'flow', 'upset', 'paired'}
    if not {a.get('family'),b.get('family')} <= known:
        return False
    first = {a['family'], *a.get('components', ())}
    second = {b['family'], *b.get('components', ())}
    if {a['family'],b['family']} == {'paired','scatter'}:
        # Jitter, a slight rotation or a missing endpoint can break exact
        # alignment while the apparent scatter still carries the same links.
        cloud = a if a['family'] == 'scatter' else b
        if cloud.get('sloped_segments', 0) >= 4:
            return False
    if (first & known) != (second & known):
        return True
    left, right = a.get('facets'), b.get('facets')
    return bool(first == second == {'scatter'} and left and right and
                left['frames'] != right['frames'] and left['points'] == right['points'] and
                any(x == y for x,y in zip(left['grids'],right['grids'])))
