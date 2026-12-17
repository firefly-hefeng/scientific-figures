"""Regression controls for semantic color, recoloring, strokes, and proofs."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import pymupdf as pdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from style_guard import check, paint_only_digest
from layout_guard import screen
from proof_colors import render, simulate

SVG = b"""<svg viewBox="0 0 60 70" xmlns="http://www.w3.org/2000/svg">
 <g id="band"><path style="fill:#257d8b;stroke:black;stroke-width:0.5;stroke-dasharray:2.1,1.68"
 d="M 3 1 L 3 4 L 8 4 Z"/></g>
 <text id="index" x="3" y="22" style="font-weight:700;font-size:8px">a</text>
</svg>"""
SPEC = dict(palette='Estuary', labels={'a': 1}, numbers=0,
            appearance={'band': {'fill': '#257D8B', 'stroke': '#000000', 'stroke-width': .5,
                                  'stroke-dasharray': [2.1, 1.68]},
                        'index': {'font-size': 8, 'font-weight': 700}})


class Finishing(unittest.TestCase):
    def test_same_card_wrong_ink_or_width(self):
        self.assertEqual(check(SVG, SPEC)['appearance_verified'], 2)
        legacy = {k: v for k, v in SPEC.items() if k != 'appearance'}
        for x, y in [(b'#257d8b', b'#68BED9'), (b'0.5', b'1.3'), (b'2.1,1.68', b'3,2'),
                     (b'8px', b'6px'), (b'700', b'400')]:
            bad = SVG.replace(x, y)
            self.assertTrue(check(bad, legacy)['ok'])
            self.assertFalse(check(bad, SPEC)['ok'])
            self.assertEqual(check(bad, SPEC)['appearance_verified'], 1)

    def test_ambiguous_targets_and_invalid_values(self):
        for value in [False, None, float('nan'), -1, '0.5pt', [.5]]:
            spec = copy.deepcopy(SPEC)
            spec['appearance']['band']['stroke-width'] = value
            self.assertFalse(check(SVG, spec)['ok'])
        for bad in [SVG.replace(b'<path ', b'<path/><path '),
                    SVG.replace(b'<path ', b'<path fill="#68BED9" '),
                    SVG.replace(b'<path ', b'<path transform="scale(2)" '),
                    SVG.replace(b'id="band"', b'id="other"'),
                    SVG.replace(b'</svg>', b'<path id="index"/></svg>')]:
            self.assertFalse(check(bad, SPEC)['ok'])
        self.assertEqual(check(SVG, SPEC, partial=True)['appearance_verified'], 0)

    def test_layout_preservation(self):
        key = paint_only_digest(SVG)
        self.assertEqual(key, paint_only_digest(SVG.replace(b'#257d8b', b'#68BED9')))
        for a, b in [(b'L 3 4', b'L 3 5'), (b'0.5', b'0.51'), (b'8px', b'9px'),
                     (b'#257d8b', b'none'), (b'>a<', b'>b<'), (b'#257d8b', b'#000000')]:
            self.assertNotEqual(key, paint_only_digest(SVG.replace(a, b)))
        with self.assertRaises(ValueError):
            paint_only_digest(SVG.replace(b'index', b'band'))

    def test_recolored_marker_hashes_preserve_references(self):
        src = b"""<svg><defs><path id="m1234567890" d="M 1 1 L 2 2"/>
        <path id="m1234567891" d="M 1 1 L 3 3"/></defs>
        <use href="#m1234567890" fill="#257d8b"/></svg>"""
        alt = src.replace(b'm1234567890', b'mabcd123456').replace(b'#257d8b', b'#68BED9')
        self.assertEqual(paint_only_digest(src), paint_only_digest(alt))
        misdirected = alt.replace(b'#mabcd123456', b'#m1234567891')
        self.assertNotEqual(paint_only_digest(src), paint_only_digest(misdirected))

    def test_axis_through_label(self):
        with pdf.open() as doc:
            page = doc.new_page(width=80, height=80)
            page.insert_text((15, 20), '11.06', fontsize=8)
            page.draw_line((3, 30), (71, 30))
            self.assertFalse(screen(page)[1]['line_crossings'])
            page.draw_line((3, 17), (71, 17))
            self.assertEqual(screen(page)[1]['line_crossings'][0]['span']['text'], '11.06')

    def test_proofs_do_not_replace_art(self):
        sample = np.array([[[0, 0, 0], [255, 255, 255], [0, 160, 80]]], dtype=np.uint8)
        gray = simulate(sample, 'gray')
        np.testing.assert_array_equal(gray[:, :2], sample[:, :2])
        np.testing.assert_array_equal(gray[:, :, 0], gray[:, :, 1])
        with tempfile.TemporaryDirectory() as directory, pdf.open() as doc:
            root = Path(directory)
            doc.new_page(width=72, height=36)
            f = root / 'plate.pdf'
            doc.save(f)
            original = f.read_bytes()
            info = render(f, root / 'proof')
            self.assertEqual(info['width_px'], 144)
            self.assertEqual(set(info['proofs']), {'color', 'gray'})
            self.assertEqual(original, f.read_bytes())


if __name__ == '__main__':
    unittest.main()
