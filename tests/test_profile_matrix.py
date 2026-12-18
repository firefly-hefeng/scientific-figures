"""Numerical, cross-view and vector checks for signed profiles."""
from decimal import Decimal as D
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import profile_matrix as pm
from style_guard import check


class ProfileTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(td.name)
        self.csv = Path('measurements.csv')
        self.input = 'id,West,East,South\nR,0.0,0.2,-0.5\nS,0.5,,0.5\nT,-0.2,-0.2,0.0\nU,0.2,0.1,-0.1\n'

    def read(self, text=None, **kw):
        self.csv.write_text(self.input if text is None else text, encoding='utf-8-sig')
        return pm.read_matrix(self.csv, **kw)

    def test_input_policy(self):
        for a, b in [('West', 'East'), ('West', ''), ('S,', 'R,'), ('R,', ','),
                     ('0.5,,0.5','0.5,'), ('0.5,,0.5', ',,'), ('-0.1', 'NaN'),
                     ('0.2', '0.0002'), ('0.2', ' '), ('0.2', 'Inf')]:
            with self.subTest(b=b), self.assertRaises(ValueError):
                self.read(self.input.replace(a,b))
        with self.assertRaises(ValueError):
            self.read(self.input.replace('-0.5', '1.1'), unit='Pearson r')
        for value in ['0.1', 0, -1, 'nan']:
            with self.assertRaises(ValueError):
                self.read(step=value)
        with self.assertRaises(ValueError):
            pm.plan(self.read(self.input.replace('0.0,0.2', '0.0,')), 'cluster')
        with self.assertRaises(ValueError):
            pm.render(self.csv, '../other')
        self.assertFalse(Path('figures').exists())

    def test_ties_missing_limits_and_true_zero(self):
        matrix = self.read()
        info = pm.plan(matrix, 'heat')['stats']
        self.assertEqual([(r['positive'], r['observed']) for r in info],
                         [(1,3), (2,2), (0,3), (2,3)])
        self.assertEqual(info[1]['minimum_in'], ['West', 'South'])
        self.assertEqual(info[0]['span'], D('0.7'))
        self.assertEqual(matrix.step, D('0.2'))
        self.assertEqual([pm.level(D(x), matrix.step) for x in
                          ('-.6','-.4','-.2','0','.2','.4','.6')],
                         [*pm.INK[:3],pm.WHITE,*pm.INK[3:]])
        basic = self.read('id,A,B\nX,0,0\nY,0,0\nZ,0,0\n')
        self.assertEqual(basic.step, 1)
        with self.assertRaisesRegex(ValueError, 'coincide'):
            pm.render(self.csv, 'Tied', 'cluster')

    def test_demo_tree_uses_only_complete_rows_and_preserves_partial_rows(self):
        matrix = pm.read_matrix(ROOT/'references/inputs/profile.csv', 'Pearson r')
        plan = pm.plan(matrix, 'cluster')
        self.assertEqual(plan['rows'][-2:], [9,16])
        self.assertEqual(sorted(plan['rows']), list(range(17)))
        self.assertEqual(sorted(plan['cols']), list(range(5)))
        self.assertEqual(sum(r['observed'] for r in plan['stats']), 83)
        data = [matrix.values[i] for i in plan['complete']]
        # Recompute the full set of merge distances independently from leaf pairs.
        for items, links in [(data,plan['row_merges']), (list(zip(*data)),plan['col_merges'])]:
            nodes = [[v] for v in items]
            for left, right, h, size in links:
                u, v = nodes[int(left)], nodes[int(right)]
                self.assertAlmostEqual(h, sum(math.dist(i,j) for i in u for j in v)/(len(u)*len(v)))
                self.assertEqual(size, len(u)+len(v))
                nodes.append(u+v)

    def test_output_positions_sign_and_annotation_checks(self):
        self.read()
        for view in ('heat','bars','cluster'):
            report = pm.render(self.csv, view, view)
            svg = Path(f'figures/{view}.svg')
            rules = json.loads(Path(f'lab-notebook/rules/{view}.json').read_text('utf8'))
            marks = rules['bindings']
            self.assertEqual(report['bindings_verified'], len(marks))
            self.assertTrue(check(svg, rules)['ok'])
            self.assertIn('item0_item0_missing-r1-c1-1', marks)
            self.assertNotIn('item0_item1_value-r1-c1', marks)
            if view == 'heat':
                self.assertEqual(marks['item0_item1_value-r0-c0']['text'], '0.0')
                self.assertEqual(marks['item0_item1_read-1']['text'], '2 / 2')
                marks['item0_item1_value-r0-c2']['text'] = '−0.2'
            elif view == 'bars':
                bar = marks['item0_item0_bar-r0-c2']['points']
                self.assertAlmostEqual((bar[1][0]-bar[0][0])/pm.S.mm, (154/6-3.6)*(-.5/.6))
                self.assertIn('item0_item0_zero-r0-c0', marks)
                bar[1][0] += 1
            else:
                total = sum(m['points'][1][0]-m['points'][0][0] for k,m in marks.items()
                            if k.startswith('item1_item0_span0-'))
                self.assertAlmostEqual(total/pm.S.mm, 28.2*.7/1.2)
                self.assertIn('item1_item0_flat1', marks)
                marks['item1_item1_min0']['at'][0] += 1
            self.assertFalse(check(svg, rules)['ok'])


if __name__ == '__main__':
    unittest.main()
