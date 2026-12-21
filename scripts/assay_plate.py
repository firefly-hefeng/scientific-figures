"""Teaching plate for 320 matched, simulated Raman/FTIR/EDS particles. No measured spectra."""
import argparse
from collections import Counter
import json
from math import atan2, cos, sin, pi, sqrt, dist, hypot
from pathlib import Path
import re

import studio as S
from palettes import foreground, resolve
from style_guard import NUMBER
from layout_guard import check as layout_check
from venn import read_members

K, W = '#000000', '#FFFFFF'
NAMES = ('Raman', 'FTIR', 'EDS')
ORDER = ('100', '010', '001', '110', '101', '011', '111', '000')
COLORED = ('100', '010', '001', '110', '011', '111')
HEIGHT = 156


class PlatePanel(S.Panel):
    def export(self, tag, notes):
        super().export('', notes)


class Scene:
    """Collect the artwork and register its source coordinates before rendering."""
    def __init__(self, rules, fills, index, x, y, w, h):
        self.rules, self.index = rules, index
        self.fills = fills
        self.inks = tuple(fills[m] for m in COLORED[:3])
        # Reuse the six region inks in the instrument drawings.
        self.body, self.particle, self.stage, self.incident, self.return_beam, self.rim = (
            fills[m] for m in COLORED)
        self.frame = (x, y, w, h)
        self.origin = 0
        self.shapes, self.labels = [], []
        self.layer = 'Scales'
        self.tag = 'abcde'[index]
        self.text('index', .85, 3.5, self.tag, 10, True, 'left')

    def xy(self, x, y):
        return [round((self.frame[0]+x)*S.mm, 7), round((self.frame[1]+y)*S.mm, 7)]

    def register(self, code, key, binding, paint):
        name = f'item{self.index}_item{code}_{key}'
        if name in self.rules['bindings']:
            raise ValueError(f'Repeated object {name}')
        self.rules['bindings'][name] = binding
        if paint:
            self.rules['appearance'][name] = paint

    def text(self, key, x, y, value, size=S.READOUT, bold=False, align='center', color=K):
        value = str(value)
        if NUMBER.fullmatch(value):
            self.rules['numbers'] += 1
            self.rules['numeric_values'].append(value)
        else:
            self.rules['labels'][value] += 1
        baseline = y + .335*size/S.mm
        x += self.origin
        self.register(1, key, dict(text=value, at=self.xy(x, baseline)), {'font-size': size})
        self.labels.append((key, x, baseline, value, size, bold, align, color))

    def path(self, pts, face='none', width=.45, edge=K, key=None):
        pts = [(x+self.origin, y) for x, y in pts]
        key = key or f'linework-{len(self.shapes)}'
        paint = {'fill': face} if face != K else {}
        if width:
            paint.update({'stroke': edge, 'stroke-width': width})
        self.register(0, key, dict(points=[self.xy(x, y) for x, y in pts]), paint)
        self.shapes.append((self.layer, key, pts, face, width, edge))

    def box(self, x, y, w, h, color=W, lw=.45, key=None):
        self.path([(x,y), (x+w,y), (x+w,y+h), (x,y+h)], color, lw, key=key)

    def oval(self, x, y, rx, ry, color=W, lw=.4, key=None):
        self.path([(x+rx*cos(a*pi/20), y+ry*sin(a*pi/20)) for a in range(40)], color, lw, key=key)

    def line(self, x, y, u, v, lw=.44, color=K, key=None):
        if color not in (K, W):
            # Thin beams must survive a switch to a light reference card.
            key = key or f'linework-{len(self.shapes)}'
            self.path([(x,y), (u,v)], width=lw+.64, edge=K, key=key+'-base')
        self.path([(x,y), (u,v)], width=lw, edge=color, key=key)

    def arrow(self, x, y, u, v, ink=K, width=.6, tip=1.4):
        angle = atan2(v-y, u-x)
        a, b = cos(angle)*tip, sin(angle)*tip
        self.line(x, y, u-a*.8, v-b*.8, width, ink)
        self.path([(u,v), (u-a+.4*b,v-b-.4*a), (u-a-.4*b,v-b+.4*a)], ink, .32 if ink != K else 0)

    def base(self, panel):
        S.mpl.rcParams['path.simplify'] = False
        axes = {}
        for z, (layer, key, pts, face, lw, edge) in enumerate(self.shapes):
            if layer not in axes:
                axes[layer] = panel.layer(layer)
            poly = S.Polygon(pts, closed=face!='none', fc=face, ec=edge if lw else 'none', lw=lw,
                             gid=key, joinstyle='round', capstyle='butt', zorder=z+1)
            axes[layer].add_patch(poly)

    def notes(self, panel):
        ax = panel.layer('Labels and counts')
        for key, x, y, value, size, bold, align, color in self.labels:
            ax.text(x, y, value, gid=key, fontsize=size, fontweight='bold' if bold else 'normal',
                    ha=align, va='baseline', color=color, parse_math=False)

    def panel(self):
        return (self.tag, *self.frame, self.base, self.notes)


