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

    def test_private_board_is_complete_unranked_and_does_not_change_the_index(self):
        from PIL import Image
        from hashlib import sha256
        lib = dict(directory=str(self.root), plates={}, swatches={})
        for i,card in enumerate(batch.palettes):
            file = self.root/f'{i+1}.png'
            Image.new('RGB',(9,12),(i,22,33)).save(file)
            lib['plates'][file.name] = f'Panel {i}'
            lib['swatches'][file.name] = dict(card=card,sha256=sha256(file.read_bytes()).hexdigest())
        hint = batch.reference_hint({},lib)['local_library']
        first = hint['swatches']['1.png']
        self.assertEqual(first['panel'],'Panel 0')
        first['originals'].clear()
        hint['plates'].clear()
        self.assertEqual(len(batch.palettes[first['card']]),6)
        self.assertEqual(len(lib['plates']),8)
        expected = sorted(batch.palettes)
        for name in ['direct','reverse']:
            dest = self.root/(name+'.png')
            self.assertEqual(batch.reference_board(lib,dest),expected)
            with Image.open(dest) as im:
                self.assertEqual(im.size,(1440,768))
                for i,card in enumerate(expected):
                    for j,ink in enumerate(batch.palettes[card]):
                        for dx,dy in [(15,322),(6,361),(19,361),(40,357),(40,365)]:
                            actual = im.getpixel((360*(i%4)+10+dx+57*j,384*(i//4)+dy))
                            self.assertEqual(bytes(actual),bytes.fromhex(ink[1:]))
            lib['swatches'] = dict(reversed(list(lib['swatches'].items())))
        self.assertEqual((self.root/'direct.png').read_bytes(),dest.read_bytes())
        with self.assertRaises(ValueError):
            batch.reference_board(lib,dest)
        file.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'Changed reference'):
            batch.reference_board(lib,self.root/'changed.png')
        self.assertFalse((self.root/'changed.png').exists())
        with self.assertRaises(ValueError):
            batch.reference_board(None,self.root/'empty.png')

    def test_short_reference_filename_is_not_a_suffix(self):
        lib = dict(swatches={'group/1.jpg': dict(card='Estuary',sha256='1'*64)})
        def find(label):
            return batch.plan_reference(None,lib,dict(color=dict(reference=label)))
        self.assertIsNone(find('11.jpg A'))
        self.assertIsNone(find('Panel1.jpg'))
        self.assertIsNone(find('1.jpg.png'))
        self.assertEqual(find('group/1.jpg, panel A')['card'],'Estuary')
        self.assertEqual(find('参见1.jpg图D')['card'],'Estuary')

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

    def test_reference_sheet_is_local_and_does_not_replace_visual_review(self):
        art = self.svg('<text x="30" y="40">A</text>')
        with pdf.open() as doc:
            page = doc.new_page(width=280, height=140)
            page.insert_text((25,30),'A')
            doc.save(art.with_suffix('.pdf'))
            image = self.root/'sample.png'
            page.get_pixmap().save(image)
        before = art.read_bytes(), art.with_suffix('.pdf').read_bytes()
        result = batch.review(art, self.out, reference=image, standalone=True)
        self.assertEqual(result['reference']['file'], image.name)
        self.assertTrue((self.out/result['reference']['sheet']).is_file())
        self.assertEqual(result['visual_review'], 'pending')
        self.assertEqual(before,(art.read_bytes(),art.with_suffix('.pdf').read_bytes()))
        self.assertFalse(batch.repeats([dict(id=str(i),palette='Example') for i in range(3)]))
        with self.assertRaises(ValueError):
            batch.review(art,self.root/'bad',reference=art.with_suffix('.pdf'),standalone=True)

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
        self.assertEqual({x['signal'] for x in result['prompts']}, {'family', 'interval_sets'})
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

    def test_relabelled_bars_prompt_an_artwork_check(self):
        entries = [dict(id=str(i), family=name, geometry={'family':'bar'}) for i,name in
                   enumerate(('change','distribution','amount'))]
        self.assertEqual(batch.repeats(entries), [dict(signal='observed', value='bar',
                         figures=['0','1','2'], count=3, questions=[])])
        self.assertFalse(batch.repeats(entries[:2]))
        for entry in entries:
            entry['family'] = 'bar'
        self.assertEqual([p['signal'] for p in batch.repeats(entries)], ['family'])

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

    def specimen(self, name='Quartz', size=9, family='Nimbus Sans', crossing=False):
        # An independent pair made without the drawing templates. Use the CFF
        # program included in PyMuPDF so this also works without OS fonts.
        points = [(32, 68), (80, 39), (116, 57), (158, 44)]
        body = '<polyline points="32,68 80,39 116,57 158,44" fill="none" stroke="black"/>'
        body += (f'<text x="32" y="96" font-size="{size*2/batch.PT}" '
                 f'font-family="{family}">Pore width (nm)</text>')
        svg = self.svg(body, name)
        with pdf.open() as doc:
            page = doc.new_page(width=100*batch.PT, height=50*batch.PT)
            page.insert_font(fontname='Sample', fontbuffer=pdf.Font('helv').buffer)
            page.draw_polyline([((x-10)*batch.PT/2, (y-20)*batch.PT/2) for x, y in points])
            x, y = 11*batch.PT, 38*batch.PT
            if crossing:
                page.draw_line((0, y-3), (250, y-3))
                page.draw_rect((x-3, y-12, x+95, y+5), color=None, fill=(1, 1, 1))
            page.insert_text((x, y), 'Pore width (nm)', fontname='Sample', fontsize=size)
            doc.save(svg.with_suffix('.pdf'))
        return svg

    def cli(self, source, *args):
        return subprocess.run([sys.executable, '-B', str(SCRIPTS/'batch_review.py'),
                               str(source), '--out', str(self.out), *args],
                              cwd=self.root, capture_output=True)

    def test_single_pair_cli_and_visual_warnings(self):
        svg = self.specimen(crossing=True)
        proc = self.cli(svg, '--strict-print', '--print-width-mm', '90', '--fonts', 'Nimbus Sans')
        self.assertEqual(proc.returncode, 0, (proc.stdout, proc.stderr))
        self.assertIn(b'8.1 pt', proc.stdout)
        saved = json.loads((self.out/'review.json').read_text('utf8'))
        self.assertTrue(saved['print_ok'])
        self.assertEqual(saved['visual_review'], 'pending')
        audit = saved['figures'][0]['print']
        self.assertEqual((audit['source_min_pt'], audit['min_pt']), (9, 8.1))
        self.assertIn('line_crossings', str(audit['review']))
        self.assertFalse(audit['errors'])

    def test_strict_print_after_scaling_does_not_change_content_status(self):
        svg = self.specimen()
        for strict in (False, True):
            with self.subTest(strict=strict):
                self.out = self.root/str(strict)
                opt = ['--strict-print'] if strict else []
                proc = self.cli(svg, '--print-width-mm', '50', *opt)
                self.assertEqual(proc.returncode, int(strict), proc.stderr)
                saved = json.loads((self.out/'review.json').read_text('utf8'))
                self.assertTrue(saved['contracts_ok'])
                self.assertFalse(saved['print_ok'])
                audit = saved['figures'][0]['print']
                self.assertEqual((audit['scale'], audit['min_pt']), (.5, 4.5))
                self.assertTrue(audit['small'])
                self.assertIn(b'print error:', proc.stdout)

    def test_explicit_plan_overrides_and_family_substitution(self):
        a = self.specimen(size=8)
        b = self.specimen('Zircon', size=7.99)
        c = self.specimen('Calcite', family='Arial')
        plan = self.plan([dict(svg=a.name, print_width_mm=100, min_pt=8, fonts=['Nimbus Sans']),
                          dict(svg=b.name, print_width_mm=100, fonts=['Nimbus Sans']),
                          dict(svg=c.name, print_width_mm=100)])
        report = batch.review(plan, self.out, print_width_mm=50, fonts=['Arial'])
        self.assertEqual(json.loads((self.out/'review.json').read_text('utf8')), report)
        x, y, z = [r['print'] for r in report['figures']]
        self.assertTrue(x['ok'], x)
        self.assertFalse(y['ok'])
        self.assertEqual(y['min_pt'], 7.99)
        self.assertIn('Unexpected PDF font', str(z['errors']))
        self.assertIn('substitution', str(z['review']))

    def test_invalid_print_spec_cannot_disable_audit(self):
        svg = self.specimen()
        for spec in [dict(min_pt=0), dict(min_pt=None), dict(min_pt=True),
                     dict(print_width_mm=float('nan')), dict(print_width_mm=-1),
                     dict(fonts='Arial'), dict(fonts=[]), dict(fonts=[' ']), dict(fonts=[3])]:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                batch.review(self.plan([dict(svg=svg.name, **spec)]), self.out)
        self.assertFalse(self.out.exists())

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
