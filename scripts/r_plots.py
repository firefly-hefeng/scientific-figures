"""Render a CSV with installed R packages. Use --probe to inspect availability."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess

from lxml import etree as ET
import pymupdf as pdf
import layout_guard
from palettes import named_colors, palettes
import style_guard


HERE = Path(__file__).resolve().parent
DEFAULTS = dict(heatmap='Garnet', upset='Canopy', ridge='Porcelain', swarm='Canopy', alluvial='Garnet')
SV = '{http://www.w3.org/2000/svg}'
INK = '{http://www.inkscape.org/namespaces/inkscape}'
ET.register_namespace('inkscape', INK[1:-1])


def rscript(path):
    if path:
        return str(path.resolve(strict=True))
    exe = shutil.which('Rscript')
    if exe:
        return exe
    if os.name == 'nt':
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r'SOFTWARE\R-core\R') as key:
                    exe = Path(winreg.QueryValueEx(key, 'InstallPath')[0])/'bin/Rscript.exe'
                    if exe.is_file():
                        return str(exe)
            except OSError:
                continue
    raise ValueError('Rscript not found. Specify the installed executable with --rscript.')


def run(exe, script, mode, cwd):
    env = dict(os.environ)
    if os.name == 'nt':
        for key in ('LC_ALL', 'LC_CTYPE', 'LANG'):
            if env.get(key) == 'C.UTF-8':
                env.pop(key)
    subprocess.run([exe, '--vanilla', str(script), mode], cwd=cwd, env=env, check=True)


def save(path, record):
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False)+'\n', 'utf8')


def layers(src, dest):
    """Inline the known svglite defaults, preserving clip groups and original paint order."""
    tree = ET.parse(str(src), ET.XMLParser(resolve_entities=False, no_network=True))
    css = tree.find('.//'+SV+'style')
    expected = ('.svglite line,.svglite polyline,.svglite polygon,.svglite path,.svglite rect,.svglite circle'
                '{fill:none;stroke:#000000;stroke-linecap:round;stroke-linejoin:round;stroke-miterlimit:10.00;}'
                '.svglite text{white-space:pre;}.svglite g.glyphgroup path{fill:inherit;stroke:none;}')
    if (css is None or re.sub(r'\s+', '', css.text) != expected.replace(' ', '')
            or tree.find('.//*[@class="glyphgroup"]') is not None):
        raise ValueError('Unrecognized svglite CSS or outlined glyphs. Inspect layers/plot.svg')
    css.getparent().remove(css)
    clips = {}
    for i, cp in enumerate(tree.iter(SV+'clipPath')):
        clips['url(#'+cp.get('id')+')'] = f'url(#clip-{i})'
        cp.set('id', f'clip-{i}')
    counts = Counter()
    for parent in list(tree.iter(SV+'g')):
        if 'clip-path' in parent.attrib:
            parent.set('clip-path', clips[parent.get('clip-path')])
        last = None
        for node in list(parent):
            tag = style_guard.tag(node)
            if tag not in ('text', 'rect', 'circle', 'line', 'polyline', 'polygon', 'path'):
                last = None
                continue
            role = {'text':'labels', 'circle':'points', 'line':'lines', 'polyline':'lines',
                    'polygon':'areas', 'rect':'blocks', 'path':'paths'}[tag]
            if role != last:
                counts[role] += 1
                group = ET.Element(SV+'g', id=f'{role}-{counts[role]}')
                group.set(INK+'groupmode', 'layer')
                group.set(INK+'label', f'{role.title()} {counts[role]}')
                parent.insert(parent.index(node), group)
                last = role
            group.append(node)
            node.set('id', group.get('id')+'-'+str(len(group)))
            if tag == 'text':
                node.set('white-space', 'pre')
            else:
                # Inline style overrides these presentation attributes in SVG.
                for key, value in [('fill', 'none'), ('stroke', '#000000'), ('stroke-linecap', 'round'),
                                   ('stroke-linejoin','round'), ('stroke-miterlimit', '10')]:
                    if key not in node.attrib and not re.search(r'(?:^|;)\s*'+key+r'\s*:', node.get('style','')):
                        node.set(key, value)
    tree.write(str(dest), encoding='utf-8', xml_declaration=True)


def render(args, exe):
    kind, source, out, name = args.kind, args.csv, args.out, args.name or args.kind
    if not source or not args.unit or not out or not kind:
        raise ValueError('Supply a chart, a CSV, --unit and --out')
    if not re.fullmatch('[a-zA-Z][a-zA-Z0-9_-]{0,49}', name) or not args.unit.isprintable():
        raise ValueError('Use a short ASCII figure ID and a printable unit')
    if any(x is not None and (not math.isfinite(x) or x <= 0) for x in (args.bw, args.step, args.width)):
        raise ValueError('Use finite positive dimensions and scales')
    if (args.bw is not None) != (kind == 'ridge') or (args.step is not None and kind != 'heatmap'):
        raise ValueError('--bw is required only for ridge. --step applies only to heatmap')
    if args.width is not None and not 89 <= args.width <= 180:
        raise ValueError('Use 89–180 mm')
    if args.font and (not args.font.isprintable() or args.font != args.font.strip()):
        raise ValueError('Use an installed font family name')
    if args.color_map and kind not in ('ridge', 'swarm', 'alluvial'):
        raise ValueError('This reader has no categorical colour map')
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError('Use a new or empty output directory')
    raw = source.read_bytes()
    text = raw.decode('utf-8-sig')
    rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
    if (len(rows) < 2 or len(set(rows[0])) != len(rows[0]) or not all(rows[0])
            or any(len(row) != len(rows[0]) for row in rows)
            or any(not s.isprintable() or s.strip() != s for row in rows for s in row)):
        raise ValueError('Use a rectangular UTF-8 CSV, unique headers and trimmed fields')
    key = named_colors(args.color_map, [], args.palette) if args.color_map else {}
    palette = key.get('palette') or args.palette or DEFAULTS[kind]
    module = 'r_distribution.R' if kind in ('ridge','swarm') else 'r_'+kind+'.R'
    cfg = dict(kind=kind, module=module, unit=args.unit, font=args.font, width=args.width,
               palette=palette, card=palettes[palette], strict=args.strict_colors,
               bw=args.bw, step=args.step, colors=key.get('colors'), key_sha256=key.get('sha256'),
               columns=rows[0], rows=len(rows)-1, source_sha256=sha256(raw).hexdigest())
    figures, book, code, data, art = [out/d for d in ('figures','lab-notebook','code','data','layers')]
    for directory in (figures, book, code, data, art):
        directory.mkdir(parents=True)
    (data/'input.csv').write_bytes(text.encode('utf8'))
    if key:
        shutil.copyfile(args.color_map, data/'colors.json')
    for file in ('r_plots.R', module, 'r_plots.py', 'palettes.py', 'style_guard.py', 'layout_guard.py'):
        shutil.copyfile(HERE/file, code/file)
    save(code/'options.json', cfg)
    run(exe, 'code/r_plots.R', kind, out)
    plan = json.loads((book/'plan.json').read_text('utf8'))
    labels = [style_guard.serial(s) for s in plan['labels']]
    numbers = [s for s in labels if style_guard.NUMBER.fullmatch(s)]
    rules = dict(palette=palette, labels=Counter(labels)-Counter(numbers), numeric_values=numbers,
                 numbers=len(numbers), tints=plan['tints'] or {}, strict_colors=args.strict_colors)
    save(book/(name+'-rules.json'), rules)
    svg, page = figures/(name+'.svg'), figures/(name+'.pdf')
    layers(art/'plot.svg', svg)
    shutil.copyfile(art/'plot.pdf', page)
    style = style_guard.check(svg, rules)
    save(book/(name+'-style.json'), style)
    report = layout_guard.check(page, svg, plan['pt'][0]/layout_guard.PT)
    save(book/(name+'-layout.json'), report)
    with pdf.open(page) as doc:
        if doc[0].get_images() or not doc[0].get_drawings() or not doc[0].get_fonts():
            raise ValueError('Expected vector geometry and embedded type')
        doc[0].get_pixmap(dpi=300).save(str(figures/(name+'.png')))
    if not style['ok'] or not report['ok'] or report['small'] or report['fonts_to_review']:
        raise ValueError(f"Inspect {book}: {style['errors'] + report['errors'] + report['review']}")
    print(name, plan['font'], report['min_pt'], 'pt', report['size_mm'], 'mm', 'Review:', report['review'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind', nargs='?', choices=DEFAULTS)
    parser.add_argument('csv', nargs='?', type=Path)
    parser.add_argument('--probe', action='store_true')
    parser.add_argument('--rscript', type=Path)
    parser.add_argument('--name')
    parser.add_argument('--unit')
    parser.add_argument('--font')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--palette', choices=palettes)
    parser.add_argument('--color-map', type=Path)
    parser.add_argument('--strict-colors', action='store_true')
    parser.add_argument('--width', type=float)
    parser.add_argument('--bw', type=float)
    parser.add_argument('--step', type=float)
    args = parser.parse_args()
    try:
        exe = rscript(args.rscript)
        if args.probe:
            run(exe, HERE/'r_plots.R', '--probe', None)
        else:
            render(args, exe)
    except (csv.Error, ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
