"""Screen a one-page figure PDF against the editable SVG. Requires PyMuPDF."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import unicodedata
from xml.etree import ElementTree as ET

import pymupdf as pdf

PT = 72 / 25.4
UNITS = {'mm': PT, 'cm': 10 * PT, 'pt': 1, 'in': 72, 'px': .75, '': .75}


def length(value):
    match = re.fullmatch(r'\s*(\d+(?:\.\d*)?|\.\d+)\s*(mm|cm|in|pt|px)?\s*', value)
    if not match or not 0 < float(match[1]) < math.inf:
        raise ValueError('SVG needs positive absolute width and height')
    return float(match[1]) * UNITS[match[2] or '']


def letters(value):
    return Counter(c for c in unicodedata.normalize('NFKC', value) if not c.isspace())


def _runs(span):
    """Cairo may reuse one font operation across unrelated table cells and lines."""
    glyphs = span['chars']
    if len(glyphs) < 2 or tuple(span['dir']) != (1., 0.):
        yield glyphs
        return
    start = 0
    for j in range(1, len(glyphs)):
        prev, cur = glyphs[j-1], glyphs[j]
        if (abs(cur[2][1] - prev[2][1]) > .1 or cur[2][0] < prev[2][0] - .1
                or cur[3][0] - prev[3][2] > .6*span['size']):
            yield glyphs[start:j]
            start = j
    yield glyphs[start:]


def _band(direction, span, origins):
    """Conservative extent perpendicular to a slanted baseline, in page points."""
    dx, dy = direction
    up, down = span['ascender'], -span['descender']
    if not dx or not dy or up <= 0 or down < 0 or span['size'] <= 0:
        return None
    # PDF texttrace uses an em box, SVG extraction can include full ascenders
    # and descenders. Cover both and any baseline shifts within a Cairo run.
    unit = span['size'] * max(1., 1. / (up + down))
    offsets = [dx*y - dy*x for x, y in origins]
    return tuple(direction), min(offsets) - unit*up, max(offsets) + unit*down


def screen(page):
    """Use distinct text spans. Box intersections are leads for visual review."""
    spans, chars, small, edge, outside, clipped = [], [], [], [], [], []
    frame = page.rect + (-.2, -.2, .2, .2)
    families, sizes = Counter(), Counter()
    for span in page.get_texttrace():
        if span['type'] == 3 or span['opacity'] == 0:
            continue
        for run in _runs(span):
            text = ''.join(chr(c[0]) for c in run)
            if not text.strip():
                continue
            chars.append(text)
            families[span['font']] += 1
            sizes[round(span['size'], 2)] += 1
            box = pdf.Rect(run[0][3])
            for char in run[1:]:
                box |= pdf.Rect(char[3])
            item = dict(text=text[:80], pt=round(span['size'], 2),
                        box_pt=[round(x, 2) for x in box])
            band = _band(span['dir'], span, (c[2] for c in run))
            spans.append((box, item, band))
            if span['size'] < 8 - .01:
                small.append(item)
            if not page.rect.intersects(box):
                outside.append(item)
            elif not frame.contains(box):
                edge.append(item)
                # A font's ascender can extend past the page without losing ink.
                # A non-space glyph centred beyond the page is a stronger signal.
                if any(not chr(c[0]).isspace() and
                       not frame.contains(pdf.Point((c[3][0]+c[3][2])/2, (c[3][1]+c[3][3])/2))
                       for c in run):
                    clipped.append(item)
    return letters(''.join(chars)), dict(
        text_spans=len(spans), font_spans=dict(families), size_spans=dict(sizes),
        min_pt=min(sizes, default=None),
        small=small, edge=edge, outside=outside, clipped=clipped, overlaps=intersections(spans),
        line_crossings=line_crossings(page, spans))


def line_crossings(page, spans):
    """Flag long, solid orthogonal strokes crossing the interior of a text span."""
    hits = []
    for drawing in page.get_drawings():
        if (drawing['type'] != 's' or drawing.get('stroke_opacity') == 0 or
                (drawing.get('dashes') or '').replace(' ', '') not in ('', '[]0')):
            continue
        for segment in drawing['items']:
            if segment[0] != 'l':
                continue
            _, a, b = segment
            dx, dy = abs(a.x - b.x), abs(a.y - b.y)
            if max(dx, dy) < 12 or min(dx, dy) > .01:
                continue
            axis = int(dy > dx)
            lo, hi = sorted([a[axis], b[axis]])
            pos = a[1-axis]
            for box, entry, _ in spans:
                low, high = box[1-axis], box[3-axis]
                if not low + .18*(high-low) < pos < high - .18*(high-low):
                    continue
                overlap = min(hi, box[axis+2]) - max(lo, box[axis])
                if overlap > .55 * (box[axis+2] - box[axis]):
                    hits.append(dict(span=entry, line_pt=[round(x, 2) for x in (*a, *b)]))
    return hits


def intersections(spans):
    overlaps = []
    active = []
    for r, entry, band in sorted(spans, key=lambda a: a[0].x0):
        active = [row for row in active if row[0].x1 > r.x0 + .25]
        for q, item, other in active:
            inter = q & r
            if inter.width > .25 and inter.height > .25:
                # Axis-aligned bounding boxes overlap across adjacent angled
                # ticks. Suppress only when parallel text bands have clear air.
                if (band and other and band[0] == other[0] and
                        (band[2] + .25 < other[1] or other[2] + .25 < band[1])):
                    continue
                overlaps.append([item, entry])
        active.append((r, entry, band))
    return overlaps


def screen_svg(art):
    """Get a second, font-dependent view. Never treat a box as proof of ink overlap."""
    spans, edge = [], []
    with pdf.open(stream=art, filetype='svg') as doc:
        page = doc[0]
        for block in page.get_text('dict', flags=0)['blocks']:
            for line in block.get('lines', []):
                for span in line['spans']:
                    if not span['text'].strip():
                        continue
                    box = pdf.Rect(span['bbox'])
                    item = dict(text=span['text'][:80], box_pt=[round(x, 2) for x in box])
                    spans.append((box, item, _band(line['dir'], span, [span['origin']])))
                    if not (page.rect + (-.2, -.2, .2, .2)).contains(box):
                        edge.append(item)
    return dict(svg_spans=len(spans), svg_edge=edge, svg_overlaps=intersections(spans))


def _svg_families(root):
    """Explicit family declarations only. CSS inheritance and fallbacks need review."""
    names = set()
    for node in root.iter():
        style = re.search(r'(?:^|;)\s*font-family\s*:\s*([^;]+)', node.get('style', ''), re.I)
        family = (style[1] if style else node.get('font-family', '')).split(',')[0].strip(' "\'')
        if family and family.lower() not in ('sans-serif', 'serif', 'monospace', 'inherit', 'system-ui'):
            names.add(family)
    return sorted(names)


def _family_key(name):
    """Match common PDF subset and PostScript names, e.g. ABCDEF+Arial-BoldMT."""
    name = re.sub(r'^[A-Z]{6}\+', '', name)
    key = re.sub(r'[\s_-]', '', name.casefold())
    return re.sub(r'(?:ps)?(?:regular|bolditalic|boldoblique|bold|italic|oblique)?(?:mt)?$', '', key)


def check(pdf_path, svg_path, width_mm=None):
    src, art = Path(pdf_path).read_bytes(), Path(svg_path).read_bytes()
    if re.search(br'<!ENTITY|<\?xml-stylesheet', art, re.I):
        raise ValueError('External definitions or entities')
    root = ET.fromstring(art)
    if root.tag.split('}')[-1] != 'svg':
        raise ValueError('Expected SVG')
    expected = [length(root.get(axis, '')) for axis in ('width', 'height')]
    svg_chars = letters(''.join(''.join(n.itertext()) for n in root.iter()
                                if n.tag.split('}')[-1] == 'text'))
    errors, review = [], []
    with pdf.open(stream=src, filetype='pdf') as doc:
        if len(doc) != 1:
            raise ValueError('Expected one PDF page per plate')
        page = doc[0]
        if page.rotation:
            raise ValueError('Export an unrotated PDF page')
        size = [page.rect.width, page.rect.height]
        if any(abs(a - b) > .1 for a, b in zip(expected, size)):
            errors.append('PDF/SVG size mismatch')
        if width_mm is not None:
            if not math.isfinite(width_mm) or width_mm <= 0:
                raise ValueError('Expected a positive target width')
            if abs(size[0] - width_mm * PT) > .1:
                errors.append('Unexpected plate width')
        actual, metrics = screen(page)
        fonts = sorted({font[3] for font in page.get_fonts() if font[1] == 'n/a' or font[2] == 'Type3'})
        if fonts:
            review.append('Check unembedded or Type 3 fonts')
    if actual != svg_chars:
        review.append('Extracted character counts differ. Verify ligatures and missing labels.')
    if metrics['outside']:
        errors.append('Text span outside page')
    metrics.update(screen_svg(art))
    if svg_chars and not metrics['svg_spans']:
        review.append('SVG renderer extracted no spans')
    for key in ('small', 'edge', 'overlaps', 'line_crossings', 'svg_edge', 'svg_overlaps'):
        if metrics[key]:
            review.append(f'{key} ({len(metrics[key])})')
    if not actual:
        review.append('No extractable text')
    return dict(ok=not errors, errors=errors, review=review, **metrics,
                fonts_to_review=fonts, svg_families=_svg_families(root),
                size_mm=[round(x / PT, 3) for x in size],
                pdf_only=dict(actual - svg_chars), svg_only=dict(svg_chars - actual),
                pdf_sha256=hashlib.sha256(src).hexdigest(),
                svg_sha256=hashlib.sha256(art).hexdigest())


def _validate_print_options(print_width_mm, min_pt, fonts):
    for key, value in [('print_width_mm', print_width_mm), ('min_pt', min_pt)]:
        if key == 'print_width_mm' and value is None:
            continue
        if type(value) not in (int, float) or not 0 < value < math.inf:
            raise ValueError(f'{key} must be a positive number')
    if fonts is not None and (not isinstance(fonts, list) or not fonts or
                              not all(isinstance(f, str) and _family_key(f) for f in fonts)):
        raise ValueError('fonts must be a nonempty list of font family names')


def print_report(layout, *, print_width_mm=None, min_pt=None, fonts=None):
    """Project a check() result to print width. This also accepts saved layout JSON."""
    specified = min_pt is not None
    if not specified:
        min_pt = 8.0
    _validate_print_options(print_width_mm, min_pt, fonts)
    source = layout['size_mm'][0]
    width = print_width_mm if print_width_mm is not None else source
    scale = width / source
    minimum = layout['min_pt']
    errors = list(layout['errors'])
    review = [s for s in layout['review'] if not s.startswith(
        ('small (', 'Check unembedded', 'No extractable text'))]
    # JSON object keys become strings when loading saved measurements.
    sizes = sorted((float(pt), n) for pt, n in layout['size_spans'].items())
    small = [dict(source_pt=pt, pt=effective, spans=n)
             for pt, n in sizes if (effective := round(pt * scale, 3)) < min_pt]
    if minimum is None:
        review.append('No extractable text. Check intentional artwork or outlined text.')
    if small:
        (errors if specified else review).append(f'{sum(s["spans"] for s in small)} text spans below {min_pt:g} pt at print width')
    if layout.get('clipped'):
        errors.append('Text clipped at PDF page boundary')
    if layout['fonts_to_review']:
        review.append('Check unembedded or Type 3 fonts: ' + ', '.join(layout['fonts_to_review']))
    actual = layout['font_spans']
    if fonts:
        allowed = {_family_key(f) for f in fonts}
        unexpected = sorted(f for f in actual if _family_key(f) not in allowed)
        if unexpected:
            errors.append('Unexpected PDF font: ' + ', '.join(unexpected))
    declared = layout.get('svg_families', [])
    if declared and {_family_key(f) for f in declared} != {_family_key(f) for f in actual}:
        review.append('SVG and PDF font families differ. Check fallback or substitution.')
    return dict(ok=not errors, errors=errors, review=review, source_width_mm=source,
                print_width_mm=width, scale=scale, source_min_pt=minimum,
                min_pt=round(minimum * scale, 3) if minimum is not None else None,
                required_min_pt=min_pt if specified else None, screening_pt=min_pt, small=small, font_spans=actual, allowed_fonts=fonts,
                svg_families=declared, pdf_sha256=layout['pdf_sha256'])


def print_check(pdf_path, svg_path, *, print_width_mm=None, min_pt=None, fonts=None):
    """Audit effective PDF type after proportional placement. Never modify either master."""
    if not Path(pdf_path).is_file():
        specified = min_pt is not None
        if not specified: min_pt = 8.
        _validate_print_options(print_width_mm, min_pt, fonts)
        return dict(ok=False, errors=['PDF missing'], review=[], source_width_mm=None,
                    print_width_mm=print_width_mm, scale=None, source_min_pt=None, min_pt=None,
                    required_min_pt=min_pt if specified else None, screening_pt=min_pt, small=[], font_spans={}, allowed_fonts=fonts,
                    svg_families=[], pdf_sha256=None)
    return print_report(check(pdf_path, svg_path), print_width_mm=print_width_mm,
                        min_pt=min_pt, fonts=fonts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('svg', type=Path)
    parser.add_argument('--width-mm', type=float)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    result = check(args.pdf, args.svg, args.width_mm)
    content = json.dumps(result, ensure_ascii=False, indent=2)
    if args.report:
        if args.report.resolve() in (args.pdf.resolve(), args.svg.resolve()):
            parser.error('Report would overwrite an input')
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(content + '\n', encoding='utf-8')
        print(json.dumps({k: result[k] for k in ('ok', 'errors', 'review')}))
    else:
        print(content)
    raise SystemExit(0 if result['ok'] else 1)


if __name__ == '__main__':
    main()