def grain(p, x, y, r):
    """A faceted particle, repeated across instruments to depict matched identities."""
    def face(pts, ink):
        p.path([(x+r*u, y+r*v) for u, v in pts], ink, .34)
    face([(-1,.3),(-.6,-.67),(.13,-1),(.9,-.28),(1,.48),(.14,.83),(-.65,.71)], p.particle)
    face([(-1,.3),(-.1,.05),(.9,-.28),(1,.48),(.14,.83),(-.65,.71)], p.incident)
    face([(-.1,.05),(.9,-.28),(1,.48),(.14,.83)], p.return_beam)
    face([(-.6,-.67),(.13,-1),(.9,-.28),(-.1,.05)], W)


def stage(p, x, y):
    p.box(x-9, y, 18, 2.2, p.stage)
    p.path([(x-9,y), (x-6,y-2.1), (x+11.5,y-2.1), (x+9,y)], W)
    p.path([(x+9,y), (x+11.5,y-2.1), (x+11.5,y+.1), (x+9,y+2.2)], p.rim)
    for j in range(5):
        p.line(x-8+j*1.1,y+.3,x-8+j*1.1,y+1.2,.32)
    grain(p, x, y-2.3, 1.8)


def column(p, x, y, w, h, color):
    """Turned metal collar with a highlighted bevel and shallow elliptical rim."""
    r = w/2
    p.oval(x, y+h, r, .8, p.rim)
    p.box(x-r, y, w, h, color)
    p.box(x-r+.6, y+.2, .85, h-.4, W, 0)
    p.box(x+r-1.2, y+.2, 1, h-.4, p.rim, 0)
    p.oval(x, y, r, .72, W)


def tube(p, start, end, r, color):
    x,y=start
    u,v=end
    length=hypot(x-u, y-v)
    ox,oy = (v-y)*r/length, (x-u)*r/length
    p.path([(x+ox,y+oy),(u+ox,v+oy),(u-ox,v-oy),(x-ox,y-oy)], color, .48)
    p.line(x+.55*ox,y+.55*oy,u+.55*ox,v+.55*oy,.6,W)


