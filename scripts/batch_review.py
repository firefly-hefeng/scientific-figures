"""Inspect an SVG/PDF pair, a folder or a JSON plan. Always review the proofs visually."""
import argparse
from collections import defaultdict
from fnmatch import fnmatchcase
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

import pymupdf as pdf
import series_review as series
from layout_guard import length, print_check, PT
from palettes import SOURCES, palettes, paper_mix
from proof_colors import vector_inks
from style_guard import tag, _vertices, _offset


def local_library(path=None):
    """Optional, machine-local visual notes. No directory scan or reference file access."""
    path = path or Path(__file__).resolve().parents[1]/'references'/'local-library.json'
    if not path.exists():
        return None
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 65536:
        raise ValueError('Expected a small regular local-library.json')
    data = series._load(path)
    if (not isinstance(data,dict) or not {'directory','plates'} <= set(data) <= {'directory','plates','swatches'}
            or not isinstance(data['directory'],str) or not data['directory'].strip()
            or not isinstance(data['plates'],dict) or not 1 <= len(data['plates']) <= 64):
        raise ValueError('Local library needs a directory and 1–64 plate descriptions')
    for name, note in data['plates'].items():
        parts = name.replace('\\','/').split('/')
        if (any(p in ('','.','..') for p in parts) or ':' in name or not name.isprintable()
                or Path(name).suffix.lower() not in {'.jpg','.jpeg','.png','.pdf'}
                or not isinstance(note,str) or not note.strip() or not note.isprintable() or len(note)>300):
            raise ValueError('Use relative image names and short, single-line visual descriptions')
    cards = data.get('swatches', {})
    if not isinstance(cards,dict) or not cards.keys() <= data['plates'].keys():
        raise ValueError('Reference cards must name indexed plates')
    known = {}
    for name, item in cards.items():
        if (not isinstance(item,dict) or set(item) != {'card','sha256'}
                or not isinstance(item['card'], str) or item['card'] not in palettes
                or not isinstance(item['sha256'],str) or not re.fullmatch('[0-9a-f]{64}',item['sha256'])
                or known.setdefault(item['sha256'],item['card']) != item['card']):
            raise ValueError('Use one known card and SHA256 per marked reference')
    return data


def identify_reference(reference, library):
    """A copied or renamed plate retains its card. A same-name replacement does not."""
    cards = (library or {}).get('swatches', {})
    match = next((item for item in cards.values() if item['sha256'] == reference['sha256']), None)
    if match:
        return dict(reference,card=match['card'])
    return dict(reference)


def plan_reference(path, library, design):
    if path:
        path = Path(path)
        if path.suffix.lower() not in ('.png','.jpg','.jpeg','.pdf') or not path.is_file():
            raise ValueError('Choose a local PNG, JPEG or PDF for --reference')
        return identify_reference(dict(file=path.name,sha256=sha256(path.read_bytes()).hexdigest()),library)
    # Older prompts may cite a unique printed plate without passing the file until review.
    note = design.get('color',{}).get('reference','')
    hits = [dict(file=Path(k).name,**v) for k,v in (library or {}).get('swatches',{}).items()
            if re.search(r'(?<![\w.-])'+re.escape(Path(k).name)+r'(?![\w-]|\.\w)',note,re.ASCII)]
    return hits[0] if len(hits)==1 else None


def reference_scope(choice, bound, library):
    """Do not treat a bundled chart or a previous draft as a verified external palette."""
    if not choice or not (library or {}).get('swatches') or choice.get('exception'):
        return []
    if not bound:
        return ['Pass the marked colour original via --reference. If unavailable, explain color.exception']
    if bound.get('card'):
        return []
    if bound['file'].lower() in {'palettes.png','chart-gallery.png','plate-gallery.png'}:
        return ['A bundled overview is not a colour reference. Choose the applicable original or explain color.exception']
    if not choice.get('card'):
        return ['No indexed card. Check the original, declare its printed color.card or explain color.exception']
    return []


