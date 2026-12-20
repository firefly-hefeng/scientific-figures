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

    def draw(self, source, mode, **options):
        result = C.render(source, 'Sample', mode, **options)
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
        self.assertEqual(layout['size_mm'][0], 180)
        self.record = json.loads(Path('lab-notebook/Sample-composition.json').read_text('utf8'))
        self.assertEqual(self.record['edition'], options.get('edition', 'main') or 'detail')

    def coords(self, name):
        path = self.elements['item0_item0_'+name].find('{*}path')
        xy = [float(x)/C.S.mm for x in re.findall(r'[-+]?\d+(?:\.\d+)?', path.get('d'))]
        return xy[::2], xy[1::2]

    def number(self, name):
        return self.elements['item0_item1_'+name].find('{*}text').text

    def test_named_flow_and_percent_keep_origin_and_contrast(self):
        colors = {'Turbulent':'#3E4F94', 'Laminar':'#4E1945', 'Mixed':'#BFDFD2'}
        key = Path('ink.json')
        key.write_text(json.dumps(dict(colors=colors)), 'utf8')
        for mode in ('flow','percent','count'):
            self.draw(EXAMPLES/'composition_paths.csv', mode, edition='main', color_map=key)
            self.assertEqual(self.record['inks'], [colors[s] for s in self.record['states']])
            rules = json.loads(Path('lab-notebook/rules/Sample.json').read_text('utf8'))
            if mode != 'count':
                role = 'count-0-0' if mode == 'flow' else 'g0-s0-pct'
                self.assertEqual(rules['appearance']['item0_item1_'+role]['fill'], '#FFFFFF')
            self.assertEqual(self.record['color_key']['sha256'], C.S.sha(key))
        with self.assertRaises(ValueError):
            C.render(EXAMPLES/'composition_paths.csv', 'Conflict', 'flow', palette='Estuary', color_map=key)

    def test_stack_and_legend_use_original_inks_without_card_overrides(self):
        self.draw(EXAMPLES/'composition_counts.csv', 'count', edition='main', palette='Lilac')
        self.assertEqual(set(self.record['inks']), {'#B7B7EB','#9D9EA3','#EAB883','#9BBBE1','#F09BA0'})
        marks = json.loads(Path('lab-notebook/rules/Sample.json').read_text('utf8'))['appearance']
        for index in range(5):
            self.assertEqual(marks[f'item0_item0_key-{index}']['fill'], self.record['inks'][index])
            self.assertEqual(marks[f'item0_item0_key-{index}']['fill'],
                             marks[f'item0_item0_g0-s{index}']['fill'])

    def test_stacked_counts_and_true_zero(self):
        self.draw(EXAMPLES/'composition_counts.csv', 'count', edition='detail')
        self.assertEqual(self.number('total-2'), '273')
        self.assertNotIn('item0_item0_g4-s4', self.elements)
        self.assertEqual(self.number('g4-s4-share'), '0')
        _, y = self.coords('g2-s0')
        self.assertAlmostEqual(max(y)-min(y), 78*94/300, places=5)

    def test_no_lost_counts_or_inflation_of_small_bars(self):
        self.draw(self.table('group,A,B\nI,1,9999\nJ,25,89'), 'count', edition='detail')
        self.assertEqual(self.number('g0-s0-n'), '1')
        self.assertEqual(self.number('g0-s1-n'), '9999')
        _, y = self.coords('g0-s0')
        self.assertAlmostEqual(max(y)-min(y), 78/10000, places=5)

    def test_main_totals_and_common_share_scale(self):
        self.draw(EXAMPLES/'composition_counts.csv', 'count', edition='main', palette='Lilac')
        self.assertEqual(self.number('total-2'), '273')
        self.assertEqual(self.number('g4-s4-share'), '0')
        self.assertNotIn('item0_item0_g4-s4-bar', self.elements)
        self.assertFalse(any(k.endswith('-track') for k in self.elements if k))
        self.assertTrue(all(c=='#000000' for c,_ in self.record['tints'].values()))
        self.assertNotIn('item0_item1_g2-s0-n', self.elements)
        self.assertFalse(any(k.endswith('-frame') for k in self.elements if k))
        for j, count, total in [(0, 119, 219), (2, 94, 273), (6, 12, 155)]:
            _, ys = self.coords(f'g{j}-s0')
            self.assertAlmostEqual(max(ys)-min(ys), 65*count/300, places=5)
            xs, _ = self.coords(f'g{j}-s0-bar')
            self.assertAlmostEqual(max(xs)-min(xs), self.record['design']['share_scale_mm']*count/total,
                                   places=5)

    def test_fraction_uses_own_denominator(self):
        self.draw(self.table('group,One,Two\nA,2,1\nB,2,4'), 'percent', edition='detail')
        xs = [self.coords(f'g{j}-s0')[0] for j in range(2)]
        self.assertAlmostEqual((max(xs[0])-min(xs[0]))/(max(xs[1])-min(xs[1])), 2., places=5)
        self.assertEqual([self.number(f'total-{j}') for j in range(2)], ['3', '6'])

    def test_main_percent_denominator_and_narrow_segment(self):
        self.draw(EXAMPLES/'composition_paths.csv', 'percent', edition='main', unit='Channels')
        self.assertEqual(self.number('unit'), 'Channels (n = 240)')
        self.assertEqual(self.number('g0-s0-pct'), '56.3%')
        self.assertFalse(self.record['design']['external_percentages'])
        self.assertNotIn('item0_item1_total-0', self.elements)
        for i in range(3):
            swatch = self.elements[f'item0_item0_key-{i}'].find('{*}path')
            fill = self.elements[f'item0_item0_g0-s{i}'].find('{*}path')
            self.assertEqual(swatch.get('style'), fill.get('style'))
            self.assertIn(self.record['inks'][i].lower(), fill.get('style').lower())
            self.assertNotIn(f'item0_item0_g0-s{i}-edge', self.elements)
        self.draw(self.table('group,One,Two\nA,1,2999\nB,0,8'), 'percent', edition='main')
        self.assertEqual([self.number(f'total-{j}') for j in range(2)], ['3000', '8'])
        self.assertTrue(self.record['design']['external_percentages'])
        self.assertEqual(self.number('g0-s0-pct'), '<0.1%')
        self.assertEqual(self.number('g0-s1-pct'), '>99.9%')
        self.assertEqual(self.number('g1-s0-pct'), '0%')
        self.assertNotIn('item0_item0_g1-s0', self.elements)
        xs, _ = self.coords('g0-s0')
        self.assertAlmostEqual(max(xs)-min(xs), self.record['design']['full_width_mm']/3000, places=5)

    def test_absent_state_has_no_denominator(self):
        self.draw(self.table('id,A,B,C\nx,K,L,L\ny,L,L,K\nz,K,L,L'), 'flow', edition=None)
        self.assertTrue(self.record['legacy_flow'])
        self.assertEqual(self.number('cell-1-0-1-undefined'), '–')
        self.assertNotIn('item0_item0_node-1-0', self.elements)

    def test_explicit_detail_shows_row_rates_separate_from_count_strips(self):
        self.draw(EXAMPLES/'composition_paths.csv', 'flow', edition='detail')
        self.assertFalse(self.record['legacy_flow'])
        self.assertEqual(self.number('metric'), 'Bar length (n)')
        self.assertEqual(self.number('from'), 'From ↓ To →')
        self.assertEqual(self.number('rate-0'), 'Row %')
        self.assertEqual(self.number('cell-1-0-0-pct'), '63.8%')
        self.assertEqual(self.number('cell-2-0-0-pct'), '100%')
        for j in (1, 2):
            self.assertEqual(self.number(f'cell-{j}-0-0-n'), '44')
            xs, _ = self.coords(f'cell-{j}-0-0')
            self.assertAlmostEqual(max(xs)-min(xs), 44*self.record['design']['matrix_mm_per_count'],
                                   places=5)
        self.draw(self.table('id,A,B,C\nx,K,L,L\ny,L,L,K\nz,K,L,L'), 'flow', edition='detail')
        self.assertEqual(self.number('cell-1-0-1-pct'), '–')
        self.assertEqual(self.number('cell-1-1-0-pct'), '33.3%')

    def test_main_matrix_strips_follow_counts_across_pairs(self):
        self.draw(EXAMPLES/'composition_paths.csv', 'flow', edition='main')
        self.assertEqual(self.number('metric'), 'Count (n)')
        self.assertEqual(self.record['design']['matrix_measure'], 'count')
        self.assertNotIn('item0_item0_cell-1-0-2', self.elements)
        self.assertEqual(self.number('cell-1-0-2-n'), '0')
        self.assertFalse(any(k.endswith('-bg') for k in self.elements if k))
        scale = self.record['design']['matrix_mm_per_count']
        for cell, count in [('0-0-0', 63), ('1-0-0', 44), ('2-0-0', 44), ('2-2-1', 69)]:
            self.assertEqual(self.number(f'cell-{cell}-n'), str(count))
            xs, _ = self.coords('cell-'+cell)
            self.assertAlmostEqual(max(xs)-min(xs), count*scale, places=5)
            _, ys = self.coords('flow-'+cell)
            self.assertAlmostEqual(ys[-1]-ys[0], 66*count/240, places=5)
        self.assertFalse(self.record['tints'])
        for i,ink in enumerate(self.record['inks']):
            ribbon = self.elements[f'item0_item0_flow-0-{i}-{i}'].find('{*}path')
            self.assertIn(ink.lower(), ribbon.get('style').lower())

    def test_main_absent_origin_is_zero_not_a_conditional_rate(self):
        self.draw(self.table('id,A,B,C\nx,K,L,L\ny,L,L,K\nz,K,L,L'), 'flow', edition='main')
        self.assertEqual(self.number('count-1-0'), '0')
        for k in range(2):
            self.assertEqual(self.number(f'cell-1-0-{k}-n'), '0')
            self.assertNotIn(f'item0_item0_cell-1-0-{k}', self.elements)

    def test_main_equal_group_totals_remain_separate(self):
        self.draw(self.table('group,P,Q\nA,1,2\nB,2,1'), 'percent', edition='main')
        self.assertFalse(self.record['design']['shared_denominator'])
        self.assertEqual([self.number(f'total-{j}') for j in range(2)], ['3', '3'])

    def test_main_strict_colors(self):
        for mode in C.MODES:
            with self.subTest(mode=mode):
                self.draw(EXAMPLES/'composition_paths.csv', mode, edition='main', strict_colors=True)
                self.assertTrue(self.record['strict_colors'])
                self.assertEqual(self.record['tints'], {})
                svg = Path('figures/Sample.svg').read_text('utf8')
                used = {s.upper() for s in re.findall(r'(?:fill|stroke):\s*(#[\dA-Fa-f]{6})', svg)}
                self.assertTrue(used <= set(self.record['inks']) | {'#000000', '#FFFFFF'})
                self.assertTrue(set(self.record['inks']) <= used)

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
