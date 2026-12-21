"""Make optional ink proofs for the eight cards. Abstract shapes are not study data."""
import argparse
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont
from palettes import palettes, foreground, luminance
import matplotlib.font_manager as fm


def mix(ink, dose, base='#FFFFFF'):
    a,b = [bytes.fromhex(x[1:]) for x in (ink,base)]
    return '#'+bytes(round(i*dose+j*(1-dose)) for i,j in zip(a,b)).hex().upper()


def stroke(ink):
    """One optional darker proof for thin marks, never used as a plotting default."""
    weight=1.
    while 1.05/(luminance(mix(ink,weight,'#000000'))+.05)<3.8:
        weight-=.04
    return mix(ink,weight,'#000000')


def atlas(dest):
    dest=Path(dest)
    dest.mkdir(exist_ok=True,parents=True)
    def face(n,bold=False):
        family=fm.FontProperties(family='DejaVu Sans',weight='bold' if bold else 'normal')
        return ImageFont.truetype(fm.findfont(family),size=n)
    def sheet(width,height):
        im=Image.new('RGB',(width,height),'white')
        d=ImageDraw.Draw(im)
        def text(x,y,s,n,b=False,c='#1D2C33'):
            d.text((x*2,y*2),s,font=face(n*2,b),fill=c)
        def box(x,y,r,h,c):
            d.rectangle((x*2,y*2,(x+r)*2,(y+h)*2),fill=c)
        def sample(x,y,w,c,scale=1):
            line=stroke(c)
            mid=2*(x+w/2)
            cy=2*(y+15*scale)
            d.line((mid-43*scale,cy,mid+43*scale,cy),fill=line,width=3*scale)
            d.ellipse((mid-11*scale,cy-11*scale,mid+11*scale,cy+11*scale),fill=c,outline=line,width=3*scale)
        return im,d,text,box,sample
    outer,_,write,rect,mark=sheet(1800,1510)
    write(23,16,'Colour studies',27,True)
    write(25,56,'Original swatches    /    Washes & fine marks    /    Use only the roles you need',14)
    for j,(name,inks) in enumerate(palettes.items()):
        x=25+(j%2)*444
        y=96+(j//2)*164
        write(x,y,name,19,True)
        im,d,txt,box,sample=sheet(1760,1304)
        txt(25,16,name,26,True)
        txt(25,55,'Source inks and possible renderings on white',14)
        for i,c in enumerate(inks):
            w=405/len(inks)
            xx=x+i*w
            rect(xx,y+35,w-1,51,c)
            write(xx+6,y+52,c,11,True,foreground(c))
            rect(xx,y+89,w-1,38,mix(c,.22))
            mark(xx,y+93,w,c)
            w=828/len(inks)
            t=26+i*w
            box(t,95,w-2,80,c)
            txt(t+12,120,c,20,True,foreground(c))
            box(t,188,w-2,43,mix(c,.22))
            box(t,235,w-2,43,mix(c,.60))
            sample(t,288,w,c,2)
            dark=stroke(c)
            txt(t+15,348,dark,16,True,dark)
            txt(t+15,378,f'{1.05/(luminance(c)+.05):.2f} : 1',14)
        txt(26,426,'Top to bottom    Original   /   22% and 60% tints   /   Stroke study   /   Original contrast on white',14)
        txt(26,475,'Marks & range',14,True)
        txt(300,475,'Thin profiles & bands',14,True)
        txt(590,475,'Adjacent fills',14,True)
        for i,c in enumerate(inks):
            yy=2*(515+104*i/max(1,len(inks)-1))
            deep=stroke(c)
            x=118+45*((i*5)%7)
            d.line((x-43,yy,x+77,yy),fill=deep,width=3)
            d.ellipse((x-9,yy-9,x+9,yy+9),fill=c,outline=deep,width=3)
            pts=[(608+t,yy+12*math.sin(.017*t+i)) for t in range(0,480,4)]
            d.polygon([(u,v-10) for u,v in pts]+[(u,v+10) for u,v in reversed(pts)],fill=mix(c,.30))
            d.line(pts,fill=deep,width=3)
            width=495/len(inks)
            for j,tint in enumerate([1,.65,.35]):
                d.rectangle((1180+i*width,1020+j*73,1178+(i+1)*width,1090+j*73),fill=mix(c,tint))
        im.save(dest/(name+'.png'))
    outer.save(dest/'overview.png')


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    atlas(p.parse_args().out)
