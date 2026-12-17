"""Render a PDF plate for visual checks. Proofs are disposable, separate from artwork."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
import pymupdf as pdf


def simulate(rgb, mode):
    """Input is an sRGB raster with integer samples. Return an RGB proof."""
    values = rgb.astype(np.float32) / 255
    linear = np.where(values <= .04045, values / 12.92, ((values + .055) / 1.055)**2.4)
    if mode == 'gray':
        y = linear @ np.array([.2126, .7152, .0722], dtype=np.float32)
        result = np.repeat(y[:, :, None], 3, axis=2)
    elif mode in ('deuteranomaly', 'protanomaly'):
        from colorspacious.cvd import machado_et_al_2009_matrix
        matrix = machado_et_al_2009_matrix(mode, 100).astype(np.float32)
        result = np.clip(linear @ matrix.T, 0, 1)
    else:
        raise ValueError('Unknown proof type')
    encoded = np.where(result <= .0031308, result * 12.92, 1.055 * result**(1/2.4) - .055)
    return np.rint(np.clip(encoded, 0, 1) * 255).astype(np.uint8)


def render(source, folder, dpi=144, cvd=False):
    source, folder = Path(source), Path(folder)
    if not 36 <= dpi <= 600:
        raise ValueError('Expected 36 to 600 dpi')
    with pdf.open(source) as doc:
        if len(doc) != 1 or not doc.is_pdf:
            raise ValueError('Supply one single-page PDF at a time')
        pix = doc[0].get_pixmap(dpi=dpi, colorspace=pdf.csRGB, alpha=False)
    rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    modes = ['color', 'gray']
    if cvd:
        modes.extend(['deuteranomaly', 'protanomaly'])
    info = dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                width_px=pix.width, height_px=pix.height, dpi=dpi, proofs={})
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
