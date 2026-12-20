"""Matched instrument errors at two visits. A worked 180 mm plate on the 24-pair CSV.

Relative changes, before/after order, measured error pairs and signed differences
are distinct views of one table. Geometry and typography are set in millimetres.
"""
import argparse
from bisect import bisect_right
from collections import Counter
import csv
import json
import math
from pathlib import Path
import re

import numpy as np
import layout_guard
from palettes import signed_scale
from ranked_change import read_pairs
import studio as S
from style_guard import NUMBER

BLACK, WHITE = '#000000', '#FFFFFF'
CUTS = [-30, -15, 0, 15, 30]
PLOTS = [(0,0,108,62), (110,0,70,138), (0,65,65,73), (66,65,42,73)]


def fmt(value):
    return f'{value:g}'.replace('-','−')


class Marks:
    """Build a layout plan and ID checks before drawing any panels."""

    def __init__(self, index, rules):
        self.i, self.spec = index, rules
        self.data, self.notes = [], []
        self.uid = 'item%d_item' % index

    def tone(self, change):
        return WHITE if change == 0 else self.spec['inks'][bisect_right(CUTS,change)]

    def xy(self, pt):
        x,y,*_ = PLOTS[self.i]
        return [float((x+pt[0])*S.mm),float((y+pt[1])*S.mm)]

    def label(self, key, x,y, value, align='left', bold=False, size=S.READOUT):
        value = str(value)
        if NUMBER.fullmatch(value):
            self.spec['numbers'] += 1
            self.spec['numeric_values'].append(value)
        else:
            self.spec['labels'][value] += 1
        base = y+.34*size/S.mm
        gid = self.uid+'1_'+key
        self.spec['bindings'][gid] = dict(text=value,at=self.xy((x,base)))
        self.spec['appearance'][gid] = {'font-size':size}
        self.notes.append(lambda ax: ax.text(x,base,value,ha=align,va='baseline',gid=key,
                          fontsize=size,weight='bold' if bold else 'normal',parse_math=False))

    def path(self, key, points, fill='none', edge=BLACK, lw=.44):
        pts = [(float(x),float(y)) for x,y in points]
        gid = self.uid+'0_'+key
        self.spec['bindings'][gid] = dict(points=list(map(self.xy,pts)))
        self.spec['appearance'][gid] = {'fill':fill, 'stroke':edge}
        if edge != 'none':
            self.spec['appearance'][gid]['stroke-width'] = lw
        def draw(ax):
            p = S.Path2(pts+[pts[0]],[S.Path2.MOVETO]+[S.Path2.LINETO]*(len(pts)-1)+[S.Path2.CLOSEPOLY])
            p.should_simplify = False
            ax.add_patch(S.PathPatch(p,facecolor=fill,edgecolor=edge,linewidth=lw,gid=key,
                                     capstyle='butt',joinstyle='round',clip_on=False))
        self.data.append(draw)

    def box(self, key,x,y,w,h,fill,edge=BLACK,lw=.4):
        self.path(key, [(x,y),(x+w,y),(x+w,y+h),(x,y+h)],fill,edge,lw)

    def line(self,key,points,lw=.46,color=BLACK):
        gid = self.uid+'0_'+key
        self.spec['bindings'][gid] = dict(points=list(map(self.xy,points)))
        self.spec['appearance'][gid] = {'stroke':color,'stroke-width':lw}
        self.data.append(lambda ax: ax.plot(*zip(*points),lw=lw,color=color,gid=key,
                         solid_capstyle='butt',solid_joinstyle='round',zorder=1))

    def dot(self,key,x,y,color,diameter=1.65,edge=.42):
        gid = self.uid+'0_'+key
        self.spec['bindings'][gid] = dict(uses=[self.xy((x,y))],fill=color)
        self.data.append(lambda ax: ax.plot([x],[y],marker='o',ms=diameter*S.mm,
                         mec=BLACK,mfc=color,mew=edge,linestyle='none',gid=key,zorder=2))

    def paint(self, base):
        def render(panel):
            panel.index_at=(.96,3.32)
            axis=panel.layer('Observations' if base else 'Type')
            for mark in (self.data if base else self.notes):
                mark(axis)
        return render

    def panel(self):
        return ('abcd'[self.i],*PLOTS[self.i],self.paint(True),self.paint(False))


