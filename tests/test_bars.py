"""Check zero baseline, grouped positions, preserved observations and interval semantics."""
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
INPUTS = SCRIPTS.parent / 'references' / 'inputs'
sys.path.insert(0, str(SCRIPTS))
import bars
import style_guard
from palettes import group_colors, propose


class BarTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)

    def sample(self, data):
        p = Path('input.csv')
        p.write_text(data + '\n', encoding='utf-8-sig')
        return p

    def audit(self, name):
        book = Path('lab-notebook')
        result = json.loads((book / (name + '-bars.json')).read_text('utf8'))
        report = json.loads((book / (name + '-style.json')).read_text('utf8'))
        layout = json.loads((book / (name + '-layout.json')).read_text('utf8'))
        for key in ('bindings', 'appearance'):
            self.assertEqual(report[key + '_verified'], report[key + '_requested'])
            self.assertGreater(report[key + '_verified'], 0)
        self.assertTrue(layout['ok'] and not layout['review'])
        self.assertEqual(report['svg_sha256'], result['figures']['svg'])
        self.assertEqual(layout['pdf_sha256'], result['figures']['pdf'])
        self.assertTrue(Path(f'layers/{name}-panel-annotations.svg').is_file())
        return result

    def test_cli_signed_zero_and_guard_mutation(self):
        path = INPUTS / 'bars_signed.csv'
        subprocess.run([sys.executable, '-B', str(SCRIPTS / 'bars.py'), str(path),
                        '--horizontal', '--unit', 'Change (pp)'], check=True)
        info = self.audit('bars')
        self.assertEqual(info['edition'], 'main')
        self.assertEqual(info['ticks'][0], -info['ticks'][-1])
        rules = json.loads(Path('lab-notebook/rules/bars.json').read_text('utf8'))
        prefix = 'item0_item0_'
        marks = rules['bindings']
        base = marks[prefix + 'zero']['points'][0][0]
        for row in info['rows']:
            key = prefix + row['key']
            if not row['value']:
                self.assertNotIn(key, marks)
                self.assertEqual(marks['item0_item1_' + row['key'] + '-number']['text'], '0')
                continue
            pts = marks[key]['points']
            self.assertAlmostEqual(pts[0][0], base)
            self.assertGreater((pts[2][0] - base) * row['value'], 0)
        marks[prefix + 'bar-0-0']['points'][1][0] += 1
        self.assertFalse(style_guard.check('figures/bars.svg', rules)['ok'])

    def test_grouped_blocks_and_order(self):
        data, series, blocks = bars.read_bars(INPUTS / 'bars_grouped.csv')
        self.assertEqual(list(blocks.values()), [3, 3, 3])
        self.assertEqual(len(series), 3)
        bars.S.defaults()
        bars.plan(data, series, blocks, 'Yield (%)', 'Estuary', 180, False, None, None)
        self.assertEqual(len({r['fill'] for r in data}), 3)
        gaps = [b['center_mm'] - a['center_mm'] for a,b in zip(data, data[1:])]
        self.assertGreater(gaps[8], gaps[2])
        self.assertGreater(gaps[2], gaps[0])

    def test_raw_sd_geometry_and_se(self):
        path = INPUTS / 'bars_replicates.csv'
        bars.render(path, 'Points', 'Activity (U/ml)', error='sd', edition='detail')
        rows = self.audit('Points')['rows']
        self.assertNotIn('estimate', rows[0])
        self.assertEqual(len(rows), 12)
        with path.open(encoding='utf-8-sig') as source:
            original = {r['replicate']: float(r['value']) for r in csv.DictReader(source)}
        self.assertEqual(len(original), 60)
        se, _, _ = bars.read_bars(path, 'sem')
        rules = json.loads(Path('lab-notebook/rules/Points.json').read_text('utf8'))
        for row, other in zip(rows, se):
            pts = row['points']
            vals = [original[p['id']] for p in pts]
            mean = sum(vals) / len(vals)
            sd = math.sqrt(sum((x-mean)**2 for x in vals)/(len(vals)-1))
            self.assertEqual(mean, row['value'])
            self.assertAlmostEqual(row['upper'], mean+sd)
            self.assertAlmostEqual(row['lower'], mean-sd)
            self.assertAlmostEqual(other['upper'], mean+sd/math.sqrt(len(vals)))
            for p, value in zip(pts, vals):
                self.assertAlmostEqual(p['y_mm'], row['zero_mm'] + value*(row['end_mm']-row['zero_mm'])/mean)
                self.assertLess(abs(p['x_mm'] - row['center_mm']), row['width_mm']/2)
                for tag in ('lo', 'hi'):
                    cap = rules['bindings'][f"item0_item0_{row['key']}-{tag}"]['points']
                    (a,b),(c,_) = [[v*25.4/72 for v in q] for q in cap]
                    dx = max(0., a-p['x_mm'], p['x_mm']-c)
                    # Retain at least 0.65 mm clear of each painted cap in the demonstration.
                    distance = math.hypot(dx, p['y_mm']-b)
                    self.assertGreater(distance - .72 - (.56+.60)*25.4/144, .65)

    def test_estimates_cli_with_unbalanced_samples(self):
        path = INPUTS / 'uptake.csv'
        subprocess.run([sys.executable, '-B', str(SCRIPTS / 'bars.py'), str(path), '--error', 'sd',
                        '--width', '180', '--palette', 'Estuary', '--unit', 'Uptake (mg/g)',
                        '--estimate-digits', '1', '--name', 'C14', '--edition', 'detail'], check=True)
        info = self.audit('C14')
        self.assertEqual(info['edition'], 'detail')
        self.assertEqual(info['estimate_digits'], 1)
        self.assertEqual(info['size_mm'], [180, 83.5])
        self.assertEqual(info['series'], ['Standard', 'Modified'])
        self.assertEqual([r['n'] for r in info['rows']], [5, 4]*4)
        rules = json.loads(Path('lab-notebook/rules/C14.json').read_text('utf8'))
        marks = rules['bindings']
        self.assertEqual(marks['item0_item1_sample-label']['text'], 'Sample')
        self.assertEqual(sum('-rep-' in key for key in marks), 36)
        self.assertEqual(rules['appearance']['item0_item0_sample-key'],
                         rules['appearance']['item0_item0_bar-0-0-rep-0'])
        with path.open(encoding='utf-8-sig') as source:
            raw = list(csv.DictReader(source))
        for row in info['rows']:
            vals = [float(p['value']) for p in raw
                    if (p['category'], p['series']) == (row['category'], row['series'])]
            mean = sum(vals) / len(vals)
            sd = math.sqrt(sum((x-mean)**2 for x in vals)/(len(vals)-1))
            self.assertAlmostEqual(row['error_radius'], sd)
            tag = 'item0_item1_' + row['key']
            self.assertEqual(marks[tag+'-estimate']['text'], f'{mean:.1f} ± {sd:.1f}')
            self.assertEqual(marks[tag+'-n']['text'], f'n={len(vals)}')
            self.assertLess(row['estimate_y_mm'], min(p['y_mm'] for p in row['points']) - 2)
        marks['item0_item1_bar-0-0-estimate']['text'] = '44.0 ± 3.3'
        self.assertFalse(style_guard.check('figures/C14.svg', rules)['ok'])

    def test_estimate_signed_sem_zero_and_repeat_ties(self):
        path = self.sample('category,value,replicate\nZero,0,a\nZero,0,b\nZero,0,c\n'
                           'Loss,-6,d\nLoss,-2,e\nGain,6,f\nGain,2,g')
        bars.render(path, 'Signed', 'Change', error='sem', width=89, estimate_digits=0)
        rows = self.audit('Signed')['rows']
        self.assertEqual([r['estimate'] for r in rows], ['0 ± 0', '−4 ± 2', '4 ± 2'])
        self.assertEqual(rows[0]['zero_mm'], rows[0]['end_mm'])
        self.assertGreater(rows[1]['estimate_y_mm'], max(p['y_mm'] for p in rows[1]['points']) + 3.)
        self.assertLess(rows[2]['estimate_y_mm'], min(p['y_mm'] for p in rows[2]['points']) - 2.)
        marks = json.loads(Path('lab-notebook/rules/Signed.json').read_text('utf8'))['bindings']
        self.assertNotIn('item0_item0_bar-0-0', marks)
        self.assertIn('Mean ± SEM', marks['item0_item1_unit']['text'])
        self.assertEqual(len({p['x_mm'] for p in rows[0]['points']}), 3)

    def test_estimate_uses_farther_cap_and_requested_precision(self):
        path = self.sample('category,value,replicate\nA,1,a\nA,3,b\nB,-1,c\nB,-3,d')
        bars.render(path, 'Both', 'Change', error='sd', width=89, estimate_digits=4)
        pos, neg = self.audit('Both')['rows']
        self.assertEqual(pos['estimate'], '2.0000 ± 1.4142')
        self.assertEqual(neg['estimate'], '−2.0000 ± 1.4142')
        self.assertEqual(pos['estimate_limit'], pos['upper'])
        self.assertEqual(neg['estimate_limit'], neg['lower'])

    def test_invalid_or_crowded_estimates(self):
        raw = INPUTS / 'uptake.csv'
        for args in [dict(estimate_digits=x) for x in (-1, 5, 1.5, True)] + [
                dict(estimate_digits=1, horizontal=True), dict(estimate_digits=1, interval='SD'),
                dict(estimate_digits=4, width=89)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                bars.render(raw, 'Bad', 'Units', error='sd', **args)
        with self.assertRaises(ValueError):
            bars.render(raw, 'Bad', 'Units', error='none', estimate_digits=1)
        with self.assertRaises(ValueError):
            bars.render(INPUTS/'bars.csv', 'Bad', 'Units', estimate_digits=1)
        small = self.sample('category,value,replicate\nA,1.001,a\nA,1.002,b')
        with self.assertRaisesRegex(ValueError, 'zero'):
            bars.render(small, 'Bad', 'Units', error='sd', estimate_digits=1)
        ties = self.sample('category,value,replicate\n'+'\n'.join(f'A,5,R{i}' for i in range(9)))
        with self.assertRaisesRegex(ValueError, 'overlap'):
            bars.render(ties, 'Bad', 'Units', error='sd', estimate_digits=1)
        self.assertFalse(Path('figures').exists())

    def test_intervals_and_explicit_zero(self):
        path = self.sample('category,value,lower,upper\nA,0,-1,.3\nB,4,2,9')
        with self.assertRaises(ValueError):
            bars.render(path, 'Range', 'Dose')
        bars.render(path, 'Range', 'Dose', interval='95% CI')
        info = self.audit('Range')
        self.assertLessEqual(info['ticks'][0], -1)
        self.assertGreaterEqual(info['ticks'][-1], 9)
        self.assertEqual(info['rows'][0]['value'], 0)
        zero = self.sample('category,value\nA,0\nB,0')
        data, _, _ = bars.read_bars(zero)
        self.assertGreater(bars.scale(data)[-1], 0)

    def test_main_sorption_originals_geometry_and_variable_n(self):
        path = INPUTS/'sorption.csv'
        subprocess.run([sys.executable, '-B', str(SCRIPTS/'bars.py'), str(path), '--error', 'sd',
                        '--edition', 'main', '--width', '180', '--name', 'Sorb',
                        '--palette', '#257D8B,#ED8D5A', '--unit', 'Sorption (mg/g)'], check=True)
        info = self.audit('Sorb')
        rules = json.loads(Path('lab-notebook/rules/Sorb.json').read_text('utf8'))
        self.assertEqual(info['tints'], {})
        self.assertEqual([r['fill'] for r in info['rows']], ['#257D8B','#ED8D5A'] * 4)
        self.assertEqual([r['n'] for r in info['rows']], [5, 4, 6, 5, 4, 6, 5, 5])
        self.assertEqual(len({r['point_radius_mm'] for r in info['rows']}), 1)
        for r in info['rows']:
            tag = 'item0_item0_'+r['key']
            self.assertEqual(rules['appearance'][tag]['stroke'], 'none')
            self.assertEqual(rules['appearance'][tag+'-rep-0']['fill'], r['point_fill'])
            self.assertEqual(rules['bindings']['item0_item1_'+r['key']+'-n']['text'], f"n={r['n']}")
            self.assertLess(r['width_mm'], 13)
            self.assertEqual(r['fill'], r['point_fill'])
            for i, p in enumerate(r['points']):
                self.assertAlmostEqual(p['y_mm'], r['zero_mm']+(r['end_mm']-r['zero_mm'])*p['value']/r['value'])
                for q in r['points'][:i]:
                    d = math.hypot(p['x_mm']-q['x_mm'], p['y_mm']-q['y_mm'])
                    self.assertGreaterEqual(d-2*r['point_radius_mm'], .599)
        rules['tints'] = {'#A8CBD1': ['#257D8B', 25]}
        with self.assertRaisesRegex(ValueError, 'tint'):
            style_guard.check('figures/Sorb.svg', rules)

    def test_main_strict_colors_and_fixed_series_sizes(self):
        bars.render(INPUTS/'uptake.csv', 'Strict', 'Uptake (mg/g)', error='sd', palette='#257D8B,#ED8D5A',
                    width=180, edition='main', strict_colors=True)
        info = self.audit('Strict')
        rules = json.loads(Path('lab-notebook/rules/Strict.json').read_text('utf8'))
        self.assertTrue(rules['strict_colors'])
        self.assertFalse(info['tints'])
        self.assertEqual({r['fill'] for r in info['rows']}, {'#257D8B', '#ED8D5A'})
        self.assertIn('Standard (n = 5)', rules['labels'])
        self.assertIn('Modified (n = 4)', rules['labels'])
        self.assertFalse(any(k.endswith('-n') for k in rules['bindings']))
        self.assertTrue(all(r['point_fill'] == r['fill'] for r in info['rows']))

    def test_strict_dark_bars_keep_points_and_whiskers_visible(self):
        bars.render(INPUTS/'sorption.csv', 'Dark', 'Sorption (mg/g)', error='sd',
                    width=180, palette='#4E1945,#3E4F94', edition='main', strict_colors=True)
        rules = json.loads(Path('lab-notebook/rules/Dark.json').read_text('utf8'))
        paint = rules['appearance']
        for row in self.audit('Dark')['rows']:
            tag = 'item0_item0_'+row['key']
            self.assertEqual(paint[tag+'-range-inside']['stroke'], '#FFFFFF')
            self.assertEqual(paint[tag+'-lo']['stroke'], '#FFFFFF')
            self.assertEqual(paint[tag+'-hi']['stroke'], '#000000')
            self.assertEqual(paint['item0_item0_sample-key-'+tag[-1]]['stroke'], '#FFFFFF')
            for j, point in enumerate(row['points']):
                dot = paint[tag+f'-rep-{j}']
                self.assertEqual(dot['fill'], row['fill'])
                self.assertEqual(dot['stroke'], '#FFFFFF' if point['value'] <= row['value'] else '#000000')

    def test_main_blocks_and_detail_share_data(self):
        bars.S.defaults()
        versions = {}
        for edition in ('main', 'detail'):
            rows, series, blocks = bars.read_bars(INPUTS/'bars_grouped.csv')
            art, _, _, ticks, _ = bars.plan(rows, series, blocks, 'Yield (%)', 'Canopy', 180,
                                            False, None, None, edition=edition)
            versions[edition] = rows, ticks
            marks = art.rules['bindings']
            self.assertEqual(sum(k.endswith('-number') for k in marks), 27 if edition=='detail' else 0)
            if edition == 'main':
                for j in range(3):
                    a, b = marks[f'item0_item0_block-{j}']['points']
                    self.assertAlmostEqual(a[0], marks[f'item0_item0_bar-{j*3}-0']['points'][0][0])
                    self.assertAlmostEqual(b[0], marks[f'item0_item0_bar-{j*3+2}-2']['points'][1][0])
        main, ticks = versions['main']
        detail, other = versions['detail']
        self.assertEqual(ticks, other)
        self.assertEqual([r['value'] for r in main], [r['value'] for r in detail])
        # The three grouping levels must be distinguishable at the larger type size.
        width = main[0]['width_mm']
        gaps = [(main[j]['center_mm']-main[j-1]['center_mm'])/width-1 for j in (1,3,9)]
        for gap, target in zip(gaps, (.095, .50, 1.25)):
            self.assertAlmostEqual(gap, target, delta=.05)

    def test_main_autofit_keeps_observations_large_and_type_readable(self):
        bars.S.defaults()
        rows, series, blocks = bars.read_bars(INPUTS/'sorption.csv', 'sd')
        art, w, _, _, _ = bars.plan(rows, series, blocks, 'Sorption (mg/g)', 'Pollen',
                                    None, False, 'sd', None, edition='main')
        self.assertTrue(89 < w < 132)
        for row in rows:
            self.assertGreaterEqual(row['point_radius_mm'], .8)
            cap = art.rules['bindings']['item0_item0_'+row['key']+'-hi']['points']
            self.assertAlmostEqual((cap[1][0]-cap[0][0])/bars.S.mm, row['width_mm']/2)
        self.assertEqual(art.rules['appearance']['item0_item1_lab-0']['font-size'], 8.5)
        self.assertGreaterEqual(art.rules['appearance']['item0_item1_unit']['font-size'], 9)

    def test_dense_single_series_gives_points_space_without_moving_values(self):
        values = [31.5, 30.8, 35.2, 32.1, 32.1, 34.7, 28.7, 29.2, 32.9, 31.5]
        body = ['category,replicate,value']
        for i in range(4):
            body.extend(f'M{i},r{i}-{j},{v+i*2}' for j,v in enumerate(values))
        source = self.sample('\n'.join(body))
        bars.render(source,'Dense','Strength (MPa)',error='sd',palette='#EAB883',width=89)
        rows = self.audit('Dense')['rows']
        pitch = rows[1]['center_mm']-rows[0]['center_mm']
        self.assertAlmostEqual(rows[0]['width_mm']/pitch,.75)
        for r in rows:
            self.assertGreaterEqual(r['point_radius_mm'],.62)
            for j,p in enumerate(r['points']):
                self.assertAlmostEqual(p['y_mm'], r['zero_mm']+(r['end_mm']-r['zero_mm'])*p['value']/r['value'])
                for q in r['points'][:j]:
                    self.assertGreaterEqual(math.dist((p['x_mm'],p['y_mm']),(q['x_mm'],q['y_mm'])),
                                            2*r['point_radius_mm']+.599)

    def test_single_column_sparse_positions_and_group_separation(self):
        bars.S.defaults()

        def positions(body, width=89, horizontal=False, edition='main'):
            rows, series, blocks = bars.read_bars(self.sample(body))
            art, actual, _, _, _ = bars.plan(rows, series, blocks, 'Time (s)', 'Estuary',
                                             width, horizontal, None, None, edition=edition)
            self.assertEqual(actual, width)
            return rows, art.rules['bindings']['item0_item0_zero']['points']

        for body, n in [('category,value\nLow,2\nHigh,7', 2),
                        ('category,value\nLow,2\nMedium,5\nHigh,7', 3)]:
            rows, baseline = positions(body)
            width = rows[0]['width_mm']
            self.assertLessEqual(width, 16)
            edges = [x/bars.S.mm for x, y in baseline]
            left = rows[0]['center_mm'] - width/2 - edges[0]
            right = edges[1] - rows[-1]['center_mm'] - width/2
            self.assertAlmostEqual(left, right)
            self.assertTrue(0 < left < width)
            for a,b in zip(rows, rows[1:]):
                gap = b['center_mm'] - a['center_mm'] - width
                self.assertTrue(.5*width < gap < 1.3*width)
            self.assertEqual(positions(body, 180)[0][0]['width_mm'], 10)
            self.assertEqual(positions(body, horizontal=True)[0][0]['width_mm'], 3.35)
            self.assertEqual(positions(body, edition='detail')[0][0]['width_mm'], 13)

        grouped = 'category,series,value\nA,X,2\nA,Y,3\nB,X,6\nB,Y,8'
        rows, _ = positions(grouped)
        gaps = [b['center_mm']-a['center_mm']-a['width_mm'] for a,b in zip(rows, rows[1:])]
        self.assertAlmostEqual(gaps[0], gaps[2])
        self.assertTrue(0 < gaps[0] < gaps[1] < rows[0]['width_mm'])

    def test_main_long_labels_signed_zero_and_invalid_edition(self):
        path = self.sample('category,value\nExtended wash and drying time,3\nStorage,0\nDelay,-2')
        bars.render(path, 'Labels', 'Change (pp)', width=89, horizontal=True, edition='main')
        self.audit('Labels')
        marks = json.loads(Path('lab-notebook/rules/Labels.json').read_text('utf8'))['bindings']
        name = ' '.join(marks['item0_item1_cat-0'+s]['text'] for s in ('', '-continued'))
        self.assertEqual(name, 'Extended wash and drying time')
        self.assertEqual([marks[f'item0_item1_bar-{i}-0-number']['text'] for i in range(3)],
                         ['+3', '0', '−2'])
        self.assertNotIn('item0_item0_bar-1-0', marks)
        with self.assertRaises(ValueError):
            bars.render(path, 'Bad', 'Change', edition='other')

    def test_named_palette_and_filtered_groups(self):
        path = Path('key.json')
        labels = ['Batch C', 'Batch B', 'Batch A']
        key = propose('Canopy', labels)
        self.assertEqual(len(set(key['colors'].values())), 3)
        self.assertEqual(key, propose('Canopy', labels))
        path.write_text(json.dumps(key), 'utf-8-sig')
        bars.render(INPUTS/'bars_grouped.csv', 'Grouped', 'Yield (%)', color_map=path,
                    edition='main', strict_colors=True)
        audit = self.audit('Grouped')
        self.assertEqual(audit['color_key']['colors'], key['colors'])
        self.assertEqual(audit['color_key']['sha256'], bars.S.sha(path))
        self.assertTrue(all(row['fill'] == key['colors'][row['series']] for row in audit['rows']))
        subset = self.sample('category,value\nBatch B,17\nBatch A,30')
        bars.render(subset, 'Subset', 'Count', color_map=path, edition='main', strict_colors=True)
        self.assertEqual([row['fill'] for row in self.audit('Subset')['rows']],
                         [key['colors']['Batch B'], key['colors']['Batch A']])

    def test_unnamed_replicates_use_one_ink_or_the_project_key(self):
        data = self.sample('category,value,replicate\nB,4,b1\nB,5,b2\nB,6,b3\nA,1,a1\nA,3,a2')
        key = Path('groups.json')
        inks = {'A': '#8D2F25', 'B': '#3E4F94', 'C': '#257D8B'}
        key.write_text(json.dumps(dict(colors=inks)), 'utf8')
        for name, extra, points in [('Solo', {}, None),
                                    ('Grey', {'palette': '#DDDDDD'}, ['#DDDDDD']*2),
                                    ('Mixed', {'palette': '#257D8B,#8D2F25'}, ['#257D8B', '#8D2F25']),
                                    ('Mapped', {'color_map': key}, [inks['B'], inks['A']])]:
            bars.render(data, name, 'Yield', error='sd', **extra)
            rows = self.audit(name)['rows']
            if points is None:
                self.assertEqual(len({r['point_fill'] for r in rows}), 1)
            else:
                self.assertEqual([r['point_fill'] for r in rows], points)
            self.assertEqual([r['n'] for r in rows], [3, 2])
            labels = json.loads(Path(f'lab-notebook/rules/{name}.json').read_text('utf8'))['labels']
            self.assertNotIn('Sample', labels)
            self.assertTrue({'n=3', 'n=2'}.issubset(labels))

    def test_reject_ambiguous_keys_and_repeated_highlight_legend(self):
        key = Path('key.json')
        for table in ('{"A":"#257D8B","A":"#ED8D5A"}', '{"A":"#257D8B","B":"#257d8b"}',
                      '{"A":"#8D2F25"}', '{"Z":"#257D8B"}', '{"A":"#A8CBD1"}'):
            key.write_text('{"palette":"Estuary","colors":'+table+'}', 'utf8')
            with self.assertRaises(ValueError):
                group_colors(['A'], color_map=key)
        with self.assertRaises(ValueError):
            group_colors(['A','B'], color_map=key, highlight='A')
        with self.assertRaises(ValueError):
            bars.render(INPUTS/'bars_signed.csv', 'Test', 'Change', highlight='Delay')
        with self.assertRaises(ValueError):
            bars.render(INPUTS/'bars_grouped.csv', 'Test', 'Yield', highlight='Batch A', strict_colors=True)
        with self.assertRaises(ValueError):
            propose('Garnet', ['A','A'])
        with self.assertRaises(ValueError):
            propose('Pollen', ['A','B','C','D'])

    def test_flow_preserves_explicit_order_across_cards(self):
        names = ['Laminar', 'Mixed', 'Turbulent']
        key = propose(None, names, flow=True)
        self.assertEqual(list(key['colors']), names)
        self.assertEqual(key, propose(None, names, flow=True))
        inks = ['#3E4F94', '#8D2F25', '#EFCE87']
        self.assertEqual(propose(','.join(inks), names, flow=True)['colors'], dict(zip(names, inks)))
        self.assertEqual(propose('Estuary', names, flow=True)['palette'], 'Estuary')
        self.assertEqual(len(set(propose(None, names)['colors'].values())), len(names))
        with self.assertRaises(ValueError):
            propose(None, names+['a', 'b'], flow=True)

    def test_line_inks_are_screened_against_paper(self):
        from palettes import luminance
        labels = ["North", "East", "South"]
        key = propose("Garnet", labels, lines=True)
        self.assertEqual(list(key["colors"]), labels)
        self.assertTrue(all(1.05 / (luminance(c) + .05) >= 4.5 for c in key["colors"].values()))
        with self.assertRaisesRegex(ValueError, "contrast"):
            propose("Porcelain", labels, lines=True)
        with self.assertRaises(ValueError):
            propose("Garnet", labels, flow=True, lines=True)

    def test_highlight_legend_and_signed_value_ink(self):
        with self.assertRaisesRegex(ValueError, 'color-map'):
            bars.render(INPUTS/'bars_grouped.csv', 'Ambiguous', 'Yield (%)', edition='main',
                        highlight='Batch B', palette='#DDDDDD,#3E608D')
        key = Path('batches.json')
        key.write_text(json.dumps(dict(colors={'Batch A':'#909291','Batch B':'#3E608D','Batch C':'#8CBF87'})), 'utf8')
        bars.render(INPUTS/'bars_grouped.csv', 'Highlight', 'Yield (%)', edition='main', color_map=key)
        data = self.audit('Highlight')
        rules = json.loads(Path('lab-notebook/rules/Highlight.json').read_text('utf8'))
        fills = [rules['appearance'][f'item0_item0_key-{i}']['fill'] for i in range(3)]
        self.assertEqual(len(set(fills)),3)
        self.assertEqual(fills[1], '#3E608D')
        self.assertEqual([r['fill'] for r in data['rows']], fills*9)
        bars.render(INPUTS/'sorption.csv', 'Gold', 'Unit', edition='main', error='sd',
                    palette='#9D9EA3,#E6B745', highlight='Rinsed')
        gold = self.audit('Gold')
        self.assertEqual({r['point_fill'] for r in gold['rows']}, {'#9D9EA3','#E6B745'})
        self.assertEqual(gold['tints'], {})
        self.assertTrue(all(row['point_fill']==row['fill'] for row in gold['rows']))
        self.assertEqual(len({r['fill'] for r in gold['rows']}), 2)
        bars.render(INPUTS/'bars_signed.csv', 'Signed', 'Change', edition='main', horizontal=True,
                    palette='#3E608D,#8D2F25')
        rules = json.loads(Path('lab-notebook/rules/Signed.json').read_text('utf8'))
        for row in self.audit('Signed')['rows']:
            tag = 'item0_item1_'+row['key']+'-number'
            v = row['value']
            self.assertEqual(rules['appearance'][tag].get('fill'), '#3E608D' if v<0 else '#8D2F25' if v else None)
        key = Path('signed.json')
        key.write_text(json.dumps(dict(colors={'positive':'#8D2F25','negative':'#3E4F94'})), 'utf8')
        bars.render(INPUTS/'bars_signed.csv', 'Detail', 'Change', horizontal=True, color_map=key,
                    edition='detail')
        for row in self.audit('Detail')['rows']:
            if row['value']:
                self.assertEqual(row['fill'], '#3E4F94' if row['value']<0 else '#8D2F25')

    def test_summary_maps_keep_roles_when_filtering_or_crossing_zero(self):
        key = Path('ink.json')
        for name, values, inks, expected in [
            ('Direction', (3, 7), {'positive':'#257D8B', 'negative':'#4E1945'}, ['#257D8B']*2),
            ('Category', (-3, 7), {'A':'#257D8B', 'B':'#4E1945'}, ['#257D8B','#4E1945']),
        ]:
            key.write_text(json.dumps(dict(colors=inks)), 'utf8')
            data = self.sample(f'category,value\nA,{values[0]}\nB,{values[1]}')
            bars.render(data, name, 'Change', color_map=key, horizontal=True, strict_colors=True)
            self.assertEqual([row['fill'] for row in self.audit(name)['rows']], expected)
        key.write_text(json.dumps(dict(colors={'A':'#257D8B'})), 'utf8')
        with self.assertRaises(ValueError):
            bars.render(data, 'Partial', 'Change', color_map=key, horizontal=True)

    def test_invalid_inputs(self):
        for raw in ('category,value\nA,2\nA,3', 'category,value\nA,NaN', 'category,value\nA,',
                    'category,value\n,0', 'category,value\nA,1e-500', 'category,value\nA,inf',
                    'category,value,lower,upper\nA,5,6,7', 'category,value,lower\nA,2,1',
                    'category,series,value\nA,x,3\nA,y,5\nB,x,6',
                    'category,group,value\nA,x,3\nB,y,4\nC,x,5'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                bars.read_bars(self.sample(raw))
        for raw, error in [('A,1,R1', 'sd'), ('A,1,R1\nB,2,R1', 'none'), ('A,1,R1', None)]:
            with self.subTest(error=error), self.assertRaises(ValueError):
                bars.read_bars(self.sample('category,value,replicate\n'+raw), error)
        with self.assertRaises(ValueError):
            bars.render(INPUTS / 'bars.csv', '../bars', 'Count')
        self.assertFalse(Path('figures').exists())


if __name__ == '__main__':
    unittest.main()
