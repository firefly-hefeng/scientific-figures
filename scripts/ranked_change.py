"""Ranked individual changes and aligned paired measurements, for positive ratio scales."""
import argparse
import csv
import json
import math
import re
from collections import Counter
from fractions import Fraction
from pathlib import Path

import layout_guard
from palettes import resolve_roles
from style_guard import NUMBER
import studio as st


def read_pairs(source):
    """Sort by the exact ratio. Preserve source order on ties."""
    result, seen = [], set()
    with Path(source).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, []) != ['id', 'before', 'after']:
            raise ValueError('Expected columns id,before,after')
        for i, row in enumerate(reader, 2):
            if len(row) != 3 or not re.fullmatch(r'[A-Za-z0-9]{1,3}', row[0]):
                raise ValueError(f'Line {i}: use 1–3 alphanumeric characters for each ID')
            uid, a, b = row
            if uid in seen:
                raise ValueError(f'Duplicate pair ID {uid}')
            seen.add(uid)
            if not all(re.fullmatch(r'[0-9]{1,9}(?:\.[0-9]{1,9})?', s) for s in (a, b)):
                raise ValueError(f'Line {i}: expected complete nonnegative decimal measurements')
            start, end = Fraction(a), Fraction(b)
            if not start:
                raise ValueError(f'Zero baseline for {uid}: use absolute differences')
            result.append((uid, start, end, 100*(end-start)/start))
    if not 2 <= len(result) <= 30:
        raise ValueError('Layout supports 2–30 pairs. For larger samples use another layout.')
    return sorted(result, key=lambda r: -r[3])


def scale(values):
    """Include zero and use enclosing round limits for both panels."""
    lo, hi = min(0, min(values)), max(0, max(values))
    if hi == lo:
        raise ValueError('No observed changes. Use a paired dot plot.')
    step = (hi-lo)/5
    power = 10**math.floor(math.log10(step))
    tick = next(f*power for f in (1, 2, 2.5, 5, 10, 20) if f*power >= step)
    ticks = [tick*j for j in range(math.floor(lo/tick), math.ceil(hi/tick)+1)]
    if max(len(f'{t:g}') for t in ticks) > 7:
        raise ValueError('Rescale units or widen tick label area.')
    return ticks


