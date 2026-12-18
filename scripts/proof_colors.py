"""Render a PDF plate for visual checks. Proofs are disposable, separate from artwork."""
import argparse
import hashlib
from itertools import combinations
import json
from pathlib import Path

import numpy as np
from PIL import Image
import pymupdf as pdf


def _linear(rgb):
    values = rgb.astype(np.float32) / 255
    return np.where(values <= .04045, values / 12.92, ((values + .055) / 1.055)**2.4)


def _luminance(linear):
    return linear @ np.array([.2126, .7152, .0722], dtype=np.float32)


def simulate(rgb, mode):
    """Input is an sRGB raster with integer samples. Return an RGB proof."""
    linear = _linear(rgb)
    if mode == 'gray':
        y = _luminance(linear)
        result = np.repeat(y[:, :, None], 3, axis=2)
    elif mode in ('deuteranomaly', 'protanomaly'):
        from colorspacious.cvd import machado_et_al_2009_matrix
        matrix = machado_et_al_2009_matrix(mode, 100).astype(np.float32)
        result = np.clip(linear @ matrix.T, 0, 1)
    else:
        raise ValueError('Unknown proof type')
    encoded = np.where(result <= .0031308, result * 12.92, 1.055 * result**(1/2.4) - .055)
    return np.rint(np.clip(encoded, 0, 1) * 255).astype(np.uint8)


def _text_advice(page, pixels, matrix):
    """Estimate local background from the majority RGB in each rendered glyph box."""
    checked = uncertain = 0
    warnings = []
    ratio_limit = 4.5
    frame = pdf.IRect(0, 0, pixels.shape[1], pixels.shape[0])
    for span in page.get_texttrace():
        if span['type'] != 0 or span['opacity'] != 1 or span['colorspace'] != 3:
            continue
        ink = tuple(round(c * 255) for c in span['color'])
        worst = None
        for code, _, _, bounds in span['chars']:
            if chr(code).isspace():
                continue
            x, y, u, v = (pdf.Rect(bounds) * matrix).irect & frame
            if u <= x or v <= y or (u-x)*(v-y) < 16:
                uncertain += 1
                continue
            area = pixels[y:v, x:u]
            values, counts = np.unique(area, return_counts=True)
            index = counts.argmax()
            bg = int(values[index])
            paper = tuple(bg.to_bytes(3, 'big'))
            same = all(abs(a-b) <= 1 for a, b in zip(ink, paper))
            # A solid patch in a different ink may hide text. A bold glyph may dominate its own box.
            if 2 * counts[index] <= area.size or (len(values) == 1) != same:
                uncertain += 1
                continue
            checked += 1
            low, high = sorted(_luminance(_linear(np.array([ink, paper]))))
            ratio = float((high + .05) / (low + .05))
            if ratio < ratio_limit and (worst is None or ratio < worst[0]):
                worst = (ratio, bg, bounds)
        if worst:
            ratio, bg, bounds = worst
            warnings.append(dict(ink='#' + bytes(ink).hex().upper(), background=f'#{bg:06X}',
                                 ratio=round(ratio, 3), box_pt=[round(x, 2) for x in bounds]))
    return dict(ratio_limit=ratio_limit, checked_glyphs=checked, uncertain_glyphs=uncertain,
                low_contrast_spans=len(warnings),
                examples=sorted(warnings, key=lambda row: row['ratio'])[:10])


