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

    def pair(self, name, kind='interval', size=9, radius=2.3, ink='#000000'):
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
                    p.draw_circle((x,y),radius,fill=tuple(v/255 for v in bytes.fromhex(ink[1:])))
                    objects.append(f'<path d="M{x-25} {y}h57" stroke="black"/>'
                                   f'<circle cx="{x}" cy="{y}" r="{radius}"/>')
                else:
                    p.draw_rect((30,y-5,x,y+5),fill=tuple(v/255 for v in bytes.fromhex(ink[1:])))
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
            svg=self.pair(name, ink=ink)
            svg.write_text(svg.read_text('utf8').replace('<circle ',f'<circle fill="{ink}" '),'utf8')
            return svg
        a,b='#3E4F94','#257D8B'
        first=self.plan('One',color=choice(a))
        stale=self.plan('Two',color=choice(b))
        self.assertEqual(self.load(stale)['color_context']['new_roles'], {'A': b})
        self.finish(plate('First',a),first)
        before=self.journal.read_bytes()
        changed=plate('Second',b)
        result=self.finish(changed,stale,code=1)
        self.assertIn('Colour changed',result['series']['errors'][0])
        self.assertEqual(result['series']['color_context']['changed_roles'], {'A': {'from': a, 'to': b}})
        self.finish(changed,self.plan('Two'),code=1)
        fresh=self.plan('Two',color=choice(a))
        self.assertEqual(self.load(fresh)['color_history'],{'A':a})
        self.finish(changed,fresh,code=1)
        self.assertEqual(before,self.journal.read_bytes())
        final = self.finish(plate('Third',a),fresh)['series']['color_context']
        self.assertEqual(final, self.load(fresh)['color_context'])
        self.assertEqual(final['inherited_roles'], {'A': a})
        self.assertFalse(final['repeated_sets'])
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

    def test_palette_handoff_to_named_renderers(self):
        from palettes import named_colors
        choice = dict(reference='panel c',reason='paired exposures',
                      colors={'intervention':'#dca7eb','control':'#A0D0D0'},
                      export_names={'intervention':'Active'})
        plan = self.cli('--plan',self.request('Dose',color=choice))
        key = named_colors(plan/'colors.json',['control','Active'])
        self.assertEqual(key['colors'],{'Active':'#DCA7EB','control':'#A0D0D0'})
        mono = self.cli('--plan',self.request('Mono'))
        self.assertFalse((mono/'colors.json').exists())
        choice['colors']['control']='#DCA7EB'
        shared = self.cli('--plan',self.request('Shared',color=choice))
        self.assertFalse((shared/'colors.json').exists())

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

    def test_reference_card_bound_to_actual_bytes_and_plan(self):
        from unittest.mock import patch
        from PIL import Image
        ref = self.root/'data.png'
        Image.new('RGB',(80,40),'white').save(ref)
        digest = sha256(ref.read_bytes()).hexdigest()
        attrs = dict(card='Porcelain',sha256=digest)
        catalog = dict(directory='gallery',plates={'Q/data.png':'a-b'},
                       swatches={'Q/data.png':attrs})
        index = self.root/'local-library.json'
        index.write_text(json.dumps(catalog),'utf8')
        library = batch.local_library(index)
        hint = batch.reference_hint({},library)
        self.assertIn('#92B4C8',hint['local_library']['swatches']['Q/data.png']['originals'])
        self.assertEqual(library,catalog)
        other = self.root/'copy.png'
        other.write_bytes(ref.read_bytes())
        bound = batch.plan_reference(other,library,{})
        self.assertEqual(bound['card'],'Porcelain')
        changed = dict(reference='data.png a-b',reason='Threshold',colors={'A':'#4A5F7E'})
        bad = self.request('Bad',color=changed)
        hinted = batch.plan_reference(None,library,self.load(bad))
        self.assertEqual(hinted['sha256'],digest)
        before = series.prepare(bad,self.fresh(),self.journal,reference=bound)
        self.assertIn('Outside reference card',before['color_issues'][0])
        ink = '#92B4C8'
        good = dict(changed,card='Porcelain',colors={'A':ink})
        frozen = self.cli('--plan',self.request('Test',color=good),'--reference',ref)/'plan.json'
        svg = self.pair('Test',ink=ink)
        svg.write_text(svg.read_text().replace('<circle ',f'<circle fill="{ink}" '),'utf8')
        initial = self.journal.read_bytes()
        self.finish(svg,frozen,code=1)
        Image.new('RGB',(80,40),'black').save(ref)
        self.finish(svg,frozen,'--reference',ref,code=1)
        self.assertEqual(initial,self.journal.read_bytes())
        with patch.object(batch,'local_library',return_value=library):
            result = batch.review(svg,self.fresh(),journal=self.journal,design=frozen,reference=other)
        self.assertEqual(result['series']['status'],'recorded')
        self.assertEqual(result['series']['color_review']['reference']['basis'],'indexed')
        self.assertEqual(self.load()['records'][0]['pdf_inks'],[ink])
        self.assertEqual(self.load()['records'][0]['reference']['card'],'Porcelain')
        for badu in [dict(attrs,card='absent'),dict(attrs,sha256='broken')]:
            index.write_text(json.dumps(dict(catalog,swatches={'Q/data.png':badu})),'utf8')
            with self.assertRaises(ValueError): batch.local_library(index)

    def test_each_original_required_and_tints_must_be_explicit(self):
        ink,accent='#257D8B','#ED8D5A'
        shade=series.paper_mix(ink,ink,25)
        choice=dict(reference='A',reason='Dense marks',colors={'A':ink,'B':accent},card='Estuary')
        def errors(*inks, **kw):
            return series.check_color([],dict(color=dict(choice,**kw)),inks)
        self.assertFalse(errors(ink,accent))
        self.assertTrue(errors(ink))
        self.assertTrue(errors(shade,accent,tints='Auxiliary scale'))
        self.assertTrue(errors(ink,accent,shade))
        self.assertFalse(errors(ink,accent,shade,tints='Secondary measured level'))
        self.assertTrue(errors(ink,accent,shade,'#123456',tints='Secondary measured level'))
        self.assertTrue(errors(ink,accent,card='Lilac'))
        self.assertFalse(errors(ink,accent,card='Lilac',exception='Preserve printed arm identifiers'))
        self.assertTrue(series.reference_colors(choice,'Lilac')['issues'])
        self.assertTrue(series.color_context([dict(id='F',color=choice)])['recent_cool_warm_pairs'])
        self.assertFalse(series.color_pattern(['#257D8B','#68BED9']))
        self.assertTrue(series.color_pattern(['#257D8B','#ED8D5A','#909291']))
        self.assertFalse(series.color_pattern(['#257D8B','#ED8D5A','#72B063']))

    def test_reuse_is_advisory_for_new_roles_and_independent_of_order(self):
        def row(uid, **inks):
            return dict(id=uid, color=dict(reference='Panel A', reason='Measure', colors=inks))
        empty = series.color_context([])
        self.assertNotRegex(empty['guidance'].lower(), 'blue|orange|warm|cool')
        self.assertFalse(empty['repeated_sets'])
        a, b, c = '#DCA7EB', '#B7F5DE', '#A7C0DF'
        first = row('F1', A=a, B=b, C=c)
        inherited = row('F2', C=c.lower(), A=a, B=b)
        new = row('F3', D=b, E=c, F=a)
        history = [dict(id='Legacy'), first, inherited]
        self.assertFalse(series.color_context(history)['repeated_sets'])
        self.assertFalse(series.color_context(history, first)['repeated_sets'])
        self.assertFalse(series.color_context(history, row('Subset', G=b, H=c))['repeated_sets'])
        repeat = [dict(inks=sorted([a,b,c]), figures=['F1', 'F3'])]
        self.assertEqual(series.color_context(history, new)['repeated_sets'], repeat)
        self.assertEqual(series.color_context(history + [new])['repeated_sets'], repeat)
        self.assertFalse(series.check_color(history, new))
        mixed = series.color_context(history, row('F4', A=a, B=c, G=b))
        self.assertEqual(mixed['new_roles'], {'G': b})
        self.assertEqual(mixed['changed_roles'], {'B': {'from': b, 'to': c}})
        self.assertEqual(mixed['inherited_roles'], {'A': a})
        self.assertEqual(mixed['repeated_sets'][0]['figures'], ['F1','F4'])

    def test_ink_reassigned_across_different_subsets_is_only_a_review_signal(self):
        def row(uid, **inks):
            return dict(id=uid, color=dict(reference='Panel A', reason='Measure', colors=inks))
        a, b, c = '#DCA7EB', '#B7F5DE', '#A7C0DF'
        first = row('F1', A=a, B=b)
        history = [first, row('F2', A=a.lower())]
        other = row('F3', C=c, D=a.lower())
        context = series.color_context(history, other)
        expected = {a: {'F1': ['A'], 'F3': ['D']}}
        self.assertEqual(context['reassigned_inks'], expected)
        self.assertFalse(context['repeated_sets'])
        self.assertFalse(series.check_color(history, other))
        self.assertEqual(series.color_context(history + [other])['reassigned_inks'], expected)
        for plan in (row('F4', D=a, E=c), row('F5', A=a, F='#257D8B'), other):
            self.assertNotIn(a, series.color_context(history + [other], plan)['reassigned_inks'])
        self.assertFalse(series.color_context([first], row('F1', D=a))['reassigned_inks'])
        old = [first] + [row(str(i), A=a) for i in range(series.WINDOW)]
        self.assertFalse(series.color_context(old, other)['reassigned_inks'])

    def test_old_role_outside_window_does_not_create_fresh_choices(self):
        def row(uid):
            return dict(id=uid, color=dict(colors={'A':'#257D8B','B':'#ED8D5A'}))
        rows = [row(str(i)) for i in range(series.WINDOW + 1)]
        self.assertFalse(series.color_context(rows)['recent_cool_warm_pairs'])
        self.assertFalse(series.color_context(rows)['repeated_sets'])
        context = series.color_context(rows, row('New'))
        self.assertEqual(context['inherited_roles'], rows[0]['color']['colors'])
        self.assertFalse(context['new_roles'])

    def test_planned_svg_with_recoloured_pdf_and_no_op_paths(self):
        a,b='#EEA599','#4A5F7E'
        design=self.plan('Pair',color=dict(reference='Paper',reason='Arm A',colors={'A':a}))
        svg=self.pair('Pair',ink=b)
        svg.write_text(svg.read_text().replace('<circle ',f'<circle fill="{a}" ').replace(
            '</svg>', '<path d="M 5 6" style="stroke:#1f77b4"/></svg>'),'utf8')
        result=self.finish(svg,design,code=1)
        self.assertEqual(result['figures'][0]['inks'],[a])
        self.assertIn('Missing original PDF inks: '+a,result['series']['errors'])
        self.assertFalse(self.load()['records'])

    def test_original_in_legend_cannot_excuse_washed_out_data(self):
        ink='#257D8B'
        shade=series.paper_mix(ink,ink,25)
        design=self.plan('Bars',task='amount',family='bar',alternative='distribution',
                         color=dict(reference='Paper',reason='Direct original',colors={'A':ink}))
        svg=self.pair('Bars',kind='bar',ink=shade)
        svg.write_text(svg.read_text().replace('<rect ',f'<rect fill="{shade}" ').replace(
            '</svg>',f'<rect x="200" y="3" width="10" height="8" fill="{ink}"/></svg>'),'utf8')
        with pdf.open(svg.with_suffix('.pdf')) as doc:
            doc[0].draw_rect((200,3,210,11),fill=tuple(v/255 for v in bytes.fromhex(ink[1:])))
            doc.saveIncr()
        check=self.finish(svg,design,code=1)
        audit=check['series']['color_review']['reference']
        self.assertEqual(audit['pdf']['originals'],[ink])
        self.assertEqual(audit['pdf']['tints'],{shade:[ink,25]})
        self.assertTrue(any('Unrequested PDF' in e for e in check['series']['errors']))
        self.assertFalse(self.load()['records'])

    def test_reference_scope_and_unverified_stale_pdf(self):
        choice = dict(reference='Paper',reason='Group colours',colors={'A':'#92B4C8'})
        lib=dict(swatches={'A.png':dict(card='Porcelain',sha256='a'*64)})
        no_card=dict(file='F1.pdf',sha256='b'*64)
        self.assertTrue(batch.reference_scope(choice,no_card,lib))
        self.assertTrue(batch.reference_scope(choice,None,lib))
        self.assertFalse(batch.reference_scope(dict(choice,exception='No permission'),None,lib))
        self.assertFalse(batch.reference_scope(dict(choice,card='Porcelain'),no_card,lib))
        self.assertTrue(batch.reference_scope(dict(choice,card='Porcelain'),dict(file='palettes.png'),lib))
        orig=dict(file='A.png',sha256='a'*64,card='Porcelain')
        plan=dict(design=dict(color=choice),reference=orig)
        record=dict(inks=['#92B4C8'],pdf_colors=dict(inks=['#4A5F7E'],unconfirmed=[]))
        report=batch.compare_reference(plan,orig,record)
        self.assertTrue(report['plan_matches'])
        self.assertFalse(report['pdf']['matches'])
        self.assertEqual(report['pdf']['outside'],['#4A5F7E'])
        self.assertFalse(report['verified_originals'])
        record['pdf_colors']=dict(inks=record['inks'],unconfirmed=record['inks'])
        self.assertFalse(batch.compare_reference(plan,orig,record)['verified_originals'])
        record['pdf_colors']['unconfirmed']=[]
        self.assertTrue(batch.compare_reference(plan,orig,record)['verified_originals'])
        self.assertFalse(batch.compare_reference(dict(design=dict(color=choice)),no_card,record)['verified_originals'])

    def test_svg_transparency_cannot_pass_on_nominal_hex_alone(self):
        ink='#EEA599'
        design=self.plan('Test',color=dict(reference='A',reason='Role A',colors={'A':ink}))
        svg=self.pair('Plot',ink=ink)
        svg.write_text(svg.read_text().replace('<circle ',f'<circle style="fill:{ink}; fill-opacity:0.25" '),'utf8')
        review=self.finish(svg,design,code=1)
        self.assertEqual(review['figures'][0]['svg_opacity'],['0.25'])
        self.assertIn('transparency',str(review['series']['errors']))
        self.assertFalse(self.load()['records'])

    def test_implicit_line_and_invisible_moveto_are_distinct(self):
        path=self.pair('Test')
        path.write_text(path.read_text().replace('</svg>',
            '<path d="M 1.2e-4,-7" stroke="#123456"/><path d="M 1 1 7 8" stroke="#E29135"/></svg>'),'utf8')
        self.assertEqual(batch.inspect_svg(path)['inks'],['#E29135'])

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