def instruments(p):
    p.layer = 'Matched particle substrate'
    p.text('source', 18, 3.5, 'Particles', S.HEADING, True)
    p.text('size', 18, 8.1, 'n = 320', S.LABEL)
    # Oblique sample stub and exposed particle surface.
    p.oval(17, 33.4, 7.3, 2.2, p.rim)
    p.box(9.7, 29.5, 14.6, 3.9, p.stage)
    for j in range(8):
        p.line(10.5+j*.8,29.8,10.5+j*.8,33.1,.32)
    p.oval(17, 29.5, 13.9, 4, p.stage)
    p.box(3.1, 25.7, 27.8, 3.8, p.stage)
    p.oval(17, 25.7, 13.9, 4, W)
    p.oval(17, 25.7, 12.4, 3.25, p.stage)
    for j, (x,y) in enumerate([(9,25),(18,25),(14,24),(26,25),(16,27),(20,27),(23,24),(12,26),(25,26)]):
        grain(p,x,y,.62+.12*(j%2))
    for i in range(7):
        p.line(4.1+.48*i,27.8+.14*i,4.1+.48*i,30.2+.14*i,.28)
    for i in range(4):
        p.line(27.15+.61*i,29.0-.17*i,27.15+.61*i,31.55-.17*i,.28)
    p.line(10.95,25.9,9.2,16.8,.36)
    p.line(12.95,25.7,24.2,16.8,.36)
    p.oval(16.7,15.8,7.55,5.35,W,.56)
    grain(p,16.8,15.85,4.55)
    p.text('matched',17,40.1,'Matched IDs',S.READOUT)
    p.layer = 'Matched ID branches'
    p.path([(26,40.1),(30.1,40.1),(30.1,42.1),(135,42.1)],width=.39)
    for x,y,u in [(47,33.4,57.4),(93.7,29.3,101),(135,33.4,144.4)]:
        p.line(x,42.1,x,y,.39)
        p.arrow(x,y,u,y,K,.39,1.24)
        if x<135:
            p.oval(x,42.1,.31,.31,K,0)
    p.layer = 'Raman excitation and return paths'
    p.origin = 39
    p.text('raman',21,3.5,'Raman (R)',S.HEADING,True)
    stage(p,21,36)
    p.box(1.2,10.8,10,5.9,p.body)
    p.box(.2,10.2,2.1,7.1,p.rim)
    for j in range(4):
        p.line(3.2+j*1.1,11.6,3.2+j*1.1,15.8,.36)
    p.box(11.2,11.7,2.2,4.1,W)
    p.oval(13.35,13.78,.4,1.8,p.stage,.37)
    p.oval(13.4,13.78,.18,.89,p.rim,.27)
    for j in range(4):
        p.line(8.2+j*.52,11.45,8.2+j*.52,12.28,.28)
    p.line(3.1,16.27,10.5,16.27,.35)
    p.text('laser',6.2,8,'Laser',S.READOUT)
    p.arrow(13.4,13.8,20.8,13.8,p.return_beam,1.08,1.65)
    p.line(18.5,11,23.9,16.4,1.4,p.rim)
    column(p,21.5,18.5,12.5,2.9,p.body)
    column(p,21.5,21.5,10.7,3.25,p.stage)
    for j in range(7):
        p.line(17.4+j*1.09,22.3,17.4+j*1.09,24.4,.3)
    p.path([(16.8,24.75),(26.2,24.75),(24.8,27.3),(18.2,27.3)],p.body)
    p.oval(21.5,27.5,3.4,.93,p.rim)
    p.oval(21.5,27.5,2.45,.7,W)
    p.oval(21.5,27.6,1.71,.44,p.body,.26)
    p.line(16.9,20.7,26.2,20.7,.36)
    p.line(18.2,26.65,24.92,26.65,.3)
    p.arrow(20.8,14.3,20.8,18,p.return_beam,1.02)
    p.arrow(22.3,18,22.3,9,p.rim,.95)
    p.arrow(19.8,28.1,21,32.35,p.return_beam,.95)
    p.arrow(21.55,32.4,23.2,28.05,p.rim,.95)
    p.line(20.3,10.9,24.2,7,1.5,K)
    p.arrow(22.3,8.9,31.5,8.9,p.rim,.95)
    p.oval(27.5,8.9,.52,2.04,p.stage,.42)
    p.line(27.5,7.23,27.5,10.57,.33)
    p.box(31.7,6.9,5.2,4.2,p.stage)
    for j in range(4):
        p.line(32.5+j,7.3,32.5+j,10.7,.45)
    p.text('scattered',34,14.8,'Return',S.READOUT)
    p.text('objective',7,22.9,'Objective',S.READOUT)
    p.line(13,22.9,15.8,22.9,.4)

    p.origin = 82
    p.layer = 'FTIR interferometer and sample'
    p.text('ftir',24,3.5,'FTIR (F)',S.HEADING,True)
    p.text('ir',6.8,14,'IR source',S.READOUT)
    p.path([(1.5,17.8),(3.3,16.2),(8,16.2),(8,21),(3.3,21),(1.5,19.5)],p.particle)
    for j in range(3):
        p.line(3.4+j*1.1,16.7,3.4+j*1.1,20.5,.4)
    p.arrow(8,18.6,19.8,18.6,p.incident,1.1)
    p.line(18.5,21.5,24.3,15.7,1.5,p.rim)
    p.box(17.8,7.8,7.4,1.25,p.stage)
    for j in range(8):
        p.line(17.95+.86*j,7.8,18.52+.86*j,7.12,.29)
    for j in range(6):
        p.line(36.2,15.2+j*1.2,37.18,14.64+j*1.2,.32)
    p.line(17.8,9.05,25.2,9.05,1.05)
    p.arrow(20.8,18.4,20.8,9.55,p.incident,.87)
    p.arrow(22.3,9.55,22.3,17.4,p.return_beam,.87)
    p.box(34.8,14.6,1.4,7.8,p.stage)
    p.line(34.8,14.6,34.8,22.4,1.04)
    p.arrow(22.1,17.8,34.4,17.8,p.incident,.87)
    p.arrow(34.4,19.35,21.9,19.35,p.return_beam,.87)
    p.arrow(31,12.75,38.8,12.75,K,.42,1.05)
    p.arrow(37,12.75,31,12.75,K,.42,1.05)
    p.text('mirror',35.4,9.25,'Mirror',S.READOUT)
    p.text('splitter',9.5,25,'Splitter',S.READOUT)
    p.path([(14.1,24.3),(15.8,22.1),(18.9,19.5)],width=.37)
    p.arrow(21.5,20.5,21.5,30.6,p.return_beam,1.07)
    p.path([(15.5,30.6),(27.5,30.6),(26,33.6),(17,33.6)],p.stage,.5)
    grain(p,21.5,29.35,1.65)
    p.line(21.5,33.6,21.5,37.8,.95,p.return_beam)
    p.line(19.65,35.95,23.3,39.6,1.43)
    p.arrow(21.5,37.8,33.4,37.8,p.return_beam,.98)
    p.box(33.5,35,6,5.6,p.particle)
    p.box(33.5,35.5,1.25,4.6,p.rim)
    p.oval(37,37.8,1.44,1.74,W,.4)
    p.oval(37,37.8,.62,.87,p.return_beam,.37)
    for j in range(3):
        p.line(39.5,36.3+1.35*j,41,36.3+1.35*j,.44)
    p.text('ir-detect',36.5,31.95,'Detector',S.READOUT)

    p.origin = 128
    p.layer = 'Electron column and X-ray detection'
    p.text('eds',25,3.5,'EDS (E)',S.HEADING,True)
    stage(p,19,36)
    column(p,19,8.6,9,3.1,p.stage)
    column(p,19,12,14,4.15,p.body)
    column(p,19,16.3,12.5,3.4,p.stage)
    p.path([(13.3,19.75),(24.7,19.75),(22.5,25.2),(15.5,25.2)],p.stage)
    p.path([(14.3,19.9),(15.5,19.9),(16.8,24.8),(16,24.8)],W,0)
    p.oval(19,25.25,3.5,.9,p.rim)
    p.oval(19,25.25,1.6,.5,K,0)
    p.line(13,15.51,25,15.51,.39)
    p.line(15.2,23.8,22.8,23.8,.36)
    for j in range(6):
        p.line(20+j*.69,17.35,20+j*.69,19.1,.35)
    p.arrow(19,25.8,19,32.25,p.rim,1.05)
    p.text('ebeam',8,27.5,'e− beam',S.READOUT)
    p.line(13.9,27.55,18.45,27.55,.38)
    tube(p,(31.7,23.7),(44.3,14.9),3.23,p.stage)
    tube(p,(29.5,25.3),(34.3,21.96),1.91,p.rim)
    tube(p,(41.3,17),(45.2,14.28),3.76,p.body)
    tube(p,(29.42,25.34),(30.16,24.82),2.34,p.particle)
    tube(p,(45.2,14.28),(46.75,13.2),2.52,p.rim)
    tube(p,(46.75,13.2),(48.3,12.1),1.03,p.stage)
    for j in range(4):
        p.line(34.2+j*1.1,20.45-j*.77,35.9+j*1.1,22.9-j*.77,.35)
    p.text('x-det',39,8.9,'Detector',S.READOUT)
    p.text('xray',36.2,30.7,'X-rays',S.READOUT)
    p.arrow(20,32.6,29.25,25.55,p.return_beam,.91)
    p.line(20.4,33.3,30.25,26.6,.42,p.return_beam)
    p.line(20,31.85,28.35,24.65,.42,p.return_beam)

