"""Regression controls for semantic color, recoloring, strokes, and proofs."""
import copy
from importlib.util import find_spec
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import pymupdf as pdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from style_guard import check, paint_only_digest
from layout_guard import screen
from proof_colors import render, simulate, vector_inks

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
    def test_vector_inks_include_hollow_symbols_and_separate_text(self):
        with tempfile.TemporaryDirectory() as directory, pdf.open() as doc:
            p = doc.new_page(width=200, height=100)
            p.draw_rect((5, 5, 20, 20), color=(1, 0, 0), fill=(.5, .25, .75), fill_opacity=.5)
            p.draw_circle((50, 15), 10, color=(0, 0, 1), fill=None)
            p.draw_line((20, 42), (128, 42), color=(.5, .5, .5))
            p.draw_line((20, 45), (128, 45), color=(.2, .4, .6), stroke_opacity=.5)
            p.insert_text((20, 70), 'open', color=(0, 1, 0), render_mode=1)
            p.insert_text((70, 70), 'label', color=(.2, .8, 1), fill_opacity=.5)
            p.insert_text((120, 70), 'hide', color=(1, 0, 1), render_mode=3)
            p.insert_text((120, 90), '   ', color=(0, 1, 1))
            p.set_rotation(270)
            source = Path(directory)/'inks.pdf'
            doc.save(source)
            original = source.read_bytes()
            result = vector_inks(source)
            self.assertEqual(result['fills'], ['#8040BF'])
            self.assertEqual(result['strokes'], ['#0000FF', '#336699', '#808080', '#FF0000'])
            self.assertEqual(result['inks'], sorted(result['fills'] + result['strokes']))
            self.assertEqual(result['translucent'], ['#336699', '#8040BF'])
            self.assertEqual(result['text_inks'], ['#00FF00', '#33CCFF'])
            self.assertEqual(result['translucent_text'], ['#33CCFF'])
            self.assertNotIn('pixel_counts', result)
            proof = vector_inks(source, pixel_dpi=300)
            self.assertEqual(proof['inks'], result['inks'])
            self.assertGreater(proof['pixel_counts']['#0000FF'], 0)
            self.assertIn('#8040BF', proof['unconfirmed'])
            self.assertEqual(proof, json.loads(json.dumps(proof)))
            self.assertEqual(original, source.read_bytes())

    def test_vector_inks_nested_clips_singletons_and_overpainting(self):
        with tempfile.TemporaryDirectory() as directory, pdf.open() as doc, pdf.open() as plate:
            inner = doc.new_page(width=170, height=110)
            # A round cap at zero length paints a dot. Butt and square caps paint nothing.
            for x, cap, rgb in [(7, 0, (1, 0, 1)), (15, 2, (1, 0, 0)), (24, 1, (0, 1, 0))]:
                inner.draw_line((x, 14), (x, 14), color=rgb, lineCap=cap, width=4)
            inner.draw_line((36, 20), (80, 20), color=(0, 0, 1))
            inner.draw_polyline([(5, 10), (22, 25), (39, 40)], color=None, fill=(.4, .2, .2))
            inner.draw_rect((120, 30, 140, 60), color=None, fill=(.3, .2, .1))
            inner.draw_rect((20, 70, 38, 90), color=(1, 0, 0), fill=(0, 0, 1),
                            stroke_opacity=0, fill_opacity=0)
            p = plate.new_page(width=260, height=180)
            p.show_pdf_page(pdf.Rect(10, 10, 130, 130), doc, 0, clip=pdf.Rect(0, 0, 100, 100))
            p.draw_rect((30, 30, 60, 40), color=None, fill=(1, 1, 0))
            p.draw_rect((29, 29, 61, 41), color=None, fill=(1, 1, 1))
            p.draw_rect((152, 38, 192, 90), color=None, fill=(.11, .33, .66))
            p.draw_rect((300, 5, 310, 20), color=None, fill=(.99, .55, .66))
            p.set_rotation(90)
            source = Path(directory)/'nested.pdf'
            plate.save(source)
            proof = vector_inks(source, pixel_dpi=300)
            self.assertEqual(proof['inks'], ['#0000FF', '#00FF00', '#1C54A8', '#FFFF00'])
            self.assertGreater(proof['pixel_counts']['#00FF00'], 0)
            self.assertIn('#FFFF00', proof['unconfirmed'])

    def test_vector_inks_validate_proof_request_and_input(self):
        with tempfile.TemporaryDirectory() as directory, pdf.open() as doc:
            doc.new_page()
            doc.new_page()
            source = Path(directory)/'two.pdf'
            doc.save(source)
            with self.assertRaisesRegex(ValueError, 'single-page'):
                vector_inks(source)
            for invalid in (True, 10, 601, 120.5):
                with self.assertRaisesRegex(ValueError, 'dpi'):
                    vector_inks(source, pixel_dpi=invalid)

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
            self.assertEqual(info['advice']['text']['checked_glyphs'], 0)
            self.assertEqual(info['advice']['fills']['colors'], [])
            self.assertEqual(original, f.read_bytes())

    def test_contrast_samples_rotated_page_and_rejects_ambiguous_background(self):
        with tempfile.TemporaryDirectory() as directory, pdf.open() as doc:
            root = Path(directory)
            p = doc.new_page(width=180, height=100)
            p.draw_rect((5, 5, 100, 28), color=None, fill=(.2, .2, .2))
            p.insert_text((10, 20), 'bad', color=(0, 0, 0))
            p.insert_text((55, 20), 'ok', color=(1, 1, 1))
            p.insert_text((15, 50), 'ok', color=(0, 0, 0))
            p.insert_text((55, 50), 'hidden', color=(1, 1, 1), render_mode=3)
            # One large letter over two equal-sized patches has no dominant background.
            p.draw_rect((5, 60, 10+pdf.get_text_length('M', fontsize=20)/2, 95),
                        color=None, fill=(.1, .2, .3))
            p.insert_text((10, 81), 'M', fontsize=20)
            p.insert_text((50, 81), 'X', color=(.1, .1, .1))
            p.draw_rect((40, 60, 100, 90), fill=(.2, .2, .2))
            p.set_rotation(90)
            source = root / 'contrast.pdf'
            doc.save(source)
            info = render(source, root / 'proof', dpi=48)
            check = info['advice']['text']
            self.assertEqual(check['checked_glyphs'], 7)
            self.assertEqual(check['uncertain_glyphs'], 2)
            self.assertEqual(check['low_contrast_spans'], 1)
            example, = check['examples']
            self.assertEqual((example['ink'], example['background']), ('#000000', '#333333'))
            self.assertAlmostEqual(example['ratio'], 1.66, places=2)
            self.assertEqual(json.loads((root/'proof/contrast-proof.json').read_text('utf8')), info)
            self.assertEqual(render(source, root/'proof', dpi=180)['advice'], info['advice'])

    def test_ink_pairs_exclude_outlines_tiny_marks_and_hidden_fills(self):
        with tempfile.TemporaryDirectory() as directory, pdf.open() as doc:
            root = Path(directory)
            p = doc.new_page(width=160, height=68)
            p.draw_rect((5, 5, 64, 50), fill=(1, 0, 0))
            p.draw_rect((73, 5, 132, 50), fill=(0, 150/255, 0))
            p.draw_rect((138, 5, 156, 50), fill=(0, 1, 1))
            p.draw_rect((138, 5, 156, 50), fill=(1, 1, 1))
            p.draw_line((3, 55), (145, 55), color=(0, 0, 1), width=1)
            for x in range(4, 148, 4):
                p.draw_circle((x, 61), 1, fill=(1, 0, 1), color=None)
            source = root/'pair.pdf'
            doc.save(source)
            original = source.read_bytes()
            fills = render(source, root/'proof')['advice']['fills']
            pair = {'#FF0000', '#009600'}
            self.assertEqual(set(fills['colors']), pair)
            self.assertEqual(set(fills['pairs']), {'gray'})
            self.assertEqual(fills['pairs']['gray']['near_pairs'], 1)
            example, = fills['pairs']['gray']['closest']
            self.assertEqual(set(example['colors']), pair)
            self.assertLessEqual(example['max_channel_gap'], 3)
            self.assertEqual(original, source.read_bytes())

    @unittest.skipUnless(find_spec('colorspacious'), 'Optional CVD proof package')
    def test_ink_pairs_cover_requested_simulations(self):
        with tempfile.TemporaryDirectory() as directory, pdf.open() as doc:
            root = Path(directory)
            p = doc.new_page(width=100, height=46)
            p.draw_rect((2, 2, 37, 44), fill=(0, 0, 1))
            p.draw_rect((45, 2, 80, 44), fill=(1, 1, 0))
            source = root/'cvd.pdf'
            doc.save(source)
            info = render(source, root/'proof', cvd=True)
            pairs = info['advice']['fills']['pairs']
            self.assertEqual(set(pairs), {'gray', 'protanomaly', 'deuteranomaly'})
            self.assertTrue(all(result['near_pairs'] == 0 for result in pairs.values()))
            self.assertEqual(set(info['proofs']), set(pairs) | {'color'})


if __name__ == '__main__':
    unittest.main()
