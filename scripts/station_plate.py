"""Polar-station plate for the specific ten-stage energy example (Wh).
Run in the output folder: python /path/to/station_plate.py data.csv --name B03
The station is a schematic. The two halves of the budget meet in a common
pool: no source-to-load allocations or time information are inferred.
"""
import argparse
import csv
import json
import math
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path, PureWindowsPath

import studio as S
from layout_guard import check
from palettes import resolve
from style_guard import NUMBER
from waterfall import read_steps, font_width

W, H = 180, 157
K, P = '#000000', '#FFFFFF'
LABELS = 'Opening Heating Optics Dawn Solar Control Standby Backup Uplink Closing'.split()


def read_budget(path):
    rows = read_steps(path)
    if [r.label for r in rows] != LABELS or [r.kind for r in rows] != [
            'start', 'change', 'change', 'subtotal', *['change']*5, 'end']:
        raise ValueError('Use the ten station stages in order: ' + ', '.join(LABELS))
    if any(r.value.as_tuple().exponent < -2 or abs(r.value) >= 100 for r in rows):
        raise ValueError('Use less than 100 Wh per entry, at most two decimal places')
    if not (rows[0].total > 0 > rows[1].total and rows[2].value < 0 and rows[4].total > 0
            and rows[5].value < 0 and 0 < -rows[6].value < 1 and rows[7].value == 0
            and rows[8].value < 0 and rows[9].value > 0):
        raise ValueError('This design needs a heating deficit, solar recovery, positive closing, '
                         'negative loads, standby use below 1 Wh and zero backup')
    return rows


def fmt(n, signed=False):
    s = format(n, 'f')
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    return ('+' if signed and n > 0 else '') + s.replace('-', '−')


class Drawing:
    """Plan native paths, layers and independent physical SVG checks."""
    def __init__(self, spec, number, x, y, w, h):
        self.spec, self.index = spec, number
        self.x, self.y, self.w, self.h = x, y, w, h
        self.shapes, self.labels = {}, []
        self.layer = 'Ground'
        self.counter = 0

    def pos(self, x, y):
        if not (0 <= x <= self.w and 0 <= y <= self.h):
            raise ValueError(f'Out of panel {self.index}: {x}, {y}')
        return [(x + self.x)*S.mm, (y + self.y)*S.mm]

    def register(self, layer, key, binding, style):
        self.counter += 1
        if not key:
            key = 'detail-' + str(self.counter)
        ident = f'item{self.index}_item{layer}_{key}'
        if ident in self.spec['bindings']:
            raise ValueError(ident)
        self.spec['bindings'][ident] = binding
        self.spec['appearance'][ident] = style
        return key

    def shape(self, pts, fill=None, lw=.35, edge=K, key=None):
        info = {'stroke': edge, 'stroke-width': lw}
        # Matplotlib omits the SVG default black fill on bolts/leader points.
        if fill and fill != K:
            info['fill'] = fill
        key = self.register(0, key, {'points': [self.pos(*p) for p in pts]}, info)
        self.shapes.setdefault(self.layer, []).append((key, list(pts), fill, lw, edge))

    def box(self, x, y, w, h, fill, lw=.35, key=None):
        self.shape([(x,y), (x+w,y), (x+w,y+h), (x,y+h)], fill, lw, key=key)

    def oval(self, x, y, rx, ry, fill, lw=.35, angle=0, key=None):
        u, v = math.cos(angle), math.sin(angle)
        pts = []
        for i in range(36):
            t = math.tau*i/36
            a, b = rx*math.cos(t), ry*math.sin(t)
            pts.append((x + a*u - b*v, y + a*v + b*u))
        self.shape(pts, fill, lw, key=key)

    def text(self, x, y, label, key, align='center', size=S.LABEL, bold=False):
        font_width(label, size, bold)
        if NUMBER.fullmatch(label):
            self.spec['numbers'] += 1
            self.spec['numeric_values'].append(label)
        else:
            self.spec['labels'][label] += 1
        self.register(1, key, {'text': label, 'at': self.pos(x,y)}, {'font-size': size})
        self.labels.append((key,x,y,label,align,size,bold))

    def draw(self, panel):
        panel.index_at = (1.1, 4.4)
        for layer, items in self.shapes.items():
            ax = panel.layer(layer)
            for key, pts, fill, lw, edge in items:
                path = S.Path2(pts+[pts[0]], closed=True) if fill else S.Path2(pts)
                ax.add_patch(S.PathPatch(path, facecolor=fill or 'none', edgecolor=edge,
                                         lw=lw, gid=key, joinstyle='round'))

    def annotate(self, panel):
        ax = panel.layer('Readouts')
        for key,x,y,label,align,size,bold in self.labels:
            ax.text(x,y,label,ha=align,va='baseline',fontsize=size,
                    weight='bold' if bold else 'normal',gid=key)

    def panel(self, letter):
        self.spec['labels'][letter] += 1
        return letter,self.x,self.y,self.w,self.h,self.draw,self.annotate


