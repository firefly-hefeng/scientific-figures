"""Inspect an SVG/PDF pair, a folder or a JSON plan. Always review the proofs visually."""
import argparse
from collections import defaultdict
from fnmatch import fnmatchcase
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import pymupdf as pdf
from layout_guard import length, print_check, PT
from palettes import palettes, paper_mix
from style_guard import tag, _vertices, _offset


def anchors(target, parents, ids, counted):
    """One identified path, text baseline or marker origin, in root viewBox units."""
    geometry = {'path', 'text', 'use', 'rect', 'circle', 'polyline', 'polygon', 'line', 'ellipse', 'image'}
    marks = [n for n in target.iter() if tag(n) in geometry and
             not any(tag(a) in ('defs', 'clipPath', 'symbol', 'metadata') for a in ancestors(n, parents))]
    if len(marks) != 1 or tag(marks[0]) not in ('path', 'text', 'use'):
        raise ValueError('select one object per ID, not a container or a compound series')
    node = marks[0]
    if node in counted:
        raise ValueError('same object matched more than once')
    counted.add(node)
    visible = [node, *ancestors(node, parents)]
    if tag(node) == 'text' and not ''.join(node.itertext()).strip():
        raise ValueError('empty text object')
    if tag(node) == 'use':
        ref = node.get('href', node.get('{http://www.w3.org/1999/xlink}href', ''))
        shape = ids.get(ref[1:])
        if not ref.startswith('#') or shape is None or tag(shape) != 'path' or not shape.get('d', '').strip():
            raise ValueError('marker must refer to a local path')
        visible.append(shape)
    for elt in visible:
        style = elt.get('style', '') + ';' + ';'.join(k+':'+elt.get(k, '') for k in ('display', 'visibility', 'opacity'))
        if re.search(r'(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|'
                     r'opacity\s*:\s*0(?:\.0*)?)\s*(?:!important\s*)?(?:;|$)', style, re.I):
            raise ValueError('hidden object')
    dx, dy = _offset(node, parents)
    pts = _vertices(node) if tag(node) == 'path' else [(float(node.get('x', 'nan')),
                                                       float(node.get('y', 'nan')))]
    if not all(math.isfinite(v) for xy in pts for v in xy):
        raise ValueError('invalid coordinates')
    return [(x+dx, y+dy) for x, y in pts]


def ancestors(node, parents):
    while node in parents:
        node = parents[node]
        yield node


def bounds(root, spec):
    if not isinstance(spec, list) or len(spec) != 4 or not all(
            type(v) in (int, float) and math.isfinite(v) for v in spec):
        raise ValueError('inside_mm needs [left, top, right, bottom]')
    w, h = [length(root.get(k, '')) / PT for k in ('width', 'height')]
    vx, vy, vw, vh = map(float, root.get('viewBox', '').replace(',', ' ').split())
    l, t, r, b = spec
    if not (0 <= l < r <= w+.01 and 0 <= t < b <= h+.01 and vw > 0 and vh > 0
            and abs(vw/vh - w/h) < .0001 and all(math.isfinite(v) for v in (vx, vy, vw, vh))):
        raise ValueError('invalid box or incompatible SVG viewBox')
    return (vx+l*vw/w, vy+t*vh/h, vx+r*vw/w, vy+b*vh/h)


