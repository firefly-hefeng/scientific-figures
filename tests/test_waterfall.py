"""Decimal accounting, geometry, guard coverage and CLI portability."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import waterfall as wf
from style_guard import check


class WaterfallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)

    def table(self, lines):
        path = Path('data.csv')
        path.write_text('label,kind,value\n' + lines + '\n', encoding='utf-8-sig')
        return path

    def test_exact_subtotals_do_not_double_count(self):
        path = self.table('A,start,0.1\nB,change,0.2\nC,subtotal,0.30\nD,change,-.4\nE,end,-0.1')
        rows = wf.read_steps(path)
        self.assertEqual([x.total for x in rows], list(map(Decimal, ['.1', '.3', '.30', '-.1', '-.1'])))
        self.assertEqual(rows[2].base, 0)
        self.assertEqual(rows[3].base, Decimal('.3'))

    def test_reject_structure_bad_values_and_false_totals_before_drawing(self):
        for body in ('A,start,1\nB,end,1',
                     'A,start,1\nB,subtotal,1\nC,end,1',
                     'A,start,1\nB,change,1\nC,subtotal,2\nD,end,2',
                     'A,start,0\nB,change,1\nC,subtotal,0\nD,change,1\nE,end,2',
                     'A,start,.1\nB,change,.2\nC,end,.300000000000000000000000000001',
                     'A,start,0\nB,change,NaN\nC,end,0',
                     'A,start,0\nB,change,1e-110\nC,end,0',
                     'A,start,0\nB,change,\nC,end,0',
                     'A,start,1\nB,change,1,000\nC,end,1001',
                     'A,start,1\n,change,-1\nC,end,0',
                     'A,start,0\n' + 'B,change,1\n' * 11 + 'C,end,11'):
            with self.subTest(body=body), self.assertRaises(ValueError):
                wf.waterfall(self.table(body), 'T', 'Energy (Wh)')
        self.assertFalse(Path('figures').exists())

    def test_reject_unsafe_output_and_long_labels(self):
        path = self.table('A,start,0\nB,change,1\nC,end,1')
        for name in ('../x', 'D:/X', '.hidden', 'CON', ''):
            with self.subTest(name=name), self.assertRaises(ValueError):
                wf.waterfall(path, name, 'Rate (%)')
        with self.assertRaises(ValueError):
            wf.waterfall(self.table('A,start,0\n' + 'M'*90 + ',change,1\nC,end,1'), 'Test', 'Rate (%)')

    def test_zero_scale(self):
        path = self.table('A,start,0\nB,change,-0\nC,end,0')
        ticks, y = wf.scale(wf.read_steps(path))
        self.assertIn(0, ticks)
        self.assertAlmostEqual(y(0), (wf.TOP + wf.BOTTOM) / 2)
        self.assertTrue(wf.waterfall(path, 'Zero', 'Mass (g)')['ok'])

    def test_below_float_resolution_remains_signed(self):
        path = self.table('A,start,1\nB,change,1e-24\nC,change,-1e-24\nD,change,0\nE,end,1')
        report = wf.waterfall(path, 'Small', 'Mass (g)', 'Estuary')
        self.assertEqual(report['bindings_requested'], report['bindings_verified'])
        ledger = json.loads(Path('lab-notebook/Small-ledger.json').read_text(encoding='utf8'))
        rows = ledger['rows']
        self.assertEqual([x['marker'] for x in rows[1:4]], ['up', 'down', 'zero'])
        self.assertNotEqual(Decimal(rows[1]['total']), Decimal('1'))
        self.assertEqual(Decimal(rows[2]['total']), Decimal('1'))
        self.assertEqual(rows[2]['start_y_mm'], rows[2]['end_y_mm'])
        self.assertTrue(rows[1]['change_text'].startswith('+'))
        self.assertTrue(rows[2]['change_text'].startswith('−'))

    def test_standalone_cli_across_zero_and_guard_mutation(self):
        path = self.table('A,start,1\nB,change,-3\nC,subtotal,-2\nD,change,4\nE,end,2')
        subprocess.run([sys.executable, '-B', str(SCRIPTS / 'waterfall.py'), str(path),
                        '--name', 'A03', '--unit', 'Energy (Wh)',
                        '--palette', '#9D9EA3,#257D8B,#E29135'], check=True)
        for suffix in ('pdf', 'svg', 'png'):
            self.assertTrue(Path('figures/A03.' + suffix).is_file())
        self.assertTrue(Path('layers/A03-panel-annotations.svg').is_file())
        rules = json.loads(Path('lab-notebook/rules/A03.json').read_text(encoding='utf8'))
        self.assertEqual([rules['appearance'][f'item0_item0_step-{i:02}-bar']['fill']
                          for i in range(1, 6)], ['#9D9EA3', '#E29135', '#9D9EA3', '#257D8B', '#9D9EA3'])
        self.assertEqual([rules['appearance']['item0_item0_key-'+k]['fill']
                          for k in ['Balance','Increase','Decrease']], ['#9D9EA3', '#257D8B', '#E29135'])
        bindings = rules['bindings']
        zero = bindings['item0_item0_zero']['points'][0][1]
        bar = bindings['item0_item0_step-02-bar']['points']
        sub = bindings['item0_item0_step-03-bar']['points']
        self.assertLess(bar[0][1], zero)
        self.assertGreater(bar[2][1], zero)
        self.assertEqual(sub[0][1], zero)
        self.assertEqual(sub[2][1], bar[2][1])
        self.assertEqual(bindings['item0_item0_step-03-link']['points'][0][1], bar[2][1])
        self.assertTrue(check('figures/A03.svg', rules)['ok'])
        bar[0][1] += 1
        self.assertFalse(check('figures/A03.svg', rules)['ok'])


if __name__ == '__main__':
    unittest.main()
