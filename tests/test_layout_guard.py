"""Physical export and text-screen regressions for paired masters."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

import pymupdf as pdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from layout_guard import check, print_check, print_report, screen_svg, _family_key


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

    def test_print_errors_do_not_redefine_legacy_width_check(self):
        self.draw()
        audit = print_check(self.doc, self.art, print_width_mm=50.8)
        self.assertEqual((audit['source_min_pt'], audit['min_pt']), (7, 14))
        self.assertFalse(audit['small'])
        self.assertNotIn('small', str(audit['review']))
        self.assertIn('unembedded', str(audit['review']))
        self.assertEqual(len(check(self.doc, self.art, 25.4)['small']), 2)
        self.assertEqual(_family_key('ABCDEF+Arial-BoldMT'), _family_key('Arial'))
        self.assertNotEqual(_family_key('Arial Narrow'), _family_key('Arial'))

    def test_reuse_saved_measurements_without_reopening_or_mutating(self):
        self.draw(size=10)
        layout = check(self.doc, self.art)
        saved = json.loads(json.dumps(layout))
        audit = print_report(saved, print_width_mm=12.7)
        self.assertEqual([s['pt'] for s in audit['small']], [3.5, 5])
        self.assertEqual(audit, print_report(layout, print_width_mm=12.7))
        self.assertEqual(json.loads(json.dumps(layout)), saved)
        with self.assertRaises(ValueError):
            print_report(layout, min_pt=True)

    def test_print_requires_text_and_consistent_geometry_and_characters(self):
        with pdf.open() as d:
            page = d.new_page(width=72, height=36)
            page.draw_line((1, 2), (20, 5))
            d.save(self.doc)
        self.art.write_text('<svg width="72pt" height="36pt"><path d="M1 2L20 5"/></svg>', 'utf8')
        audit = print_check(self.doc, self.art)
        self.assertIsNone(audit['min_pt'])
        self.assertIn('No extractable text', str(audit['review']))
        self.draw()
        self.art.write_text('<svg width="100pt" height="36pt"><text>AC</text></svg>', 'utf8')
        audit = print_check(self.doc, self.art)
        self.assertIn('PDF/SVG size mismatch', audit['errors'])
        self.assertIn('Extracted character counts differ', str(audit['review']))

    def test_print_detects_clipping_and_outside_text(self):
        self.draw(x=68, s='BBBB')
        self.assertIn('clipped', str(print_check(self.doc, self.art)['errors']))
        self.draw(x=84)
        self.assertIn('outside page', str(print_check(self.doc, self.art)['errors']))

    def test_print_flags_type3_even_with_correct_type_size(self):
        from matplotlib import rc_context
        from matplotlib.figure import Figure
        with rc_context({'pdf.fonttype': 3, 'savefig.bbox': None}):
            fig = Figure(figsize=(1, .5))
            fig.text(.2, .5, 'AB', fontsize=9)
            fig.savefig(self.doc)
        with pdf.open(self.doc) as doc:
            self.assertEqual(doc[0].get_fonts()[0][2], 'Type3')
        audit = print_check(self.doc, self.art)
        self.assertTrue(audit['ok'])
        self.assertEqual(audit['min_pt'], 9)
        self.assertIn('Type 3', str(audit['review']))

    def test_text_drift(self):
        self.draw(s='C')
        r = check(self.doc, self.art)
        self.assertTrue(r['ok'])
        self.assertIn('Extracted character counts differ', str(r['review']))
        self.assertEqual(r['svg_only'], {'B': 1})
        self.assertEqual(r['pdf_only'], {'C': 1})

    def test_svg_only_overlap(self):
        svg = b"""<svg xmlns="http://www.w3.org/2000/svg" width="120pt" height="80pt">
        <text x="32" y="24">Left</text><text x="35" y="30">Right</text></svg>"""
        self.assertTrue(screen_svg(svg)['svg_overlaps'])
        self.assertFalse(screen_svg(svg.replace(b'y="30"', b'y="60"'))['svg_overlaps'])

    def test_slanted_labels_separated_crowded_and_crossing(self):
        for angle in (35, -35, 45):
            for second_x, second_angle, warn in [(43, angle, False), (31, angle, True), (20, -angle, True)]:
                with self.subTest(angle=angle, x=second_x, second_angle=second_angle), pdf.open() as doc:
                    page = doc.new_page(width=180, height=180)
                    body = ''
                    for x, degrees in [(20, angle), (second_x, second_angle)]:
                        baseline = pdf.Point(x, 90)
                        page.insert_text(baseline, 'Quartz crystals', fontsize=8.5,
                                         morph=(baseline, pdf.Matrix(degrees)))
                        body += (f'<text x="{x}" y="90" transform="rotate({-degrees} {x} 90)" '
                                 'font-size="8.5">Quartz crystals</text>')
                    doc.save(self.doc)
                    self.art.write_text(f'<svg width="180pt" height="180pt">{body}</svg>', 'utf8')
                    result = check(self.doc, self.art)
                    self.assertTrue(result['ok'])
                    self.assertEqual(bool(result['overlaps']), warn)
                    self.assertEqual(bool(result['svg_overlaps']), warn)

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
