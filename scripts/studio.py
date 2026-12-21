"""Standalone Matplotlib masters. Translation-only SVG / PDF compositing in mm."""
from contextlib import contextmanager
import sys
import warnings
import matplotlib as mpl
if 'matplotlib.pyplot' not in sys.modules:
    mpl.use('Agg')
from pathlib import Path
from lxml import etree as ET
import json, hashlib, re, os, math
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Ellipse,Polygon,PathPatch,Circle
from matplotlib.path import Path as Path2
from matplotlib.colors import to_rgb,LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.transforms import Affine2D
import numpy as np
import pymupdf as pdf
from PIL import Image
mm=72/25.4
sv='http://www.w3.org/2000/svg'
ink='http://www.inkscape.org/namespaces/inkscape'
ET.register_namespace('inkscape',ink)

# Physical points at final size. Measure and render from the same roles.
READOUT, LABEL, HEADING, PANEL = 8., 8.5, 9., 10.5
AXIS_PT, POINT_PT, CAP_PT = .58, 5., 5.


def _family(font=None):
    families = {f.name for f in mpl.font_manager.fontManager.ttflist}
    for choice in ([font] if font is not None else ['Arial', 'DejaVu Sans', 'Liberation Sans']):
        if isinstance(choice, str) and choice in families:
            return choice
    raise ValueError(f'No matching installed font family for {font or "publication text"}')


def project_style(palette=None, *, color_map=None, font=None):
    """One portable set of physical defaults for arbitrary Python and R plots."""
    from palettes import named_colors, pool
    key = named_colors(color_map, [], palette) if color_map else {}
    name = key.get('palette', palette)
    # A typography-only context must not silently decide which series uses which ink.
    # Explicit styles exported by earlier releases still carry their original palette.
    card = pool(name) if name is not None else ['#000000']
    return dict(font=_family(font), sizes=dict(readout=READOUT, label=LABEL, heading=HEADING, panel=PANEL),
                palette=name, card=card, colors=key.get('colors'),
                color_key_sha256=key.get('sha256'), axis_pt=AXIS_PT, point_pt=POINT_PT, cap_pt=CAP_PT)


def read_style(source):
    """Validate styles before drawing. Avoid palette drift between successive jobs."""
    from palettes import _unique_keys
    style = json.loads(Path(source).read_text('utf-8-sig'), object_pairs_hook=_unique_keys)
    if not isinstance(style, dict):
        raise ValueError('Supply a project style exported by studio.py')
    expected = project_style(style.get('palette'), font=style.get('font'))
    sizes = style.get('sizes')
    if (set(style) != set(expected) or not isinstance(sizes, dict)
            or set(sizes) != set(expected['sizes']) or style['card'] != expected['card']
            or style['font'] != expected['font']):
        raise ValueError('Invalid project style or inconsistent colour card')
    dims = [*sizes.values(), style['axis_pt'], style['point_pt'], style['cap_pt']]
    if not all(type(v) in (int, float) and 0 < v < math.inf for v in dims):
        raise ValueError('Use positive finite physical dimensions')
    table = style.get('colors')
    if (table is None) != (style['color_key_sha256'] is None):
        raise ValueError('Missing colour map or provenance')
    if table is not None and (not isinstance(table, dict) or not table
            or not re.fullmatch('[0-9a-f]{64}', str(style['color_key_sha256']))
            or any(not k.isprintable() or not k.strip() or k != k.strip() or v not in style['card'] for k, v in table.items())
            or len(set(table.values())) != len(table)):
        raise ValueError('Invalid project colour map')
    return style


