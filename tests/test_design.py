"""Regression checks for the three additions. No changes to archived images."""
import base64,sys,unittest,tempfile
from pathlib import Path
from PIL import Image
pkg=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(pkg/'scripts'))
import colour_atlas,reference,specimen

class Design(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.out=Path(t.name)
        self.p=pkg/'scripts/examples/v4/ihc.png'

    def test_atlas(self):
        d=self.out/'cards'
        colour_atlas.atlas(d)
        self.assertEqual(len(list(d.glob('*.png'))),9)
        for f in d.glob('*.png'):
            with Image.open(f) as a,Image.open(pkg/'gallery/palettes'/f.name) as b:
                self.assertEqual(a.size, b.size, f.name)

        for name,inks in colour_atlas.palettes.items():
            with Image.open(d/(name+'.png')) as proof, Image.open(pkg/'gallery/palettes'/(name+'.png')) as published:
                for i,ink in enumerate(inks):
                    xy=(int(2*(28+i*828/len(inks))),193)
                    self.assertEqual(proof.getpixel(xy),tuple(bytes.fromhex(ink[1:])))
                    self.assertEqual(published.getpixel(xy),proof.getpixel(xy))

    def test_study(self):
        s=self.out/'source'
        s.mkdir()
        for i in range(2):(s/f'{i}.png').write_bytes(self.p.read_bytes())
        records=reference.sheets([s],self.out/'browse')
        self.assertEqual(len(records),1)
        self.assertEqual(len(records[0]['duplicates']),1)
        self.assertEqual(len(reference.sheets([self.p,self.p],self.out/'compare',compare=True)),2)
        with self.assertRaises(ValueError):reference.sheets([s],self.out/'browse')
        pair=reference.sheets([self.p,pkg/'docs/plates/F2.pdf'],self.out/'mixed',compare=True)
        self.assertEqual(len(pair),2)

    def test_sampling(self):
        box=[48,224,112,288]
        rec=specimen.extract(self.p,box,self.out/'asset','CMMI','No known copyright restrictions')
        self.assertIsNone(rec['size_um'])
        spacing=specimen.extract(self.p,box,self.out/'units','CMMI','test',[.25,.5])
        self.assertEqual(spacing['size_um'],[16.0,32.0])
        dest=self.out/'asset/pixels.png'
        with Image.open(self.p) as src,Image.open(dest) as crop:
            self.assertTrue(crop.tobytes()==src.crop(box).tobytes())
        svg=self.out/'draft.svg'
        svg.write_text('<svg><image href="data:image/png;base64,'+base64.b64encode(dest.read_bytes()).decode()+'"/></svg>','utf8')
        self.assertEqual(specimen.match_embedded(svg,[dest]),[rec['crop_sha256']])
        for bad in [[self.p],[],[dest,dest]]:
            with self.assertRaises(ValueError):specimen.match_embedded(svg,bad)
        for bad in [[0,0,513,10],[0,0,0,10],[1.5,2,10,20]]:
            with self.assertRaises(ValueError):specimen.extract(self.p,bad,self.out/'bad','CMMI','source')
        with self.assertRaises(ValueError):specimen.extract(self.p,box,self.out/'bad','CMMI','source',[1,float('nan')])

    def test_image_export(self):
        import studio
        import matplotlib.pyplot as plt
        import numpy as np
        with studio.publication(palette='Garnet') as style:
            fig,ax=plt.subplots(figsize=(3.5,3.5))
            with Image.open(self.p) as src:ax.imshow(np.asarray(src),interpolation='none')
            ax.set_axis_off()
            ax.set_title('Gland')
            stem=self.out/'field'
            studio.export_checked(fig,stem,style,labels=['Gland'],image_sources=[self.p])
            plt.close(fig)
            self.assertEqual(len(specimen.match_embedded(stem.with_suffix('.svg'),[self.p])),1)
            with self.assertRaises(ValueError):specimen.match_embedded(stem.with_suffix('.svg'),[])
            # Source verification must catch a single changed channel, even at equal size.
            with Image.open(self.p) as src:
                different=np.array(src)
            different[0,0,0]^=1
            wrong=self.out/'altered-control.png'
            Image.fromarray(different).save(wrong)
            with self.assertRaises(ValueError):specimen.match_embedded(stem.with_suffix('.svg'),[wrong])

if __name__=='__main__':unittest.main(verbosity=2)
