"""Independent set arithmetic and real Venn exports, including empty combinations."""
from collections import Counter
from contextlib import contextmanager
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import style_guard
import venn
from palettes import luminance, palettes


@contextmanager
def working_folder():
    old = Path.cwd()
    with tempfile.TemporaryDirectory() as temp:
        try:
            os.chdir(temp)
            yield
        finally:
            os.chdir(old)


def source(rows, name='data.csv'):
    path = Path(name)
    path.write_text(rows, encoding='utf8')
    return path


class Venn(unittest.TestCase):
    def test_three_set_identities(self):
        with working_folder():
            path = source('\ufeffid,Raman,FTIR,EDS\n' + ''.join(
                f'{i}-{j},' + ','.join(f'{i:03b}') + '\n'
                for i in range(8) for j in range(i+1)))
            result = venn.read_members(path)
            with path.open(encoding='utf-8-sig') as f:
                sets = {s: set() for s in result.names}
                for row in csv.DictReader(f):
                    for s in sets:
                        if row[s] == '1':
                            sets[s].add(row['id'])
            self.assertEqual(result.union, len(set.union(*sets.values())))
            self.assertEqual(result.counts['000'], 1)
            self.assertEqual(result.counts['111'], len(set.intersection(*sets.values())))
            for summary in result.summary():
                members = sets[summary['name']]
                rest = set.union(*(v for k, v in sets.items() if k != summary['name']))
                self.assertEqual(summary['shared'], len(members & rest))
                self.assertEqual(summary['exclusive'], len(members - rest))
                self.assertEqual(summary['total'], len(members))

    def test_invalid(self):
        with working_folder():
            for bad in ('', 'id,A\nx,1\n', 'id,A,B,C,D\nx,1,0,1,0', 'id,A,B\n',
                        'ID,A,B\nx,1,0', 'id,A,a\nx,1,1', 'id,A,id\nx,1,1',
                        'id,Too_long,B\nx,1,1', 'id,1,B\nx,1,1', 'id,A,B\nx,0,0',
                        'id,A,B,C\nx,0,0,0', 'id,A,B\nx,1,0\nx,0,1', 'id,A,B\n,1,1',
                        'id,A,B\nx,1,', 'id,A,B\nx,1,0.0', 'id,A,B\nx,1,NA',
                        'id,A,B\nx,1, 0', 'id,A,B\nx,1,0,1', 'id,A,B\nx,1',
                        'id,A,B\nx,1,"0', 'id,A,B\nx,1,0\n\n'):
                with self.subTest(bad=bad), self.assertRaises((ValueError, csv.Error)):
                    venn.read_members(source(bad))
            for name in ('../other', 'A/B', 'CON', '', 'f.pdf'):
                with self.assertRaises(ValueError):
                    venn.draw('data.csv', name)
            self.assertFalse(Path('figures').exists())

    def test_two_set_cli(self):
        with working_folder():
            path = source('id,Soil,Water\ns1,1,0\ns2,1,0\ns3,1,1\ns4,0,1\ns5,0,0\n')
            run = subprocess.run([sys.executable, '-B', str(SCRIPTS/'venn.py'), str(path),
                                  '--name', 'Pair'], text=True, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            report = json.loads(Path('lab-notebook/Pair-counts.json').read_bytes())
            self.assertEqual(report['disjoint_counts'], {'10': 2, '01': 1, '11': 1})
            self.assertEqual((report['union'], report['excluded_all_zero']), (4, 1))
            self.assertEqual([r['total'] for r in report['sets']], [3, 2])
            self.assertEqual(report['layout_review'], [])
            self.assertEqual(len(report['centers_mm']), 2)
            for suffix in ('svg', 'pdf', 'png'):
                self.assertTrue(Path('figures/Pair.'+suffix).is_file())

    def test_two_empty_intersection(self):
        with working_folder():
            report = venn.draw(source('id,A,B\nx,0,1\ny,1,0\n'), 'Two')
            self.assertEqual(report['disjoint_counts']['11'], 0)
            self.assertEqual([r['shared'] for r in report['sets']], [0, 0])
            self.assertNotIn('bar-shared', Path('figures/Two.svg').read_text('utf8'))

    def test_three_empty_set_and_geometry(self):
        with working_folder():
            report = venn.draw(source('id,A,B,C\nx,1,0,0\ny,1,1,0\nz,0,0,0\n'), 'Three')
            self.assertEqual([r['total'] for r in report['sets']], [2, 1, 0])
            self.assertEqual(report['layout_review'], [])
            root = ET.parse('figures/Three.svg').getroot()
            words = [root.find(f".//*[@id='item0_item1_region-{m}']/{{*}}text").text
                     for m in ('100', '010', '001', '110', '101', '011', '111')]
            self.assertEqual(Counter(words), {'1': 2, '0': 5})
            self.assertEqual(len(report['centers_mm']), 3)
            self.assertIsNone(root.find(".//*[@id='item1_item0_bar-shared-2']"))
            path = root.find(".//*[@id='item1_item0_bar-shared-0']/{*}path")
            coords = path.get('d').split()
            self.assertAlmostEqual((float(coords[4])-float(coords[1]))*25.4/72, 22, places=5)
            rules = json.loads(Path('lab-notebook/rules/Three.json').read_bytes())
            for i in range(3):
                stroke = rules['appearance'][f'item0_item0_set-{i}']['stroke']
                # The coloured ring sits on a wider black contour, not on white.
                rim = rules['appearance'][f'item0_item0_set-{i}-base']
                self.assertEqual(rim['stroke'], '#000000')
                self.assertGreater(rim['stroke-width'], rules['appearance'][f'item0_item0_set-{i}']['stroke-width'])
                self.assertGreaterEqual(1.05/(.05+luminance(rim['stroke'])), 3)
                self.assertNotEqual(stroke, rim['stroke'])
            self.assertTrue(style_guard.check('figures/Three.svg', rules)['ok'])
            coords[4] = '0'
            path.set('d', ' '.join(coords))
            self.assertFalse(style_guard.check(ET.tostring(root), rules)['ok'])

    def test_recolor_and_triple_only(self):
        with working_folder():
            path = source('id,A,B,C\nx,1,1,1\n')
            for name in ('Canopy', 'Estuary'):
                report = venn.draw(path, name, name)
                self.assertEqual(report['union'], 1)
                self.assertEqual([s['shared'] for s in report['sets']], [1, 1, 1])
            a = Path('figures/Canopy.svg')
            b = Path('figures/Estuary.svg')
            self.assertEqual(style_guard.paint_only_digest(a), style_guard.paint_only_digest(b))
            rules = json.loads(Path('lab-notebook/rules/Canopy.json').read_bytes())
            rings = rules['appearance']
            first, second = [rings[f'item0_item0_set-{i}']['stroke'].lower().encode() for i in (0, 1)]
            self.assertFalse(style_guard.check(a.read_bytes().replace(first, second), rules)['ok'])

    def test_choice_across_cards_and_reordered_subset(self):
        with working_folder():
            data = venn.read_members(source('id,A,B,C\nx,1,1,1\n'))
            for card, pool in palettes.items():
                with self.subTest(card=card):
                    _, spec, _ = venn.plan(data, card)
                    actual = {spec['appearance'][f'item0_item0_set-{i}']['stroke'] for i in range(3)}
                    self.assertEqual(len(actual), 3)
                    self.assertTrue(actual <= set(pool))
            key = source('{"colors":{"A":"#3E4F94","B":"#8D2F25","C":"#257D8B"}}', 'key.json')
            path = source('id,C,A\nx,1,0\ny,0,1\n')
            venn.draw(path, 'Subset', color_map=key)
            rules = json.loads(Path('lab-notebook/rules/Subset.json').read_bytes())
            for i, ink in enumerate(['#257D8B', '#3E4F94']):
                self.assertEqual(rules['appearance'][f'item0_item0_set-{i}']['stroke'], ink)
                self.assertEqual(rules['appearance'][f'item1_item0_bar-exclusive-{i}']['fill'], ink)
            self.assertTrue(style_guard.check('figures/Subset.svg', rules)['ok'])


if __name__ == '__main__':
    unittest.main()
