"""Check the V5.1 workflow from a clean checkout with no private files."""
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

from lxml import etree as ET
import pymupdf as pdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import assembly
import layout_guard
import palettes
import review
import studio
import style_guard
import matplotlib.pyplot as plt


class Workflow(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)

    def draw(self, name='curve'):
        stem = self.work / name
        with studio.publication(palette='#097152,#37384E'):
            fig, ax = plt.subplots(figsize=(3.5, 2.4), layout='constrained')
            ax.fill_between([0, 1], [2, 5], color='#AD2083', alpha=.4)
            ax.set_xlabel('Length', fontsize=7)
            studio.export(fig, stem)
            plt.close(fig)
        return stem

    def test_links_and_syntax(self):
        docs = list(ROOT.glob('README*.md')) + [ROOT / 'SKILL.md']
        for folder in ('references', 'gallery', 'assets'):
            docs.extend((ROOT / folder).rglob('*.md'))
        for page in docs:
            source = page.read_text('utf8')
            targets = re.findall(r'\]\(([^)]+)\)', source)
            targets += re.findall(r'(?:href|src)="([^"]+)"', source)
            for target in targets:
                if target.startswith(('https://', 'http://')):
                    continue
                if target.startswith('#'):
                    self.assertIn(f'id="{target[1:]}"', source)
                    continue
                self.assertTrue((page.parent / target.split('#')[0]).is_file(), target)
        for script in (ROOT / 'scripts').rglob('*.py'):
            compile(script.read_bytes(), str(script), 'exec')

    def test_custom_colours(self):
        self.assertEqual(len(palettes.SOURCES), 44)
        self.assertEqual(palettes.resolve('#013647,#A73733', 2)[1], ['#013647', '#A73733'])
        key = self.work / 'colors.json'
        key.write_text(json.dumps({'colors': {'Q': '#ff5511'}}), 'utf8')
        self.assertEqual(palettes.named_colors(key, ['Q'])['colors']['Q'], '#FF5511')
        with self.assertRaises(ValueError):
            palettes.pool('#badhex')
        with self.assertRaises(ValueError):
            palettes.named_colors(key, ['unknown'])

    def test_optional_constraints(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><path fill="#AB0002" opacity=".3" d="M1 1L4 4"/></svg>'
        rules = dict(labels={}, palette=None, numbers=0)
        self.assertTrue(style_guard.check(svg, rules)['ok'])
        self.assertFalse(style_guard.check(svg, dict(rules, strict_colors=True))['ok'])
        binding = {'missing': {'text': '3'}}
        self.assertFalse(style_guard.check(svg, dict(rules, bindings=binding))['ok'])

    def test_print_review(self):
        stem = self.draw()
        self.assertTrue(review.inspect(stem)['ok'])
        self.assertFalse(review.inspect(stem, minimum=8)['ok'])
        self.assertFalse(layout_guard.print_check(self.work/'none', self.work/'absent')['ok'])
        report = review.batch(self.work, self.work/'report', geometry=True)
        self.assertTrue(report['figures'][0]['ok'])

    def test_colour_roles_must_match_the_measured_artwork(self):
        for name, ink in [('a', '#257D8B'), ('b', '#4E1945')]:
            stem = self.draw(name)
            meta = stem.with_suffix('.json')
            record = json.loads(meta.read_bytes())
            record['style'] = {'colors': {'treated': ink}}
            meta.write_text(json.dumps(record), 'utf8')
        report = review.batch(self.work, self.work/'review')
        self.assertEqual(report['role_changes_to_review'], {'treated': ['#257D8B', '#4E1945']})
        record['layout']['pdf_sha256'] = 'stale'
        meta.write_text(json.dumps(record), 'utf8')
        stale = review.batch(self.work, self.work/'updated')
        self.assertEqual(stale['role_changes_to_review'], {})

    def test_assembly_preserves_editable_objects(self):
        self.draw()
        plan = self.work / 'layout.json'
        items = [{'stem': 'curve', 'xy_mm': [3, 4]},
                 {'stem': 'curve', 'xy_mm': [95, 4], 'width_mm': 70}]
        plan.write_text(json.dumps(dict(size_mm=[185, 80], items=items)), 'utf8')
        out = self.work / 'out'
        self.assertEqual(assembly.assemble(plan, out)['check_overlap'], [])
        ids = ET.parse(str(out.with_suffix('.svg'))).xpath('//@id')
        self.assertEqual(len(ids), len(set(ids)))
        with pdf.open(out.with_suffix('.pdf')) as doc:
            self.assertEqual(doc[0].get_text().count('Length'), 2)
        with self.assertRaises(FileExistsError):
            assembly.assemble(plan, out)
        plan.write_text(json.dumps(dict(size_mm=[30, 10], items=items)), 'utf8')
        with self.assertRaises(ValueError):
            assembly.assemble(plan, self.work/'overflow')


if __name__ == '__main__':
    unittest.main()
