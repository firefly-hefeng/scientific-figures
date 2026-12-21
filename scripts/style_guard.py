"""Audit a static scientific SVG against its palette, labels and selected data marks.
Python 3.9+. Run: python style_guard.py plate.svg rules.json
Only the standard library and the adjacent palettes.py are needed.
"""
import argparse
import base64
import hashlib
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

from palettes import pool, verified_tints

NUMBER = re.compile(r'[+−-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+−-]?\d+)?')
ALLOWED_TAGS = set((
    'svg g path use defs rect circle ellipse line polygon polyline clipPath style '
    'text tspan image title desc symbol'
).split())
INKS = {
    'fill', 'stroke', 'color', 'flood-color', 'stop-color', 'lighting-color',
    'solid-color', 'text-decoration-color',
}
SAFE = set((
    'font font-size font-style font-weight font-family font-stretch text-anchor '
    'letter-spacing word-spacing dominant-baseline baseline-shift stroke-width '
    'stroke-linecap stroke-linejoin stroke-dashoffset stroke-dasharray '
    'stroke-miterlimit fill-rule clip-rule clip-path image-rendering vector-effect '
    'shape-rendering paint-order white-space'
).split())
UNSUPPORTED = {
    'filter', 'mask', 'mix-blend-mode', 'visibility', 'display', 'background',
    'background-color', 'text-decoration',
}
NEUTRALS = {'white': '#FFFFFF', 'black': '#000000', '#fff': '#FFFFFF', '#000': '#000000'}


def tag(node):
    return node.tag.rsplit('}', 1)[-1]


def serial(value):
    return ' '.join(value.split())


# Use the root SVG viewBox, as studio.join stacks translation-only layers.
SCALAR = r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?'
SEP = r'(?:\s*,\s*|\s+)'
PAIR = rf'({SCALAR}){SEP}({SCALAR})'
TRANSLATE = re.compile(rf'translate\(\s*({SCALAR})(?:{SEP}({SCALAR}))?\s*\)')
ZERO_ROTATION = re.compile(rf'rotate\(\s*[+-]?0(?:\.0+)?(?:{SEP}{PAIR})?\s*\)')
VERTEX = re.compile(rf'([ML])\s*{PAIR}\s*')
TOLERANCE = 0.01


def _position(value):
    if (not isinstance(value, (tuple, list)) or len(value) != 2 or
            not all(type(x) in (float, int) and math.isfinite(x) for x in value)):
        raise ValueError('expected a finite [x, y] pair')
    return value


def _offset(node, parents):
    """Refuse geometry we cannot compare, including unhandled ancestor transforms."""
    x = y = 0.0
    while node is not None:
        if tag(node) in ('defs', 'clipPath', 'metadata', 'symbol'):
            raise ValueError('target in a non-rendered container')
        if tag(node) == 'svg' and node in parents:
            raise ValueError('nested viewport')
        transform = node.get('transform', '').strip()
        if transform and not ZERO_ROTATION.fullmatch(transform):
            m = TRANSLATE.fullmatch(transform)
            if not m:
                raise ValueError('expected translation-only geometry')
            x += float(m[1])
            y += float(m[2] or 0)
        node = parents.get(node)
    return _position((x, y))


def _vertices(node):
    """Parse explicit absolute M/L pairs, optionally closed by Z."""
    data = node.get('d', '').strip()
    cursor = 0
    points = []
    while cursor < len(data):
        match = VERTEX.match(data, cursor)
        if not match or match[1] != ('L' if points else 'M'):
            break
        points.append((float(match[2]), float(match[3])))
        cursor = match.end()
    if len(points) < 2 or data[cursor:] not in ('', 'z', 'Z'):
        raise ValueError('expected one absolute M/L path')
    return points


def _verify_position(actual, desired, offset, index):
    x, y = _position(actual)
    u, v = _position(desired)
    dx, dy = offset
    if abs(x + dx - u) > TOLERANCE or abs(y + dy - v) > TOLERANCE:
        raise ValueError(f'position mismatch at point {index + 1}')


def _direct_fill(node):
    values = [node.get('fill')] if 'fill' in node.attrib else []
    for declaration in node.get('style', '').split(';'):
        key, _, value = declaration.partition(':')
        if key.strip().lower() == 'fill':
            values.append(value.strip())
    if len(values) > 1:
        raise ValueError('ambiguous marker fill')
    return values[0].upper() if values else None