def compare_reference(plan, reference, record):
    choice = plan['design'].get('color', {})
    locked = plan.get('reference', {})
    issues = reference_scope(choice,reference,local_library())
    if locked and locked['sha256'] != (reference or {}).get('sha256'):
        issues.append('Supply the same --reference file used for the plan')
    if choice.get('card') and not reference and not choice.get('exception'):
        issues.append('Supply --reference to compare the declared color.card')
    card = (reference or {}).get('card') or locked.get('card')
    check = series.reference_colors(choice,card)
    check['issues'].extend(issues)
    check['basis'] = 'indexed' if card else 'declared' if choice.get('card') else 'unverified'
    check['plan_matches'] = check.pop('matches')
    pdf_colors = record.get('pdf_colors',{})
    planned = {c.upper() for c in choice.get('colors',{}).values()}
    for key,inks in [('svg',record.get('inks',[])), ('pdf',pdf_colors.get('inks',[]))]:
        colours = series.ink_report(planned,inks)
        outside = sorted(set(colours['originals'])-set(palettes[check['card']])) if check['card'] else None
        check[key] = dict(colours, outside=outside)
        # A justified exception remains visible as a difference. Text, photos
        # and invisible antialiasing pixels do not establish a data ink.
        exact = (not outside and not colours['missing'] and not colours['unexpected']
                 and not colours['tints'] and not (key=='pdf' and pdf_colors.get('translucent')))
        check[key]['matches'] = exact if planned and check['card'] else None
    if record.get('svg_opacity'):
        check['svg']['matches'] = False
        check['issues'].append('Check SVG transparency and restore opaque marks: '+str(record['svg_opacity']))
    check['unconfirmed'] = pdf_colors.get('unconfirmed')
    check['verified_originals'] = bool(check['basis']=='indexed' and not check['issues']
        and check['unconfirmed']==[]
        and check['plan_matches'] and check['pdf']['matches'] and check['svg']['matches'])
    return check


def reference_hint(view, library):
    if library:
        local = view['local_library'] = dict(library, plates=dict(library['plates']))
        if 'swatches' in library:
            local['swatches'] = {
                name: dict(card=spec['card'], originals=list(palettes[spec['card']]),
                           panel=library['plates'][name])
                for name,spec in marked_plates(library)}
            view['reference_board'] = ('If all marked images are in scope, run --reference-board <new.png> '
                'and view it locally. Alphabetical order is not a ranking. Compare eligible originals '
                'by mark size and role, separating existing identities from new roles.')
        view['reference_check'] = ('The authorized library is a visual resource, separate from research projects. '
            'Respect explicit read restrictions. A write-only restriction on other directories does not restrict reading references. '
            'When permitted, open a relevant original from local_library before choosing a chart. '
            'Use prior manuscript artwork for continuity. Inspect the actual linked panels, '
            'not just the index. Use the printed card and exact originals for all data fills. '
            'If a layout lacks labels, select a marked colour reference separately. '
            'Pass the colour plate via --reference in both --plan and review. Respect user restrictions.')
    return view


def marked_plates(library):
    return sorted((library or {}).get('swatches',{}).items(), key=lambda p:(p[1]['card'],p[0]))