@contextmanager
def publication(source=None, *, palette=None, color_map=None, font=None):
    """Local Matplotlib settings, including plots made through third-party packages."""
    if source is not None and any(x is not None for x in (palette, color_map, font)):
        raise ValueError('Use an exported style or choose the style parameters')
    spec = read_style(source) if source is not None else project_style(palette, color_map=color_map, font=font)
    with mpl.rc_context(), warnings.catch_warnings():
        warnings.filterwarnings('error', message='Glyph .* missing from font')
        defaults()
        sizes = spec['sizes']
        mpl.rcParams.update({'font.family':[spec['font']], 'axes.linewidth':spec['axis_pt'],
                             'font.size':sizes['label'], 'axes.labelsize':sizes['heading'],
                             'xtick.labelsize':sizes['label'], 'ytick.labelsize':sizes['label'],
                             'legend.fontsize':sizes['label'],
                             'lines.markersize':spec['point_pt'], 'errorbar.capsize':spec['cap_pt']/2,
                             })
        if spec['palette'] is not None:
            inks = list(spec['colors'].values()) if spec.get('colors') else spec['card']
            mpl.rcParams['axes.prop_cycle'] = mpl.cycler(color=inks)
        yield spec


def _place_categories(fig):
    """Test horizontal labels before angling. Prefer the shallowest separation in physical space."""
    axes = [a for a in fig.axes if a.axison and a.name == 'rectilinear']
    if not axes:
        return []
    fig.canvas.draw()
    plans = []
    for ax in axes:
        ticks = [t for t in ax.get_xticklabels() if t.get_visible() and t.get_text().strip()]
        if len(ticks) < 2 or any(t.get_rotation() or t.get_va() != 'top' for t in ticks):
            continue
        # Leave numeric scales, explicit rotations and top ticks alone.
        if (ax.xaxis.get_ticks_position() not in ('bottom','default')
                or not any(any(c.isalpha() for c in t.get_text()) for t in ticks)):
            continue
        boxes = sorted((t.get_window_extent() for t in ticks), key=lambda b:b.x0+b.x1)
        pad = fig.dpi * .45/25.4
        if all(b.x0-a.x1 >= pad for a,b in zip(boxes,boxes[1:])):
            continue
        # For aligned angled labels, separation perpendicular to the baselines
        # depends on tick pitch and text height, not the longest word.
        for angle in (35, 45, 55, 60):
            ax.tick_params(axis='x', labelrotation=angle)
            for t in ticks:
                t.set_ha('right')
                t.set_rotation_mode('anchor')
            fig.canvas.draw()
            xs = sorted(t.get_transform().transform(t.get_position())[0] for t in ticks)
            if min(np.diff(xs))*np.sin(np.deg2rad(angle)) >= max(b.height for b in boxes)+pad:
                plans.append(dict(axis=fig.axes.index(ax), angle=angle))
                break
        else:
            raise ValueError('Crowded category axis. Wrap names, transpose, split or widen the plot')
    return plans


def export_checked(fig, base, style, *, labels, bindings=None, appearance=None, tints=None, auto_angle=False, strict_colors=False, min_pt=None, image_sources=None):
    """Check a custom Matplotlib figure against a predeclared inventory at final size."""
    from collections import Counter
    from style_guard import NUMBER, check, serial
    import layout_guard
    base = Path(base)
    if base.suffix or not base.name or isinstance(labels, (str, bytes)):
        raise ValueError('Supply an extension-free output stem and an iterable of planned labels')
    paths = {k:base.with_suffix('.'+k) for k in ('svg','pdf','png','json')}
    if any(p.exists() for p in paths.values()):
        raise FileExistsError('Choose a fresh figure stem to protect earlier artwork')
    planned = [serial(str(s)) for s in labels]
    if not planned or not all(planned):
        raise ValueError('Plan the visible labels before exporting')
    nums = [s for s in planned if NUMBER.fullmatch(s)]
    rules = dict(palette=style['palette'], strict_colors=strict_colors, labels=Counter(planned)-Counter(nums),
                 numbers=len(nums), numeric_values=nums, bindings=bindings or {},
                 appearance=appearance or {}, tints=tints or {})
    angles = _place_categories(fig) if auto_angle else []
    # Constrained layout otherwise recomputes different panel placements for PDF and SVG.
    if fig.get_layout_engine() is not None:
        fig.canvas.draw()
        fig.set_layout_engine('none')
    base.parent.mkdir(parents=True, exist_ok=True)
    width = fig.get_figwidth()*25.4
    write(fig, base)
    preview(paths['pdf'])
    if image_sources is not None:
        from specimen import match_embedded
        rules['images'] = match_embedded(paths['svg'], image_sources)
    art = check(paths['svg'], rules)
    layout = layout_guard.check(paths['pdf'], paths['svg'], width)
    audit = layout_guard.print_report(layout, min_pt=min_pt)
    result = dict(style=style, angles=angles, rules=rules, artwork=art, layout=layout,
                  print=audit, visual_review='pending')
    paths['json'].write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n','utf8')
    if not art['ok'] or not audit['ok']:
        raise ValueError(f"Review {paths['json']}: {art['errors'] + audit['errors'] + audit['review']}")
    return result