def inspect_svg(path, checks=()):
    raw = path.read_bytes()
    if re.search(br'<!ENTITY|<\?xml-stylesheet', raw, re.I):
        raise ValueError('unexpected XML declaration')
    root = ET.fromstring(raw)
    if tag(root) != 'svg':
        raise ValueError('expected SVG')
    parents = {child: p for p in root.iter() for child in p}
    ids, inks = {}, set()
    errors, verified = [], []
    for node in root.iter():
        key = node.get('id')
        if key:
            if key in ids:
                errors.append(f'duplicate ID {key}')
            ids[key] = node
        for attr in ('style', 'fill', 'stroke'):
            inks.update(re.findall(r'#[0-9A-F]{6}\b', node.get(attr, '').upper()))
    inks -= {'#FFFFFF', '#000000'}
    # Identify candidate cards only. The exact recipes must still pass style_guard.
    cards = []
    for name, card in palettes.items():
        allowed = {paper_mix(name, source, part) for source in (*card, '#000000')
                   for part in (25, 40, 60, 80)}
        if inks and inks <= allowed.union(card):
            cards.append(name)
    intervals = sum(k.endswith('-ci') and all(k[:-3]+s in ids for s in ('-cap0', '-cap1', '-value'))
                    for k in ids)
    for rule in checks:
        allowed = {'match', 'count', 'inside_mm', 'panel', 'caption', 'phrase'}
        if (not isinstance(rule, dict) or set(rule)-allowed or not isinstance(rule.get('match'), str)
                or not rule['match'].strip() or type(rule.get('count')) != int or rule['count'] < 0):
            raise ValueError('checks require a match pattern and a nonnegative integer count')
        key, expected = rule['match'], rule['count']
        targets = {k: v for k, v in ids.items() if fnmatchcase(k, key)}
        verified.append(dict(pattern=key, expected=expected, observed=len(targets)))
        if len(targets) != expected:
            errors.append(f'{key}: expected {expected} marks, found {len(targets)}')
        if 'panel' in rule and (not isinstance(rule['panel'], str) or not rule['panel'].strip()):
            raise ValueError('supply a panel ID')
        if 'caption' in rule or 'phrase' in rule:
            phrase = rule.get('phrase', '')
            if not isinstance(phrase, str) or phrase.count('{n}') != 1 or not isinstance(rule.get('caption'), str):
                raise ValueError('supply a caption path and one {n} in phrase')
            caption = (path.parent/rule['caption']).read_text('utf-8-sig')
            before, after = map(re.escape, phrase.split('{n}'))
            if not re.search(before+rf'(?<![\d.]){expected}(?!\d|\.\d)'+after, caption):
                errors.append(f'{key}: caption does not contain the expected count in context')
        box = bounds(root, rule['inside_mm']) if 'inside_mm' in rule else None
        counted = set()
        for ident, node in targets.items():
            chain = list(ancestors(node, parents))
            if tag(node) not in ('path', 'text', 'use', 'g') or any(
                    tag(a) in ('defs', 'metadata', 'clipPath', 'symbol') for a in chain):
                errors.append(f'{ident}: invalid target')
                continue
            if 'panel' in rule and not any(a.get('id') == rule['panel'] for a in chain):
                errors.append(f'{ident}: outside panel group {rule["panel"]}')
            try:
                pts = anchors(node, parents, ids, counted)
                if box and any(not (box[0]-.01 <= x <= box[2]+.01 and box[1]-.01 <= y <= box[3]+.01)
                               for x, y in pts):
                    errors.append(f'{ident}: outside declared panel rectangle')
            except ValueError as e:
                errors.append(f'{ident}: {e}')
    return dict(svg_sha256=sha256(raw).hexdigest(), inks=sorted(inks),
                palette=cards[0] if len(cards) == 1 else None, interval_sets=intervals,
                checks=verified, errors=errors)


def repeats(records):
    flags = []
    for key in ('palette', 'family', 'interval_sets'):
        groups = defaultdict(list)
        for item in records:
            value = item.get(key)
            if value:
                groups['capped intervals' if key == 'interval_sets' else value].append(item)
        for value, rows in groups.items():
            questions = sorted({r['question'] for r in rows if r.get('question')})
            if len(rows) >= 3 and (len(questions) >= 2 or len(rows)*2 >= len(records)):
                flags.append(dict(signal=key, value=value, figures=[r['id'] for r in rows],
                                  count=len(rows), questions=questions))
    return flags