def draw(source, name, unit, palette=None, *, color_map=None):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,39}', name):
        raise ValueError('Use a short output name beginning with an ASCII letter')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ()/.-]{0,24}', unit):
        raise ValueError('Use a brief measurement label including the units')
    rows = read_pairs(source)
    ticks = scale([float(r[3]) for r in rows])
    raw_ticks = scale([float(t) for r in rows for t in r[1:3]])
    count, left, right = len(rows), 16., 178.
    step = (right-left)/count
    bar_width = min(8., .78*step)
    if any((len(uid)*2.55 > step-.6) for uid, *_ in rows):
        raise ValueError('Shorten IDs to fit the column width')
    palette, (increase, decrease, after), mapping = resolve_roles(
        palette, ('increase', 'decrease', 'after'), color_map)
    rules = dict(palette=palette, labels=Counter(a=1, b=1), numbers=0,
                 numeric_values=[], bindings={}, appearance={}, images=[])
    if mapping:
        rules['color_key'] = mapping
    layers = [[[], []], [[], []]]
    offsets = [0, 64]

    def put(j, annotation, gid, fn, *, at=None, shape=None, label=None, ink=None):
        key = f'item{j}_item{int(annotation)}_{gid}'
        def pt(x, y):
            return [x*st.mm, (y+offsets[j])*st.mm]
        if label is not None:
            if NUMBER.fullmatch(label):
                rules['numbers'] += 1
                rules['numeric_values'].append(label)
            else:
                rules['labels'][label] += 1
            binding = dict(text=label, at=pt(*at))
        elif shape is not None:
            binding = dict(points=[pt(*p) for p in shape])
        else:
            binding = dict(uses=[pt(*at)], fill=ink)
        rules['bindings'][key] = binding
        layers[j][int(annotation)].append(fn)

    def text(j, gid, x, y, value, *, ha='left', bold=False, size=st.READOUT):
        put(j, True, gid, lambda a: a.text(x, y, value, ha=ha, va='baseline', gid=gid,
            fontsize=size, weight='bold' if bold else 'normal'), at=(x,y), label=value)

    def line(j, gid, x, y, u, v, width=.5):
        put(j, False, gid, lambda a: st.line(a, x, y, u, v, lw=width, gid=gid),
            shape=[(x,y),(u,v)])

    def dot(gid, x, y, ink, key=False):
        put(1, key, gid, lambda a: a.plot([x],[y],marker='o',ms=4.5,linestyle='none',
            mec='black',mew=.5,mfc=ink,gid=gid), at=(x,y),ink=ink)

    def bar(gid, x, y, w, h, ink, key=False):
        put(0, key, gid, lambda a: st.rect(a,x,y,w,h,ink,'black',.4,gid=gid),
            shape=[(x,y),(x+w,y),(x+w,y+h),(x,y+h)])
        rules['appearance'][f'item0_item{int(key)}_{gid}'] = {
            'fill':ink,'stroke':'#000000','stroke-width':.4}

    def axes(j, title, tick_list, top, bottom):
        def y(v):
            return bottom - (float(v)-tick_list[0])*(bottom-top)/(tick_list[-1]-tick_list[0])
        text(j,'measure',left,4.9,title,bold=True,size=st.HEADING)
        line(j,'scale',left,top,left,bottom,.55)
        for k, tick in enumerate(tick_list):
            line(j,f'tick-{k}',left-1,y(tick),left,y(tick))
            label = f'{tick:g}'.replace('-','−')
            text(j,f'value-{k}',left-2.2,y(tick)+.9,label,ha='right',size=st.READOUT)
        return y

    delta = axes(0, 'Relative change (%)',ticks,10.5,59.5)
    raw = axes(1,unit,raw_ticks,10.5,39.5)
    line(0,'zero',left,delta(0),right,delta(0),.6)
    line(1,'baseline',left,41.15,right,41.15,.55)
    for k,(label,ink,operator) in enumerate([('Increase',increase,1), ('Decrease',decrease,-1),
                                              ('Unchanged',None,0)]):
        n = sum(((v>0)-(v<0)) == operator for _,_,_,v in rows)
        x = 85+31*k
        if operator == 0:
            line(0,'key-zero',x,3.95,x+3,3.95,1.3)
        else:
            bar(f'key-{k}',x,2.85,3,2.2,ink,True)
        text(0,f'key-label-{k}',x+4.5,4.85,f'{label} ({n})',size=st.READOUT)
    dot('key-before',133,3.94,'#FFFFFF',True)
    dot('key-after',156,3.94,after,True)
    text(1,'before',135.3,4.85,'Before')
    text(1,'after',158.3,4.85,'After')
    text(1,'id',left-2.2,46.,'ID',ha='right',bold=True)
    for i,(uid,start,end,pct) in enumerate(rows):
        x = left+(i+.5)*step
        base, tip = delta(0), delta(pct)
        if pct:
            if abs(tip-base) < .35:
                raise ValueError(f'Change for {uid} below print resolution. Add a detail panel or use dots.')
            bar(f'change-{i}',x-bar_width/2,base,bar_width,tip-base,increase if pct>0 else decrease)
        else:
            line(0,f'unchanged-{i}',x-1.5,base,x+1.5,base,1.3)
        line(1,f'link-{i}',x-1,raw(start),x+1,raw(end),.55)
        dot(f'start-{i}',x-1,raw(start),'#FFFFFF')
        dot(f'end-{i}',x+1,raw(end),after)
        text(1,f'unit-{i}',x,46.,uid,ha='center',size=st.READOUT)

    def paint(j, ann):
        def render(panel):
            panel.index_at = (.94,3.25)
            ax = panel.layer('Labels' if ann else 'Measurements')
            for fn in layers[j][ann]:
                fn(ax)
        return render

    specs = [(key,0,offsets[j],180,h,paint(j,0),paint(j,1))
             for j,(key,h) in enumerate([('a',62.8),('b',48.)])]
    outcome = st.assemble_checked(name,180,112,specs,rules=rules)
    f = Path('figures')/name
    book = Path('lab-notebook')
    check = layout_guard.check(f.with_suffix('.pdf'),f.with_suffix('.svg'),180)
    (book/f'{name}-layout.json').write_text(json.dumps(check,indent=2,ensure_ascii=False),'utf8')
    with (book/f'{name}-rank.csv').open('w',encoding='utf8',newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['id','before','after','percent'])
        for uid,a,b,v in rows:
            writer.writerow([uid,float(a),float(b),float(v)])
    if not check['ok'] or check['review']:
        raise ValueError(f'Inspect {name}-layout.json for the layout issues')
    return outcome


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv',type=Path,help='id,before,after in the same ratio-scale units')
    parser.add_argument('--name',default='RankedChange')
    parser.add_argument('--unit',required=True,help='Measurement and unit, e.g. Error (mV)')
    parser.add_argument('--palette', help='Card name or comma-separated built-in HEX values for increase, decrease, after')
    parser.add_argument('--color-map', type=Path, help='JSON colour key for increase, decrease and after')
    args = parser.parse_args()
    try:
        report = draw(args.csv, args.name, args.unit, args.palette, color_map=args.color_map)
        print(report['bindings_verified'], 'verified bindings')
    except (ValueError, csv.Error, OSError) as exc:
        parser.error(str(exc))