def regions():
    """Join oriented outline arcs by membership. Adjacent regions use identical vertices."""
    centers = [(24.5,25.7),(44.5,25.7),(34.5,25.7+10*sqrt(3))]
    edges = {m:[] for m in ORDER[:-1]}
    for i, (x,y) in enumerate(centers):
        at = lambda t: (x+20*cos(t), y+20*sin(t))
        for k in range(6):
            t = (k+.5)*pi/3
            bits = ['1' if dist(c, at(t))<20 else '0' for c in centers]
            arc = [at((k+j/30)*pi/3) for j in range(31)]
            for flag in ('1','0'):
                bits[i]=flag
                mask=''.join(bits)
                if mask in edges:
                    edges[mask].append(arc if flag=='1' else arc[::-1])
    for mask, parts in edges.items():
        points = parts.pop()
        while parts:
            j, = [q for q, v in enumerate(parts) if dist(points[-1],v[0]) < 1e-6]
            points.extend(parts.pop(j)[1:])
        if dist(points[-1], points[0]) > 1e-6:
            raise ValueError('Unclosed region '+mask)
        yield mask, points[:-1]


def venn(p, data):
    positions = [(13,24),(56,24),(34.5,53),(34.5,17.5),(22.9,37.8),(46.1,37.8),(34.5,31.5)]
    p.layer = 'Seven disjoint regions'
    for (mask, pts), (x,y) in zip(regions(), positions):
        p.path(pts, p.fills[mask], .53, key='area-'+mask)
        p.text('count-'+mask,x,y,data.counts[mask],S.HEADING,mask=='111',color=foreground(p.fills[mask]))
    for k, (x,y) in enumerate([(20,3.1),(49,3.1),(34.5,66)]):
        p.text('method-'+str(k),x,y,NAMES[k]+' (n = '+str(data.summary()[k]['total'])+')',S.LABEL,True)