def station(a):
    MINT, SEA, ICE, SAND, GOLD, FIRE = a.spec["inks"]
    s, b, e, t = a.shape, a.box, a.oval, a.text
    # Cut ice edge, with the upper surface behind the hardware.
    a.layer = 'Ice face'
    s([(1,55),(19,48),(44,49),(66,47),(85,49),(96,55),(94,74),(78,77),
       (60,76),(45,79),(18,78),(3,74)], MINT, .48)
    s([(1,55),(17,48),(31,49),(37,48),(52,49),(66,47),(85,49),(96,55),
       (86,59),(71,57),(48,60),(23,58),(11,59)], P,.48)
    s([(1,55),(11,59),(23,58),(22,62),(13,62),(9,65),(3,62)], ICE,.26)
    s([(96,55),(86,59),(74,57.4),(85,62),(91,61),(95,65)], ICE,.26)
    for x,y,q in [(4,67,10),(10,64,8),(6,74,12),(86,67,7),(15,76,9),(83,73,8)]:
        s([(x,y),(x+q*.35,y-.65),(x+q*.72,y),(x+q,y-.3)],None,.37,SEA)
    for x,y in [(7,62),(19,61),(85,65),(92,69),(11,72),(71,71)]:
        s([(x,y),(x+.48,y+1.6),(x+.06,y+2.6)],None,.27)
    for x,y,w in [(4,69.8,11),(10,70.2,10.4),(85,70,6),(86,71,6.5)]:
        s([(x,y),(x+w*.35,y-.7),(x+w,y-.1)],None,.54,P)
    a.layer = 'Foundation and wiring'
    for x in (17,46,75):
        s([(x-2,54),(x+1.5,54),(x+1.2,58),(x,62),(x-1.4,59)], P,.41)
        for i in range(3):
            s([(x-1.4,55+i),(x+1.35,55.7+i)],None,.31)
        b(x-5,52.2,10,1.7,SEA)
        b(x-3.8,51,7.6,1.2,P)
        for u in (-3,3):
            b(x+u-.5,50.5,1,.6,K)
    for pts in [[(18,48),(22,51),(26,51),(28,55),(29,65)],
                [(47,42),(49,42),(53,48),(54,57),(57,65)],[(76,42),(80,48),(80,54),(65,59),(64,64)]]:
        s(pts,None,1.55)
        s(pts,None,.84,SAND)
    # Isometric split array with tilted cell grids, bus bars and frame.
    a.layer = 'Solar collectors'
    for u in (23,27,31):
        s([(u+3,10),(u-1.8,22.9)],None,.87,GOLD)
        s([(u-1.8,22.9),(u-1.93,20.78),(u-.35,21.4)],GOLD,.29)
    b(15.5,31,3,20,P)
    b(15.5,44,1,7,MINT,.23)
    s([(14.4,51),(8,37),(9,37),(16,51)],MINT)
    s([(17.6,50),(30,39),(31.3,39),(19,51)],MINT)
    for k in range(2):
        x0,y0 = 7.4 + k*15.2, 23.4 + k*2.7
        def pv(x,y):
            return x0+x-.31*y, y0+.18*x+y
        def tile(u,v,w,h,c,lw):
            s([pv(u,v),pv(u+w,v),pv(u+w,v+h),pv(u,v+h)], c,lw)
        tile(.4,.9,14.7,18.1,SEA,.48)
        tile(0,0,14.6,18.1,P,.46)
        for col in range(4):
            for j in range(5):
                x,y = .55+col*3.43,.54+j*3.42
                tile(x,y,3.12,3.08, SEA if col != 2 else ICE,.2)
                s([pv(x+1.56,y),pv(x+1.56,y+3.08)],None,.2,P)
                s([pv(x+.18,y+.48),pv(x+.64,y+.48)],None,.2,P)
    # Exposed objective, detector, copper collar, insulated support.
    a.layer = 'Photometer'
    b(44,39,4,12,P)
    b(46.8,39,1.2,12,MINT)
    b(42,48.6,8,2.4,MINT)
    b(41.3,50.3,9.4,.7,P)
    for yy in (41.6,46.2):
        b(43.2,yy,5.6,1,SEA)
    b(38,14,16,23.5,MINT,.54)
    e(46,37.5,8,2.2,MINT,.5)
    b(38,14,16,23.4,MINT,.43)
    b(39,23,1.3,13.6,P,.28)
    b(50.8,23,2,13.6,SEA,.28)
    b(40.6,23,10.2,13.4,P,.47)
    s([(41,24.4),(45.3,33.5),(46.7,33.5),(50.4,24.4)],SAND,.28)
    for x in (42,46,49.4):
        s([(x,24.4),(46,33.8)],None,.37,FIRE)
    e(45.7,24.4,4.95,1.05,ICE)
    b(42.2,34,7.2,1.65,SEA)
    b(44.2,33,3.1,1,P)
    for i in range(5):
        b(42.8+i*1.2,35.6,.48,.77,GOLD,.23)
    for yy in (15.4,17,18.6,20.2):
        b(37.4,yy,17.2,1.55,FIRE,.34)
        e(37.5,yy+.77,.65,.78,GOLD)
        e(54.5,yy+.77,.65,.78,GOLD)
        s([(39,yy+.45),(51.2,yy+.45)],None,.28,SAND)
    b(36.9,11.4,18.2,4.2,SEA,.48)
    e(46,11.4,9.1,3.55,P,.5)
    e(46,11.4,7.8,2.96,MINT,.4)
    e(46,11.4,6.1,2.35,SEA,.35)
    e(46,11.4,4.65,1.97,ICE,.31)
    e(44,10.9,1.7,.66,P,.2,-.2)
    for x in (38.5,53.5):
        e(x,14.3,.52,.52,P)
        s([(x-.33,14.64),(x+.33,13.98)],None,.19)
    coil = [(54,21),(57.5,22.7),(57.5,35),(52.4,40),(52.4,45),(52,46.5)]
    s(coil,None,1.35)
    s(coil,None,.75,FIRE)
    b(51.1,45.7,1.8,1.9,GOLD,.33)
    # Parabolic reflector seen obliquely, truss, feed and inclination hinge.
    a.layer = 'Radio uplink'
    b(73.5,32,3,19,P)
    b(75.4,32,1.1,19,MINT)
    b(72,48,6,3,SEA)
    for y in (39,44):
        b(72.6,y,4.8,1.1,SEA)
        e(75,y+.53,.37,.37,P,.21)
    s([(68,26),(74,35),(77,33),(74,25)],MINT,.54)
    e(75,33.5,2.7,2.7,SEA,.5)
    e(75,33.5,1.3,1.3,P)
    s([(74.1,34.4),(75.9,32.6)],None,.42)
    s([(66,12),(64.7,17.5),(65.9,24),(70,29),(76,32.6),(82,33.1),(88,31)],
      MINT,.47)
    for x,y in [(66,12),(68,20),(77,27),(88,31)]:
        s([(68.3,26.6),(x,y)],None,.31,SEA)
    e(77,21.5,14.57,5.3,P,.55,.712)
    e(77,21.5,13.8,4.65,MINT,.31,.712)
    e(77,21.5,12.9,4.04,P,.26,.712)
    for x,y in [(66.8,12.6),(74,24.2),(87.3,30.7)]:
        s([(x,y),(84.2,13)],None,.62)
    s([(81.3,13.5),(83.6,10.4),(86.7,13.1),(84.2,16.1)],SEA,.45)
    s([(83.7,10.9),(84.9,9.6),(87.2,11.5),(86.1,12.9)],MINT,.35)
    # Cylindrical cells and a cutaway controller, all schematic.
    a.layer = 'Power compartment'
    s([(22,59.6),(27,56.4),(67,56.4),(70,59.6)],P,.49)
    b(22,59.6,48,16.8,P,.52)
    for x in (23.7,42.7,68.1):
        for y in (60.25,75.72):
            e(x,y,.42,.42,P,.28)
            s([(x-.29,y+.29),(x+.29,y-.29)],None,.23)
    for i in range(8):
        s([(33+2*i,59.05),(34.5+2*i,57.14)],None,.37,SEA)
    b(23.2,60.9,45.6,14.2,SEA,.4)
    b(24,61.8,25.2,12.5,P)
    for i in range(6):
        x = 26.4+i*4.03
        b(x-1.73,64,3.46,9.5,MINT,.34)
        b(x+.79,64,.7,9.5,ICE,.18)
        b(x-1.73,64.35,3.46,1.2,SEA,.22)
        e(x,64,1.73,.62,P,.3)
        b(x-.75,62.9,1.5,.83,GOLD,.24)
    s([(26.4,62.9),(26.4,62.4),(46.55,62.4),(46.55,62.9)],None,.6)
    b(50.3,61.8,17.55,12.5,MINT)
    for i in range(5):
        y = 64+i*1.33
        s([(51,y),(52.4,y),(53.4,y+1),(57,y+1)],None,.31,SEA)
        b(53.9,y+.65,1.24,.64,SAND,.23)
        b(62,y,1,.7,SAND,.2)
    b(56.2,63.7,5.8,7.7,SEA,.44)
    b(57.2,64.8,3.8,5.5,P,.31)
    e(57.95,65.7,.32,.32,K)
    for x in (64.4,66.2):
        for j in range(4):
            b(x-.56,63.5+2.4*j,1.1,1.6,GOLD,.3)
    for x in (51.7,54.2,56.7,59.2,61.7):
        b(x-.7,72,1.4,1.56,SAND,.21)
    b(72.7,60.6,11.8,14.9,P,.45)
    b(73.6,61.5,10,12.8,MINT)
    for i in range(3):
        b(74.3+i*3,64,2.5,9,P,.35)
        b(74.8+i*3,63,1.5,1,SEA)
    s([(69,66),(72.9,66)],None,1.3)
    s([(69,69),(72.9,69)],None,.85)
    a.layer = 'Component leaders'
    for key, label, x, y, pts in [
        ('panel','Solar',15,17.7,[(15,19),(15,25.2)]),
        ('lens','Optics',32,5.4,[(36.8,4.7),(43,4.7),(45.8,8.6)]),
        ('winding','Heating',63.3,10.1,[(63.3,11.5),(63.3,17.7),(55.2,17.7)]),
        ('dish','Uplink',82.7,4.6,[(82.7,6),(82.7,8),(85.2,10.3)]),
        ('cells','Storage',17,83,[(17,79.7),(17,77.6),(25.3,72.2)]),
        ('board','Control',59,83,[(59,79.7),(59,71.5)]),
        ('spare','Backup',79,83,[(79,79.7),(79,74.5)])]:
        t(x,y,label,key)
        s(pts,None,.43)
        e(*pts[-1],.36,.36,K,.22)