def waterfall(a, rows):
    # Cut points label shared bin edges. The hollow point singles out exact zero.
    axis = lambda v: 27.6-.448*float(v)
    a.label('measure',11,3.4,'Change in RMSE (%)',bold=True,size=S.HEADING)
    a.line('ordinate',[(11,axis(40)),(11,axis(-60))],.55)
    a.line('zero',[(11,axis(0)),(107,axis(0))],.55)
    for j in range(-60,41,20):
        a.line(f'tick{j}',[(9.9,axis(j)),(11,axis(j))])
        a.label(f'ticktext{j}',8.7,axis(j),fmt(j),'right')
    id_row = axis(-60) + 4.6
    for j,(uid,_,_,pct) in enumerate(rows):
        x=13+4*j
        if pct:
            a.box('bar-'+uid,x-1.67,axis(0),3.34,axis(pct)-axis(0),a.tone(pct))
        else:
            a.dot('unchanged-'+uid,x,axis(0),WHITE,1.53)
        a.label('id-'+uid,x,id_row,uid,'center',size=S.READOUT)
    a.label('ids',8.9,id_row,'ID','right',True)
    a.label('n',107,3.4,f'n = {len(rows)}','right',True)
    for j,col in enumerate(a.spec['inks']):
        a.box(f'swatch-{j}',62+7*j,10,7,3.1,col,lw=.33)
    for j,t in enumerate(CUTS):
        a.label(f'edge-{j}',69+7*j,16,fmt(t),'center',size=S.READOUT)

    a.dot('zero-key',63,20.5,WHITE,1.53)
    a.label('zero-title',65.6,20.5,'Unchanged',size=S.READOUT)
    # The free region below the positive bars accommodates a signed count key.
    for j,(s,sign) in enumerate([('Increase',1),('Decrease',-1)]):
        vals=[v for *_,v in rows if v*sign>0]
        y=41+j*5.
        a.label(f'sign{j}',16,y,s,size=S.READOUT)
        a.label(f'count{j}',35,y,len(vals),'right',True,size=S.LABEL)
        seq=sorted(vals)
        for k,v in enumerate(seq):
            a.box(f'count-mark{j}-{k}',37+1.47*k,y-1,1.18,2,a.tone(v),lw=.23)


def ranks(b, rows):
    # Enumerate both orders explicitly. Cubic interpolation has horizontal end tangents.
    ordered=[sorted(rows,key=lambda r:(-r[k], r[0])) for k in (1,2)]
    pos=[{r[0]:14.4+j*5.21 for j,r in enumerate(s)} for s in ordered]
    b.label('title',35,3.35,'RMSE (mV)','center',True,S.HEADING)
    for key,x,title in [('codeL',4,'ID'),('t0',15,'Before'),('t1',55,'After'),('codeR',66,'ID')]:
        b.label(key,x,8.2,title,'center',True)
    b.line('divider',[(.9,10.9),(69.1,10.9)],.49)
    b.line('end',[(.9,137),(69.1,137)],.49)
    for uid,x,y,delta in sorted(rows,key=lambda r:abs(r[3])):
        left,right=[p[uid] for p in pos]
        band=[(22+26*t,left+(right-left)*t*t*(3-2*t)) for t in np.linspace(0,1,65)]
        pts=[(x,v-.83) for x,v in band]+[(x,v+.83) for x,v in reversed(band)]
        b.path('band-'+uid,pts,b.tone(delta),WHITE if delta else BLACK,.38)
    for uid,x,y,delta in rows:
        left,right=[p[uid] for p in pos]
        b.label('l-'+uid,4,left,uid,'center',size=S.READOUT)
        b.label('r-'+uid,66,right,uid,'center',size=S.READOUT)
        for j,(value,cy,cx,ex) in enumerate(((x,left,14.4,22),(y,right,55.6,48))):
            b.label(f'rmse{j}-'+uid,cx,cy,f'{float(value):.3f}','center',size=S.READOUT)
            b.dot(f'anchor{j}-'+uid,ex,cy,b.tone(delta),1.93)
    return [[r[0] for r in s] for s in ordered]