def membership(p, data):
    p.layer = 'Membership matrix'
    p.text('source', 26, 3.5, 'Detected by', S.LABEL, True)
    p.text('exact', 52, 3.5, 'Particles', S.LABEL, True)
    p.text('target', 88, 3.5, 'Methods', S.LABEL, True)
    p.text('total', 103, 3.5, 'Total', S.LABEL, True)
    for k,s in enumerate(NAMES):
        p.text('assay-'+str(k),11+14*k,9,s,S.READOUT)
    for k,(a,b) in enumerate([(4,46),(47,57),(81.8,94),(97,108)]):
        p.line(a,6.3,b,6.3,.49,key=f'underline-{k}')
    width = 5.6 / max(data.counts.values())
    yy = lambda j: 15+6.88*j
    grouped = [(1,[0,1,2]),(2,[3,4,5]),(3,[6]),(0,[7])]
    for k, indices in grouped:
        center = (yy(indices[0])+yy(indices[-1]))/2
        total = sum(data.counts[ORDER[i]] for i in indices)
        dest = center-width*total/2
        p.text('degree-'+str(k),88,center,k,S.LABEL,True)
        p.text('total-'+str(k),103,center,total,S.LABEL)
        for i in indices:
            mask=ORDER[i]
            y=yy(i)
            positions=[11+14*j for j,t in enumerate(mask) if t=='1']
            if len(positions)>1:
                p.line(positions[0],y,positions[-1],y,1.05,key='link-'+mask)
            for j,t in enumerate(mask):
                r=1.34 if t=='1' else .72
                p.oval(11+14*j,y,r,r,p.inks[j] if t=='1' else W,.45,key=f'member-{mask}-{j}')
            count=data.counts[mask]
            p.text('frequency-'+mask,52,y,count,S.LABEL)
            h=count*width
            if count:
                p.layer='Frequency bands'
                boundary=[]
                for j in range(41):
                    t=j/40
                    boundary.append((60+19*t, (y-h/2)+(dest-y+h/2)*t*t*(3-2*t)))
                p.path(boundary+[(x,v+h) for x,v in reversed(boundary)],p.fills[mask],.4,key='band-'+mask)
                p.box(58.45,y-h/2,1.55,h,p.fills[mask],.4,'left-'+mask)
                p.box(79,dest,1.55,h,p.fills[mask],.4,'right-'+mask)
                if mask=='000':
                    for tick in range(11):
                        x=60.2+1.58*tick
                        p.line(x,y+h/2,x+1.24,y-h/2,.35,key=f'none-hatch-{tick}')
                p.layer='Membership matrix'
                dest+=h


def conditional(p, data):
    """Within each row-positive set, the fraction also in a column-positive set."""
    p.text('measure',7,3.5,'Co-detection (% of row)',S.HEADING,True,'left')
    for i,s in enumerate(NAMES):
        p.text('col-'+str(i),26+16.2*i,10,s,S.READOUT,True)
    p.layer = 'Conditional percentages'
    p.line(1.3,13.2,67.5,13.2,.53)
    for i,s in enumerate(NAMES):
        y=18.1+7.75*i
        p.text('row-'+str(i),3.4,y,s,S.LABEL,True,'left')
        for j in range(3):
            x=26+16.2*j
            key=f'{i}-{j}'
            den=data.summary()[i]['total']
            if i==j or den==0:
                p.text('empty-'+key,x,y,'—',S.LABEL)
                continue
            val=sum(v for m,v in data.counts.items() if m[i]==m[j]=='1')/den
            p.box(x-6.3,y+1.85,12.6,1.16,W,.36,'frame-'+key)
            if val:
                p.box(x-6.3,y+1.85,12.6*val,1.16,p.inks[j],.36,'fraction-'+key)
            p.text('rate-'+key,x,y,f'{100*val:.1f}',S.READOUT)


