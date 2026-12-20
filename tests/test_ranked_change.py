import contextlib
import csv
from fractions import Fraction
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from ranked_change import draw, read_pairs, scale


class RankedChangeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / 'pairs.csv'

    def fixture(self, data):
        self.source.write_text('id,before,after\n'+data+'\n',encoding='utf-8')
        return self.source

    def test_ties_and_zero_endpoint(self):
        pairs = read_pairs(self.fixture('D,5,0\nB,3,4\nA,6,8\nC,0.1,0.1'))
        self.assertEqual([r[0] for r in pairs], ['B','A','C','D'])
        self.assertEqual([r[3] for r in pairs], [Fraction(100,3),Fraction(100,3),0,-100])

    def test_invalid_pairs(self):
        for case in ['D,0,1','A,-1,1','B,3,','C,NaN,1','X,1,2','D,1,-1','D,2,1,0']:
            with self.subTest(case=case), self.assertRaises(ValueError):
                read_pairs(self.fixture('X,8,3\n'+case))

    def test_zero_and_extremes_in_scale(self):
        for changes in [[1,7],[-4.4,-0.01],[-35,24],[1.001,-.6]]:
            ticks = scale(changes)
            self.assertLessEqual(ticks[0],min(changes))
            self.assertGreaterEqual(ticks[-1],max(changes))
            self.assertIn(0,ticks)
        with self.assertRaises(ValueError):
            scale([0,0])

    def test_no_fake_height_or_unsafe_output_name(self):
        source = self.fixture('A,1,1.00001\nB,5,1')
        with contextlib.chdir(self.source.parent):
            with self.assertRaisesRegex(ValueError,'print resolution'):
                draw(source, 'Rank', 'Error (mV)')
            with self.assertRaisesRegex(ValueError,'output name'):
                draw(source, '../out', 'Error (mV)')
            self.assertFalse(Path('figures').exists())

    def test_sort_binding_and_zero_mark(self):
        source = self.fixture('15,4,1\n04,4,4\n02,2,3')
        with contextlib.chdir(self.source.parent):
            result = draw(source, 'Ranking', 'Error (mV)')
            self.assertTrue(result['ok'])
            self.assertEqual(result['appearance_verified'],4)
            self.assertEqual(result['bindings_verified'],result['bindings_requested'])
            with open('lab-notebook/Ranking-rank.csv',encoding='utf-8') as f:
                table = list(csv.DictReader(f))
            self.assertEqual([r['id'] for r in table], ['02','04','15'])
            art = Path('figures/Ranking.svg').read_text('utf8')
            self.assertIn('item0_item0_unchanged-1',art)
            self.assertNotIn('item0_item0_change-1',art)

    def test_change_roles_shared_with_ledger(self):
        source = self.fixture('15,4,1\n04,4,4\n02,2,3')
        with contextlib.chdir(self.source.parent):
            key = Path('key.json')
            key.write_text(json.dumps({'colors': {'balance': '#9D9EA3', 'after': '#3E4F94',
                                                   'decrease': '#E29135', 'increase': '#257D8B'}}), 'utf8')
            self.assertTrue(draw(source, 'ByRole', 'Error (mV)', color_map=key)['ok'])
            rules = json.loads(Path('lab-notebook/rules/ByRole.json').read_bytes())
            self.assertEqual(rules['appearance']['item0_item0_change-0']['fill'], '#257D8B')
            self.assertEqual(rules['appearance']['item0_item0_change-2']['fill'], '#E29135')
            self.assertEqual(rules['bindings']['item1_item0_end-0']['fill'], '#3E4F94')
            self.assertEqual(rules['bindings']['item1_item0_start-0']['fill'], '#FFFFFF')


if __name__ == '__main__':
    unittest.main()