def scatter(c, rows):
    c.label('after',8.7,2.95,'After (mV)',bold=True,size=S.READOUT)
    space=46.125/4
    x=lambda v:9.5+space*(float(v)-.5)
    y=lambda v:61.5-space*(float(v)-.5)
    c.line('frame',[(x(.5),y(4.5)),(x(.5),y(.5)),(x(4.5),y(.5))],.55)
    for j in range(1,5):
        c.label(f'x{j}',x(j),64.75,j,'center')
        c.label(f'y{j}',6.7,y(j),j,'right')
        c.line(f'xt{j}',[(x(j),61.5),(x(j),62.4)])
        c.line(f'yt{j}',[(8.6,y(j)),(9.5,y(j))])
    c.label('before',32.6,70,'Before (mV)','center',True,S.LABEL)
    for i in range(20):
        v=.5+i*4/20
        c.line(f'identity-{i}',[(x(v),y(v)),(x(v+.12),y(v+.12))],.42)
    peak=max(sum(k/2 <= r[t] < (k+1)/2 for r in rows) for k in range(9) for t in [1,2])
    unit=6.8/peak
    for j in range(1,9):
        for t in [1,2]:
            counts=Counter(c.tone(r[3]) for r in rows if j/2 <= r[t] < (j+1)/2)
            start=0.
            for k,col in enumerate([*c.spec['inks'],WHITE]):
                if not counts[col]:
                    continue
                length=unit*counts[col]
                key=f'hist-{j}-{t}-{k}'
                if t==1:
                    c.box(key,x(j/2),13.9-start,space/2,-length,col,lw=.32)
                else:
                    c.box(key,57.2+start,y(j/2),length,-space/2,col,lw=.32)
                start+=length
    gap=space*min(math.dist(r[1:3],s[1:3]) for j,r in enumerate(rows) for s in rows[:j])
    size=min(1.65,gap-.26)
    if size<.95:
        raise ValueError('Overlapping observations: add a detail inset or enlarge the scatter.')
    for uid,before,after,delta in rows:
        c.dot('obs-'+uid,x(before),y(after),c.tone(delta),size,.34)
    for j,(uid,u,v,d) in enumerate((rows[0],rows[-1])):
        sign=1 if j==0 else -1
        cx,cy=x(u),y(v)
        c.line('leader-'+uid,[(cx-sign*.92,cy-sign*.3),(cx-sign*4.1,cy-sign*2.4)])
        c.label('tag-'+uid,cx-sign*4.8,cy-sign*2.4,uid,'right' if sign>0 else 'left',True)
    return peak


