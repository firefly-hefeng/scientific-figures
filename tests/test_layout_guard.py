"""Physical export and text-screen regressions for paired masters."""
from pathlib import Path
import sys
import tempfile
import unittest

import pymupdf as pdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from layout_guard import check, screen_svg


class TestLayout(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.doc = Path(temporary.name) / 'plate.pdf'
        self.art = self.doc.with_suffix('.svg')
        self.art.write_text('<svg width="25.4mm" height="48px"><text>AB</text></svg>', encoding='utf8')

    def draw(self, x=28, s='B', size=7):
        with pdf.open() as doc:
            page = doc.new_page(width=72, height=36)
            page.insert_text((10, 20), 'A', fontsize=7)
            page.insert_text((x, 20), s, fontsize=size, fontname='cour')
            doc.save(self.doc)

    def test_table_cells_and_type_hierarchy(self):
        from layout_guard import _runs
        glyphs = [(ord('A'), 1, (x,y), (x,y-8,x+4,y)) for x,y in ((0,10),(4,10),(30,10),(0,20))]
        span = dict(chars=glyphs, size=8, dir=(1.,0.))
        self.assertEqual([len(run) for run in _runs(span)], [2,1,1])
        self.draw(size=8.5)
        report = check(self.doc, self.art)
        self.assertEqual(report['size_spans'], {7.:1, 8.5:1})
        self.assertEqual([x['text'] for x in report['small']], ['A'])

    def test_matching_and_width(self):
        self.draw()
        r = check(self.doc, self.art, 25.4)
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['overlaps'], [])
        self.assertFalse(check(self.doc, self.art, 89)['ok'])
        self.art.write_text('<svg width="1in" height="37pt"><text>AB</text></svg>', encoding='utf8')
        self.assertFalse(check(self.doc, self.art)['ok'])

    def test_text_drift(self):
        self.draw(s='C')
        r = check(self.doc, self.art)
        self.assertFalse(r['ok'])
        self.assertEqual(r['svg_only'], {'B': 1})
        self.assertEqual(r['pdf_only'], {'C': 1})

    def test_svg_only_overlap(self):
        svg = b"""<svg xmlns="http://www.w3.org/2000/svg" width="120pt" height="80pt">
        <text x="32" y="24">Left</text><text x="35" y="30">Right</text></svg>"""
        self.assertTrue(screen_svg(svg)['svg_overlaps'])
        self.assertFalse(screen_svg(svg.replace(b'y="30"', b'y="60"'))['svg_overlaps'])

    def test_review_and_errors_are_distinct(self):
        self.draw(x=11, size=6)
        r = check(self.doc, self.art)
        self.assertTrue(r['ok'], r)
        self.assertTrue(r['overlaps'])
        self.assertTrue(r['small'])
        self.draw(x=71)
        self.assertTrue(check(self.doc, self.art)['edge'])
        self.draw(x=74)
        self.assertFalse(check(self.doc, self.art)['ok'])


if __name__ == '__main__':
    unittest.main()
