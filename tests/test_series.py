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
    *[('profile_matrix', 'profile', 'Pearson r', ['--view', v]) for v in ('heat', 'bars', 'cluster')],
    ('distribution', 'deviation', 'Thickness deviation (nm)',
     ['--view', 'ridge', '--bw', '0.28', '--limits', '-1.5', '1.5']),
    ('distribution', 'deviation', 'Thickness deviation (nm)', ['--view', 'rain', '--bw', '0.28']),
    ('distribution', 'deviation', 'Thickness deviation (nm)', ['--view', 'hist', '--bins', '21']),
    ('bars', 'uptake', 'Uptake (mg/g)',
     ['--width', '180', '--error', 'sd', '--palette', 'Estuary', '--estimate-digits', '1']),
]


def render_case(skill, workspace, index):
    script, csv, unit, options = CASES[index-1]
    name = f'C{index:02}'
    project = workspace / name
    project.mkdir()
    cmd = [sys.executable, '-X', 'utf8', '-B', str(skill / 'scripts' / (script+'.py')),
           str(skill / 'references/inputs' / (csv+'.csv')), '--name', name, '--unit', unit, *options]
    env = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME', 'PYTHONSAFEPATH')}
    env['MPLCONFIGDIR'] = str(workspace / 'mpl')
    subprocess.run(cmd, cwd=project, env=env, check=True, timeout=180, stdout=subprocess.DEVNULL)
    return name


class SeriesTests(unittest.TestCase):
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