def flow(a, rows):
    # Two partitions of the same total. The common trunk has no source identity.
    supply = rows[0].value + rows[4].value
    outgoing = [1, 2, 5, 6, 8, 9]
    if sum(abs(rows[i].value) for i in outgoing) != supply:
        raise ValueError('Energy budget does not close')
    factor = 41/float(supply)
    def ribbon(key, x0, y0, x1, y1, height, color):
        edge = []
        for k in range(29):
            u = k/28
            edge.append((x0+(x1-x0)*u, y0+(y1-y0)*u*u*(3-2*u)))
        pts = edge + [(x,y+height) for x,y in reversed(edge)]
        a.shape(pts,color,.32,key=key)
    a.layer = 'Energy pool'
    a.text(6.7,4.4,'Energy (Wh)','unit','left',S.HEADING,True)
    a.text(35,15,fmt(supply),'pool-label',bold=True)
    a.shape([(35,16),(35,21.2)],None,.4)
    a.box(33.8,22,2.4,41,P,.5,'pool')
    for j, indices in enumerate(([0,4], outgoing)):
        a.layer = 'Sources' if not j else 'Destinations'
        gap = 7 if not j else 5
        pool_y = 22
        y = 22 - gap*(len(indices)-1)/2
        for i in indices:
            h = float(abs(rows[i].value))*factor
            key = rows[i].label
            center = y+h/2
            if not j:
                ribbon(key,15.3,y,33.8,pool_y,h,a.spec['stages'][i])
                a.text(13.8,center-1.25,key,key+'-label','right')
                a.text(13.8,center+3.25,fmt(rows[i].value),key+'-value','right',S.LABEL,True)
            else:
                ribbon(key,36.2,pool_y,54.6,y,h,a.spec['stages'][i])
                a.text(56.1,center+.94,key,key+'-label','left')
                a.text(80.1,center+.94,fmt(abs(rows[i].value)),key+'-value','right',S.LABEL,True)
            y += h + gap
            pool_y += h
    a.layer = 'Net change'
    a.shape([(2,79),(80,79)],None,.46)
    net = rows[-1].value-rows[0].value
    a.text(2,83,'Net change (Wh)','net-label','left',S.LABEL)
    a.text(79.8,83,fmt(net,True),'net-value','right',S.HEADING,True)


