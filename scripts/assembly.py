"""Assemble existing SVG/PDF pairs in mm. No redraw, raster conversion or palette rules."""
import argparse, hashlib, json, math, re
from pathlib import Path
from lxml import etree as ET
import pymupdf as pdf
from layout_guard import PT, length

SVG='{http://www.w3.org/2000/svg}'
INK='{http://www.inkscape.org/namespaces/inkscape}'
URL=re.compile(r"""url\(\s*['"]?#([^\s)'"]+)['"]?\s*\)""")
def positive(v):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not 0<v<math.inf:
        raise ValueError('Expected positive finite size in millimetres')
    return v
def read_pair(stem, prefix):
    p=stem.with_suffix('.svg')
    data=p.read_bytes()
    if re.search(br'<!ENTITY|<\?xml-stylesheet',data,re.I):
        raise ValueError('External SVG definitions cannot be placed')
    root=ET.fromstring(data,ET.XMLParser(resolve_entities=False,no_network=True,remove_comments=True))
    if root.tag!=SVG+'svg': raise ValueError('Expected SVG')
    dims=[length(root.get(k,'')) for k in ('width','height')]
    view=[float(x) for x in re.split(r'[,\s]+',root.get('viewBox','').strip())]
    if len(view)!=4 or not all(math.isfinite(x) for x in view) or min(view[2:])<=0 or abs(view[2]*dims[1]/view[3]-dims[0])>.15:
        raise ValueError('Use proportional SVG page and viewBox')
    ids=root.xpath('//@id')
    if len(ids)!=len(set(ids)): raise ValueError('Duplicate SVG IDs')
    known=set(ids)
    def ref(key):
        if key not in known: raise ValueError('Broken reference '+key)
        return prefix+'art_'+key
    for e in root.iter():
        if not isinstance(e.tag,str): continue
        name=ET.QName(e).localname
        if name in ('script','foreignObject','animate','set'): raise ValueError('Use static artwork')
        if name=='style':
            if re.sub(r'\s+','',e.text or '').rstrip(';') not in ('','*{stroke-linejoin:round;stroke-linecap:butt;}','*{stroke-linejoin:round;stroke-linecap:butt}'):
                raise ValueError('Inline CSS before assembly')
            # Scope Matplotlib defaults to this panel.
            if (e.text or '').strip():
                e.text='#'+prefix+'frame *{stroke-linejoin:round;stroke-linecap:butt;}'
        for attr,v in list(e.attrib.items()):
            local=ET.QName(attr).localname
            if local.startswith('on'): raise ValueError('No event handlers')
            if local=='id': e.set(attr,ref(v))
            elif local=='href':
                if v.startswith('#'):e.set(attr,'#'+ref(v[1:]))
                elif not v.startswith(('data:image/png;base64,','data:image/jpeg;base64,')):
                    raise ValueError('Embed images, remove external links')
            elif 'url(' in v:
                if 'url(' in URL.sub('',v):raise ValueError('Unresolved paint')
                e.set(attr,URL.sub(lambda m:'url(#'+ref(m[1])+')',v))
    return root,dims

def assemble(plan, dest):
    plan,dest=Path(plan),Path(dest)
    spec=json.loads(plan.read_text('utf-8-sig'))
    w,h=map(positive,spec['size_mm'])
    if not spec['items'] or dest.suffix:raise ValueError('Supply panels and output stem')
    files=[dest.with_suffix('.'+t) for t in ('svg','pdf','png','json')]
    if any(p.exists() for p in files): raise FileExistsError(dest)
    art=ET.Element(SVG+'svg',nsmap={None:SVG[1:-1],'inkscape':INK[1:-1]},width=f'{w}mm',height=f'{h}mm',viewBox=f'0 0 {w*PT} {h*PT}')
    records=[]; alerts=[]
    with pdf.open() as doc:
        page=doc.new_page(width=w*PT,height=h*PT)
        for i,d in enumerate(spec['items']):
            stem=plan.parent/d['stem']
            if stem.suffix:raise ValueError('Use stems without suffixes')
            prefix=f'panel{i}_'
            node,dims=read_pair(stem,prefix)
            x,y=d['xy_mm']
            a=positive(d.get('width_mm',dims[0]/PT)); b=a*dims[1]/dims[0]
            if type(x) not in (int,float) or type(y) not in (int,float):
                raise ValueError('Use numeric millimetres')
            if not (0<=x<=w-a+.002 and 0<=y<=h-b+.002):raise ValueError('Panel outside page: '+str(stem))
            box=pdf.Rect(x*PT,y*PT,(x+a)*PT,(y+b)*PT)
            for r in records:
                overlap=box & pdf.Rect(r['box_pt'])
                if not d.get('overlay') and min(overlap.width,overlap.height)>.05:alerts.append([r['name'],d['stem']])
            with pdf.open(stem.with_suffix('.pdf')) as src:
                if len(src)!=1 or src[0].rotation or max(abs(v-u) for v,u in zip(dims,src[0].rect[2:]))>.15:
                    raise ValueError('PDF/SVG page mismatch: '+str(stem))
                page.show_pdf_page(box,src,0)
            label=d.get('name',stem.name)
            layer=ET.SubElement(art,SVG+'g',id=prefix+'frame',attrib={INK+'label':label,INK+'groupmode':'layer'})
            for k,v in zip(('x','y','width','height'),(x,y,a,b)):node.set(k,str(v*PT))
            layer.append(node)
            records.append(dict(name=label,box_pt=list(box),scale=a*PT/dims[0],sha256={ext:hashlib.sha256(stem.with_suffix(ext).read_bytes()).hexdigest() for ext in ('.svg','.pdf')}))
        dest.parent.mkdir(exist_ok=True,parents=True)
        ET.ElementTree(art).write(str(files[0]),xml_declaration=True,encoding='utf-8')
        doc.save(files[1],garbage=4,deflate=True)
        page.get_pixmap(dpi=300).save(str(files[2]))
    result=dict(plan=spec,placements=records,check_overlap=alerts)
    files[3].write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
    return result
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('layout');ap.add_argument('stem')
    args=ap.parse_args()
    print(assemble(args.layout,args.stem)['check_overlap'])
