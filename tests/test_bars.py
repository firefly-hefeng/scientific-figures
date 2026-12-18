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
        bars.render(path, 'Points', 'Activity (U/ml)', error='sd')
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
                        '--estimate-digits', '1', '--name', 'C14'], check=True)
        info = self.audit('C14')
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
