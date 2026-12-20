"""The same simulated project, one CLI process and one SVG per call."""
from hashlib import sha256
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
import series_review as series


class SeriesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.journal = self.root/series.DEFAULT
        self.counter = 0

    def fresh(self):
        self.counter += 1
        return self.root/f'proof-{self.counter}'

    def pair(self, name, kind='interval', size=9, radius=2.3):
        """No template, custom object IDs, or labels that disclose a chart type."""
        path = self.root/f'{name}.svg'
        objects = []
        with pdf.open() as doc:
            p = doc.new_page(width=240, height=140)
            p.insert_font(fontname='Sample', fontbuffer=pdf.Font('helv').buffer)
            p.insert_text((10,18), name, fontname='Sample', fontsize=size)
            for i in range(4):
                y = 42+22*i
                x = 80+21*i
                if kind == 'interval':
                    p.draw_line((x-25,y),(x+32,y))
                    p.draw_circle((x,y),radius,fill=(.1,.2,.3))
                    objects.append(f'<path d="M{x-25} {y}h57" stroke="black"/>'
                                   f'<circle cx="{x}" cy="{y}" r="{radius}"/>')
                else:
                    p.draw_rect((30,y-5,x,y+5),fill=(.1,.2,.3))
                    objects.append(f'<rect x="30" y="{y-5}" width="{x-30}" height="10"/>')
            doc.save(path.with_suffix('.pdf'))
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="240pt" height="140pt" '
                        f'viewBox="0 0 240 140"><text x="10" y="18" font-family="Nimbus Sans" '
                        f'font-size="{size}pt">{name}</text>'+''.join(objects)+'</svg>', 'utf8')
        return path

    def cli(self, *args, code=0, cwd=None):
        out = self.fresh()
        call = subprocess.run([sys.executable,'-B',str(SCRIPTS/'batch_review.py'),
                               *map(str,args),'--out',str(out)], cwd=cwd or self.root,
                              capture_output=True, timeout=30)
        self.assertEqual(call.returncode,code,(call.stdout,call.stderr))
        self.assertNotIn(b'Traceback',call.stderr)
        return out

    def request(self, name, **updates):
        design = dict(id=name, task='interval', question='What interval crosses zero?',
                      unit='Run', readout='Bounds in ms', family='interval', alternative='bar')
        design.update(updates)
        file = self.fresh().with_suffix('.json')
        file.write_text(json.dumps(design), 'utf-8-sig')
        return file

    def plan(self, name, **updates):
        return self.cli('--plan',self.request(name, **updates))/'plan.json'

    def load(self, path=None):
        return json.loads((path or self.journal).read_text('utf-8-sig'))

    def finish(self, svg, design, *args, code=0):
        folder = self.cli(svg,'--design',design,*args,code=code)
        return self.load(folder/'review.json')

    def test_soft_card_advice_and_named_export_coverage(self):
        choice = dict(reference='Local diverging scale', reason='Retain the measured endpoints',
                      colors={'Offset low':'#3E608D','Offset high':'#EAA558'},
                      export_names={'Offset low':'negative','Offset high':'positive'})
        plan = self.load(self.plan('Mixed',color=choice))
        self.assertEqual(len(plan['source_cards']),2)
        self.assertFalse(plan['color_issues'])
        design = plan['design']
        self.assertEqual(series.color_review(design)['manual_names'],list(choice['colors']))
        table = {'negative':'#3E608D', 'positive':'#EAA558', 'Unused':'#719AAC'}
        self.assertFalse(series.check_color([],design,exported=table))
        self.assertFalse(series.color_review(design,exported=table)['manual_names'])
        self.assertEqual(len(series.check_color([],design,exported=dict(table,negative='#EAA558'))),1)
        with self.assertRaises(ValueError):
            series.validate_color(dict(choice,export_names={'Offset low':'Offset high'}))

    def test_color_survives_process_change_and_checks_the_live_journal(self):
        def choice(ink):
            return dict(reference='Muted marker on paper',reason='Retain the same cohort ink',colors={'A':ink})
        def plate(name,ink):
            svg=self.pair(name)
            svg.write_text(svg.read_text('utf8').replace('<circle ',f'<circle fill="{ink}" '),'utf8')
            return svg
        a,b='#3E4F94','#257D8B'
        first=self.plan('One',color=choice(a))
        stale=self.plan('Two',color=choice(b))
        self.finish(plate('First',a),first)
        before=self.journal.read_bytes()
        changed=plate('Second',b)
        result=self.finish(changed,stale,code=1)
        self.assertIn('Colour changed',result['series']['errors'][0])
        self.finish(changed,self.plan('Two'),code=1)
        fresh=self.plan('Two',color=choice(a))
        self.assertEqual(self.load(fresh)['color_history'],{'A':a})
        self.finish(changed,fresh,code=1)
        self.assertEqual(before,self.journal.read_bytes())
        self.finish(plate('Third',a),fresh)
        self.assertEqual(self.load()['records'][1]['actual_inks'],[a])

    def test_one_per_process_two_preplanned_rounds_and_real_exception(self):
        p1 = self.plan('First')
        p2 = self.plan('Second')
        p3 = self.plan('Third')
        self.assertFalse(self.load(p3)['signals'])
        for name, p in [('One',p1),('Two',p2)]:
            report = self.finish(self.pair(name),p)
            self.assertEqual(report['series']['status'],'recorded')
            self.assertEqual(report['figures'][0]['geometry']['family'],'interval')
        f = self.pair('Three')
        saved = self.journal.read_bytes()
        res = self.finish(f,p3,code=1)
        self.assertTrue(res['contracts_ok'] and res['print_ok'])
        self.assertIn('recurring:interval',res['series']['signals'])
        self.assertEqual(saved,self.journal.read_bytes())
        self.finish(f,p3,'--keep','interval',code=1)
        self.finish(f,p3,'--keep','interval','--reason','The interval crossing zero is the primary result')
        self.assertEqual(len(self.load()['records']),3)
        self.assertIn('recurring:interval',self.load(self.plan('Fourth'))['signals'])

    def test_cosmetic_alternative_rejected_actual_switch_accepted(self):
        d = self.plan('F01', important=True)
        one = self.pair('One')
        style = self.pair('Recolor',radius=3.4)
        b = self.pair('Bars','bar')
        self.finish(one,d,code=1)
        result = self.finish(one,d,'--alternative',style,'--reason','Larger markers',code=1)
        self.assertIn('structure',result['series']['errors'][0])
        self.assertFalse(self.load()['records'])
        self.finish(one,d,'--alternative',b,code=1)
        result = self.finish(b,d,'--select','alternative','--alternative',one,
                             '--reason','The bars expose the zero baseline')
        self.assertEqual(result['series']['status'],'recorded')
        self.assertEqual(self.load()['records'][0]['families'],['bar'])
        self.assertEqual(len(result['figures']),1)
        self.assertEqual(result['visual_review'],'pending')

    def test_existing_pairs_untracked_and_explicit_start(self):
        for name in ['Old1','Old2','New']:
            new = self.pair(name)
        legacy = self.load(self.cli(new)/'review.json')
        self.assertIn('recurring:interval',legacy['series']['signals'])
        self.assertFalse(self.journal.exists())
        d = self.cli('--plan',self.request('New'),'--prior',self.root)/'plan.json'
        self.assertEqual(len(self.load(d)['recent']),2)
        self.finish(new,d,code=1)
        self.cli(new,code=1)
        self.cli(new,'--standalone')
        self.assertEqual(len(self.load(self.plan('Next'))['recent']),3)

    def test_default_initial_import_keeps_only_final_pairs_and_is_local(self):
        finals = self.root/'figures'
        finals.mkdir()
        for name in ['Round1','Round2','Round2-panel','Round3-draft']:
            f = self.pair(name)
            for path in [f, f.with_suffix('.pdf')]:
                path.rename(finals/path.name)
        plan = self.load(self.plan('Round3'))
        self.assertEqual({r['id'] for r in plan['recent']},{'Round1','Round2'})
        self.assertIn('recurring:interval', plan['signals'])
        other = self.cli('--plan', self.request('Round4'),'--series',self.root/'second.json')
        self.assertFalse(self.load(other/'plan.json')['recent'])

    def test_directory_can_use_unlabelled_vector_geometry(self):
        for name in ['One','Two','Three']:
            self.pair(name)
        result = batch.review(self.root, self.fresh())
        self.assertEqual({r['signal'] for r in result['prompts']},{'family','interval_sets'})
        self.assertFalse(self.journal.exists())

    def test_stable_ids_deduplicate_and_invalid_revisions_never_replace(self):
        d = self.plan('F01')
        f = self.pair('Good')
        self.finish(f,d)
        self.assertEqual(self.finish(f,d)['series']['status'],'unchanged')
        self.finish(f,self.plan('Copy'),code=1)
        self.assertEqual(len(self.load()['records']),1)
        self.assertEqual(self.load()['records'][0]['id'],'F01')
        d = self.plan('F01')
        self.assertEqual(self.load(d)['recent'],[])
        saved = self.journal.read_bytes()
        self.finish(self.pair('Tiny',size=6),d,code=1)
        self.assertEqual(saved,self.journal.read_bytes())
        self.finish(self.pair('Revised'),d)
        self.assertEqual(len(self.load()['records']),1)
        self.finish(self.pair('Older'),d,code=1)

    def test_scope_and_integrity(self):
        design = self.plan('X')
        other = self.root/'separate'/'history.json'
        self.cli('--plan',self.request('X'),'--series',other)
        self.cli(self.pair('Example'),'--design',design,'--series',other,code=2)
        self.assertEqual(self.load(other)['records'],[])
        design.write_text(design.read_text('utf8').replace('ms','km'),'utf8')
        self.cli(self.root/'Example.svg','--design',design,code=2)
        self.assertEqual(self.load()['records'],[])
        self.journal.write_text('corrupt','utf8')
        self.cli('--plan',self.request('Bad'),code=2)
        self.assertEqual(self.journal.read_text('utf8'),'corrupt')

    def test_adjustments_to_questions_and_panel_selection(self):
        panels = [dict(task=t, family='interval',question=q) for t,q in
                  [('amount','How much?'),('interval','What range?')]]
        d = self.plan('Report',panels=panels)
        self.assertIn('different-panel-tasks:interval',self.load(d)['signals'])
        self.assertIn('check-task-fit:amount/interval',self.load(d)['signals'])
        self.cli('--plan',self.request('Same',alternative='interval'),code=2)
        self.cli('--plan',self.request('Empty',question='  '),code=2)
        self.cli('--plan',self.request('Invalid',panels=[{}]),code=2)
        self.cli('--plan',self.request('BadTask',task='foo'),code=2)
        plan = self.plan('Mistyped',family='bar',task='amount',alternative='distribution')
        result = self.finish(self.pair('Unexpected'),plan,code=1)
        self.assertIn('unexpected-intervals',result['series']['signals'])
        self.finish(self.root/'Unexpected.svg',plan,'--keep','interval','--reason','wrong task',code=1)

    def test_explicit_series_paths_across_workdirs_and_lock(self):
        d = self.plan('Trial')
        with series.journal(self.journal):
            self.cli('--plan',self.request('Busy'),code=2)
        sub = self.root/'another-working-dir'
        sub.mkdir()
        self.cli(self.pair('One'),'--series',self.journal,'--design',d,cwd=sub)
        other = self.plan('Other',task='paired',family='paired')
        self.assertEqual(self.load(other)['recent'][0]['id'],'Trial')
        self.finish(self.pair('Two'),other,'--keep','comparable','--reason','No pairing precedent',code=1)

    def test_window_and_task_switch(self):
        history = [dict(id=str(j),digest=str(j),task='amount',families=['bar']) for j in range(20)]
        recent = series.recent(history,'19')
        self.assertEqual([r['id'] for r in recent],list(map(str,range(13,19))))
        design = self.load(self.request('A',task='change',family='bar',alternative='matrix'))
        self.assertIn('changed-task:bar',series.assess(design,recent[-1:]))
        self.assertFalse(series.assess(design,[]))

    def test_alternative_width_source_and_unit(self):
        first = self.pair('Trial')
        other = self.pair('Different','bar')
        d = self.plan('Trial', important=True)
        records = self.root/'lab-notebook'
        art = self.root/'figures'
        art.mkdir()
        for svg in [first, other]:
            for file in [svg, svg.with_suffix('.pdf')]:
                file.rename(art/file.name)
        def attach(name, data, unit):
            files = {e:sha256((art/f'{name}.{e}').read_bytes()).hexdigest() for e in ('svg','pdf')}
            report = dict(figures=files,unit=unit,source_sha256=sha256(data).hexdigest())
            (records/f'{name}-bars.json').write_text(json.dumps(report),'utf8')
        attach('Trial',b'data','mm')
        for data, unit in [(b'wrong','mm'),(b'data','kg')]:
            attach('Different',data,unit)
            r = self.finish(art/first.name,d,'--alternative',art/other.name,'--reason','Compare',code=1)
            self.assertEqual(r['series']['source_check'],'mismatch')
        attach('Different',b'data','mm')
        r = self.finish(art/first.name,d,'--alternative',art/other.name,'--reason','Compare')
        self.assertEqual(r['series']['source_check'],'matching-source-and-unit')
        alt = r['series']['alternative']
        alt['print']['print_width_mm'] += 20
        result = series.decide(self.load(),series.read_plan(d),r['figures'][0],alt,reason='Compare')
        self.assertTrue(any('width' in s for s in result['errors']))

    def test_range_summary_is_not_a_forest(self):
        for kind in ['matrix','distribution','bar','flow']:
            evidence = dict(family=kind,horizontal_intervals=5)
            self.assertNotIn('interval',series.families(None,evidence))

    def test_repeated_support_does_not_displace_new_primary(self):
        panel = dict(task='amount', family='bar', question='How many participants contributed?')
        history = []
        for task, family in [('survival','survival'), ('diagnostic','roc'), ('spatial','spatial')]:
            design = self.load(self.request(task, task=task, family=family, panels=[panel]))
            series.validate(design)
            evidence = dict(family='bar', horizontal_intervals=0)
            self.assertFalse(series.assess(design, history, evidence))
            history.append(dict(id=task, task=task, families=series.families(design, evidence),
                                **series.roles(design, evidence)))
        amount = self.load(self.request('New', task='amount', family='bar', alternative='distribution'))
        result = series.planning(amount, history)
        self.assertEqual(result['support_history']['bar'], ['survival','diagnostic','spatial'])
        self.assertNotIn('bar', result['main_history'])
        self.assertFalse(series.assess(amount, history))
        self.assertFalse(series.assess(amount, history, evidence))

    def test_optional_reference_index_is_advisory_and_local(self):
        path = self.root/'local-library.json'
        view = series.consider('change',self.journal)
        self.assertNotIn('local_library',batch.reference_hint(view,batch.local_library(path)))
        def write(name, note='Shared baseline and counts'):
            path.write_text(json.dumps(dict(directory='not-mounted',plates={name:note})),'utf8')
        write('Example/Panel 3.png')
        preview = batch.reference_hint(view,batch.local_library(path))
        self.assertIn('Example/Panel 3.png',preview['local_library']['plates'])
        self.assertFalse(self.journal.exists())
        for filename in ('../not.png', '/a.png', 'C:\\a.png', 'x/../test.png', 'test.txt'):
            write(filename)
            with self.assertRaises(ValueError): batch.local_library(path)
        write('ok.pdf', [])
        with self.assertRaises(ValueError): batch.local_library(path)

    def test_consider_is_read_only_and_respects_project_scope(self):
        def consider(*args, code=0):
            call = subprocess.run([sys.executable, '-B', str(SCRIPTS/'batch_review.py'),
                                   '--consider', 'distribution', *map(str,args)], cwd=self.root,
                                  capture_output=True, timeout=30)
            self.assertEqual(call.returncode, code, (call.stdout, call.stderr))
            if code == 0:
                return json.loads(call.stdout)
        empty = consider()
        self.assertEqual(empty['task'], 'distribution')
        self.assertEqual(empty['main_history'], {})
        self.assertIn('ecdf',empty['suggestions'])
        self.assertIn('ecdf',series.consider('change')['suggestions'])
        targets = series.consider('threshold',self.journal)
        self.assertIn('ties',targets['comparison'])
        self.assertIn('ecdf',targets['suggestions'])
        self.assertIn('distribution',targets['suggestions'])
        self.assertEqual(empty['recent_choices'], [])
        self.assertIn('reference',empty['reference_check'])
        self.assertFalse(list(self.root.iterdir()))
        for extra in [('--out','new'), ('--plan','input.json'), ('--standalone',),
                      ('--select','primary'), ('source.svg',), ('--design','stale.json')]:
            consider(*extra, code=2)
        self.assertFalse(list(self.root.iterdir()))
        finals = self.root/'figures'
        finals.mkdir()
        art = self.pair('Previous')
        for file in art, art.with_suffix('.pdf'):
            file.rename(finals/file.name)
        self.assertEqual(consider()['main_history'], {'interval':['Previous']})
        self.assertFalse(self.journal.parent.exists())
        custom = self.root/'other/history.json'
        self.assertFalse(consider('--series',custom)['main_history'])
        self.assertEqual(consider('--prior',finals,'--series',custom)['main_history'], {'interval':['Previous']})
        self.assertFalse(custom.parent.exists())
        with series.journal(self.journal, create=True) as book:
            book['records'].append(dict(id='A',digest='a',families=['bar','matrix'], primary='matrix',
                                        support=['bar'], observed='matrix', color=dict(
                                            reference='Local plate',reason='Labels match',colors={'甲':'#257D8B'})))
        before = self.journal.read_bytes(), self.journal.stat().st_mtime_ns
        with series.journal(self.journal):
            result = consider()
            self.assertEqual(result['color_history'], {'甲':'#257D8B'})
            self.assertEqual(result['main_history'], {'matrix':['A']})
            self.assertEqual(result['support_history'], {'bar':['A']})
            self.assertEqual(result['recent_choices'], [dict(id='A',primary='matrix',observed='matrix',reference='Local plate')])
        self.assertEqual(before, (self.journal.read_bytes(), self.journal.stat().st_mtime_ns))

    def test_observed_bars_survive_a_semantic_rename_across_calls(self):
        first = self.plan('First', task='change', family='waterfall', alternative='paired')
        self.finish(self.pair('Before','bar'), first)
        original = self.load()['records'][0]
        self.assertEqual((original['primary'], original['support'], original['observed']), ('waterfall', [], 'bar'))
        second = self.plan('Second', task='amount', family='bar', alternative='distribution')
        plan = self.load(second)
        self.assertEqual(plan['main_history']['bar'], ['First'])
        self.assertEqual(plan['suggestions'][0], 'distribution')
        self.assertIn('changed-task:bar', plan['signals'])
        self.assertTrue(plan['comparison'])
        # A renamed second bar can be caught only once the artwork has been measured.
        renamed = self.plan('Second', task='distribution', family='distribution', alternative='ecdf')
        self.assertFalse(self.load(renamed)['signals'])
        proof = self.finish(self.pair('After','bar'), renamed, code=1)
        self.assertIn('changed-task:bar', proof['series']['signals'])
        self.assertEqual(len(self.load()['records']), 1)

    def test_distinct_questions_sharing_primitives_and_comparable_exception(self):
        history = [dict(id='F01', primary='survival', observed='line', task='survival', families=['line','survival'])]
        for task, family in [('diagnostic','roc'), ('distribution','ecdf'), ('distribution','density'),
                             ('diagnostic','calibration'), ('agreement','agreement'), ('spatial','spatial')]:
            design = self.load(self.request('F02', task=task, family=family))
            series.validate(design)
            self.assertFalse(series.assess(design, history, dict(family='line',horizontal_intervals=0)))
        self.assertEqual(set(series.COMPARISON), set(series.TASKS))
        self.finish(self.pair('X','bar'), self.plan('X', task='amount', family='bar', alternative='distribution'))
        self.finish(self.pair('Y','bar'), self.plan('Y', task='amount', family='bar', alternative='distribution'),
                    '--keep', 'comparable', '--reason', 'Same eligible cohort counts in both study periods')
        last = self.load(self.plan('Z', task='amount', family='bar', alternative='distribution'))
        self.assertEqual(last['main_history']['bar'], ['X','Y'])
        self.assertIn('recurring:bar', last['signals'])
        self.assertEqual(last['suggestions'][0], 'bar')


if __name__ == '__main__':
    unittest.main()
