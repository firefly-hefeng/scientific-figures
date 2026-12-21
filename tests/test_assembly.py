"""Run with the plotting dependencies from requirements.txt."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import studio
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

    def test_final_plate_flags_small_annotations(self):
        def add_note(panel):
            studio.text(panel.layer("Detail"), 2, 5, "Depth", size=6)

        self.rules["labels"]["Depth"] = 1
        assemble_checked("demo", 30, 24, [(*self.panels[0][:-1], add_note)], rules=self.rules)
        report = json.loads(self.report.read_text("utf8"))
        self.assertTrue(report["ok"])
        self.assertIn("below 8 pt", str(report["print"]["review"]))
        self.assertEqual(report["print"]["min_pt"], 6.)

    def test_custom_plot_uses_shared_style_and_measured_tick_angle(self):
        names = ["Baseline", "Hydration", "Buffer rinse", "Exposure", "Washout",
                 "Recovery", "Second cycle", "Final rinse", "After drying"]
        inks = {"A": "#3E608D", "B": "#8D2F25", "C": "#4E1945"}
        Path("groups.json").write_text(json.dumps(dict(palette="Garnet", colors=inks)), "utf8")
        style = studio.project_style(color_map="groups.json")
        Path("style.json").write_text(json.dumps(style), "utf8")
        rc = studio.mpl.rcParams
        old = (rc["font.size"], rc["errorbar.capsize"])
        with studio.publication("style.json") as s:
            self.assertEqual(s["colors"], inks)
            self.assertEqual(rc["font.size"], 8.5)
            self.assertEqual(rc["errorbar.capsize"] * 2, s["cap_pt"])
            fig, ax = studio.plt.subplots(figsize=(89/25.4, 60/25.4), layout="constrained")
            for label, y in [("C", 2), ("A", 1)]:
                ax.scatter(range(len(names)), [y]*len(names), color=s["colors"][label])
            ax.set(xticks=range(len(names)), xticklabels=names, yticks=[1, 2], ylim=(0, 3))
            report = studio.export_checked(fig, "custom", s, labels=[*names, 1, 2], auto_angle=True)
            self.assertTrue(report["print"]["ok"])
            self.assertEqual(report["print"]["min_pt"], 8.5)
            self.assertIn(report["angles"][0]["angle"], (35, 45, 55, 60))
            self.assertEqual(report["visual_review"], "pending")
            with self.assertRaises(FileExistsError):
                studio.export_checked(fig, "custom", s, labels=names)
        self.assertEqual(old, (rc["font.size"], rc["errorbar.capsize"]))
        style["colors"]["A"] = "#FF00FF"
        Path("style.json").write_text(json.dumps(style), "utf8")
        with self.assertRaisesRegex(ValueError, "colour map"):
            studio.read_style("style.json")

    def test_typography_alone_does_not_install_a_six_colour_cycle(self):
        from style_guard import check
        spec = studio.project_style()
        self.assertIsNone(spec['palette'])
        self.assertEqual(spec['card'], ['#000000'])
        Path("type.json").write_text(json.dumps(spec),'utf8')
        original = studio.mpl.rcParams['axes.prop_cycle'].by_key()['color']
        with studio.publication("type.json"):
            cycle = studio.mpl.rcParams['axes.prop_cycle'].by_key()['color']
            self.assertEqual(cycle, original)
        rules = dict(palette=None,labels={},numbers=0,strict_colors=True)
        self.assertFalse(check(b'<svg><rect fill="#8D2F25"/></svg>',rules)['ok'])
        self.assertTrue(check(b'<svg><rect fill="black"/></svg>',rules)['ok'])
        saved = studio.project_style('#8D2F25,#4E1945')
        Path("old.json").write_text(json.dumps(saved),'utf8')
        self.assertEqual(studio.read_style('old.json'),saved)

    def test_custom_plot_keeps_short_labels_and_catches_overrides(self):
        with studio.publication() as s:
            for case in ("good", "small", "foreign", "undeclared"):
                fig, ax = studio.plt.subplots(figsize=(3, 2), layout="constrained")
                ax.set(xticks=[0, 1], xticklabels=["A", "B"], yticks=[], xlim=(-.5, 1.5))
                ax.set_xlabel("Time", fontsize=6 if case == "small" else 9)
                ax.bar([0, 1], [1, 2], color="#FF00FF" if case == "foreign" else s["card"][0])
                words = ["A", "B", "Time"] if case != "undeclared" else ["A", "B"]
                if case == "good":
                    r = studio.export_checked(fig, case, s, labels=words, min_pt=8, strict_colors=True)
                    self.assertEqual(r["angles"], [])
                else:
                    with self.assertRaisesRegex(ValueError, "Review"):
                        studio.export_checked(fig, case, s, labels=words, min_pt=8, strict_colors=True)

    def test_missing_rules_stop_before_rendering(self):
        with self.assertRaises(FileNotFoundError):
            assemble_checked('demo', 30, 24, self.panels)
        self.assertFalse(Path('figures/demo.svg').exists())

    def test_single_without_label_preserves_component(self):
        panels = [('', *self.panels[0][1:])]
        self.rules['labels'] = {}
        report = assemble_checked('demo', 30, 24, panels, rules=self.rules)
        self.assertEqual(report['labels'], 0)
        self.assertNotEqual(sha('figures/demo.svg'), sha('figures/demo-panel.svg'))
        data = json.loads(Path('lab-notebook/demo.json').read_text(encoding='utf-8'))
        for file, digest in data['panels'][0]['sha256'].items():
            self.assertEqual(sha(file), digest)
        with self.assertRaisesRegex(ValueError, 'unique panel labels'):
            assemble_checked('demo', 30, 24, panels + self.panels, rules=self.rules)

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