def _fill_advice(page, pixels, scale, modes):
    """Count visible flat interiors of broad PDF fills, excluding thin strokes and image-only inks."""
    inks = {}
    for path in page.get_cdrawings():
        if not path.get('fill') or path['fill_opacity'] != 1:
            continue
        box = pdf.Rect(path['rect'])
        if min(box.width, box.height) < 72/25.4 or box.get_area() < 4 * (72/25.4)**2:
            continue
        # MuPDF truncates RGB fractions. Keep the nearest nominal HEX for looking up the recipe.
        color = int.from_bytes(bytes(int(c * 255) for c in path['fill']), 'big')
        if color not in (0, 0xFFFFFF):
            inks[color] = '#' + bytes(round(c * 255) for c in path['fill']).hex().upper()
    mid = pixels[1:-1, 1:-1]
    flat = ((mid == pixels[:-2, 1:-1]) & (mid == pixels[2:, 1:-1]) &
            (mid == pixels[1:-1, :-2]) & (mid == pixels[1:-1, 2:]))
    values, counts = np.unique(mid[flat], return_counts=True)
    minimum = 4 * (scale * 72 / 25.4)**2
    areas = sorted(((int(n), int(c)) for c, n in zip(values, counts)
                    if n >= minimum and c in inks), reverse=True)
    colors = [color for _, color in areas[:16]]
    labels = [inks[c] for c in colors]
    pairs = {}
    limit = 16
    if len(colors) > 1:
        rgb = np.array([[tuple(c.to_bytes(3, 'big')) for c in colors]], dtype=np.uint8)
        for mode in modes:
            proof = simulate(rgb, mode)[0].astype(int)
            distances = sorted((int(np.abs(proof[i] - proof[j]).max()), i, j)
                               for i, j in combinations(range(len(colors)), 2))
            pairs[mode] = dict(near_pairs=sum(d <= limit for d, _, _ in distances),
                               closest=[dict(colors=[labels[i], labels[j]], max_channel_gap=d)
                                        for d, i, j in distances[:5]])
    return dict(colors=labels, omitted=len(areas)-len(colors), gap_limit=limit, pairs=pairs)


def _advice(page, modes):
    # Independent sampling scale keeps comparisons stable when preview DPI changes.
    scale = min(300/72, 2048/max(page.rect.width, page.rect.height))
    matrix = pdf.Matrix(scale, scale)
    pix = page.get_pixmap(matrix=matrix, colorspace=pdf.csRGB, alpha=False)
    samples = np.frombuffer(pix.samples_mv, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    pixels = samples @ np.array([65536, 256, 1], dtype=np.uint32)
    return dict(sample_dpi=round(72 * scale, 2),
                text=_text_advice(page, pixels, page.rotation_matrix * matrix),
                fills=_fill_advice(page, pixels, scale, modes))


def render(source, folder, dpi=144, cvd=False):
    source, folder = Path(source), Path(folder)
    if not 36 <= dpi <= 600:
        raise ValueError('Expected 36 to 600 dpi')
    modes = ['color', 'gray']
    if cvd:
        modes.extend(['deuteranomaly', 'protanomaly'])
    with pdf.open(source) as doc:
        if len(doc) != 1 or not doc.is_pdf:
            raise ValueError('Supply one single-page PDF at a time')
        pix = doc[0].get_pixmap(dpi=dpi, colorspace=pdf.csRGB, alpha=False)
        try:
            advice = _advice(doc[0], modes[1:])
        except (ValueError, RuntimeError, OverflowError, TypeError) as error:
            # A non-standard text or drawing stream must not suppress ordinary proofs.
            advice = dict(unavailable=str(error))
    rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    info = dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                width_px=pix.width, height_px=pix.height, dpi=dpi, proofs={}, advice=advice)
    folder.mkdir(parents=True, exist_ok=True)
    for name in modes:
        f = folder / (source.stem + '-proof-' + name + '.png')
        image = rgb if name == 'color' else simulate(rgb, name)
        Image.fromarray(image).save(f, dpi=(dpi, dpi))
        info['proofs'][name] = f.name
    (folder / (source.stem + '-proof.json')).write_text(
        json.dumps(info, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--dpi', type=int, default=144)
    parser.add_argument('--cvd', action='store_true', help='Also simulate two color vision conditions with colorspacious')
    args = parser.parse_args()
    print(json.dumps(render(args.pdf, args.out, args.dpi, args.cvd)))


if __name__ == '__main__':
    main()