def export(fig, base, *, print_width_mm=None, min_pt=None):
    """Open-ended artwork. Check physical output without a palette or text inventory."""
    import layout_guard
    base = Path(base)
    if base.suffix or not base.name:
        raise ValueError("Supply a file stem")
    paths = [base.with_suffix(ext) for ext in ('.pdf','.svg','.png','.json')]
    if any(p.exists() for p in paths):
        raise FileExistsError(base)
    base.parent.mkdir(exist_ok=True,parents=True)
    if fig.get_layout_engine() is not None:
        fig.canvas.draw()
        fig.set_layout_engine('none')
    with mpl.rc_context({'svg.fonttype':'none','pdf.fonttype':42,'savefig.bbox':None}):
        write(fig,base)
    preview(paths[0])
    layout = layout_guard.check(*paths[:2])
    report = layout_guard.print_report(layout, print_width_mm=print_width_mm, min_pt=min_pt)
    paths[-1].write_text(json.dumps(dict(layout=layout,print=report,visual_review='pending'), ensure_ascii=False,indent=2),'utf8')
    if not report['ok']:
        raise ValueError(report['errors'])
    return report


def defaults(*, historical=False):
    mpl.rcParams.update({'font.family':[_family()],'font.size':7 if historical else LABEL,'axes.labelsize':7 if historical else HEADING,'axes.linewidth':AXIS_PT,'axes.edgecolor':'black','axes.labelcolor':'black','text.color':'black','xtick.color':'black','ytick.color':'black',
    'axes.spines.top':False,'axes.spines.right':False,'xtick.major.size':2.05,'ytick.major.size':2.05,
    'xtick.major.width':.53,'ytick.major.width':.53,'xtick.major.pad':1.9,'ytick.major.pad':1.9,
    'xtick.labelsize':6.35 if historical else LABEL,'ytick.labelsize':6.35 if historical else LABEL,'axes.labelpad':2,'legend.frameon':False,'legend.fontsize':6.5 if historical else LABEL,
    'legend.borderaxespad':.2,'legend.handletextpad':.42,'legend.columnspacing':.95,'legend.handlelength':1.4,
    'lines.linewidth':.78,'pdf.fonttype':42,'svg.fonttype':'none','svg.hashsalt':'science4','image.interpolation':'none',
    'axes.unicode_minus':True,'savefig.bbox':None})
    if not historical:
        mpl.rcParams.update({'lines.markersize':POINT_PT, 'errorbar.capsize':CAP_PT/2})


def text(a,x,y,s,size=None,c='black',ha='left',bold=False,**kw):
    if size is None:
        size = 6.8 if getattr(a.figure, "_historical", False) else LABEL
    return a.text(x,y,s,color=c,fontsize=size,fontweight='bold' if bold else 'normal',va='center',ha=ha,**kw)
def rect(a,x,y,w,h,c,edge='none',lw=.48,**kw):
    a.add_patch(Rectangle((x,y),w,h,fc=c,ec=edge,lw=lw,**kw))
def line(a,x,y,u,v,c='black',lw=.5,**kw):
    return a.plot([x,u],[y,v],color=c,lw=lw,solid_capstyle='butt',**kw)
def frame(a,lw=.55):
    for s in a.spines.values():s.set(visible=True,linewidth=lw,color='black')
    return a
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def preview(path,width=None):
    with pdf.open(path) as d:
        d[0].get_pixmap(dpi=300).save(str(path.with_suffix('.png')))
    if width:
        img=Image.open(path.with_suffix('.png'))
        img.thumbnail((width,int(width*1.6)))
        img.save('lab-notebook/'+path.stem+'.png')
