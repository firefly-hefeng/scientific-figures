"""Exercise the custom R mode and a cross-tool SVG/PDF montage in a fresh location."""
from pathlib import Path
import json,sys,tempfile,subprocess,shutil
import pymupdf as pdf
from lxml import etree as ET
root=Path(__file__).resolve().parents[1]
scripts=root/'scripts'
sys.path.insert(0,str(scripts))
import studio,r_plots,assembly,review
import matplotlib.pyplot as plt
def main():
    with tempfile.TemporaryDirectory() as d:
        t=Path(d)
        style=studio.project_style()
        style['sizes'].update(readout=7.1,label=7.25,heading=7.8)
        f=t/'theme.json';f.write_text(json.dumps(style))
        old=list(plt.rcParams['axes.prop_cycle'])
        with studio.publication(f):
            assert list(plt.rcParams['axes.prop_cycle'])==old
            assert plt.rcParams['xtick.labelsize']==7.25
            fig,ax=plt.subplots(figsize=(3.2,1.9),layout='constrained')
            ax.plot([1,2,3],[2,4,3],gid='frame')
            ax.set_xlabel('Python')
            studio.export(fig,t/'curve')
        style['sizes']['label']=0
        (t/'bad.json').write_text(json.dumps(style))
        try:studio.read_style(t/'bad.json')
        except ValueError:pass
        else:raise AssertionError('accepted zero font')
        (t/'make.R').write_text("""
library(ggplot2)
source(commandArgs(trailingOnly=TRUE)[1])
s <- figure_style('theme.json')
stopifnot(s$sizes$label == 7.25)
p <- ggplot(data.frame(x=1:3,y=c(2,4,3)),aes(x,y)) +
   geom_point(colour='#906010',size=2) + labs(x='Visit',y='Readout') +
   scale_x_continuous(breaks=1:3) + scale_y_continuous(breaks=2:4) + figure_theme(s)
figure_export(p,s,'r',80,48,c('Visit','Readout','1','2','3','2','3','4'),list(n=3))
""")
        r_plots.run(r_plots.rscript(None),'make.R',str(scripts/'r_style.R'),t)
        shutil.copytree(t/'r',t/'strict')
        cmd=[sys.executable,'-B',scripts/'r_plots.py','--custom']
        subprocess.run([*cmd,'r'],cwd=t,check=True)
        proc=subprocess.run([*cmd,'strict','--strict-colors'],cwd=t,capture_output=True)
        assert proc.returncode!=0
        assert not json.loads((t/'strict/lab-notebook/Figure-style.json').read_bytes())['ok']
        plan=dict(size_mm=[180,60],items=[dict(stem='curve',xy_mm=[3,4]),dict(stem='r/figures/Figure',xy_mm=[89,4],width_mm=82)])
        (t/'layout.json').write_text(json.dumps(plan))
        placement=assembly.assemble(t/'layout.json',t/'montage')
        assert not placement['check_overlap']
        tree=ET.parse(str(t/'montage.svg'));ids=tree.xpath('//@id')
        assert len(ids)==len(set(ids)) and 'panel0_art_frame' in ids
        with pdf.open(t/'montage.pdf') as doc:
            text=doc[0].get_text()
            assert 'Python' in text and 'Readout' in text
            assert len(doc[0].get_images())==0 and doc[0].get_drawings()
        report=review.inspect(t/'montage')
        assert report['ok'],report['errors']
        print('Custom R and Python combined',report['source_width_mm'],report['min_pt'])
if __name__=='__main__':main()
