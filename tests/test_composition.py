"""Recount each adjacent transfer, then measure the actual SVG polygons."""
from collections import Counter
import csv
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'references/inputs'
sys.path.insert(0, str(ROOT / 'scripts'))
import composition as C


class CompositionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)

    @staticmethod
    def table(body):
        path = Path('table.csv')
        path.write_text(body, encoding='utf-8-sig')
        return path

    def test_incomplete_or_ambiguous_inputs(self):
        for body in ('id,A,B\nx,P,Q\nx,Q,P', 'count,A,A\n3,X,Y',
                     'count,A,B\n0,X,Y', 'count,A,B\n3,X,NA',
                     'id,A,B\nx,P,Q\ny,,Q', 'group,A,B\none,3,0\ntwo,0,0',
                     'group,A,B\none,0,4\none,4,0', 'group,A,B\none,1,3\ntwo,1,-3',
                     'group,A,B\na,3,0\nb,2.5,3', 'count,A,B\n2,P,P\n3,Q,Q,R'):
            with self.subTest(body=body), self.assertRaises(ValueError):
                C.read_data(self.table(body))

    def test_no_inference_from_margins_or_minimum_width_substitution(self):
        for body in ('group,P,Q\nA,2,3\nB,3,2', 'count,A,B\n500,P,P\n500,Q,Q\n1,P,Q'):
            with self.subTest(body=body), self.assertRaises(ValueError):
                C.render(self.table(body), 'test', 'flow')
        self.assertFalse(Path('figures').exists())

    def test_weighted_paths_equal_individuals(self):
        a = C.read_data(self.table('id,A,B,C\nx,K,L,L\ny,L,L,K\nz,K,L,L'))
        b = C.read_data(self.table('count,A,B,C\n2,K,L,L\n1,L,L,K'))
        self.assertEqual(a.counts, [[2, 1], [0, 3], [1, 2]])
        self.assertEqual(a.counts, b.counts)
        self.assertEqual(a.transitions, [[[0, 2], [0, 1]], [[0, 0], [1, 2]]])
        self.assertEqual(a.transitions, b.transitions)

    def test_scale_and_rounding(self):
        for peak in [1, 4, 7, 8, 9, 19, 29, 100, 3333, 999999]:
            ticks = C.ticks(peak)
            self.assertEqual(ticks[0], 0)
            self.assertGreaterEqual(ticks[-1], peak)
            self.assertEqual(len(set(ticks)), len(ticks))
        self.assertEqual([C.percent(x, 3000) for x in (0, 1, 2999, 3000)],
                         ['0', '<0.1', '>99.9', '100'])
        self.assertEqual(C.percent(135, 240), '56.3')

    def draw(self, source, mode):
        result = C.render(source, 'Sample', mode)
        self.assertEqual(result['bindings_verified'], result['bindings_requested'])
        self.assertEqual(result['appearance_verified'], result['appearance_requested'])
        tree = ET.parse('figures/Sample.svg')
        self.elements = {obj.get('id'): obj for obj in tree.findall('.//{*}g')}
        self.assertFalse(tree.findall('.//{*}image'))
        self.assertGreater(len(tree.findall('.//{*}text')), 8)
        self.assertEqual(len(tree.findall('{*}g')), 1)
        layout = json.loads(Path('lab-notebook/Sample-layout.json').read_text('utf8'))
        self.assertTrue(layout['ok'])
        self.assertFalse(layout['review'])

    def coords(self, name):
        path = self.elements['item0_item0_'+name].find('{*}path')
        xy = [float(x)/C.S.mm for x in re.findall(r'[-+]?\d+(?:\.\d+)?', path.get('d'))]
        return xy[::2], xy[1::2]

    def number(self, name):
        return self.elements['item0_item1_'+name].find('{*}text').text

    def test_stacked_counts_and_true_zero(self):
        self.draw(EXAMPLES/'composition_counts.csv', 'count')
        self.assertEqual(self.number('total-2'), '273')
        self.assertNotIn('item0_item0_g4-s4', self.elements)
        self.assertEqual(self.number('g4-s4-share'), '0')
        _, y = self.coords('g2-s0')
        self.assertAlmostEqual(max(y)-min(y), 78*94/300, places=5)

    def test_no_lost_counts_or_inflation_of_small_bars(self):
        self.draw(self.table('group,A,B\nI,1,9999\nJ,25,89'), 'count')
        self.assertEqual(self.number('g0-s0-n'), '1')
        self.assertEqual(self.number('g0-s1-n'), '9999')
        _, y = self.coords('g0-s0')
        self.assertAlmostEqual(max(y)-min(y), 78/10000, places=5)

    def test_fraction_uses_own_denominator(self):
        self.draw(self.table('group,One,Two\nA,2,1\nB,2,4'), 'percent')
        xs = [self.coords(f'g{j}-s0')[0] for j in range(2)]
        self.assertAlmostEqual((max(xs[0])-min(xs[0]))/(max(xs[1])-min(xs[1])), 2., places=5)
        self.assertEqual([self.number(f'total-{j}') for j in range(2)], ['3', '6'])

    def test_absent_state_has_no_denominator(self):
        self.draw(self.table('id,A,B,C\nx,K,L,L\ny,L,L,K\nz,K,L,L'), 'flow')
        self.assertEqual(self.number('cell-1-0-1-undefined'), '–')
        self.assertNotIn('item0_item0_node-1-0', self.elements)

    def test_actual_ribbon_widths_and_adjacent_matrices(self):
        source = EXAMPLES/'composition_paths.csv'
        with source.open(encoding='utf8') as fh:
            rows = list(csv.reader(fh))[1:]
        states = ['Laminar', 'Mixed', 'Turbulent']
        self.draw(source, 'flow')
        for j in range(3):
            pairs = Counter()
            for count, *path in rows:
                pairs[path[j], path[j+1]] += int(count)
            self.assertEqual(sum(pairs.values()), 240)
            for i, prior in enumerate(states):
                for k, nxt in enumerate(states):
                    n = pairs[prior, nxt]
                    self.assertEqual(self.number(f'cell-{j}-{i}-{k}-n'), str(n))
                    key = f'flow-{j}-{i}-{k}'
                    if n == 0:
                        self.assertNotIn('item0_item0_'+key, self.elements)
                        continue
                    xs, ys = self.coords(key)
                    self.assertEqual(len(xs), 98)
                    for p in range(49):
                        self.assertEqual(xs[p], xs[-1-p])
                        self.assertAlmostEqual(ys[-1-p]-ys[p], 66*n/240, places=5)


if __name__ == '__main__':
    unittest.main()
