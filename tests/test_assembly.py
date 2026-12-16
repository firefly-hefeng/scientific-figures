"""Run with the plotting dependencies from requirements.txt."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from studio import assemble_checked, line, mm, sha


class CheckedAssembly(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self._restore, Path.cwd())
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        self.panels = [('a', 3, 4, 24, 16, self.draw, None)]
        self.rules = {
            'palette': 'Estuary', 'labels': {'a': 1}, 'numbers': 0,
            'bindings': {'item0_item0_band': {
                'points': [[(3 + x) * mm, (4 + 8) * mm] for x in (2, 20)]
            }},
        }
        self.file = Path('lab-notebook/rules/demo.json')
        self.report = Path('lab-notebook/demo-style.json')

    def _restore(self, previous):
        os.chdir(previous)
        self.tmp.cleanup()

    def draw(self, panel):
        line(panel.layer('Intervals'), 2, 8, 20, 8, gid='band')

    def test_missing_rules_stop_before_rendering(self):
        with self.assertRaises(FileNotFoundError):
            assemble_checked('demo', 30, 24, self.panels)
        self.assertFalse(Path('figures/demo.svg').exists())

    def test_accept_and_reject_with_persisted_rules(self):
        report = assemble_checked('demo', 30, 24, self.panels, rules=self.rules)
        self.assertEqual(report['bindings_verified'], 1)
        self.assertEqual(report['rules_sha256'], sha(self.file))
        self.assertEqual(report['svg_sha256'], sha('figures/demo.svg'))
        self.rules['bindings']['item0_item0_band']['points'][0][0] += 1
        self.file.write_text(json.dumps(self.rules), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'position mismatch'):
            assemble_checked('demo', 30, 24, self.panels)
        self.assertFalse(json.loads(self.report.read_text(encoding='utf-8'))['ok'])

    def test_rules_must_survive_render(self):
        def modify_rules(panel):
            self.draw(panel)
            self.file.write_text('{}', encoding='utf-8')

        with self.assertRaisesRegex(ValueError, 'Rules changed'):
            assemble_checked('demo', 30, 24, [('a', 3, 4, 24, 16, modify_rules, None)],
                             rules=self.rules)


if __name__ == '__main__':
    unittest.main()