def write(fig,path):
    fig.savefig(path.with_suffix('.pdf'),transparent=True,metadata={'CreationDate':None})
    fig.savefig(path.with_suffix('.svg'),transparent=True,metadata={'Date':None})
    tree=ET.parse(str(path.with_suffix('.svg')))
    for node in tree.iter('{'+sv+'}g'):
        key=node.get('id','')
        if re.fullmatch(r'axes_[1-9][0-9]*', key) and int(key[5:]) <= len(fig.axes):
            ax=fig.axes[int(key.split('_')[1])-1]
            node.set('{'+ink+'}groupmode','layer')
            node.set('{'+ink+'}label',ax.get_label() or key)
    tree.write(str(path.with_suffix('.svg')),encoding='utf-8',xml_declaration=True)
    plt.close(fig)
def join(base,w,h,items):
    svg=ET.Element('{'+sv+'}svg',nsmap={None:sv,'inkscape':ink,'xlink':'http://www.w3.org/1999/xlink'},
        width=f'{w}mm',height=f'{h}mm',viewBox=f'0 0 {w*mm:.7f} {h*mm:.7f}',version='1.1')
    doc=pdf.open()
    page=doc.new_page(width=w*mm,height=h*mm)
    for i,(path,x,y,label) in enumerate(items):
        with pdf.open(path.with_suffix('.pdf')) as src:
            r=src[0].rect
            assert x>=0 and y>=0 and x*mm+r.width<=w*mm+.01 and y*mm+r.height<=h*mm+.01
            page.show_pdf_page(pdf.Rect(x*mm,y*mm,x*mm+r.width,y*mm+r.height),src,0)
        root=ET.parse(str(path.with_suffix('.svg'))).getroot()
        assert np.allclose([r.width,r.height],list(map(float,root.get('viewBox').split()[2:])),atol=.001)
        prefix='item'+str(i)+'_'
        g=ET.SubElement(svg,'{'+sv+'}g',id='p'+str(i),transform=f'translate({mm*x:.7f} {mm*y:.7f})')
        g.set('{'+ink+'}groupmode','layer');g.set('{'+ink+'}label',label)
        for obj in root.iter():
            for k,v in list(obj.attrib.items()):
                if k=='id':obj.set(k,prefix+v)
                elif k.endswith('href') and v.startswith('#'):obj.set(k,'#'+prefix+v[1:])
                elif 'url(#' in v:obj.set(k,v.replace('url(#','url(#'+prefix))
        for obj in list(root):
            if obj.tag!='{'+sv+'}metadata':g.append(obj)
    ET.ElementTree(svg).write(str(base.with_suffix('.svg')),encoding='utf-8',xml_declaration=True)
    doc.save(base.with_suffix('.pdf'),garbage=4,deflate=True)
    doc.close()
def manifest(panel,x,y):
    p=panel.out
    return dict(id=p.name,mm=[x,y,panel.w,panel.h],axes=panel.axes,
        sha256={str(q):sha(q) for q in [t.with_suffix(ext) for t in [panel.raw,panel.over,p] for ext in ['.pdf','.svg']]})
class Panel:
    def __init__(self,key,w,h):
        self.w,self.h=w,h
        self.historical = False
        self.index_at=(.75, 2.8)
        self.raw=Path('layers')/(key+'-base')
        self.over=Path('layers')/(key+'-annotations')
        self.out=Path('figures')/key
        self.fig=plt.figure(figsize=(w/25.4,h/25.4))
        self.axes=[]
    def ax(self,x,y,w,h,name,free=False):
        assert x>=0 and y>=0 and x+w<=self.w+.001 and y+h<=self.h+.001,(name,x,y,w,h)
        self.axes.append((name,x,y,w,h))
        a=self.fig.add_axes([x/self.w,1-(y+h)/self.h,w/self.w,h/self.h],label=name)
        if free:
            a.set(xlim=(0,w),ylim=(h,0));a.axis('off')
        return a
    def layer(self,name):return self.ax(0,0,self.w,self.h,name,True)
    def export(self,t,notes):
        write(self.fig,self.raw)
        self.fig=plt.figure(figsize=(self.w/25.4,self.h/25.4))
        self.fig._historical = self.historical
        if notes:notes(self)
        if t:
            text(self.layer('Index'),*self.index_at,t,9.7 if self.historical else PANEL,bold=True)
        write(self.fig,self.over)
        join(self.out,self.w,self.h,[(self.raw,0,0,'Artwork'),(self.over,0,0,'Annotations')])
        preview(self.out.with_suffix('.pdf'))
