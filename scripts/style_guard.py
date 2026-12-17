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

from palettes import palettes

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


def check(svg, spec, partial=False):
    """Partial permits a subset for components. Always check the assembled plate in full."""
    if not isinstance(svg, bytes):
        svg = Path(svg).read_bytes()
    if re.search(br'<!ENTITY|<\?xml-stylesheet', svg, re.I):
        raise ValueError('External definitions or entities')
    root = ET.fromstring(svg)
    if tag(root) != 'svg':
        raise ValueError('Expected SVG')
    if not isinstance(spec, dict) or spec.get('palette') not in palettes:
        raise ValueError('Unknown palette')
    ink = {v.upper() for v in palettes[spec['palette']]} | set(NEUTRALS.values())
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

    def prop(key, value, style=False):
        key = key.strip().lower()
        value = value.strip()
        if key in INKS:
            if value.lower() == 'none':
                return
            color = NEUTRALS.get(value.lower(), value.upper())
            if color not in ink:
                errors.add('ink ' + value[:60])
            swatches.add(color)
        elif key.endswith('opacity'):
            if not re.fullmatch(r'(?:1(?:\.0*)?|100%)', value):
                errors.add('opacity ' + value)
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
    return dict(
        ok=not errors, errors=sorted(errors), palette=spec['palette'], inks=sorted(swatches),
        bindings_verified=verified, bindings_requested=len(bindings) if isinstance(bindings, dict) else 0,
        partial=partial, labels=sum(words.values()), numbers=len(numbers), images=sum(embedded.values()),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('svg', type=Path)
    parser.add_argument('rules', type=Path)
    args = parser.parse_args()
    try:
        report = check(args.svg, json.loads(args.rules.read_text(encoding='utf-8-sig')))
    except (ValueError, KeyError, OSError, TypeError, OverflowError, ET.ParseError) as exc:
        report = {'ok': False, 'errors': [str(exc)]}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
