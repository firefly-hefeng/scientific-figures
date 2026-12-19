"""Exercise the CSV-to-vector commands in fresh workspaces and review them together."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from layout_guard import check
CASES = [
    ('bars', 'bars', 'Fragments (n)', []),
    ('bars', 'bars_grouped', 'Yield (%)', []),
    ('bars', 'bars_replicates', 'Activity (U/ml)', ['--error', 'sd']),
    ('bars', 'bars_signed', 'Change (pp)', ['--horizontal']),
    ('composition', 'composition_counts', 'Grains', ['--mode', 'count', '--palette', 'Lilac']),
    ('composition', 'composition_paths', 'Channels', ['--mode', 'percent', '--palette', 'Estuary']),
    ('composition', 'composition_paths', 'Channels', ['--mode', 'flow', '--palette', 'Estuary']),
    *[('profile_matrix', 'profile', 'Pearson r', ['--view', v]) for v in ('heat', 'bars')],
    ('profile_matrix', 'profile', 'Pearson r', ['--view', 'cluster', '--edition', 'detail']),
    ('distribution', 'deviation', 'Thickness deviation (nm)',
     ['--view', 'ridge', '--bw', '0.28', '--limits', '-1.5', '1.5']),
    ('distribution', 'deviation', 'Thickness deviation (nm)', ['--view', 'rain', '--bw', '0.28']),
    ('distribution', 'deviation', 'Thickness deviation (nm)', ['--view', 'hist', '--bins', '21']),
    ('bars', 'uptake', 'Uptake (mg/g)',
     ['--width', '180', '--error', 'sd', '--palette', 'Estuary', '--estimate-digits', '1']),
]


def run_chart(skill, workspace, name, script, source, unit, options):
    project = workspace / name
    project.mkdir()
    cmd = [sys.executable, '-X', 'utf8', '-B', str(skill / 'scripts' / (script+'.py')),
           str(source), '--name', name, '--unit', unit, *options]
    env = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME', 'PYTHONSAFEPATH')}
    env['MPLCONFIGDIR'] = str(workspace / 'mpl')
    subprocess.run(cmd, cwd=project, env=env, check=True, timeout=180, stdout=subprocess.DEVNULL)
    return project


def render_case(skill, workspace, index):
    script, csv, unit, options = CASES[index-1]
    name = f'C{index:02}'
    run_chart(skill, workspace, name, script, skill / 'references/inputs' / (csv+'.csv'), unit, options)
    return name


class SeriesTests(unittest.TestCase):
    def test_default_main_on_new_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)

            def draw(script, suffix, body, unit, *options):
                source = workspace / (script+'.csv')
                source.write_text(body, 'utf8')
                project = run_chart(ROOT, workspace, 'New'+suffix, script, source, unit, options)
                book = project / 'lab-notebook'
                record = json.loads((book / f'{project.name}-{suffix}.json').read_text('utf8'))
                self.assertEqual(record['edition'], 'main', script)
                layout = check(project/'figures'/f'{project.name}.pdf', project/'figures'/f'{project.name}.svg')
                self.assertGreaterEqual(layout['min_pt'], 8, script)
                self.assertFalse(layout['fonts_to_review'], script)
                rules = json.loads((book / 'rules' / f'{project.name}.json').read_text('utf8'))
                return record, rules['bindings']

            bars, marks = draw('bars', 'bars', 'category,value,replicate\n'
                               'Cold,2,c1\nCold,3,c2\nCold,4,c3\nWarm,5,w1\nWarm,7,w2\nWarm,9,w3',
                               'Rate (Hz)', '--error', 'sd', '--estimate-digits', '1', '--strict-colors')
            self.assertTrue(bars['strict_colors'])
            self.assertFalse(bars['tints'])
            self.assertEqual(marks['item0_item1_shared-n']['text'], 'n = 3 per bar')
            self.assertNotIn('item0_item1_series-0', marks)
            self.assertEqual(marks['item0_item1_bar-1-0-estimate']['text'], '7.0 ± 2.0')
            self.assertEqual(sum('-rep-' in k for k in marks), 6)

            flow, marks = draw('composition', 'composition',
                               'count,Start,End\n7,A,A\n3,A,B\n5,B,A\n8,B,B', 'Units', '--mode', 'flow')
            self.assertFalse(flow['legacy_flow'])
            self.assertEqual(flow['totals'], [23, 23])
            self.assertEqual(marks['item0_item1_metric']['text'], 'Count (n)')

            matrix, marks = draw('profile_matrix', 'matrix', 'Test,East,West,North\n'
                                 'X,0,0.3,-0.4\nY,0.1,-0.5,0.2\nZ,0.2,0.1,0.4\nQ,,-0.2,0.3',
                                 'Offset', '--view', 'cluster')
            self.assertFalse(matrix['legacy_cluster'])
            self.assertEqual(matrix['complete'], [0, 1, 2])
            self.assertEqual(marks['item0_item1_value-r0-c0']['text'], '0')
            self.assertIn('item0_item0_missing-r3-c0-1', marks)

            rain = 'id,group,value\n' + ''.join(f'{g}{i},{g},{i+d}\n'
                                                 for g,d in [('A', 1), ('B', 4)] for i in range(8))
            _, marks = draw('distribution', 'review', rain, 'Length (mm)', '--view', 'rain', '--bw', '1')
            self.assertEqual(marks['item0_item1_key-label']['text'], 'Median and IQR')
            self.assertEqual(sum('-raw' in k for k in marks), 16)

    def test_export_and_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            plan = []
            for i in range(1, len(CASES)+1):
                name = render_case(ROOT, workspace, i)
                project = workspace / name
                for ext in ('.svg', '.pdf', '.png'):
                    self.assertGreater((project / 'figures' / (name+ext)).stat().st_size, 100)
                style = json.loads((project / 'lab-notebook' / (name+'-style.json')).read_text('utf8'))
                self.assertTrue(style['ok'])
                self.assertGreater(style['bindings_verified'], 0)
                layout = check(project/'figures'/(name+'.pdf'), project/'figures'/(name+'.svg'))
                self.assertGreaterEqual(layout['min_pt'], 8, name)
                self.assertTrue(layout['font_spans'], name)
                self.assertFalse(layout['fonts_to_review'], name)
                plan.append(dict(id=name, svg=f'{name}/figures/{name}.svg'))
            plan[9]['checks'] = [dict(match='item1_item1_min[0-9]*', count=17,
                                      panel='p1', inside_mm=[128, 0, 180, 146.2])]
            plan[11]['checks'] = [dict(match='item0_item0_g*-raw*', count=237, panel='p0')]
            plan[13]['checks'] = [dict(match='item0_item0_bar-*-rep-*', count=36),
                                  dict(match='item0_item1_bar-*-estimate', count=8)]
            (workspace / 'plan.json').write_text(json.dumps(plan), 'utf8')
            subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/batch_review.py'),
                            'plan.json', '--out', 'review'], cwd=workspace, check=True, timeout=90)
            report = json.loads((workspace / 'review/review.json').read_text('utf8'))
            self.assertTrue(report['contracts_ok'])
            self.assertEqual(report['checked_rules'], 4)
            self.assertEqual(report['visual_review'], 'pending')
            self.assertEqual(len(report['sheets']), 3)