def reference_board(library, output):
    """Private contact sheet. Only this explicit operation opens all indexed colour plates."""
    entries = marked_plates(library)
    if not entries:
        raise ValueError('No indexed colour plates. Compare the permitted originals directly')
    output = Path(output)
    if output.suffix.lower() != '.png' or output.exists():
        raise ValueError('Choose a new local PNG for the reference board')
    root = Path(library['directory']).expanduser().resolve(strict=True)
    cols = min(4,len(entries))
    width, height = 360, 384
    with pdf.open() as doc:
        page = doc.new_page(width=width*cols,height=height*math.ceil(len(entries)/cols))
        for i,(name,spec) in enumerate(entries):
            path = (root/name).resolve(strict=True)
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError('Reference must be a file under the indexed directory')
            content = path.read_bytes()
            if sha256(content).hexdigest()!=spec['sha256']:
                raise ValueError(f'Changed reference: {name}. Check its printed labels before re-indexing')
            x,y = width*(i%cols)+10,height*(i//cols)
            card = spec['card']
            page.insert_text((x,y+19),card,fontname='hebo',fontsize=14)
            frame = pdf.Rect(x,y+26,x+340,y+308)
            with pdf.open(stream=content,filetype=path.suffix[1:]) as src:
                if len(src)!=1:
                    raise ValueError('Expected a single reference page')
                if src.is_pdf:
                    page.show_pdf_page(frame,src,0)
                else:
                    page.insert_image(frame,stream=content,keep_proportion=True)
            # Keep chip size constant even for cards with fewer swatches.
            for j,ink in enumerate(palettes[card]):
                left = x+57*j
                rgb = tuple(v/255 for v in bytes.fromhex(ink[1:]))
                page.draw_rect((left,y+316,left+53,y+333),color=None,fill=rgb)
                page.insert_text((left+1,y+346),ink,fontsize=10)
                # Compare the same ink at the same size, with and without a casing.
                page.draw_circle((left+6,y+361),4.5,color=None,fill=rgb)
                page.draw_circle((left+19,y+361),4.5,color=(0,0,0),fill=rgb,width=.8)
                page.draw_line((left+29,y+357),(left+52,y+357),color=rgb,width=2)
                page.draw_line((left+29,y+365),(left+52,y+365),color=(0,0,0),width=3.6)
                page.draw_line((left+29,y+365),(left+52,y+365),color=rgb,width=2)
        data = page.get_pixmap().tobytes('png')
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('xb') as fp:
        fp.write(data)
    return [spec['card'] for _,spec in entries]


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


_NUMBER = r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?'
_MOVE_ONLY = re.compile(rf'\s*[Mm]\s*{_NUMBER}(?:\s*,\s*|\s+){_NUMBER}\s*')


def inspect_svg(path, checks=()):
    raw = path.read_bytes()
    if re.search(br'<!ENTITY|<\?xml-stylesheet', raw, re.I):
        raise ValueError('unexpected XML declaration')
    root = ET.fromstring(raw)
    if tag(root) != 'svg':
        raise ValueError('expected SVG')
    parents = {child: p for p in root.iter() for child in p}
    ids, inks, opacity = {}, set(), set()
    errors, verified = [], []
    for node in root.iter():
        key = node.get('id')
        if key:
            if key in ids:
                errors.append(f'duplicate ID {key}')
            ids[key] = node
        # Matplotlib emits isolated moveto paths with a cycle colour for some markers.
        if tag(node)=='path' and _MOVE_ONLY.fullmatch(node.get('d','')):
            continue
        for prop in ('opacity', 'fill-opacity', 'stroke-opacity'):
            if prop in node.attrib:
                opacity.add(node.attrib[prop].strip())
        opacity.update(s.strip() for s in re.findall(
            r'(?:^|;)\s*(?:fill-|stroke-)?opacity\s*:\s*([^;]+)',node.get('style',''),re.I))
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
    alpha = sorted(v for v in opacity if not re.fullmatch(r'(?:1(?:\.0*)?|100%)',v))
    return dict(svg_sha256=sha256(raw).hexdigest(), inks=sorted(inks), svg_opacity=alpha,
                palette=cards[0] if len(cards) == 1 else None, interval_sets=intervals,
                checks=verified, errors=errors)


def repeats(records):
    flags = []
    for key in ('family', 'interval_sets'):
        groups = defaultdict(list)
        for item in records:
            value = item.get(key)
            if key == 'family' and not value:
                evidence = item.get('geometry', {})
                inferred = evidence.get('template_family') or evidence.get('family')
                if inferred != 'other':
                    value = inferred
            if key == 'interval_sets' and not value:
                value = item.get('geometry', {}).get('family') == 'interval'
            if value:
                groups['capped intervals' if key == 'interval_sets' else value].append(item)
        for value, rows in groups.items():
            questions = sorted({r['question'] for r in rows if r.get('question')})
            if len(rows) >= 3 and (len(questions) >= 2 or len(rows)*2 >= len(records)):
                flags.append(dict(signal=key, value=value, figures=[r['id'] for r in rows],
                                  count=len(rows), questions=questions))
    # Manifest authors may use different task names for visually identical bars.
    # Keep this as a visual prompt, never infer scientific intent from rectangles.
    for kind in ('bar', 'stack'):
        rows = [r for r in records if r.get('geometry', {}).get('family') == kind]
        if len(rows) >= 3 and len({r.get('family') or kind for r in rows}) > 1:
            flags.append(dict(signal='observed', value=kind, figures=[r['id'] for r in rows],
                              count=len(rows), questions=sorted({r['question'] for r in rows if r.get('question')})))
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


def reference_proof(reference, plate, out):
    """Create a separate local proof. Never place reference pixels in the deliverable."""
    path = Path(reference)
    if path.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.pdf') or not path.is_file():
        raise ValueError('Choose a local PNG, JPEG or single-page PDF as the reference')
    if path.resolve() == plate.resolve() or not plate.is_file():
        raise ValueError('Provide a separate reference and a completed PDF')
    contents = path.read_bytes()
    with pdf.open(stream=contents, filetype=path.suffix[1:]) as src, pdf.open(plate) as art, pdf.open() as doc:
        if len(src) != 1 or len(art) != 1:
            raise ValueError('Use a single reference page and one figure')
        page = doc.new_page(width=1200, height=700)
        for x, title, item in ((16, 'Reference', src), (610, 'Figure', art)):
            page.insert_text((x, 23), title, fontname='hebo', fontsize=13)
            rect = pdf.Rect(x, 36, x+574, 684)
            if item.is_pdf:
                page.show_pdf_page(rect,item,0)
            else:
                page.insert_image(rect,stream=contents,keep_proportion=True)
        name = 'reference-proof.png'
        page.get_pixmap(matrix=pdf.Matrix(1.6,1.6)).save(out/name)
    return dict(file=path.name, sha256=sha256(contents).hexdigest(), sheet=name)


def review(source, out, *, print_width_mm=None, min_pt=8., fonts=None, reference=None,
           design=None, journal=None, alternative=None, reason=None, keep=None, select='primary',
           standalone=False):
    source, out = Path(source), Path(out)
    single = source.is_file() and source.suffix.lower() == '.svg'
    if reference is not None and not single:
        raise ValueError('Use --reference with one completed SVG/PDF pair')
    if design is not None and (not single or standalone):
        raise ValueError('Use --design for one final SVG at a time, without --standalone')
    if design is None and (journal or alternative or reason or keep or select != 'primary'):
        raise ValueError('Run --plan before drawing and pass its plan.json with --design')
    if keep not in (None, 'interval', 'specified', 'comparable') or select not in ('primary', 'alternative'):
        raise ValueError('Invalid exception or selection')
    frozen = series.read_plan(design) if design is not None else None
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
        if art.is_file():
            result['geometry'] = series.inspect(result, art)
            dpi = None
            if single:
                with pdf.open(art) as doc:
                    area = doc[0].rect.get_area()
                    if area > 0 and area < 24_000_000*4:
                        dpi = min(300, int(72*math.sqrt(24_000_000/area)))
            result['pdf_colors'] = vector_inks(art,pixel_dpi=dpi)
            if result['pdf_colors'].get('unconfirmed'):
                result['print']['review'].append('No solid pixels for some PDF inks. Check occlusion and line weight: '
                                                 + str(result['pdf_colors']['unconfirmed']))
        entries.append((result, art))
    records = [r for r, _ in entries]
    other = None
    if alternative:
        alt = Path(alternative)
        if alt.suffix.lower() != '.svg' or not alt.with_suffix('.pdf').is_file():
            raise ValueError('Supply an alternative SVG with its companion PDF')
        other = inspect_svg(alt)
        paired = alt.with_suffix('.pdf')
        other.update(id='Alternative', svg=alt.name,
                     print=print_check(paired, alt, print_width_mm=print_width_mm, min_pt=min_pt, fonts=fonts))
        other['geometry'] = series.inspect(other, paired)
        entries.append((other, paired))
    # Avoid silently overwriting an input or a previous human review.
    if out.exists() and any(out.iterdir()):
        raise ValueError('choose a fresh output directory')
    out.mkdir(exist_ok=True, parents=True)
    report = dict(contracts_ok=not any(r['errors'] for r in records),
                  print_ok=all(r['print']['ok'] for r in records), visual_review='pending',
                  checked_rules=sum(len(r['checks']) for r in records), figures=records,
                  prompts=repeats(records), sheets=sheets(entries, out))
    if reference is not None:
        report['reference'] = identify_reference(reference_proof(reference,entries[0][1],out),local_library())
        if report['reference'].get('card'):
            report['reference']['swatches'] = palettes[report['reference']['card']]
    def save():
        with (out/'review.json').open('x', encoding='utf8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
            f.write('\n')

    if frozen and report['contracts_ok'] and report['print_ok']:
        with series.journal(journal or series.DEFAULT) as book:
            decision = series.decide(book, frozen, records[0], other,
                                     reason=reason, keep=keep, select=select)
            ref = report.get('reference')
            check = compare_reference(frozen,ref,records[0])
            decision['color_review']['reference'] = check
            decision['errors'].extend(e for e in check['issues'] if e not in decision['errors'])
            if decision['errors'] and check['verified_originals']:
                check['verified_originals'] = False
            if ref:
                decision['reference'] = {k:ref[k] for k in ('file','sha256','card') if k in ref}
            if other and (other['errors'] or not other['print']['ok']):
                decision['errors'].append('The alternative failed content or print checks')
            if decision['errors']:
                decision['status'] = 'blocked'
            else:
                series.register(book, decision, records[0])
            report['series'] = decision
            save()
    else:
        if frozen:
            report['series'] = dict(status='blocked', errors=['Fix content or print before registration'])
        elif single and not standalone:
            if series.DEFAULT.exists():
                report['series'] = dict(status='blocked', errors=[
                    'Active project journal. Use --plan and --design for new figures or --standalone for inspection'])
            elif source.resolve().is_relative_to(Path.cwd().resolve()):
                report['series'] = series.standalone(records[0], source)
            else:
                report['series'] = dict(status='untracked', recent=[], signals=[], skipped=[])
        save()
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path, nargs='?')
    cli.add_argument('--consider', choices=sorted(series.TASKS), help='Read-only: examine a question before choosing a chart')
    cli.add_argument('--plan', type=Path, help='Before drawing: design JSON to compare against this project')
    cli.add_argument('--prior', type=Path, help='Directory containing previous final pairs for --consider or --plan')
    cli.add_argument('--series', type=Path, help='Project journal (default lab-notebook/figure-series.json)')
    cli.add_argument('--design', type=Path, help='Saved plan.json for a single finished SVG')
    cli.add_argument('--reference', type=Path, help='Bind the colour reference in --plan and compare it to the final pair on review')
    cli.add_argument('--reference-board', type=Path, help='Compare all permitted indexed colour references in one new local PNG')
    cli.add_argument('--alternative', type=Path, help='Other rendered SVG/PDF pair for comparison')
    cli.add_argument('--select', choices=['primary','alternative'], default='primary',
                     help='Which planned design the positional final SVG represents')
    cli.add_argument('--reason', help='Describe the comparison or the scientific reason for reuse')
    cli.add_argument('--keep', choices=['interval','specified','comparable'], help='Justified reuse exception')
    cli.add_argument('--standalone', action='store_true', help='Inspect only, without project history')
    cli.add_argument('--out', type=Path, help='Fresh output directory, required except for --consider')
    cli.add_argument('--strict-print', action='store_true', help='also fail on print errors')
    cli.add_argument('--print-width-mm', type=float, help='final insertion width, defaults to PDF width')
    cli.add_argument('--min-pt', type=float, default=8., help='minimum type at print width (default 8 pt)')
    cli.add_argument('--fonts', nargs='+', help='permitted PDF font families, quote multi-word names')
    args = cli.parse_args()
    try:
        if args.reference_board:
            if len(sys.argv) != (2 if sys.argv[1].startswith('--reference-board=') else 3):
                cli.error('Use --reference-board <new.png> separately')
            library = local_library()
            cards = reference_board(library,args.reference_board)
            print('Reference board:',args.reference_board,', '.join(cards))
            for name, spec in marked_plates(library):
                card = spec['card']
                print(card, ' '.join(palettes[card]), name, library['plates'][name], sep=' | ')
            raise SystemExit(0)
        if args.consider:
            allowed = {'--consider', '--prior', '--series'}
            if args.source or any(a.split('=',1)[0] not in allowed for a in sys.argv[1:] if a.startswith('--')):
                cli.error('--consider is read-only. Use only --series and --prior with it')
            view = series.consider(args.consider, args.series, args.prior)
            print(json.dumps(reference_hint(view, local_library()), ensure_ascii=not sys.stdout.encoding.lower().startswith('utf'), indent=2))
            raise SystemExit(0)
        if not args.out:
            cli.error('--out is required for planning or review')
        if args.plan:
            if any((args.source, args.design, args.alternative, args.reason, args.keep, args.standalone,
                    args.select != 'primary')):
                cli.error('Use --plan separately, before drawing')
            library = local_library()
            request = series._load(args.plan)
            series.validate(request)
            bound = plan_reference(args.reference,library,request)
            scope = reference_scope(request.get('color'),bound,library)
            if scope:
                cli.error(scope[0])
            decision = series.prepare(args.plan, args.out, args.series, args.prior, reference=bound)
            if bound and bound.get('card'):
                print('Original reference card:',bound['card'],palettes[bound['card']])
            if decision['design'].get('color'):
                context = decision['color_context']
                for key in ('new_roles','inherited_roles','changed_roles','repeated_sets','reassigned_inks'):
                    if context.get(key):
                        print(key,context[key])
                choice = decision['design']['color']
                names = choice.get('export_names',{})
                table = {names.get(k,k): v.upper() for k,v in choice['colors'].items()}
                if not decision['color_issues'] and len(set(table.values())) == len(table):
                    with (args.out/'colors.json').open('x',encoding='utf8') as fp:
                        json.dump(dict(colors=table),fp,ensure_ascii=False,indent=2)
                        fp.write('\n')
                    print('For named roles use --color-map', args.out/'colors.json')
            if library:
                reference = decision['design'].get('color',{}).get('reference','')
                if not any(Path(k).name in reference for k in library['plates']):
                    print('Local references are available. If permitted compare an original, not just the previous figure or bundled examples. See --consider for the local index.')
            print('Journal:', (args.series or series.DEFAULT).resolve())
            print('Manuscript colours:', decision['color_history'])
            if decision['source_cards']:
                print('Selected source cards:', decision['source_cards'])
                if len(decision['source_cards']) > 1:
                    print('Review a single-card candidate first. Keep cross-card inks when justified by the reference, readability or prior roles.')
            for issue in decision['color_issues']:
                print('Resolve before drawing:', issue)
            print('Recent main structures:', decision['main_history'])
            print('Supporting panels:', decision['support_history'])
            print('Suggested:', decision['suggestions'], 'Signals:', decision['signals'])
            print('Compare for this question:', decision['comparison'])
            print('Compare a rendered alternative or justify reuse.' if decision['signals']
                  else 'Recheck the actual geometry after drawing.')
            print('Saved', args.out/'plan.json')
            raise SystemExit(1 if decision['color_issues'] else 0)
        if not args.source or args.prior:
            cli.error('Supply SVG, directory or manifest. Use --prior only with --plan')
        result = review(args.source, args.out, print_width_mm=args.print_width_mm,
                        min_pt=args.min_pt, fonts=args.fonts, journal=args.series,
                        design=args.design, alternative=args.alternative, reason=args.reason,
                        keep=args.keep, select=args.select, standalone=args.standalone, reference=args.reference)
    except (ValueError, KeyError, OSError, ET.ParseError, pdf.FileDataError) as exc:
        cli.error(str(exc))
    print(len(result['figures']), 'figures,', result['checked_rules'], 'content rules,',
          len(result['prompts']), 'within-batch repetition signals. Inspect the sheets manually.')
    if 'reference' in result:
        print('Inspect both at reading size:', args.out/result['reference']['sheet'])
    for plate in result['figures']:
        for error in plate['errors']:
            print(plate['id'], 'content:', error)
        if 'pdf_colors' in plate:
            print('Actual PDF inks:',plate['pdf_colors']['inks'])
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
    decision = result.get('series', {})
    if decision:
        print('Series:', decision['status'], 'signals:', decision.get('signals', []))
        if 'primary' in decision:
            print('Main:', decision['primary'], 'Supporting:', decision['support'], 'Observed:', decision['observed'])
        if 'color_review' in decision:
            print('Reference colours:',decision['color_review']['reference'])
        manual = decision.get('color_review',{}).get('manual_names')
        if manual:
            print('Verify group-to-ink mapping manually (no matching export name):', manual)
        if decision.get('source_check') == 'manual':
            print('Verify both sources, units and statistical definitions manually.')
        if decision.get('skipped'):
            print('Prior files requiring manual checks:', [r['id'] for r in decision['skipped']])
        if args.design:
            print('Journal:', (args.series or series.DEFAULT).resolve())
        if decision['status'] == 'untracked':
            print('Adjacent files only. Start --plan for persistent cross-round checks.')
        for issue in decision.get('errors', []):
            print(issue)
    raise SystemExit(0 if result['contracts_ok'] and (result['print_ok'] or not args.strict_print)
                     and decision.get('status') != 'blocked' else 1)
