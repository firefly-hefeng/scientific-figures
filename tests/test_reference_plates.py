"""Exercise the portable teaching plates using only the bundled inputs and scripts."""
import csv
import hashlib
import json
import os
from collections import Counter
from decimal import Decimal
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
COMMON = ('studio', 'style_guard', 'layout_guard', 'palettes')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ReferencePlateTests(unittest.TestCase):
    """The subprocesses cannot import helpers or load project data from the checkout."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.temp = Path(folder.name)
        self.skill = self.temp / 'portable skill'
        (self.skill / 'scripts').mkdir(parents=True)
        (self.skill / 'references/inputs').mkdir(parents=True)
        self.env = os.environ.copy()
        for key in ('PYTHONHOME', 'PYTHONPATH', 'PYTHONSAFEPATH', 'FIGURE_SKILL'):
            self.env.pop(key, None)
        self.env['MPLCONFIGDIR'] = str(self.temp / 'mpl')

    def run_cli(self, folder, source, name, *options):
        cwd = self.temp / folder
        cwd.mkdir()
        proc = subprocess.run(
            [sys.executable, '-X', 'utf8', '-B', str(self.script), str(source), '--name', name, *options],
            cwd=cwd, env=self.env, capture_output=True, encoding='utf-8', timeout=180,
        )
        return cwd, proc

    def example(self, name, script, sample, summary):
        for stem in (*COMMON, script, sample):
            file = ROOT / 'scripts' / (stem + '.py')
            shutil.copyfile(file, self.skill / 'scripts' / file.name)
        self.script = self.skill / 'scripts' / (script + '.py')
        source = self.skill / 'references/inputs' / (sample + '.csv')
        shutil.copyfile(ROOT / 'references/inputs' / source.name, source)
        with source.open(encoding='utf-8-sig', newline='') as f:
            header, *rows = csv.reader(f)

        out, proc = self.run_cli('valid output', source, name)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        base = out / 'figures' / name
        book = out / 'lab-notebook'
        for suffix in ('.pdf', '.svg', '.png'):
            self.assertGreater(base.with_suffix(suffix).stat().st_size, 0)
        for layer in ('base', 'annotations'):
            self.assertTrue(list((out / 'layers').glob(f'{name}*-{layer}.svg')))

        def report(label):
            return json.loads((book / f'{name}-{label}.json').read_text(encoding='utf-8'))

        data = report(summary)
        self.assertEqual(data.get('source_sha256', data.get('sha256')), digest(source))
        self.assertEqual(data.get('script_sha256', data.get('script')), digest(self.script))
        style = report('style')
        self.assertTrue(style['ok'], style['errors'])
        self.assertEqual(style['rules_sha256'], digest(book / 'rules' / (name + '.json')))
        self.assertEqual(style['svg_sha256'], digest(base.with_suffix('.svg')))
        for what in ('bindings', 'appearance'):
            self.assertGreater(style[what + '_requested'], 0)
            self.assertEqual(style[what + '_verified'], style[what + '_requested'])
        layout = data['layout'] if 'layout' in data else report('layout')
        self.assertTrue(layout['ok'], layout['errors'])
        self.assertAlmostEqual(layout['size_mm'][0], 180, places=2)
        self.assertEqual(layout['pdf_sha256'], digest(base.with_suffix('.pdf')))
        self.assertEqual(layout['svg_sha256'], style['svg_sha256'])
        inks = '#4E1945,#719AAC,#E3EDE0,#FFE9BE,#E6B745,#3E4F94'
        painted, proc = self.run_cli('custom colours', source, name, '--palette', inks)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        report = json.loads((painted/'lab-notebook/rules'/(name+'.json')).read_bytes())
        self.assertEqual(report['palette'], inks)
        return data, header, rows

    def rejected(self, header, rows, message):
        source = self.temp / 'bad input.csv'
        with source.open('w', encoding='utf-8', newline='') as f:
            csv.writer(f).writerows([header, *rows])
        out, proc = self.run_cli('invalid output', source, 'Invalid')
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(message, proc.stderr)
        self.assertFalse(list((out / 'figures').glob('Invalid*')))

    def test_assay_exact_regions(self):
        d, header, rows = self.example('B01', 'assay_plate', 'venn', 'counts')
        self.assertEqual((len(rows), d['union']), (320, 289))
        self.assertEqual(d['masks'], Counter(''.join(r[1:]) for r in rows))
        self.assertEqual(d['masks']['111'], 61)
        for j, record in enumerate(d['sets'], start=1):
            self.assertEqual(record['name'], header[j])
            self.assertEqual(record['total'], sum(row[j] == '1' for row in rows))
        self.rejected(header, rows[:-1], '320 rows')

    def test_membership_reordered_sets_and_shared_members(self):
        d, header, rows = self.example('B02', 'membership_plate', 'upset', 'analysis')
        self.assertEqual((d['all_rows'], d['union'], d['excluded']), (430, 399, 31))
        # Tied dendrograms may change the order. Derive counts in the rendered order.
        cols = [header.index(label) for label in d['sets']]
        self.assertCountEqual(cols, range(1, len(header)))
        masks = Counter(''.join(r[i] for i in cols) for r in rows)
        self.assertEqual(masks.pop('00000'), d['excluded'])
        self.assertEqual(len(masks), 17)
        self.assertEqual(dict(zip(d['patterns'], d['counts'], strict=True)), masks)
        members = [{r[0] for r in rows if r[i] == '1'} for i in cols]
        for i, left in enumerate(members):
            for j, right in enumerate(members):
                self.assertEqual(d['shared'][i][j], len(left & right))
                self.assertAlmostEqual(d['jaccard'][i][j], len(left & right) / len(left | right))
        self.rejected(header, rows[:3], 'nonempty exact patterns')

    def test_station_budget_and_subtotal(self):
        d, header, rows = self.example('B03', 'station_plate', 'waterfall', 'budget')
        values = [Decimal(row[2]) for row in rows]
        balance = values[0]
        levels = [balance]
        for (_, kind, _), value in zip(rows[1:], values[1:], strict=True):
            if kind == 'change':
                balance += value
            else:
                self.assertEqual(balance, value)
            levels.append(balance)
        self.assertEqual(list(map(Decimal, d['levels'])), levels)
        self.assertEqual(Decimal(d['supply']), Decimal('35.6'))
        self.assertEqual(Decimal(d['consumption']), Decimal('29.3'))
        self.assertEqual(Decimal(d['net']), levels[-1] - levels[0])
        self.assertEqual(Decimal(d['supply']) - Decimal(d['consumption']), levels[-1])
        rows[3][2] = '-11.01'
        self.rejected(header, rows, 'differs from running total')

    def test_paired_order_and_signed_differences(self):
        d, header, rows = self.example('B04', 'paired_plate', 'ranked_change', 'review')
        self.assertEqual(len(rows), 24)
        for col in (1, 2):
            ordered = sorted(rows, key=lambda r: (-Decimal(r[col]), r[0]))
            self.assertEqual(d['orders'][col-1], [r[0] for r in ordered])
        delta = [Decimal(after) - Decimal(before) for _, before, after in rows]
        expected = statistics.quantiles(delta, n=4, method='inclusive')
        for got, want in zip(d['stats']['quartiles'], expected, strict=True):
            self.assertAlmostEqual(got, float(want))
        self.rejected(header, rows[:-1], '24 pairs')


if __name__ == '__main__':
    unittest.main()