def differences(d, rows):
    delta=np.array([float(b-a) for uid,a,b,pct in rows])
    grid=np.linspace(-2,2,97)
    bw=.24
    curve=np.exp(-.5*((grid[None,:]-delta[:,None])/bw)**2).mean(axis=0)
    sy=lambda v:36.3-v*12.6
    d.label('variable',10,2.95,'After − before (mV)',bold=True,size=S.READOUT)
    d.line('axis',[(9.1,sy(-2)),(9.1,sy(2))],.55)
    for t in [-2,-1,0,1,2]:
        d.line(f'tick-{t}',[(8.1,sy(t)),(9.1,sy(t))])
        d.label(f'tick-label-{t}',6.9,sy(t),fmt(t),'right')
    # Each observation contributes 1/n to a common-bandwidth density, even in small bins.
    start=np.zeros_like(curve)
    for k,col in enumerate([*d.spec['inks'][:3],WHITE,*d.spec['inks'][3:]]):
        keep=[d.tone(p)==col for _,_,_,p in rows]
        if not any(keep):
            continue
        end=start+np.exp(-.5*((grid[None,:]-delta[keep,None])/bw)**2).sum(axis=0)/len(rows)
        coords=lambda a:[(25+15*m/curve.max(),sy(t)) for t,m in zip(grid,a)]
        d.path(f'component-{k}',coords(end)+coords(start)[::-1],col,col,.1)
        start=end
    if not np.allclose(start,curve,rtol=1e-12,atol=1e-14):
        raise ValueError("Density components do not sum to the pooled profile")
    d.line('profile',[(25,sy(-2)),*coords(curve),(25,sy(2)),(25,sy(-2))],.47)
    for i in range(9):
        d.line(f'zero-{i}',[(10+3.45*i,sy(0)),(12+3.45*i,sy(0))],.35)
    occupied=[]
    for uid,a,b,pct in sorted(rows,key=lambda r:r[2]-r[1]):
        cy=sy(float(b-a))
        cx=next((x for x in (18.5,16.7,20.3,14.9,22.1,13.1)
                if all(math.hypot(x-other,cy-yy)>1.64 for other,yy in occupied)),None)
        if cx is None:
            raise ValueError("Enlarge the point strip for this density of observations.")
        occupied.append((cx,cy))
        d.dot('difference-'+uid,cx,cy,d.tone(pct),1.4)
    q1,med,q3=np.quantile(delta,[.25,.5,.75])
    d.line('iqr',[(25,sy(q1)),(25,sy(q3))],1.65)
    d.line('mid',[(23.68,sy(med)),(26.32,sy(med))],1.55)
    d.label('median',10,66,'Median',bold=True)
    d.label('stat',40.2,66,fmt(round(med,3)),'right',True)
    return dict(bandwidth=bw,quartiles=[q1,med,q3])


def render(source,name,palette=None,*,allow_tints=False):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,39}',name):
        raise ValueError('Invalid output stem')
    rows=read_pairs(source)
    if len(rows)!=24 or any(len(uid)!=2 or min(a,b)<.5 or max(a,b)>4 or abs(a-b)>1.9 or
            not -60<=v<=40 or 0<abs(v)<1 or (a*1000).denominator>1 or (b*1000).denominator>1
            for uid,a,b,v in rows):
        raise ValueError('This worked layout expects 24 pairs with two-character IDs. Adapt axis ranges and precision first.')
    signs=[sum(v>0 for *_,v in rows),sum(v<0 for *_,v in rows)]
    if signs != [9,14] or rows[11][3] <= -37:
        raise ValueError("Move the inset keys before changing the 9 / 14 / 1 split or extending bars under them.")
    key, inks, tints = signed_scale(palette, allow_tints=allow_tints)
    rules=dict(palette=key,inks=inks,tints=tints,labels=Counter('abcd'),numbers=0,numeric_values=[],bindings={},appearance={},images=[])
    a,b,c,d=[Marks(k,rules) for k in range(4)]
    waterfall(a,rows)
    ordering=ranks(b,rows)
    peak=scatter(c,rows)
    stats=differences(d,rows)
    result=S.assemble_checked(name,180,138,[part.panel() for part in (a,b,c,d)],rules=rules)
    root=Path('figures')/name
    layout=layout_guard.check(root.with_suffix('.pdf'),root.with_suffix('.svg'),180)
    summary=dict(source_sha256=S.sha(source),script_sha256=S.sha(__file__),orders=ordering,
                 histogram_peak=peak,stats=stats,bindings=result['bindings_verified'],
                 appearance=result['appearance_verified'],layout=layout)
    Path(f'lab-notebook/{name}-review.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False),'utf8')
    if not layout['ok'] or layout['review']:
        raise ValueError(str(layout['errors']+layout['review']))
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('csv',type=Path)
    cli.add_argument('--name',default='B04')
    cli.add_argument('--palette',help='Two endpoints or six original inks, from negative to positive')
    cli.add_argument('--allow-tints', action='store_true', help='Derive signed bins only from two explicit endpoints')
    args=cli.parse_args()
    print(render(args.csv,args.name,args.palette,allow_tints=args.allow_tints)['bindings_verified'],'verified')