def accumulation(p, data):
    p.layer='Cumulative detection scales'
    p.text('measure',7,3.5,'Cumulative detections (n)',S.HEADING,True,'left')
    p.text('union',78,3.5,f'Union = {data.union}',S.LABEL,True)
    p.line(61,3.55,66,3.55,.53)
    y=lambda n:31.9-21.8*n/320
    for j in (0,160,320):
        p.text('tick-'+str(j),8.1,y(j),j,S.READOUT,False,'right')
        p.line(9.3,y(j),10.3,y(j))
    p.path([(10.3,y(320)),(10.3,y(0)),(108,y(0))],width=.55,key='axes')
    p.layer='Ordered additions'
    for i in range(3):
        seen=set()
        for j in range(3):
            k=(i+j)%3
            x=13.45+i*32.3+9.35*j
            old=sum(data.counts[m] for m in seen)
            seen.update(m for m in ORDER if m[k]=='1')
            new=sum(data.counts[m] for m in seen)
            key=f'{i}-{j}'
            if j:
                p.line(x-3.15,y(old),x,y(old),.45,key='link-'+key)
            if new>old:
                p.box(x,y(new),6.2,y(old)-y(new),p.inks[k],.46,'gain-'+key)
            else:
                p.line(x,y(new),x+6.2,y(new),.5,key='zero-'+key)
            p.text('n-'+key,x+3.1,y(new)-2,new,S.READOUT,j==2)
            p.text('method-'+key,x+3.1,35.5,'RFE'[k],S.READOUT,True)
            if j==2:
                p.line(x+6.2,y(new),x+8.1,y(new),.54)


def draw(path,name,palette=None):
    if not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,39}',name) or re.fullmatch(
            r'(?i:con|aux|nul|prn|com[1-9]|lpt[1-9])',name):
        raise ValueError('Use a short letter-led output stem')
    data=read_members(path)
    if data.names != NAMES or sum(data.counts.values()) != 320:
        raise ValueError('Teaching case only: 320 rows and exactly id,Raman,FTIR,EDS in this order')
    palette, inks = resolve(palette, len(COLORED))
    fills = dict(zip(COLORED, inks))
    fills.update({'101': W, '000': W})
    spec=dict(palette=palette,labels=Counter(),numbers=0,numeric_values=[],images=[],bindings={},appearance={})
    panels=[Scene(spec,fills,i,*box) for i,box in enumerate([(0,0,180,43),(0,45,69,69),
                                                       (71,45,109,69),(0,117,69,39),(71,117,109,39)])]
    instruments(panels[0])
    for p,fn in zip(panels[1:],[venn,membership,conditional,accumulation]):
        fn(p,data)
    report=S.assemble_checked(name,180,HEIGHT,[p.panel() for p in panels],PlatePanel,rules=spec)
    base=Path('figures')/name
    book=Path('lab-notebook')
    layout=layout_check(base.with_suffix('.pdf'),base.with_suffix('.svg'),width_mm=180)
    stats=dict(sha256=data.source_sha256,script=S.sha(__file__),masks=data.counts,
               union=data.union,sets=data.summary(),names=NAMES,
               palette=palette,exclusive_fills=fills,
               band_mm_per_particle=5.6/max(data.counts.values()))
    for suffix,obj in [('layout',layout),('counts',stats)]:
        (book/(name+'-'+suffix+'.json')).write_text(json.dumps(obj,indent=2)+'\n',encoding='utf8')
    print(name,report['bindings_verified'],report['appearance_verified'],layout['review'])
    if not layout['ok']:
        raise ValueError(layout['errors'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv',type=Path)
    parser.add_argument('--name',default='B01')
    parser.add_argument('--palette', help='Card name or six source HEX values, comma-separated in '
                                         'mask order 100,010,001,110,011,111')
    args=parser.parse_args()
    try:
        draw(args.csv,args.name,args.palette)
    except (ValueError,OSError) as problem:
        parser.error(str(problem))
