"""Local proof sheets for voluntary reference study and comparing stages."""
from pathlib import Path
from hashlib import sha256
import argparse, json
import pymupdf
from PIL import Image, ImageOps, ImageDraw, ImageFont

EXT = {'.png','.jpg','.jpeg','.tif','.tiff','.webp','.pdf','.bmp'}


def proof(p, page, size):
    if p.suffix.lower() == '.pdf':
        with pymupdf.open(p) as doc:
            if not 1 <= page <= len(doc):
                raise ValueError('Missing PDF page')
            f = doc[page-1]
            k = min(size[0]/f.rect.width, size[1]/f.rect.height)
            pix = f.get_pixmap(matrix=pymupdf.Matrix(k,k),colorspace=pymupdf.csRGB)
            return Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
    with Image.open(p) as raw:
        im = ImageOps.exif_transpose(raw)
        im.thumbnail(size, Image.Resampling.LANCZOS)
        bg = Image.new('RGBA',im.size,'white')
        bg.alpha_composite(im.convert('RGBA'))
        return bg.convert('RGB')


def sheets(paths, out, page=1, compare=False):
    out = Path(out).resolve()
    if out.exists() or page < 1:
        raise ValueError('Use a fresh output directory and a positive page number')
    paths = [Path(f).expanduser().resolve(strict=True) for f in paths]
    if compare:
        if len(paths) != 2 or any(not p.is_file() for p in paths):
            raise ValueError('Compare two files')
    else:
        if len(paths) != 1 or not paths[0].is_dir():
            raise ValueError('Supply one authorized directory')
        base = paths[0]
        paths = sorted(p for p in base.rglob('*') if p.is_file() and
                       p.suffix.lower() in EXT and p.resolve().is_relative_to(base))
    groups = []
    seen = {}
    for p in paths:
        key = sha256(p.read_bytes()).hexdigest()
        if not compare and key in seen:
            seen[key]['duplicates'].append(str(p))
        else:
            item = dict(path=str(p),sha256=key,duplicates=[])
            groups.append(item)
            seen[key] = item
    if not groups:
        raise ValueError('No supported reference images')
    out.mkdir(parents=True)
    cols, rows, w, h = (2,1,1060,1280) if compare else (3,3,490,485)
    step = cols*rows
    for start in range(0,len(groups),step):
        subset = groups[start:start+step]
        sheet = Image.new('RGB',(cols*w,((len(subset)-1)//cols+1)*h),'#EFF2F3')
        draw = ImageDraw.Draw(sheet)
        top_height = 0
        for j,record in enumerate(subset):
            x,y = j%cols*w,j//cols*h
            file = Path(record['path'])
            label = ['A','B'][j] if compare else f'{start+j+1:02}'
            record['label'] = label
            record['sheet'] = start//step+1
            record['page'] = page if file.suffix.lower()=='.pdf' else 1
            try:
                im = proof(file,page,(w-16,h-42))
                top_height = max(top_height, im.height)
                sheet.paste(im,(x+(w-im.width)//2,y+33))
            except (OSError,ValueError,RuntimeError) as err:
                if compare:
                    raise
                record['error'] = str(err)
                label += '  Check original'
            draw.text((x+10,y+4),label,fill='#253B42',font=ImageFont.load_default(size=19))
        if compare:
            sheet = sheet.crop((0,0,cols*w,top_height+40))
        sheet.save(out/f'sheet-{start//step+1:02}.png')
    (out/'index.json').write_text(json.dumps(groups,ensure_ascii=False,indent=2),'utf8')
    return groups


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=['browse','compare'])
    ap.add_argument('paths',nargs='+')
    ap.add_argument('--out',required=True)
    ap.add_argument('--page',type=int,default=1)
    args = ap.parse_args()
    for result in sheets(args.paths,args.out,args.page,args.mode=='compare'):
        print(result['label'], result['path'], result.get('error',''))
