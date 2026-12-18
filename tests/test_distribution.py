import math
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import distribution as D


class DistributionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        D.S.defaults()
        cls.groups = D.data(ROOT / 'references/inputs/deviation.csv')
        cls.edge = {'A': list(enumerate([-2., -1., -1., 0., 0., 1., 1., 2.]))}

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
        self.assertEqual({g['color'] for g in info['groups']}, set(D.palettes['Canopy']))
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
