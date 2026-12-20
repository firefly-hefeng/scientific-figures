"""Colour decisions are declared by the agent, not assigned by chart type."""
import json
from importlib.util import find_spec
from pathlib import Path
import subprocess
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

    def test_unassigned_draft_prefers_one_card_and_can_expand(self):
        for role, n in [('category',6), ('ordered',5), ('flow',3), ('lines',3),
                        ('signed',2), ('highlight',2)]:
            with self.subTest(role=role):
                key, inks = p.resolve(None,n,role=role)
                self.assertEqual(p.pool(key),inks)
                self.assertEqual(len({p.SOURCES[h] for h in inks}),1)
                if role=='lines':
                    self.assertTrue(all(1.05/(p.luminance(h)+.05)>=4.5 for h in inks))
        for role, n in [('category',7), ('lines',5)]:
            key,inks = p.resolve(None,n,role=role)
            self.assertGreater(len({p.SOURCES[h] for h in inks}),1)
            self.assertEqual(len(set(inks)),n)
            if role=='lines':
                self.assertTrue(all(1.05/(p.luminance(h)+.05)>=3 for h in inks))
        free = p.resolve(None,4,allow_mix=True)[1]
        self.assertEqual(len(set(free)),4)
        self.assertGreater(len({p.SOURCES[h] for h in free}),1)

    def test_reference_card_preference_is_soft_and_preserves_exact_anchors(self):
        def match(anchors, card=None, **opts):
            key=p.propose(card,['X','Y'],targets=anchors,**opts)
            return list(key['colors'].values())
        targets = ['#257D8B','#58B6E2']
        self.assertEqual(match(targets),['#257D8B','#68BED9'])
        self.assertEqual(match(targets,allow_mix=True),['#257D8B','#58B6E9'])
        # Exact anchors, even those from different cards, are never nudged.
        exact = ['#257D8B','#58B6E9']
        self.assertEqual(match(exact),exact)
        self.assertEqual(p.propose(None,['X'],targets=exact[:1])['colors']['X'],exact[0])
        self.assertEqual(match(['#257D8C','#257D8B'])[1],'#257D8B')
        with self.assertRaisesRegex(ValueError, 'Duplicate exact reference #257D8B'):
            match(['#257D8B']*2)
        self.assertEqual(match(['#3F5094','#E9B883']),self.inks[:2])
        self.assertLessEqual(set(match(targets,card='Estuary',allow_mix=True)),set(p.pool('Estuary')))
        many=list(p.SOURCES)[:7]
        key=p.propose(None,list("ABCDEFG"),targets=many)
        self.assertEqual(list(key['colors'].values()),many)
        self.assertEqual(p.resolve(','.join(exact),2,allow_mix=True)[1],exact)

    def test_cli_reports_final_distances_without_changing_mapping_format(self):
        for flags, ink, delta in [([], '#68BED9', '9.94'), (['--allow-mix'], '#58B6E9', '4.03')]:
            out = self.key.with_name(ink[1:]+'.json')
            run = subprocess.run([sys.executable,'-B',p.__file__,*flags,'--targets','#257D8B','#58B6E2',
                                  '--labels','X','Y','--out',str(out)], check=True, capture_output=True, text=True)
            self.assertIn('X  #257D8B -> #257D8B (Estuary)  DeltaE76=0.00', run.stdout)
            self.assertIn(f'Y  #58B6E2 -> {ink} ({p.SOURCES[ink]})  DeltaE76={delta}', run.stdout)
            self.assertEqual(set(json.loads(out.read_text('utf8'))), {'palette','colors'})
            self.assertEqual(p.named_colors(out,['X','Y'])['colors'], {'X':'#257D8B','Y':ink})

    def test_cli_conflicting_originals_do_not_write_a_mapping(self):
        out = self.key.with_name('conflict.json')
        run = subprocess.run([sys.executable,'-B',p.__file__,'--targets','#257d8b','#257D8B',
                              '--labels','X','Y','--out',str(out)], capture_output=True, text=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("Duplicate exact reference #257D8B for 'X' and 'Y'", run.stderr)
        self.assertFalse(out.exists())

    def test_list_contrast_keeps_all_originals_in_card_order(self):
        cmd = [sys.executable,'-B',p.__file__,'--list']
        self.assertEqual(json.loads(subprocess.check_output(cmd)), p.palettes)
        report = json.loads(subprocess.check_output([*cmd,'--contrast']))
        self.assertEqual(list(report), list(p.palettes))
        for card, inks in p.palettes.items():
            self.assertEqual(list(report[card]), inks)
            for ink in inks:
                self.assertAlmostEqual(report[card][ink], 1.05/(p.luminance(ink)+.05), places=2)

    def test_exact_reference_inks_never_silently_substituted(self):
        with self.assertRaisesRegex(ValueError, 'contrast'):
            p.propose(None, ['light'], targets=['#FFE9BE'], lines=True)
        with self.assertRaisesRegex(ValueError, 'outside'):
            p.propose('Canopy', ['cool','warm'], targets=['#92B4C8','#EEA599'])
        self.assertEqual(p.propose('Porcelain',['cool','warm'],targets=['#92B4C8','#EEA599'])['colors'],
                         {'cool':'#92B4C8','warm':'#EEA599'})

    def test_signed_tints_only_for_explicit_endpoints(self):
        for choice in [None, 'Estuary', 'Fluorite', 'Porcelain']:
            _,scale,tints = p.signed_scale(choice)
            self.assertEqual(len(set(scale)),6)
            self.assertFalse(tints)
            if choice:
                self.assertEqual(set(scale),set(p.pool(choice)))
            with self.assertRaises(ValueError):
                p.signed_scale(choice,allow_tints=True)
        endpoints = '#3E4F94,#ED8D5A'
        with self.assertRaises(ValueError):
            p.signed_scale(endpoints)
        for opts in ({'strict':True}, {'bars':True}):
            with self.assertRaises(ValueError):
                p.signed_scale(endpoints,allow_tints=True,**opts)
        _,scale,tints = p.signed_scale(endpoints,allow_tints=True)
        self.assertEqual(scale[::5],endpoints.split(','))
        self.assertEqual(set(scale[1:5]),set(tints))

    def test_strict_signed_ramps_prefer_one_card_unless_overridden(self):
        _,inks,tints=p.signed_scale(None,strict=True)
        self.assertEqual(len({p.SOURCES[h] for h in inks}),1)
        self.assertEqual(len(set(inks)),6)
        self.assertFalse(tints)
        light=list(map(p.luminance,inks))
        self.assertTrue(light[0]<light[1]<light[2] and light[3]>light[4]>light[5])
        _,free,_=p.signed_scale(None,strict=True,allow_mix=True)
        self.assertGreater(len({p.SOURCES[h] for h in free}),1)
        self.assertEqual(p.signed_scale(','.join(free),strict=True)[1],free)
        with self.assertRaises(ValueError):
            p.signed_scale('Pollen',strict=True,allow_mix=True)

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
        self.assertTrue(series.check_color(prior,changed,[p.paper_mix(self.inks[1],self.inks[1],40)]))
        self.assertTrue(series.check_color([],{},self.inks))
        for bad in ({},dict(original,colors={'A':'#123456'}),dict(original,reference='')):
            with self.assertRaises(ValueError):
                series.validate_color(bad)