def waterfall(a, rows):
    MINT, SEA, ICE, SAND, GOLD, FIRE = a.spec["inks"]
    t,s,b = a.text,a.shape,a.box
    low, high = min(x.total for x in rows), max(x.total for x in rows)
    if low < -15 or high > 20:
        raise ValueError('This example uses a fixed margin scale of −15 to 20 Wh')
    def y(value):
        return 33-float(value)*1.22
    def center(i):
        return 23.7 + i*16.32
    a.layer = 'Margin scale'
    s([(15.6,y(20)),(15.6,y(-15))],None,.56)
    s([(15.6,y(0)),(178.8,y(0))],None,.56,key='zero')
    for i in range(-15,21,5):
        s([(14.7,y(i)),(15.6,y(i))],None,.47)
        t(13.4,y(i)+.9,fmt(i),f'tick{i}','right')
    t(6.7,4.4,'Margin (Wh)','unit','left',S.HEADING,True)
    for i,(word,ink) in enumerate([('Margin',SEA),('Solar',MINT),('Heating',FIRE),
                                   ('Optics',ICE),('Control / standby',SAND),('Uplink',GOLD)]):
        x = [45,65,86,108,126,158][i]
        b(x,2.15,4.1,2.55,ink,.32,'swatch-'+str(i))
        t(x+5.45,4.38,word,'key-'+str(i),'left',S.READOUT)
    a.layer = 'Step levels'
    for i,row in enumerate(rows):
        x = center(i)
        key = row.label
        top,end = y(row.base), y(row.total)
        level = row.kind != 'change'
        if i:
            z = y(rows[i-1].total)
            s([(center(i-1)+5.6,z),(x-5.6,z)],None,.45,key=key+'-link')
        if row.value:
            b(x-5.6,top,11.2,end-top,a.spec['stages'][i],.46,key)
            if abs(top-end) < .7:
                d = 1 if row.value>0 else -1
                s([(x-1,end-d*.7),(x+1,end-d*.7),(x,end-d*2.4)],a.spec['stages'][i],key=key+'-direction')
        else:
            s([(x-5.6,end),(x+5.6,end)],None,.56,key=key+'-zero')
            s([(x-1,end),(x,end-1),(x+1,end),(x,end+1)],P,key=key+'-diamond')
        t(x,57.25,key,key+'-label',bold=level)
        t(x,63,'–' if level else fmt(row.value,True),key+'-change')
        t(x,67.8,fmt(row.total),key+'-total',bold=level)
    a.layer = 'Ledger'
    s([(1.6,59),(178.6,59)],None,.46)
    t(1.6,63,'Change','delta','left')
    t(1.6,67.8,'Margin','balance','left',S.LABEL,True)

    # Independently scaled inset. Report actual net levels, no intermediate samples.
    a.layer = 'Standby detail'
    t(102,38.3,'d','inset',size=9.7,bold=True)
    t(106,38.3,'Wh','inset-unit','left')
    x0 = 123
    s([(x0,37.2),(x0,47.3)],None,.53)
    for k,yy in enumerate((38.7,45.8)):
        s([(x0-1,yy),(x0,yy)],None,.48)
        t(x0-1.9,yy+.93,f'{rows[5+k].total:.2f}',f'micro{k}','right')
    for j,i in enumerate((5,6,7)):
        x = 132.5 + j*18.7
        t(x,51,rows[i].label,'micro-'+rows[i].label)
        if j == 1:
            b(x-4.8,38.7,9.6,7.1,SAND,.46,'standby-detail')
            s([(x-13.9,38.7),(x-4.8,38.7)],None,.45)
            s([(x+4.8,45.8),(x+13.9,45.8)],None,.45)
        else:
            yy = 38.7 if j == 0 else 45.8
            s([(x-4.8,yy),(x+4.8,yy)],None,.68)
            if j == 2:
                s([(x-1,yy),(x,yy-1),(x+1,yy),(x,yy+1)],P)
    t(151.2,43.2,fmt(rows[6].value,True),'standby-delta',size=S.READOUT,bold=True)


