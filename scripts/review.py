"""Read-only review of one figure pair or a folder. No history or candidate required."""
import argparse, json, re
from pathlib import Path
from collections import defaultdict
import pymupdf as pdf
from PIL import Image,ImageDraw,ImageFont
import layout_guard

def inspect(stem, width=None, minimum=None, geometry=False):
    page=stem.parent/(stem.name+'.pdf'); svg=stem.parent/(stem.name+'.svg')
    result={'name':stem.name,'errors':[],'review':[]}
    if not svg.is_file() or not page.is_file():
        result['errors'].append('Missing companion PDF or SVG')
        return result
    try:
        report=layout_guard.check(page,svg)
        result.update(layout_guard.print_report(report,print_width_mm=width,min_pt=minimum))
        result['layout']=report
        with pdf.open(page) as doc:
            f=doc[0]
            result['images']=len(f.get_image_info())
            result['paths']=len(f.get_drawings())
            if result['images'] and not result['paths']:result['review'].append('Raster content without vector paths. Verify intended image and editability.')
            if not f.get_text().strip() and not result['images'] and not result['paths']:result['errors'].append('Empty PDF')
        if geometry:
            import mark_profile
            result['geometry']=mark_profile.profile(page)
        info=stem.parent/(stem.name+'.json')
        if info.exists():
            try:
                meta=json.loads(info.read_bytes())
                if meta.get('layout',{}).get('pdf_sha256')==report['pdf_sha256']:
                    result['declared_colors']=meta.get('style',{}).get('colors') or {}
            except (ValueError,AttributeError):pass
    except Exception as e:result['errors'].append(str(e))
    result['ok']=not result['errors']
    return result

def batch(source,out,width=None,minimum=None,geometry=False):
    source,out=Path(source),Path(out)
    stems=sorted({p.with_suffix('') for p in source.iterdir() if p.suffix in ('.pdf','.svg')}) if source.is_dir() else [source.with_suffix('') if source.suffix in ('.pdf','.svg') else source]
    if not stems:raise ValueError('No pairs to inspect')
    out.mkdir(exist_ok=False,parents=True)
    rows=[];inks=defaultdict(set)
    for i,stem in enumerate(stems):
        r=inspect(stem,width,minimum,geometry)
        rows.append(r)
        for role,color in r.get('declared_colors',{}).items():inks[role].add(color)
        if i%6==0:
            sheet=Image.new('RGB',(1440,3*502),'white');draw=ImageDraw.Draw(sheet)
        x=i%2*720;y=(i%6//2)*502
        draw.text((x+12,y+6),f'{i+1:02}  {stem.name}',fill='black',font=ImageFont.load_default(size=17))
        if 'layout' in r:
            with pdf.open(stem.parent/(stem.name+'.pdf')) as d:
                a=d[0];s=min(700/a.rect.width,460/a.rect.height)
                pix=a.get_pixmap(matrix=pdf.Matrix(s,s))
                sheet.paste(Image.frombytes('RGB',(pix.width,pix.height),pix.samples),(x+10,y+32))
        if i%6==5 or i==len(stems)-1:
            sheet.crop((0,0,1440,y+502)).save(out/f'sheet-{i//6+1:02}.png')
    report={'figures':rows,'role_changes_to_review':{k:sorted(v) for k,v in inks.items() if len(v)>1}}
    (out/'review.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
    return report

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source');cli.add_argument('--out',required=True)
    cli.add_argument('--width-mm',type=float);cli.add_argument('--min-pt',type=float)
    cli.add_argument('--geometry',action='store_true')
    a=cli.parse_args()
    r=batch(a.source,a.out,a.width_mm,a.min_pt,a.geometry)
    for x in r['figures']:print(x['name'],x['errors'],x['review'])
    raise SystemExit(int(any(x['errors'] for x in r['figures'])))
