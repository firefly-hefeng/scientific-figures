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


def screen(page):
    """Use distinct text spans. Box intersections are leads for visual review."""
    spans, chars, small, edge, outside = [], [], [], [], []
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
            spans.append((box, item))
            if span['size'] < 8 - .01:
                small.append(item)
            if not page.rect.intersects(box):
                outside.append(item)
            elif not (page.rect + (-.2, -.2, .2, .2)).contains(box):
                edge.append(item)
    return letters(''.join(chars)), dict(
        text_spans=len(spans), font_spans=dict(families), size_spans=dict(sizes),
        min_pt=min((s['pt'] for _, s in spans), default=None),
        small=small, edge=edge, outside=outside, overlaps=intersections(spans),
        line_crossings=line_crossings(page, spans))


def line_crossings(page, spans):
    """Flag long, solid orthogonal strokes crossing the interior of a text span."""
    hits = []
    for drawing in page.get_drawings():
        if drawing['type'] != 's' or (drawing.get('dashes') or '').replace(' ', '') not in ('', '[]0'):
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
            for box, entry in spans:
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
    for r, entry in sorted(spans, key=lambda a: a[0].x0):
        active = [(q, item) for q, item in active if q.x1 > r.x0 + .25]
        for q, item in active:
            inter = q & r
            if inter.width > .25 and inter.height > .25:
                overlaps.append([item, entry])
        active.append((r, entry))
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
                    spans.append((box, item))
                    if not (page.rect + (-.2, -.2, .2, .2)).contains(box):
                        edge.append(item)
    return dict(svg_spans=len(spans), svg_edge=edge, svg_overlaps=intersections(spans))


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
        fonts = sorted({font[3] for font in page.get_fonts() if font[1] == 'n/a'})
        if fonts:
            review.append('Check unembedded or Type 3 fonts')
    if actual != svg_chars:
        errors.append('Extracted character counts differ')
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
                fonts_to_review=fonts, size_mm=[round(x / PT, 3) for x in size],
                pdf_only=dict(actual - svg_chars), svg_only=dict(svg_chars - actual),
                pdf_sha256=hashlib.sha256(src).hexdigest(),
                svg_sha256=hashlib.sha256(art).hexdigest())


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
