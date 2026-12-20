import math
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import distribution as D
from palettes import luminance, pool


class DistributionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        D.S.defaults()
        cls.groups = D.data(ROOT / 'references/inputs/deviation.csv')
        cls.film = D.data(ROOT / 'references/inputs/film.csv')
        cls.edge = {'A': list(enumerate([-2., -1., -1., 0., 0., 1., 1., 2.]))}

    def test_explicit_order_and_named_selection(self):
        _, _, spec, info = D.layout(self.groups, 'nm', 'hist', ordered=True, strict_colors=True)
        self.assertEqual(spec['color_key']['ordered'], list(self.groups))
        values = [luminance(row['color']) for row in info['groups']]
        self.assertTrue(all(u>v for u,v in zip(values, values[1:])))
        with tempfile.TemporaryDirectory() as temp:
            key = Path(temp)/'key.json'
            key.write_text(json.dumps(dict(palette=spec['palette'], colors=spec['color_key']['colors'])), 'utf8')
            rev = dict(list(self.groups.items())[::-2])
            output = D.layout(rev, 'nm', 'hist', color_map=key)[3]
            self.assertEqual([row['color'] for row in output['groups']],
                             [row['color'] for row in info['groups']][::-2])
        for opts in [dict(ordered=True, palette='Lilac'), dict(ordered=True, highlight='Batch A'),
                     dict(highlight='Missing')]:
            with self.assertRaises(ValueError):
                D.layout(self.groups, 'nm', 'hist', **opts)

    def test_ordered_cross_card_and_common_ink(self):
        groups = dict(list(self.groups.items())[:3])
        inks = ['#FAF9CB','#BFDFD2','#4A5F7E']
        info = D.layout(groups, 'nm', 'hist', ordered=True, palette=','.join(inks))[3]
        self.assertEqual([r['color'] for r in info['groups']], inks)
        with self.assertRaisesRegex(ValueError, 'light to dark'):
            D.layout(groups, 'nm', 'hist', ordered=True, palette=','.join(reversed(inks)))
        info = D.layout(groups, 'nm', 'hist', palette=inks[-1])[3]
        self.assertEqual({r['color'] for r in info['groups']}, {inks[-1]})

    def test_highlight_preserves_observations(self):
        before = D.layout(self.film, 'nm', 'rain', 2, edition='main')
        after = D.layout(self.film, 'nm', 'rain', 2, edition='main', highlight='Film D',
                         palette='#DDDDDD,#3E608D')
        old, new = before[2]['bindings'], after[2]['bindings']
        self.assertEqual(old.keys(), new.keys())
        for key, expected in old.items():
            if '-raw' in key:
                ink = '#3E608D' if '_g3-' in key else '#DDDDDD'
                expected = dict(expected, fill=ink)
            self.assertEqual(expected, new[key], key)
        self.assertEqual([r['color'] for r in after[3]['groups']].count('#3E608D'), 1)
        self.assertEqual(after[2]['color_key']['colors']['Film D'], '#3E608D')

    def test_limits_are_inclusive_and_raw(self):
        for bw in (.18, .5):
            _, panels, spec, info = D.layout(self.edge, 'Offset (nm)', 'ridge', bw, [-1, 1])
            self.assertEqual(info['groups'][0]['outside'], [1, 1])
            self.assertEqual(info['groups'][0]['quartiles'], [-1, 0, 1])
            self.assertEqual(len(panels), 2)
            self.assertIn('6/8', spec['labels'])

    def test_common_bins_conserve_count_and_include_right_edge(self):
        _, _, _, info = D.layout(self.edge, 'Offset (nm)', 'hist', bins=4)
        self.assertEqual(info['edges'], [-2, -1, 0, 1, 2])
        self.assertEqual(info['groups'][0]['counts'], [1, 2, 2, 3])
        _, _, _, result = D.layout(self.groups, 'Thickness deviation (nm)', 'hist', bins=21)
        self.assertEqual([sum(g['counts']) for g in result['groups']], [38, 44, 42, 44, 34, 35])

    def test_shared_zero_and_observed_tails(self):
        for bw in (.18, .5):
            _, _, spec, info = D.layout(self.edge, 'nm', 'ridge', bw, [-1, 1], edition='main')
            self.assertEqual(info['groups'][0]['outside'], [1, 1])
            self.assertIn('6/8', spec['labels'])
            marks = spec['bindings']
            zero = marks['item1_item0_zero']['points'][0][0]
            ends = marks['item1_item0_axis']['points']
            for j in (0, 1):
                bar = marks[f'item1_item0_g0-tail{j}']['points']
                self.assertEqual(bar[0][0], zero)
                self.assertAlmostEqual((bar[1][0]-zero)/(ends[j][0]-zero), 1/8)
        _, _, spec, info = D.layout(self.groups, 'nm', 'ridge', .28, [-1.5, 1.5], edition='main')
        self.assertEqual([g['outside'] for g in info['groups']],
                         [[26, 0], [8, 0], [7, 0], [0, 0], [0, 3], [0, 28]])
        self.assertIn('44/44', spec['labels'])
        self.assertIn('item1_item0_g3-none', spec['bindings'])
        self.assertFalse(any('-track' in k for k in spec['bindings']))
        self.assertEqual(sum('-tail' in k for k in spec['bindings']), 5)

    def test_film_individual_positions_and_quartiles(self):
        _, _, spec, info = D.layout(self.film, 'nm', 'rain', 2., edition='main', palette='Canopy')
        self.assertEqual([g['n'] for g in info['groups']], [38, 52, 43, 63, 32])
        marks = spec['bindings']
        self.assertEqual(sum('-raw' in k for k in marks), 228)
        start, end = marks['item0_item0_axis']['points']
        lo, hi = info['range']
        def x(v):
            return start[0]+(v-lo)/(hi-lo)*(end[0]-start[0])
        for i, group in enumerate(self.film.values()):
            for j, value in group:
                self.assertAlmostEqual(marks[f'item0_item0_g{i}-raw{j}']['uses'][0][0], x(value))
        self.assertAlmostEqual(marks['item0_item0_g1-median']['uses'][0][0], x(48.25))
        q1, q3 = marks['item0_item0_g1-quartiles']['points']
        self.assertAlmostEqual(q1[0], x(46.55))
        self.assertAlmostEqual(q3[0], x(57.85))

    def test_histogram_common_scale_and_tail_observations(self):
        _, _, spec, info = D.layout(self.film, 'nm', 'hist', bins=20, edition='main')
        self.assertEqual(info['edges'], list(range(30, 91, 3)))
        self.assertEqual(info['count_ticks'], [0, 10, 20])
        self.assertEqual(info['groups'][3]['counts'][15:18], [1, 0, 1])
        self.assertFalse(any('-freq' in k for k in spec['bindings']))
        heights = []
        for i, row in enumerate(info['groups']):
            self.assertEqual(sum(row['counts']), row['n'])
            for j, count in enumerate(row['counts']):
                if count:
                    pts = spec['bindings'][f'item0_item0_g{i}-bin{j}']['points']
                    heights.append((pts[0][1]-pts[2][1])/count)
        self.assertAlmostEqual(min(heights), max(heights))
        self.assertGreater(min(heights), 0)

    def test_histogram_splits_reverse_on_dark_bins(self):
        for color, edge in [('#4E1945','#FFFFFF'), ('#FFE9BE','#000000')]:
            _, _, rules, _ = D.layout(self.film, 'nm', 'hist', bins=20,
                                       palette=color, strict_colors=True, edition='main')
            self.assertEqual({v['stroke'] for k,v in rules['appearance'].items() if '-split' in k}, {edge})

    def test_editions_preserve_data_and_strict_inks(self):
        for view, data, opts in [('ridge', self.groups, dict(bw=.28, limits=[-1.5, 1.5])),
                                 ('rain', self.film, dict(bw=2)), ('hist', self.film, dict(bins=20))]:
            with self.subTest(view=view):
                def build(**extra):
                    return D.layout(data, 'nm', view, **opts, **extra)
                height, _, default, detail = build()
                self.assertEqual(default, build(edition='detail')[2])
                h, _, main, report = build(edition='main')
                self.assertLess(h, height)
                for field in ('groups', 'range'):
                    self.assertEqual(detail[field], report[field])
                strict = build(edition='main', strict_colors=True)[2]
                self.assertEqual(main['bindings'], strict['bindings'])
                self.assertTrue(all(color=='#000000' for color,_ in main.get('tints',{}).values()))
                for i, row in enumerate(report['groups']):
                    if view != 'hist':
                        self.assertEqual(main['appearance'][f'item0_item0_g{i}-shape']['fill'], row['color'])
                self.assertFalse(strict.get('tints'))
                allowed = set(pool(strict['palette'])) | {'#000000', '#FFFFFF', 'none'}
                for mark in strict['appearance'].values():
                    for prop in ('fill', 'stroke'):
                        self.assertIn(mark.get(prop, 'none'), allowed)
        with self.assertRaises(ValueError):
            D.layout(self.groups, 'nm', 'hist', edition='unknown')

    def test_perpendicular_swarm(self):
        xs = [1, 1, 1, 1.1, 1.3, 1.6, 8]
        size, pts = D.swarm(xs)
        self.assertEqual([p[0] for p in pts], xs)
        for i, p in enumerate(pts):
            for q in pts[:i]:
                self.assertGreaterEqual(math.dist(p, q), size+.249)
        with self.assertRaises(ValueError):
            D.swarm([1]*20)
        _, _, spec, _ = D.layout(self.groups, 'Offset (nm)', 'rain', .28)
        self.assertEqual(sum('-raw' in k for k in spec['bindings']), 237)

    def test_palette_preserves_geometry_and_group_identity(self):
        _, _, before, _ = D.layout(self.groups, 'nm', 'ridge', .28, [-1, 1])
        _, _, after, info = D.layout(self.groups, 'nm', 'ridge', .28, [-1, 1], palette='Canopy')
        self.assertEqual(before['bindings'], after['bindings'])
        self.assertEqual({g['color'] for g in info['groups']}, set(pool('Canopy')))
        with self.assertRaises(ValueError):
            D.layout(self.groups, 'nm', 'hist', palette='Pollen')

    def test_reject_unsupported_smoothing(self):
        for view, opts in [('ridge', dict(bw=.3)), ('rain', dict(bw=.3, limits=[-1, 1])),
                           ('hist', dict(bins=64)), ('rain', dict(bw=.00001)),
                           ('ridge', dict(bw=.3, limits=[2, 2])), ('rain', dict(bw=math.nan))]:
            with self.subTest(view=view, opts=opts), self.assertRaises(ValueError):
                D.layout(self.edge, 'nm', view, **opts)
        with self.assertRaises(ValueError):
            D.layout({'A': [(1, 1), (2, 2)]}, 'nm', 'rain', .25)

    def test_fail_closed_on_bad_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.csv'
            for bad in ('a,A,1\na,B,2', 'a,A,', 'a,A,NaN', 'a,A,1e-800', 'a, A,2', 'a,A,2,3'):
                path.write_text('id,group,value\n'+bad, encoding='utf8')
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    D.data(path)
