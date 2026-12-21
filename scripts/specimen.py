"""Extract a measured pixel window without interpolation or colour conversion."""
from pathlib import Path
from hashlib import sha256
import json, math, argparse
from PIL import Image


def extract(file, box, out, source, rights, spacing_um=None):
    file, out = Path(file), Path(out)
    if not source.strip() or not rights.strip():
        raise ValueError('Specify source and use conditions')
    if len(box) != 4 or not all(type(u) is int for u in box):
        raise ValueError('Use four integer boundary coordinates')
    if spacing_um is not None and (len(spacing_um) != 2 or
            not all(type(u) in (int, float) and 0 < u < math.inf for u in spacing_um)):
        raise ValueError('Supply positive finite x,y spacing in micrometres')
    x0, y0, x1, y1 = box
    with Image.open(file) as im:
        if (im.format != 'PNG' or im.mode not in ('L', 'RGB') or im.n_frames != 1
                or im.getexif().get(274, 1) != 1 or 'transparency' in im.info):
            raise ValueError('Use a single unrotated opaque 8-bit L or RGB PNG')
        with file.open('rb') as f:
            if f.read(25)[24] != 8:
                raise ValueError('Use the native image tool for other bit depths')
        if not (0 <= x0 < x1 <= im.width and 0 <= y0 < y1 <= im.height):
            raise ValueError('Invalid or out-of-bounds ROI')
        crop = im.crop(box)
        size = list(im.size)
    out.mkdir(parents=True, exist_ok=False)
    target = out/'pixels.png'
    crop.save(target)
    with Image.open(target) as check:
        if check.mode != crop.mode or check.size != crop.size or check.tobytes() != crop.tobytes():
            raise ValueError('PNG round-trip failed')
    record = dict(source=source, rights=rights, file=file.name, source_size_px=size,
                  sha256=sha256(file.read_bytes()).hexdigest(),
                  coordinates='top left, 0-based, [x0,x1) by [y0,y1)', box=list(box),
                  size_px=list(crop.size), mode=crop.mode, spacing_um=spacing_um,
                  size_um=None if spacing_um is None else [n*s for n,s in zip(crop.size,spacing_um)],
                  crop_sha256=sha256(target.read_bytes()).hexdigest())
    (out/'source.json').write_text(json.dumps(record,ensure_ascii=False,indent=2,allow_nan=False),'utf8')
    return record


def match_embedded(svg, sources):
    """Bind decoded PNG payloads to source pixels, independent of PNG encoder metadata."""
    import base64, io
    from collections import Counter
    from lxml import etree as ET

    def key(img):
        if img.mode not in ('L','RGB','RGBA','P') or img.n_frames != 1:
            raise ValueError('Unsupported source format')
        return (img.size, sha256(img.convert('RGBA').tobytes()).hexdigest())

    expected = Counter()
    for file in sources:
        with Image.open(file) as img:
            expected[key(img)] += 1
    tree = ET.parse(str(svg), ET.XMLParser(no_network=True,resolve_entities=False))
    payloads = []
    for node in tree.xpath('//*[local-name()="image"]'):
        url = node.get('{http://www.w3.org/1999/xlink}href',node.get('href',''))
        if not url.startswith('data:image/png;base64,'):
            raise ValueError('Supply embedded PNG')
        data = base64.b64decode(''.join(url.split(',',1)[1].split()),validate=True)
        with Image.open(io.BytesIO(data)) as img:
            expected[key(img)] -= 1
        payloads.append(sha256(data).hexdigest())
    if any(expected.values()):
        raise ValueError('Source pixels or count do not match embedded PNGs')
    return payloads


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('file')
    p.add_argument('--box',type=int,nargs=4,required=True)
    p.add_argument('--out',required=True)
    p.add_argument('--source',required=True)
    p.add_argument('--rights',required=True)
    p.add_argument('--spacing-um',type=float,nargs=2)
    print(extract(**vars(p.parse_args())))
