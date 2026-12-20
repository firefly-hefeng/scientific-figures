"""Colour decisions are declared by the agent, not assigned by chart type."""
import json
from importlib.util import find_spec
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import palettes as p
import series_review as series
import studio
import style_guard


class PaletteSelection(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.key = Path(folder.name)/'groups.json'
        self.inks = ['#3E4F94','#EAB883','#257D8B','#F09BA0']
        self.by_name = dict(zip(('A','B','C','D'),self.inks))
        self.key.write_text(json.dumps({'colors':self.by_name}),'utf8')

    def test_all_originals_are_addressable_and_only_named_locks_restrict_them(self):
        self.assertEqual(len(p.SOURCES),44)
        for h in p.SOURCES:
            self.assertEqual(p.resolve(h.lower(),1)[1],[h])
        for name, card in p.palettes.items():
            self.assertSetEqual(set(p.resolve(name,len(card))[1]),set(card))
        for unknown in ('', 'junk', '#000000','#123456', '#257d8b,#257D8B',None):
            with self.assertRaises(ValueError):
                p.pool(unknown)
        with self.assertRaises(ValueError):
            p.named_colors(self.key,['A'],'Garnet')
        with self.assertRaises(ValueError):
            p.resolve(','.join(self.inks),3)
        with self.assertRaises(ValueError):
            p.named_colors(self.key,['Z'])

    def test_explicit_and_reference_order(self):
        for values in [self.inks,self.inks[::-1]]:
            for role in ('category','flow'):
                self.assertEqual(p.resolve(','.join(values),4,role=role)[1],values)
            key = p.propose(None,list(self.by_name),targets=values)
            self.assertEqual(list(key['colors'].values()),values)
        # A nearby screenshot pixel does not become an extra source swatch.
        result = p.propose(None,['X','Y'],targets=['#3F5094','#E9B883'])
        self.assertEqual(list(result['colors'].values()),self.inks[:2])
        self.assertEqual(len(set(p.propose(None,['X','Y'],targets=['#3F5094']*2)['colors'].values())),2)
        self.assertTrue(all(1.05/(p.luminance(h)+.05)>=3 for h in
                            p.propose(None,['A','B'],targets=['#eeeeee','#cccccc'],lines=True)['colors'].values()))
        with self.assertRaises(ValueError):
            p.propose(None,['A','B'],targets=['#123456'])

    def test_cross_card_registration_and_undeclared_ink_rejection(self):
        # Subsetting must not restart at the first swatch.
        key,values,m = p.resolve_roles(None,['C','A'],self.key)
        self.assertEqual(values,[self.inks[2],self.inks[0]])
        self.assertEqual(m['colors'],self.by_name)
        style = studio.project_style(color_map=self.key)
        self.assertEqual(style['card'],self.inks)
        data = self.key.with_name('style.json')
        data.write_text(json.dumps(style),'utf8')
        with studio.publication(data) as opts:
            self.assertEqual(opts['colors'],self.by_name)
        rules = dict(palette=key,labels={},numbers=0)
        tint = p.tint(rules,values[0],40)
        def check(ink):
            return style_guard.check(('<svg xmlns="http://www.w3.org/2000/svg"><rect fill="'+values[1]+
                '"/><circle fill="'+ink+'"/></svg>').encode(),rules)
        self.assertTrue(check(tint)['ok'])
        self.assertFalse(check(self.inks[3])['ok'])
        with self.assertRaises(ValueError):
            p.tint(rules,self.inks[3],40)
        rules['strict_colors']=True
        with self.assertRaises(ValueError):
            check(tint)

    def test_proof_uses_actual_tints_and_cross_strengths(self):
        fills = ['#719AAC','#EAB883']
        self.assertGreater(p._gaps(fills,levels=[100])[0,1],16)
        self.assertLessEqual(p._gaps(fills,levels=[100,25])[0,1],16)
        nodes = ['#3E90BF','#4E1945']
        self.assertGreater(p._gaps(nodes,levels=[100,60])[0,1],16)
        self.assertLessEqual(p._gaps(nodes,flow=True,cvd=find_spec("colorspacious") is not None,levels=[100,60])[0,1],16)
        with self.assertRaises(ValueError):
            p._gaps(nodes,levels=[100,55])

    def test_signed_and_ordered_direction(self):
        inks = ['#4E1945','#719AAC','#E3EDE0','#FFE9BE','#EAA558','#3E4F94']
        key = ','.join(inks)
        self.assertEqual(p.signed_scale(key,strict=True)[1],inks)
        with self.assertRaises(ValueError):
            p.signed_scale(','.join([inks[1],inks[0],*inks[2:]]))
        self.assertEqual(p.signed_scale(key,bars=True)[1],inks[::5])
        for role in ['ordered','lines','flow','category']:
            _,vals = p.resolve(None,4,role=role,cvd=find_spec("colorspacious") is not None)
            self.assertEqual(len(set(vals)),4)
            if role=='ordered':
                self.assertEqual(vals,sorted(vals,key=p.luminance,reverse=True))
        with self.assertRaises(ValueError):
            p.resolve('#4E1945,#FFE9BE',2,role='ordered')

    def test_exported_names_detect_exchange_even_with_identical_inks(self):
        figures = self.key.parent/'figures'
        book = self.key.parent/'lab-notebook'
        book.mkdir()
        figures.mkdir()
        swaps = dict(self.by_name, A=self.inks[1], B=self.inks[0])
        details = dict(color_key=dict(colors=swaps), source_sha256='c'*64,
                       figures={'svg':'a'*64, 'pdf':'b'*64})
        (book/'F-bars.json').write_text(json.dumps(details),'utf8')
        record = dict(svg_sha256='a'*64, print=dict(pdf_sha256='b'*64))
        native = series.provenance(record, figures/'F.pdf')
        design = dict(color=dict(colors=self.by_name))
        self.assertEqual(len(series.check_color([],design,self.inks,exported=native['colors'])),2)
        record['svg_sha256'] = 'd'*64
        self.assertIsNone(series.provenance(record, figures/'F.pdf'))
        with self.assertRaises(ValueError):
            p.propose(','.join(self.inks),list(self.by_name),targets=self.inks)

    def test_history_rechecks_beyond_recent_window(self):
        original = dict(reference='Figure A, muted marks', reason='Track across visits',colors=self.by_name)
        prior = [dict(color=original)]+[{}]*8
        changed = dict(color=dict(original,colors={'A':self.inks[1]}))
        self.assertTrue(series.check_color(prior,changed))
        changed['color']['change']='The author relabelled the cohort'
        self.assertFalse(series.check_color(prior,changed))
        self.assertTrue(series.check_color(prior,changed,['#DDDDDD']))
        self.assertFalse(series.check_color(prior,changed,[p.paper_mix(self.inks[1],self.inks[1],40)]))
        self.assertTrue(series.check_color([],{},self.inks))
        for bad in ({},dict(original,colors={'A':'#123456'}),dict(original,reference='')):
            with self.assertRaises(ValueError):
                series.validate_color(bad)
