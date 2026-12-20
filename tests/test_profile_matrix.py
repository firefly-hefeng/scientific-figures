"""Numerical, cross-view and vector checks for signed profiles."""
from decimal import Decimal as D
import json
import math
import os
from pathlib import Path
from statistics import mean, median
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import profile_matrix as pm
from style_guard import check

DEMO = ROOT/'references/inputs/profile.csv'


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
        inks = pm.signed_scale(None)[1]
        self.assertEqual([pm.level(D(x), matrix.step) for x in
                          ('-.6','-.4','-.2','0','.2','.4','.6')],
                         [*inks[:3],pm.WHITE,*inks[3:]])
        basic = self.read('id,A,B\nX,0,0\nY,0,0\nZ,0,0\n')
        self.assertEqual(basic.step, 1)
        with self.assertRaisesRegex(ValueError, 'coincide'):
            pm.render(self.csv, 'Tied', 'cluster')

    def test_demo_tree_uses_only_complete_rows_and_preserves_partial_rows(self):
        matrix = pm.read_matrix(DEMO, 'Pearson r')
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

    def test_invalid_edition_or_focus_writes_nothing(self):
        for view, opts in [('atlas', dict(edition='unknown')), ('atlas', dict(focus='A99')),
                           ('cluster', dict(focus='A09')), ('bars', dict(focus='A09')),
                           ('bars', dict(annotations='none')), ('heat', dict(annotations='bad')),
                           ('heat', dict(focus='A09'))]:
            with self.subTest(view=view, opts=opts), self.assertRaises(ValueError):
                pm.render(DEMO, 'Invalid', view, **opts)
        self.assertFalse(Path('lab-notebook').exists())
        self.assertFalse(Path('figures').exists())

    def test_signed_endpoints_and_strict_bars(self):
        endpoints = '#3E608D,#8D2F25'
        for view in ('heat', 'cluster', 'atlas'):
            with self.subTest(view=view), self.assertRaisesRegex(ValueError, 'six'):
                pm.render(DEMO, 'Bad', view, palette=endpoints, strict_colors=True)
            with self.subTest(view=view), self.assertRaisesRegex(ValueError, 'allow-tints'):
                pm.render(DEMO, 'Bad', view, palette=endpoints)
        with self.assertRaisesRegex(ValueError, 'six'):
            pm.render(DEMO, 'Bad', palette=endpoints+',#BFDFD2')
        self.assertFalse(Path('lab-notebook').exists())
        self.assertFalse(Path('figures').exists())
        report = pm.render(DEMO, 'Bars', 'bars', palette=endpoints, strict_colors=True, edition='main')
        self.assertTrue(report['ok'])
        record = json.loads(Path('lab-notebook/Bars-matrix.json').read_text('utf8'))
        self.assertTrue(record['strict_colors'])
        self.assertEqual(record['tints'], {})
        self.assertEqual(record['inks'], ['#3E608D', '#8D2F25'])
        rules = json.loads(Path('lab-notebook/rules/Bars.json').read_text('utf8'))
        for j, color in enumerate(record['inks']):
            self.assertEqual(rules['appearance'][f'item0_item0_bar-r8-c{j}']['fill'], color)

    def test_cross_card_signed_maps_resolve_by_role(self):
        inks = ['#3E4F94','#68BED9','#E3EDE0','#FFE9BE','#E6B745','#8D2F25']
        key = Path('inks.json')
        mapping = dict(zip(['3','2','1','-1','-2','-3'], reversed(inks)))
        key.write_text(json.dumps(dict(colors=mapping)), 'utf8')
        rules = self.render_demo('heat', color_map=key, strict_colors=True)
        self.assertEqual(rules['inks'], inks)
        self.assertEqual(rules['color_key']['sha256'], pm.S.sha(key))
        rules = self.render_demo('bars', color_map=key, strict_colors=True)
        self.assertEqual(rules['inks'], [inks[0], inks[-1]])
        key.write_text(json.dumps(dict(colors={'positive':inks[-1], 'negative':inks[0]})), 'utf8')
        rules = self.render_demo('heat', color_map=key, allow_tints=True)
        self.assertEqual(rules['inks'][::5], [inks[0], inks[-1]])

    def test_signed_tints_text_and_provenance(self):
        inks = ['#3E608D', '#8BA0BB', '#CFD7E3', '#E3CBC9', '#BB827C', '#8D2F25']
        sample = self.read()
        self.assertEqual([pm.level(D(x), sample.step, inks) for x in
                          ('-.6','-.4','-.2','0','.2','.4','.6')],
                         [*inks[:3],pm.WHITE,*inks[3:]])
        for view in ('heat', 'cluster'):
            with self.subTest(view=view):
                rules = self.render_demo(view, 'detail', palette='#3E608D,#8D2F25', allow_tints=True)
                audit = json.loads(Path(f'lab-notebook/{view}-detail-matrix.json').read_text('utf8'))
                self.assertEqual(audit['palette'], '#3E608D,#8D2F25')
                self.assertEqual(audit['inks'], inks)
                self.assertEqual(audit['tints'], rules['tints'])
                paints = rules['appearance']
                self.assertEqual([paints[f'item0_item0_bin{i}']['fill'] for i in range(6)], inks)
                for key in ('r1-c1', 'r0-c2'):
                    self.assertEqual(paints['item0_item1_value-'+key]['fill'], pm.WHITE)
                self.assertEqual(paints['item0_item0_tile-r8-c4']['fill'], pm.WHITE)
                self.assertIn('item0_item0_missing-r9-c1-1', rules['bindings'])
                if view == 'cluster':
                    self.assertEqual(paints['item1_item0_span1--3']['fill'], inks[0])
                    self.assertEqual(paints['item1_item0_span0-2']['fill'], inks[-1])
                paints['item0_item1_value-r1-c1']['fill'] = pm.BLACK
                self.assertFalse(check(Path(f'figures/{view}-detail.svg'), rules)['ok'])

    def test_signed_atlas_cross_panel_color_and_geometry(self):
        rules = self.render_demo('atlas', focus='A09', palette='#3E608D,#8D2F25', allow_tints=True)
        original = self.render_demo('atlas', focus='A09')
        self.assertEqual(original['inks'], pm.signed_scale(None)[1])
        def geometry(spec):
            return {key: {k: v for k, v in mark.items() if k != 'fill'}
                    for key, mark in spec['bindings'].items()}
        self.assertEqual(geometry(rules), geometry(original))
        paints = rules['appearance']
        self.assertEqual(paints['item0_item0_minus-r1-c1']['stroke'], pm.WHITE)
        self.assertNotEqual(paints['item0_item0_minus-r1-c0']['stroke'], pm.WHITE)
        self.assertEqual(rules['bindings']['item1_item0_end1-0']['fill'], '#3E608D')
        matrix = pm.read_matrix(DEMO)
        for r, row in enumerate(matrix.values):
            for c, value in enumerate(row):
                if value is not None:
                    key = f'item2_item0_obs-r{r}-c{c}'
                    mark = paints[key] if r == 8 else rules['bindings'][key]
                    self.assertEqual(mark['fill'], paints[f'item0_item0_tile-r{r}-c{c}']['fill'])

    def render_demo(self, view, edition='main', **opts):
        name = view + '-' + edition
        report = pm.render(DEMO, name, view, 'Pearson r', edition=edition, **opts)
        rules = json.loads(Path(f'lab-notebook/rules/{name}.json').read_text('utf8'))
        self.assertEqual(rules['edition'], edition)
        self.assertEqual(report['bindings_verified'], len(rules['bindings']))
        self.assertEqual(report['appearance_verified'], len(rules['appearance']))
        if opts.get('strict_colors'):
            self.assertTrue(rules['strict_colors'])
            self.assertFalse(rules.get('tints'))
            self.assertEqual(set(report['inks']), {*rules['inks'], pm.BLACK, pm.WHITE})
        return rules

    def test_heat_readings_without_ranking_or_sidebars(self):
        matrix = pm.read_matrix(DEMO)
        rules = self.render_demo('heat', annotations='none', palette='#3E608D,#8D2F25', allow_tints=True)
        marks = rules['bindings']
        for key in ('item0_item1_summary', 'item0_item1_read-0', 'item0_item0_lowest',
                    'item0_item1_min', 'item0_item0_minus-key'):
            self.assertNotIn(key, marks)
        for r, row in enumerate(matrix.values):
            for c, value in enumerate(row):
                cell = f'r{r}-c{c}'
                self.assertEqual(rules['appearance']['item0_item0_tile-'+cell]['stroke'], 'none')
                if value is None:
                    self.assertIn('item0_item0_missing-'+cell+'-1', marks)
                    self.assertNotIn('item0_item1_value-'+cell, marks)
                else:
                    self.assertEqual(marks['item0_item1_value-'+cell]['text'], matrix.fmt(value))
        record = json.loads(Path('lab-notebook/heat-main-matrix.json').read_text('utf8'))
        self.assertEqual(record['annotations'], 'none')
        self.assertEqual(record['width_mm'], 89)
        self.assertEqual(record['rows'], list(range(17)))
        self.assertEqual(record['cols'], list(range(5)))

    def test_four_column_readings_keep_zero_without_a_missing_key(self):
        self.read('Sample,A,B,C,D\nR,0,9,-15,3\nS,50,64,42,2\nT,60,73,43,65\n')
        pm.render(self.csv, 'Four', step='45', annotations='none', edition='detail')
        rules = json.loads(Path('lab-notebook/rules/Four.json').read_text('utf8'))
        marks = rules['bindings']
        self.assertEqual(marks['item0_item1_value-r0-c0']['text'], '0')
        self.assertEqual(marks['item0_item1_value-r0-c2']['text'], '−15')
        self.assertNotIn('item0_item1_missing-text', marks)
        self.assertEqual(len([k for k in marks if k.startswith('item0_item1_value-')]), 12)
        layout = json.loads(Path('lab-notebook/Four-layout.json').read_text('utf8'))
        self.assertAlmostEqual(layout['size_mm'][0], 89, delta=.01)

    def test_main_heat_sign_zero_and_tied_minima(self):
        rules = self.render_demo('heat', strict_colors=True)
        marks, paints = rules['bindings'], rules['appearance']
        self.assertIn('item0_item0_minus-key', marks)
        self.assertEqual(marks['item0_item1_minus-key-text']['text'], 'Negative')
        self.assertIn('item0_item0_minus-r8-c2', marks)
        self.assertNotIn('item0_item1_value-r8-c2', marks)
        self.assertEqual(marks['item0_item1_value-r8-c4']['text'], '0')
        self.assertEqual(marks['item0_item1_read-8']['text'], '2 / 5')
        self.assertEqual(marks['item0_item1_read-16']['text'], '2 / 4')
        self.assertIn('item0_item0_missing-r16-c3-1', marks)
        self.assertNotIn('item0_item1_value-r16-c3', marks)
        for col in (1, 4):
            key = f'r16-c{col}'
            self.assertEqual(marks['item0_item1_value-'+key]['text'], '−0.11')
            self.assertNotIn('item0_item0_minus-'+key, marks)
            self.assertEqual(paints['item0_item0_tile-'+key]['stroke-width'],
                             paints['item0_item0_lowest']['stroke-width'])

    def test_main_bars_and_cluster(self):
        bars = self.render_demo('bars')['bindings']
        tiny = {k: v['text'] for k, v in bars.items() if k.startswith('item0_item1_value-r')}
        self.assertEqual(tiny, {'item0_item1_value-r12-c0': '+0.02', 'item0_item1_value-r15-c4': '+0.02'})
        self.assertEqual(bars['item0_item1_echo8']['text'], bars['item0_item1_row8']['text'])
        self.assertIn('item0_item0_zero-r8-c4', bars)
        self.assertIn('item0_item0_missing-r9-c1-1', bars)
        for col, value in [(0, -.55), (1, .26)]:
            bar = bars[f'item0_item0_bar-r8-c{col}']['points']
            left, right = bars[f'item0_item0_axis{col}']['points']
            self.assertAlmostEqual((bar[1][0]-bar[0][0])/(right[0]-left[0]), value/1.8)
        cluster = self.render_demo('cluster')['bindings']
        self.assertNotIn('item0_item0_selected', cluster)
        self.assertIn('item1_item0_minus-key', cluster)
        self.assertEqual(cluster['item1_item1_pos9']['text'], '3 / 4')
        self.assertEqual(cluster['item1_item1_pos16']['text'], '2 / 4')

    def assert_diamond(self, mark):
        points = mark['points']
        self.assertEqual(len(points), 4)
        x, y = map(mean, zip(*points))
        self.assertEqual(sum(math.isclose(u, x) for u, v in points), 2)
        self.assertEqual(sum(math.isclose(v, y) for u, v in points), 2)
        self.assertEqual(len(set(map(tuple, points))), 4)
        return x, y

    def test_atlas_partial_focus_and_half_step_median(self):
        self.read()
        pm.render(self.csv, 'Partial', 'atlas', focus='S')
        marks = json.loads(Path('lab-notebook/rules/Partial.json').read_text('utf8'))['bindings']
        self.assertNotIn('item2_item0_obs-r1-c1', marks)
        for c in (0, 2):
            self.assert_diamond(marks[f'item2_item0_obs-r1-c{c}'])
        self.assertEqual(marks['item2_item1_count1']['text'], '3')
        self.assertEqual(marks['item2_item1_median2']['text'], '−0.05')

    def test_atlas_observations_focus_and_columns(self):
        matrix = pm.read_matrix(DEMO, 'Pearson r')
        expected = {f'item2_item0_obs-r{r}-c{c}': (r, c, value)
                    for r, row in enumerate(matrix.values) for c, value in enumerate(row)
                    if value is not None}
        self.assertEqual(len(expected), 83)
        for edition in ('main', 'detail'):
            with self.subTest(edition=edition):
                rules = self.render_demo('atlas', edition, focus='A09', strict_colors=edition == 'main')
                marks = rules['bindings']
                record = json.loads(Path(f'lab-notebook/atlas-{edition}-matrix.json').read_text('utf8'))
                self.assertEqual(record['focus'], 'A09')
                self.assertEqual(marks['item0_item1_row8']['text'], 'A09')
                self.assertEqual(marks['item2_item1_focus-name']['text'], 'A09')
                self.assert_diamond(marks['item2_item0_focus'])
                _, row_y = self.assert_diamond(marks['item0_item0_selected'])
                self.assertAlmostEqual(row_y, mean(y for x, y in marks['item0_item0_tile-r8-c4']['points']))
                if edition == 'main':
                    self.assertEqual(marks['item1_item1_pos8']['text'], '2 / 5')
                    left, right = marks['item1_item0_baseline']['points']
                    for (x, y), val in zip(marks['item1_item0_span8']['points'], (-.55, .26), strict=True):
                        self.assertAlmostEqual(y, row_y)
                        self.assertAlmostEqual((x-left[0])/(right[0]-left[0]), (val+.9)/1.8)
                else:
                    self.assertEqual(marks['item1_item1_min8']['text'], '−0.55')
                    self.assertEqual(marks['item1_item1_max8']['text'], '0.26')
                self.assertEqual({k for k in marks if k.startswith('item2_item0_obs-')}, set(expected))
                # Invert the actual axis so horizontal dodging can never mask a shifted reading.
                bottom = marks['item2_item0_tick-3']['points'][0][1]
                top = marks['item2_item0_tick3']['points'][0][1]
                for key, (r, c, value) in expected.items():
                    mark = marks[key]
                    if r == 8:
                        x, y = self.assert_diamond(mark)
                    else:
                        [(x, y)] = mark['uses']
                    self.assertAlmostEqual((y-bottom)/(top-bottom), (float(value)+.9)/1.8, msg=key)
                    tile = marks[f'item0_item0_tile-r{r}-c{c}']['points']
                    self.assertLess(min(u for u, v in tile), x)
                    self.assertGreater(max(u for u, v in tile), x)
                summaries = []
                self.assertEqual(sorted(record['cols']), list(range(5)))
                for c in record['cols']:
                    site = matrix.sites[c]
                    values = [row[c] for row in matrix.values if row[c] is not None]
                    summaries.append((site, len(values), median(values)))
                    self.assertEqual(marks[f'item2_item1_col{c}']['text'], site)
                    self.assertEqual(marks[f'item2_item1_site{c}']['text'], site)
                    self.assertAlmostEqual(marks[f'item2_item1_col{c}']['at'][0],
                                           marks[f'item0_item1_site{c}']['at'][0])
                    self.assertEqual(marks[f'item2_item1_count{c}']['text'], str(len(values)))
                    self.assertEqual(marks[f'item2_item1_median{c}']['text'], matrix.fmt(median(values)))
                self.assertEqual([(s['site'], s['observed'], D(s['median'])) for s in record['columns']],
                                 summaries)

    def test_output_positions_sign_and_annotation_checks(self):
        self.read()
        for view in ('heat','bars','cluster'):
            report = pm.render(self.csv, view, view, edition='detail')
            svg = Path(f'figures/{view}.svg')
            rules = json.loads(Path(f'lab-notebook/rules/{view}.json').read_text('utf8'))
            self.assertEqual(rules['edition'], 'detail')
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
                left, right = marks['item0_item0_axis2']['points']
                self.assertAlmostEqual((bar[1][0]-bar[0][0])/(right[0]-left[0]), -.5/1.2)
                self.assertIn('item0_item0_zero-r0-c0', marks)
                bar[1][0] += 1
            else:
                total = sum(m['points'][1][0]-m['points'][0][0] for k,m in marks.items()
                            if k.startswith('item1_item0_span0-'))
                left, right = marks['item1_item0_baseline']['points']
                self.assertAlmostEqual(total/(right[0]-left[0]), .7/1.2)
                self.assertIn('item1_item0_flat1', marks)
                marks['item1_item1_min0']['at'][0] += 1
            self.assertFalse(check(svg, rules)['ok'])


if __name__ == '__main__':
    unittest.main()
