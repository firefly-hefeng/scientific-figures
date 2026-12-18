"""Content validation must block bad counts or locations, not an intentional common style."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import pymupdf as pdf

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import batch_review as batch


class BatchReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root/'review'

    def svg(self, body, name='F01'):
        path = self.root/(name+'.svg')
        path.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="50mm" '
            'viewBox="10 20 200 100">' + body + '</svg>', 'utf8')
        return path

    def plan(self, rows):
        source = self.root/'plan.json'
        source.write_text(json.dumps(rows, ensure_ascii=False), 'utf-8-sig')
        return source

    def test_caption_and_counts_are_independent(self):
        dots = ''.join(f'<path id="module-{n}" d="M {n+20} 30 L {n+21} 31"/>'
                       for n in range(43))
        path = self.svg(dots + '<path id="all-genes" d="M 70 30 L 71 31"/>')
        spec = dict(match='module-*', count=43, caption='caption.txt', phrase='圆为 {n} 个模块')
        caption = self.root/'caption.txt'
        caption.write_text('a，圆为 44 个模块。b，包含 43 个样本。', 'utf-8-sig')
        bad = batch.inspect_svg(path, [spec])
        self.assertEqual(bad['checks'][0]['observed'], 43)
        self.assertTrue(any('caption' in e for e in bad['errors']))
        bad = batch.inspect_svg(path, [dict(spec, count=44)])
        self.assertTrue(bad['errors'])
        self.assertNotEqual(bad['checks'][0]['expected'], bad['checks'][0]['observed'])
        caption.write_text('a，圆为 43 个模块。b，包含 44 个模块。', 'utf8')
        self.assertFalse(batch.inspect_svg(path, [spec])['errors'])

    def test_caption_number_boundaries(self):
        path = self.svg('<text id="item" x="45" y="31">sample</text>')
        check = dict(match='item', count=1, caption='caption.txt', phrase='Total {n}')
        for value, good in [('1.', True), ('1', True), ('1。', True), ('13', False), ('1.2', False)]:
            with self.subTest(value=value):
                (self.root/'caption.txt').write_text('Total '+value, 'utf8')
                self.assertEqual(not batch.inspect_svg(path, [check])['errors'], good)

    def test_panel_ancestor_and_physical_extent_are_separate(self):
        path = self.svg('<g id="c" transform="translate(20 10)">'
                        '<g transform="translate(2,1)"><g id="effect">'
                        '<path d="M 5 20 L 15 30"/></g></g></g><g id="d"/>')
        # Root vertices (27,31) and (37,41) become (8.5,5.5) and (13.5,10.5) mm.
        spec = dict(match='effect', count=1, panel='c', inside_mm=[8, 5, 14, 11])
        self.assertFalse(batch.inspect_svg(path, [spec])['errors'])
        for change in [dict(panel='d'), dict(panel='effect'), dict(inside_mm=[8, 5, 12, 11])]:
            with self.subTest(change=change):
                self.assertTrue(batch.inspect_svg(path, [dict(spec, **change)])['errors'])

    def test_empty_or_ambiguous_group_without_geometry_rule(self):
        mark = '<path d="M 30 35 L 60 35"/>'
        for content in ['', mark + mark, mark + '<rect width="6" height="7"/>',
                        '<defs>'+mark+'</defs>', '<text x="nan" y="32">A</text>',
                        '<text x="30" y="32">  </text>']:
            with self.subTest(content=content):
                path = self.svg('<g id="token">'+content+'</g>')
                result = batch.inspect_svg(path, [dict(match='token', count=1)])
                self.assertTrue(result['errors'])

    def test_two_ids_cannot_count_one_mark_twice_within_a_rule(self):
        path = self.svg('<g id="mark-group"><path id="mark-line" d="M 30 35 L 60 35"/></g>')
        self.assertTrue(batch.inspect_svg(path, [dict(match='mark-*', count=2)])['errors'])
        independent = [dict(match='mark-group', count=1),
                       dict(match='mark-line', count=1, panel='mark-group')]
        self.assertFalse(batch.inspect_svg(path, independent)['errors'])

    def test_hidden_ancestor_cannot_supply_a_mark(self):
        path = self.svg('<g style="display: none"><path id="token" d="M 30 35 L 60 35"/></g>')
        self.assertTrue(batch.inspect_svg(path, [dict(match='token', count=1)])['errors'])

    def test_marker_instances_need_local_geometry(self):
        defs = '<defs><path id="dot" d="M 0 0 L 2 0 L 1 2 Z"/></defs>'
        uses = ('<g xmlns:xlink="http://www.w3.org/1999/xlink" id="c" transform="translate(2 1)">'
                '<use id="mark-1" href="#dot" x="20" y="30"/>'
                '<use id="mark-2" xlink:href="#dot" x="30" y="34"/></g>')
        spec = dict(match='mark-*', count=2, panel='c', inside_mm=[6, 5, 11, 8])
        self.assertFalse(batch.inspect_svg(self.svg(defs+uses), [spec])['errors'])
        broken = uses.replace('#dot', '#absent', 1)
        self.assertTrue(batch.inspect_svg(self.svg(defs+broken), [spec])['errors'])

    def test_duplicate_and_nonrendered_ids(self):
        mark = '<path id="token" d="M 30 35 L 60 35"/>'
        for body in [mark + mark, '<defs>'+mark+'</defs>', '<clipPath>'+mark+'</clipPath>']:
            with self.subTest(body=body):
                path = self.svg(body)
                self.assertTrue(batch.inspect_svg(path, [dict(match='token', count=1)])['errors'])
        path = self.svg(mark)
        self.assertFalse(batch.inspect_svg(path, [dict(match='absent-*', count=0)])['errors'])

    def test_repeated_style_prompts_human_review(self):
        rows = []
        ink = '#3e608d'
        body = ''.join(f'<path id="sample-{key}" d="M 30 35 L 60 35" stroke="{ink}"/>'
                       for key in ['ci', 'cap0', 'cap1', 'value'])
        for i in range(3):
            path = self.svg(body, 'C0'+str(i+1))
            with pdf.open() as doc:
                page = doc.new_page(width=280, height=140)
                page.draw_line((25, 30), (55, 30))
                doc.save(path.with_suffix('.pdf'))
            rows.append(dict(svg=path.name, family='forest', question=['coverage', 'effect', 'effect'][i],
                             checks=[dict(match='sample-ci', count=1)]))
        source = self.plan(rows)
        result = batch.review(source, self.out)
        self.assertTrue(result['contracts_ok'])
        self.assertEqual(result['visual_review'], 'pending')
        self.assertEqual(result['checked_rules'], 3)
        self.assertEqual({x['signal'] for x in result['prompts']}, {'palette', 'family', 'interval_sets'})
        self.assertTrue(all(x['count'] == 3 for x in result['prompts']))
        self.assertTrue((self.out/result['sheets'][0]).read_bytes().startswith(b'\x89PNG'))
        saved = (self.out/'review.json').read_bytes()
        self.assertEqual(json.loads(saved), result)
        with self.assertRaises(ValueError):
            batch.review(source, self.out)
        self.assertEqual((self.out/'review.json').read_bytes(), saved)

    def test_missing_pdf_in_directory_mode_is_not_a_pass(self):
        path = self.svg('<text x="15" y="20">A</text>')
        before = path.read_bytes()
        result = batch.review(self.root, self.out)
        self.assertFalse(result['contracts_ok'])
        self.assertIn('PDF', str(result['figures'][0]['errors']))
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(result['checked_rules'], 0)

    def test_invalid_entries_and_missing_files(self):
        path = self.svg('<text x="15" y="20">A</text>')
        record = dict(svg=path.name)
        for rows in [[], [{}], [record, record], [dict(record, checks='auto')],
                     [dict(record, checks=[dict(match='*', count=True)])],
                     [dict(record, checks=[dict(match='*', count=1, phrase=None)])]]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                batch.review(self.plan(rows), self.out)
        self.assertFalse(self.out.exists())
        with self.assertRaises((OSError, ValueError)):
            batch.review(self.plan([dict(svg='not-found.svg')]), self.out)

    def cli(self, source):
        return subprocess.run([sys.executable, '-B', str(SCRIPTS/'batch_review.py'),
                               str(source), '--out', str(self.out)],
                              cwd=self.root, capture_output=True)

    def test_cli_empty_pdf_is_an_input_error(self):
        path = self.svg('<text x="15" y="20">A</text>')
        path.with_suffix('.pdf').write_bytes(b'')
        proc = self.cli(self.root)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn(b'error:', proc.stderr)
        self.assertNotIn(b'Traceback', proc.stderr)
        self.assertFalse((self.out/'review.json').exists())

    def test_cli_mismatch_exit_code(self):
        path = self.svg('<path id="dot" d="M 11 28 L 13 29"/>')
        with pdf.open() as doc:
            doc.new_page().insert_text((10, 20), 'Review')
            doc.save(path.with_suffix('.pdf'))
        source = self.plan([dict(svg=path.name, checks=[dict(match='dot', count=2)])])
        proc = self.cli(source)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads((self.out/'review.json').read_text('utf8'))
        self.assertFalse(report['contracts_ok'])
        self.assertEqual(report['figures'][0]['checks'][0]['observed'], 1)


if __name__ == '__main__':
    unittest.main()