def sheets(entries, out):
    generated = []
    for base in range(0, len(entries), 6):
        group = entries[base:base+6]
        with pdf.open() as doc:
            page = doc.new_page(width=1060, height=365*((len(group)+1)//2))
            for i, (record, path) in enumerate(group):
                x, y = 12+(i%2)*530, 18+(i//2)*365
                page.insert_text((x, y), record['id'], fontname='hebo', fontsize=11)
                page.draw_line((x, y+5), (x+502, y+5), width=.4)
                if not path.is_file():
                    page.insert_text((x, y+28), 'PDF missing')
                    continue
                with pdf.open(path) as src:
                    if len(src) != 1:
                        raise ValueError(f'{path}: expected a one-page plate')
                    page.show_pdf_page(pdf.Rect(x, y+12, x+502, y+335), src, 0)
            name = f'sheet-{base//6+1:02d}.png'
            page.get_pixmap(matrix=pdf.Matrix(1.45, 1.45)).save(out/name)
            generated.append(name)
    return generated


def review(source, out, *, print_width_mm=None, min_pt=8., fonts=None):
    source, out = Path(source), Path(out)
    if source.is_dir():
        directory = source
        plan = [dict(svg=p.name) for p in sorted(directory.glob('*.svg'))]
    else:
        directory = source.parent
        plan = ([dict(svg=source.name)] if source.suffix.lower() == '.svg' else
                json.loads(source.read_text('utf-8-sig')))
    if not isinstance(plan, list) or not plan:
        raise ValueError('provide a nonempty JSON array or a folder of final SVGs')
    entries, seen, files = [], set(), set()
    for row in plan:
        if (not isinstance(row, dict) or set(row)-{'svg', 'id', 'family', 'question', 'checks',
                                                  'print_width_mm', 'min_pt', 'fonts'}
                or any(k in row and row[k] is None for k in ('print_width_mm', 'min_pt', 'fonts'))
                or any(not isinstance(row.get(k, ''), str) for k in ('family', 'question', 'id', 'svg'))
                or not row.get('svg') or not isinstance(row.get('checks', []), list)):
            raise ValueError('invalid figure entry')
        path = (directory/row['svg']).resolve()
        uid = row.get('id', path.stem)
        if not re.fullmatch(r'[ -~]{1,64}', uid) and 'id' not in row:
            uid = f'Plate-{len(entries)+1}'
        if (path.suffix.lower() != '.svg' or not re.fullmatch(r'[ -~]{1,64}', uid)
                or uid in seen or path in files):
            raise ValueError('use distinct SVGs and short unique ASCII IDs')
        seen.add(uid)
        files.add(path)
        result = inspect_svg(path, row.get('checks', ()))
        art = path.with_suffix('.pdf')
        if not art.is_file():
            result['errors'].append('missing PDF for visual review')
        result['print'] = print_check(art, path, print_width_mm=row.get('print_width_mm', print_width_mm),
                                      min_pt=row.get('min_pt', min_pt), fonts=row.get('fonts', fonts))
        result.update(id=uid, svg=row['svg'], family=row.get('family'), question=row.get('question'))
        entries.append((result, art))
    records = [r for r, _ in entries]
    # Avoid silently overwriting an input or a previous human review.
    if out.exists() and any(out.iterdir()):
        raise ValueError('choose a fresh output directory')
    out.mkdir(exist_ok=True, parents=True)
    report = dict(contracts_ok=not any(r['errors'] for r in records),
                  print_ok=all(r['print']['ok'] for r in records), visual_review='pending',
                  checked_rules=sum(len(r['checks']) for r in records), figures=records,
                  prompts=repeats(records), sheets=sheets(entries, out))
    (out/'review.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', 'utf8')
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path)
    cli.add_argument('--out', required=True, type=Path)
    cli.add_argument('--strict-print', action='store_true', help='also fail on print errors')
    cli.add_argument('--print-width-mm', type=float, help='final insertion width, defaults to PDF width')
    cli.add_argument('--min-pt', type=float, default=8., help='minimum type at print width (default 8 pt)')
    cli.add_argument('--fonts', nargs='+', help='permitted PDF font families, quote multi-word names')
    args = cli.parse_args()
    try:
        result = review(args.source, args.out, print_width_mm=args.print_width_mm,
                        min_pt=args.min_pt, fonts=args.fonts)
    except (ValueError, KeyError, OSError, ET.ParseError, pdf.FileDataError) as exc:
        cli.error(str(exc))
    print(len(result['figures']), 'figures,', result['checked_rules'], 'content rules,',
          len(result['prompts']), 'repetition signals. Inspect the sheets manually.')
    for plate in result['figures']:
        for error in plate['errors']:
            print(plate['id'], 'content:', error)
        audit = plate['print']
        if audit['source_width_mm'] is not None:
            size = 'none' if audit['min_pt'] is None else f"{audit['min_pt']:g} pt"
            print(plate['id'], 'print OK' if audit['ok'] else 'print FAIL',
                  f"{audit['source_width_mm']:g} -> {audit['print_width_mm']:g} mm,",
                  f"smallest type {size} (required {audit['required_min_pt']:g} pt),",
                  ', '.join(audit['font_spans']) or 'no fonts')
        for error in audit['errors']:
            print(plate['id'], 'print error:', error)
        for note in audit['review']:
            print(plate['id'], 'visual review:', note)
    raise SystemExit(0 if result['contracts_ok'] and (result['print_ok'] or not args.strict_print) else 1)