def render(path,name,palette=None):
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,55}',name) or PureWindowsPath(name).is_reserved():
        raise ValueError('Use a plain file stem')
    rows = read_budget(path)
    key, inks = resolve(palette,6)
    solar, margin, optics, control, uplink, heating = inks
    stages = [margin, heating, optics, margin, solar, control, control, P, uplink, margin]
    spec = dict(palette=key,inks=inks,stages=stages,labels=Counter(),numbers=0,numeric_values=[],images=[],
                bindings={},appearance={})
    S.defaults()
    a = Drawing(spec,0,0,0,96,85)
    b = Drawing(spec,1,98,0,82,85)
    c = Drawing(spec,2,0,87,180,70)
    station(a)
    flow(b,rows)
    waterfall(c,rows)
    report = S.assemble_checked(name,W,H,[a.panel('a'),b.panel('b'),c.panel('c')],rules=spec)
    file = Path('figures')/name
    layout = check(file.with_suffix('.pdf'),file.with_suffix('.svg'),W)
    stats = dict(source_sha256=S.sha(path),script_sha256=S.sha(__file__),matplotlib=S.mpl.__version__,
                 supply=rows[0].value+rows[4].value,
                 consumption=sum(-r.value for r in rows if r.kind=='change' and r.value < 0),
                 net=rows[-1].value-rows[0].value, levels=[r.total for r in rows],
                 figures={e:S.sha(file.with_suffix(e)) for e in ('.svg','.pdf','.png')})
    for label,value in [('layout',layout),('budget',stats)]:
        (Path('lab-notebook')/f'{name}-{label}.json').write_text(
            json.dumps(value,ensure_ascii=False,default=str,indent=2)+'\n',encoding='utf-8')
    print(name,report['bindings_verified'],report['appearance_verified'],layout['review'])
    if not layout['ok'] or layout['review']:
        raise ValueError('Inspect the layout report before using this version')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('csv',type=Path)
    p.add_argument('--name',required=True)
    p.add_argument('--palette',help='Solar, margin, optics, control, uplink, heating')
    args = p.parse_args()
    try:
        render(args.csv,args.name,args.palette)
    except (OSError,csv.Error,ValueError) as error:
        p.error(str(error))