def _verify_uses(target, rule, parents, ids):
    """Compare ordered instance origins and optional explicit series fill."""
    expected = rule['uses']
    fill = rule.get('fill')
    if 'fill' in rule and (not isinstance(fill, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', fill)):
        raise ValueError('expected series fill as #RRGGBB')
    nodes = [node for node in target.iter() if tag(node) == 'use']
    if not nodes or not isinstance(expected, (tuple, list)) or len(nodes) != len(expected):
        raise ValueError('use count mismatch')
    for index, (node, desired) in enumerate(zip(nodes, expected)):
        refs = [node.get(k) for k in ('href', '{http://www.w3.org/1999/xlink}href') if k in node.attrib]
        if len(refs) != 1 or not refs[0].startswith('#') or len(refs[0]) < 2:
            raise ValueError('expected one local marker reference')
        source = ids.get(refs[0][1:])
        if source is None or tag(source) != 'path' or source.get('transform'):
            raise ValueError('expected one untransformed marker path')
        if fill and (_direct_fill(source) is not None or _direct_fill(node) != fill.upper()):
            raise ValueError(f'marker fill mismatch at point {index + 1}')
        actual = (float(node.get('x', '0')), float(node.get('y', '0')))
        _verify_position(actual, desired, _offset(node, parents), index)


def _verify_binding(target, rule, parents, ids):
    keys = set(rule) if isinstance(rule, dict) else set()
    if keys in ({'uses'}, {'uses', 'fill'}):
        return _verify_uses(target, rule, parents, ids)
    if keys not in ({'text'}, {'text', 'at'}, {'points'}):
        raise ValueError('expected text, text with at, points or uses')
    kind = 'text' if 'text' in rule else 'path'
    matches = [node for node in target.iter() if tag(node) == kind]
    if len(matches) != 1:
        raise ValueError(f'expected one {kind} element, found {len(matches)}')
    mark = matches[0]
    if kind == 'text':
        actual = serial(''.join(mark.itertext()))
        if not actual or actual != rule['text']:
            raise ValueError('text mismatch')
        if 'at' not in rule:
            return
        if len(mark) or any(key in mark.attrib for key in ('dx', 'dy', 'rotate')):
            raise ValueError('expected simple text with one anchor')
        vertices = [(float(mark.get('x', '0')), float(mark.get('y', '0')))]
        expected = [rule['at']]
    else:
        vertices = _vertices(mark)
        expected = rule['points']
        if not isinstance(expected, (tuple, list)) or len(vertices) != len(expected):
            raise ValueError('vertex count mismatch')
    offset = _offset(mark, parents)
    for index, (actual, desired) in enumerate(zip(vertices, expected)):
        _verify_position(actual, desired, offset, index)


def _check_bindings(root, bindings, errors):
    """Only the assembled SVG has final IDs and final coordinates."""
    if not isinstance(bindings, dict):
        errors.add('bindings must map SVG IDs to rules')
        return 0
    if not bindings:
        return 0
    parents = {child: parent for parent in root.iter() for child in parent}
    targets = {}
    for node in root.iter():
        key = node.get('id')
        if key:
            targets[key] = None if key in targets else node
    checked = 0
    for key, rule in bindings.items():
        try:
            if not isinstance(key, str) or not key.strip() or key not in targets:
                raise ValueError('missing ID')
            if targets[key] is None:
                raise ValueError('duplicate ID')
            _verify_binding(targets[key], rule, parents, targets)
            checked += 1
        except (ValueError, OverflowError) as exc:
            errors.add(f'binding {key}: {exc}')
    return checked


def _declared(mark, key):
    values = [mark.get(key)] if key in mark.attrib else []
    for declaration in mark.get('style', '').split(';'):
        name, _, value = declaration.partition(':')
        if name.strip().lower() == key:
            values.append(value.strip())
    if len(values) != 1:
        raise ValueError('expected one direct declaration for ' + key)
    return values[0].strip()


def _check_appearance(root, rules, errors):
    """Check direct paint, line and type settings on unambiguously named marks."""
    if not isinstance(rules, dict):
        errors.add('appearance must map SVG IDs to properties')
        return 0
    if not rules:
        return 0
    parents = {child: parent for parent in root.iter() for child in parent}
    ids = {}
    for node in root.iter():
        key = node.get('id')
        if key in rules:
            ids[key] = None if key in ids else node
    checked = 0
    for key, props in rules.items():
        try:
            target = ids.get(key)
            if target is None or not isinstance(key, str) or not key.strip():
                raise ValueError('missing or duplicate ID')
            if not isinstance(props, dict) or not props:
                raise ValueError('empty or invalid appearance rule')
            marks = [n for n in target.iter() if tag(n) in
                     ('path', 'rect', 'line', 'polygon', 'polyline', 'circle',
                      'ellipse', 'text', 'use', 'image')]
            if len(marks) != 1 or tag(marks[0]) in ('image', 'use') or len(marks[0]):
                raise ValueError('expected one simple shape or text')
            m = marks[0]
            _offset(m, parents)
            for prop, desired in props.items():
                if prop not in ('fill', 'stroke', 'stroke-width', 'stroke-dasharray',
                                'font-size', 'font-weight'):
                    raise ValueError('unsupported appearance property')
                # SVG defaults to no stroke. An inherited outline still needs an explicit override.
                if prop == 'stroke' and desired == 'none':
                    ancestor = m
                    while ancestor is not None and 'stroke' not in ancestor.attrib and not re.search(
                            r'(?:^|;)\s*stroke\s*:', ancestor.get('style', ''), re.I):
                        ancestor = parents.get(ancestor)
                    if ancestor is None:
                        continue
                actual = _declared(m, prop)
                if prop in ('fill', 'stroke'):
                    matches = (isinstance(desired, str) and
                               re.fullmatch(r'#[a-fA-F0-9]{6}|none', desired) and
                               NEUTRALS.get(actual.lower(), actual.upper()) == desired.upper())
                else:
                    if prop.startswith('font-') and tag(m) != 'text':
                        raise ValueError('expected a text element')
                    if prop == 'stroke-dasharray':
                        parts = re.split(SEP, actual)
                        exp = desired
                    else:
                        parts = [actual[:-2] if actual.endswith('px') and prop != 'font-weight' else actual]
                        exp = [desired]
                    matches = (isinstance(exp, list) and len(parts) == len(exp) and
                               all(type(v) in (float, int) and math.isfinite(v) and v >= 0
                                   and re.fullmatch(SCALAR, part)
                                   and abs(float(part) - v) <= 1e-5
                                   for part, v in zip(parts, exp)))
                if not matches:
                    raise ValueError(prop + ' mismatch')
            checked += 1
        except (ValueError, OverflowError) as exc:
            errors.add(f'appearance {key}: {exc}')
    return checked


def check(svg, spec, partial=False):
    """Partial permits a subset for components. Always check the assembled plate in full."""
    if not isinstance(svg, bytes):
        svg = Path(svg).read_bytes()
    if re.search(br'<!ENTITY|<\?xml-stylesheet', svg, re.I):
        raise ValueError('External definitions or entities')
    root = ET.fromstring(svg)
    if tag(root) != 'svg':
        raise ValueError('Expected SVG')
    if not isinstance(spec, dict) or 'palette' not in spec:
        raise ValueError('Unknown palette')
    ink = set(NEUTRALS.values())
    if spec['palette'] is not None:
        ink.update(pool(spec['palette']))
    ink.update(verified_tints(spec))
    if not isinstance(spec['labels'], dict):
        raise ValueError('Expected label counts')
    counts = Counter(spec['labels'])
    if any(type(n) is not int or n < 1 or not s or serial(s) != s for s, n in counts.items()):
        raise ValueError('Invalid label counts')
    nt = spec['numbers']
    if type(nt) is not int or nt < 0:
        raise ValueError('Invalid numeric budget')
    imgs = Counter(spec.get('images', []))
    words, embedded = Counter(), Counter()
    numbers, swatches, errors = [], set(), set()
    advice = set()
    paint = errors if spec.get('strict_colors') else advice

    def prop(key, value, style=False):
        key = key.strip().lower()
        value = value.strip()
        if key in INKS:
            if value.lower() == 'none':
                return
            color = NEUTRALS.get(value.lower(), value.upper())
            if color not in ink:
                paint.add('ink ' + value[:60])
            swatches.add(color)
        elif key.endswith('opacity'):
            if not re.fullmatch(r'(?:1(?:\.0*)?|100%)', value):
                paint.add('opacity ' + value)
        elif key in UNSUPPORTED or key.startswith('on'):
            errors.add('unsupported ' + key)
        elif style and key not in SAFE:
            errors.add('style ' + key)
        elif 'url(' in value.lower():
            if key != 'clip-path' or not re.fullmatch(r'url\(#[\w.-]+\)', value):
                errors.add('external paint')

    def visit(node):
        name = tag(node)
        if name == 'metadata':
            return
        if name not in ALLOWED_TAGS:
            errors.add('element ' + name)
        if name == 'style':
            rule = re.sub(r'\s+', '', node.text or '')
            if rule and not re.fullmatch(r'\*\{stroke-linejoin:round;stroke-linecap:butt;?\}', rule):
                errors.add('CSS requires review')
        if name == 'text':
            text = serial(''.join(node.itertext()))
            if NUMBER.fullmatch(text):
                numbers.append(text)
            elif text:
                words[text] += 1
        if name == 'image' and not any(k.rsplit('}', 1)[-1] == 'href' for k in node.attrib):
            errors.add('unspecified raster')
        for key, value in node.attrib.items():
            key = key.rsplit('}', 1)[-1]
            if key == 'style':
                for decl in value.split(';'):
                    if not decl.strip():
                        continue
                    field, sep, setting = decl.partition(':')
                    if not sep:
                        errors.add('malformed style')
                    else:
                        prop(field, setting, True)
            elif key == 'href':
                if name == 'image' and value.startswith('data:image/png;base64,'):
                    data = ''.join(value.split(',', 1)[1].split())
                    payload = base64.b64decode(data, validate=True)
                    embedded[hashlib.sha256(payload).hexdigest()] += 1
                elif name != 'use' or not value.startswith('#'):
                    errors.add('unapproved reference')
            else:
                prop(key, value)
        for child in node:
            visit(child)

    visit(root)
    for label in words - counts:
        errors.add('unexpected or repeated label ' + label[:90])
    if not partial:
        for label in counts - words:
            errors.add('missing label ' + label[:90])
    if len(numbers) > nt or (not partial and len(numbers) != nt):
        errors.add(f'numeric labels {len(numbers)}/{nt}')
    if embedded - imgs or (not partial and imgs - embedded):
        errors.add('raster digest mismatch')
    if 'numeric_values' in spec:
        expected, actual = Counter(spec['numeric_values']), Counter(numbers)
        if actual - expected or (not partial and actual != expected):
            errors.add('numeric values changed')
    bindings = spec.get('bindings', {})
    verified = 0 if partial else _check_bindings(root, bindings, errors)
    appearance = spec.get('appearance', {})
    styled = 0 if partial else _check_appearance(root, appearance, errors)
    return dict(
        ok=not errors, errors=sorted(errors), review=sorted(advice), palette=spec['palette'], inks=sorted(swatches),
        appearance_verified=styled, appearance_requested=len(appearance) if isinstance(appearance, dict) else 0,
        bindings_verified=verified, bindings_requested=len(bindings) if isinstance(bindings, dict) else 0,
        partial=partial, labels=sum(words.values()), numbers=len(numbers), images=sum(embedded.values()),
    )


def paint_only_digest(svg):
    """Compare fixed exports modulo palette inks and Matplotlib marker hashes."""
    data = svg if isinstance(svg, bytes) else Path(svg).read_bytes()
    if re.search(br'<!ENTITY|<\?xml-stylesheet', data, re.I):
        raise ValueError('External definitions or entities')
    root = ET.fromstring(data)
    if tag(root) != 'svg':
        raise ValueError('Expected SVG')

    def color(value):
        stripped = value.strip()
        if re.fullmatch(r'#[a-fA-F0-9]{6}', stripped) and stripped.lower() not in ('#000000', '#ffffff'):
            return '<ink>'
        return value

    # Matplotlib's marker hash includes the color. Preserve the reference graph
    # by numbering only path definitions in the same document order.
    ids = Counter(node.get('id') for node in root.iter() if node.get('id'))
    if any(count > 1 for count in ids.values()):
        raise ValueError('Recolor comparison needs unique IDs')
    markers = {}
    for defs in root.iter():
        if tag(defs) == 'defs':
            for node in defs:
                key = node.get('id', '')
                if tag(node) == 'path' and re.fullmatch(r'(?:item[0-9]+_)*m[0-9a-f]{10}', key):
                    markers[key] = f'<marker:{len(markers)}>'
    for node in root.iter():
        if node.get('id') in markers:
            node.set('id', markers[node.get('id')])
        if tag(node) == 'use':
            for href in ('href', '{http://www.w3.org/1999/xlink}href'):
                target = node.get(href, '')
                if target.startswith('#') and target[1:] in markers:
                    node.set(href, '#' + markers[target[1:]])
        for key in ('fill', 'stroke'):
            if key in node.attrib:
                node.set(key, color(node.get(key)))
        if 'style' in node.attrib:
            fields = []
            for decl in node.get('style').split(';'):
                name, sep, value = decl.partition(':')
                if name.strip().lower() in ('fill', 'stroke'):
                    value = color(value)
                fields.append(name + sep + value)
            node.set('style', ';'.join(fields))
    return hashlib.sha256(ET.tostring(root, encoding='utf-8')).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('svg', type=Path)
    parser.add_argument('rules', type=Path)
    parser.add_argument('--recolor-of', type=Path, help='Verify the same export with only palette inks changed')
    args = parser.parse_args()
    try:
        report = check(args.svg, json.loads(args.rules.read_text(encoding='utf-8-sig')))
        if args.recolor_of:
            report['same_layout'] = paint_only_digest(args.svg) == paint_only_digest(args.recolor_of)
            if not report['same_layout']:
                report['errors'].append('Recolor comparison differs outside permitted colors')
                report['ok'] = False
    except (ValueError, KeyError, OSError, TypeError, OverflowError, ET.ParseError) as exc:
        report = {'ok': False, 'errors': [str(exc)]}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