def assemble(name,w,h,panels,make_panel=Panel,*,historical=False):
    panels = list(panels)
    labels = [panel[0] for panel in panels]
    if (not labels or len(labels) != len(set(labels)) or
            (labels != [''] and any(not label.strip() for label in labels))):
        raise ValueError('Use unique panel labels or a single unlettered panel')
    defaults(historical=historical)
    for folder in ['layers','figures','lab-notebook']:Path(folder).mkdir(exist_ok=True)
    placements=[]; records=[]
    for t,x,y,u,v,plot,annotation in panels:
        assert not any(min(x+u,l+a)-max(x,l)>.001 and min(y+v,k+b)-max(y,k)>.001 for l,k,a,b in [d['mm'] for d in records])
        p=make_panel(name+(t or '-panel'),u,v)
        p.historical = p.fig._historical = historical
        if historical:
            p.index_at = (.65, 2.52)
        plot(p)
        p.export(t,annotation)
        placements.append((p.out,x,y,t or 'Panel'))
        records.append(manifest(p,x,y))
    dest=Path('figures')/name
    join(dest,w,h,placements)
    preview(dest.with_suffix('.pdf'),1210)
    Path('lab-notebook/'+name+'.json').write_text(json.dumps(dict(size=[w,h],panels=records),indent=1),encoding='utf8')


def assemble_checked(name, w, h, panels, make_panel=Panel, *, rules=None, fonts=None):
    """Check a new plate after assembly. Legacy examples still use assemble()."""
    from style_guard import check
    import layout_guard

    book = Path('lab-notebook')
    file = book / 'rules' / (name + '.json')
    if rules is None:
        if not file.exists():
            raise FileNotFoundError(f'Missing approved rules: {file}')
    else:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(rules, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    # Audit against the persisted JSON so replaying the CLI uses the same rules.
    rules = json.loads(file.read_text(encoding='utf-8-sig'))
    rules_digest = sha(file)
    assemble(name, w, h, panels, make_panel)
    svg = Path('figures') / (name + '.svg')
    report = check(svg, rules)
    layout = layout_guard.check(svg.with_suffix('.pdf'), svg, w)
    # Pure artwork may have no text. Any declared or visible type must pass at final size.
    if layout['text_spans'] or report['labels'] or rules.get('numbers'):
        audit = layout_guard.print_report(layout, fonts=fonts)
        report['print'] = audit
        report['errors'].extend(audit['errors'])
    else:
        report['errors'].extend(layout['errors'])
    report['ok'] = report['ok'] and not report['errors']
    report['visual_review'] = 'pending'
    report['svg_sha256'] = sha(svg)
    report['rules_sha256'] = rules_digest
    if sha(file) != rules_digest:
        report['ok'] = False
        report['errors'].append('Rules changed during assembly')
    (book / (name + '-style.json')).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    if not report['ok']:
        raise ValueError(f'{name}: ' + ', '.join(report['errors']))
    return report


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Save reusable final-size defaults for Python and R')
    parser.add_argument('--style-out', required=True, type=Path)
    parser.add_argument('--palette')
    parser.add_argument('--color-map', type=Path)
    parser.add_argument('--font')
    args = parser.parse_args()
    try:
        spec = project_style(args.palette, color_map=args.color_map, font=args.font)
        with args.style_out.open('x', encoding='utf8') as out:
            json.dump(spec, out, ensure_ascii=False, indent=2)
            out.write('\n')
    except (ValueError, OSError) as error:
        parser.error(str(error))
