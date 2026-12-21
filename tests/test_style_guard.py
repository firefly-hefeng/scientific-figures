"""Regression tests for the static plate audit. No plotting dependencies needed."""
import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from style_guard import check

SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">
  <g transform="translate(50, 10)">
    <g id="estimate-A"><text x="12" y="9" transform="rotate(-0 12 9)">1.40</text></g>
    <text id="estimate-B" x="12" y="28">1.81</text>
    <g transform="translate(0 2)" id="interval">
      <path d="M 3 7 L 9 7" stroke="#257D8B" fill="none"/>
    </g>
    <path id="bar" d="M 20 24 L 18 24 L 18 30 L 20 30 Z" fill="#68BED9"/>
  </g>
</svg>"""
RULES = {
    "palette": "Estuary", "labels": {}, "numbers": 2,
    "numeric_values": ["1.40", "1.81"], "images": [],
    "bindings": {
        "estimate-A": {"text": "1.40", "at": [62, 19]},
        "estimate-B": {"text": "1.81"},
        "interval": {"points": [[53, 19], [59, 19]]},
        "bar": {"points": [[70, 34], [68, 34], [68, 40], [70, 40]]},
    },
}


class CheckPlate(unittest.TestCase):
    def test_registered_solids_and_inherited_edges(self):
        # 40% Estuary #257D8B on paper, with no border.
        source = SVG.replace(b'#68BED9', b'#A8CBD1')
        rules = dict(RULES, tints={'#A8CBD1': ['#257D8B', 40]},
                     appearance={'bar': {'stroke': 'none', 'fill': '#A8CBD1'}})
        self.assertTrue(check(source, rules)['ok'])
        self.assertTrue(check(source, RULES)['review'])
        self.assertFalse(check(source, dict(RULES, strict_colors=True))['ok'])
        for attr in (b'stroke="#000000"', b'style="stroke: #257D8B"'):
            altered = source.replace(b'<g transform=', b'<g '+attr+b' transform=', 1)
            self.assertFalse(check(altered, rules)['ok'])
            explicit = altered.replace(b'id="bar"', b'id="bar" stroke="none"')
            self.assertTrue(check(explicit, rules)['ok'])
        for recipe in (['#257D8B', 25], ['#A8CBD1', 40], ['#257D8B', 40.0], ['#DCA7EB', 40]):
            with self.assertRaises(ValueError):
                check(source, dict(rules, tints={'#A8CBD1':recipe}))
        with self.assertRaises(ValueError):
            check(source, dict(rules, strict_colors=True))

    def test_ordered_marker_instances(self):
        group = b"""<g id="scatter" transform="translate(3 4)">
        <defs><path id="dot" d="M 0 1 L 1 1"/></defs>
        <use href="#dot" x="8" y="2"/>
        <g transform="translate(-1)"><use href="#dot" x="5" y="6"/></g></g>"""
        svg = SVG.replace(b'</svg>', group + b'</svg>')
        spec = deepcopy(RULES)
        spec['bindings']['scatter'] = {'uses': [[11, 6], [7, 10]]}
        self.assertTrue(check(svg, spec)['ok'])
        painted = svg.replace(b'<use ', b'<use style="fill: #257d8b" ')
        swapped = painted.replace(b'#257d8b', b'#68BED9', 1)
        self.assertTrue(check(swapped, spec)['ok'])
        fixed = deepcopy(spec)
        fixed['bindings']['scatter']['fill'] = '#257D8B'
        self.assertTrue(check(painted, fixed)['ok'])
        self.assertFalse(check(swapped, fixed)['ok'])
        self.assertFalse(check(svg, fixed)['ok'])
        self.assertFalse(check(painted.replace(b'id="dot"', b'id="dot" fill="#68BED9"'), fixed)['ok'])
        moved = svg.replace(b'x="8"', b'x="8.1"')
        self.assertTrue(check(moved, RULES)['ok'])
        for bad in [moved, svg.replace(b'x="5"', b'x="nan"'),
                    svg.replace(b'#dot', b'#missing'), svg.replace(b'<use ', b'<use transform="scale(2)" '),
                    svg.replace(b'<path id="dot"', b'<path id="dot"/><path id="dot"'),
                    svg.replace(b'</svg>', b'<use href="#dot"/></svg>').replace(b'x="8"', b'x="4"')]:
            self.assertFalse(check(bad, spec)['ok'])
        spec['bindings']['scatter']['uses'].reverse()
        self.assertFalse(check(svg, spec)['ok'])
        spec['bindings']['scatter']['uses'].pop()
        self.assertFalse(check(svg, spec)['ok'])

    def test_complete(self):
        report = check(SVG, RULES)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["bindings_verified"], 4)
        self.assertEqual(report["bindings_requested"], 4)

    def test_swapped_labels_need_object_ids(self):
        swapped = SVG.replace(b"1.40", b"_").replace(b"1.81", b"1.40").replace(b"_", b"1.81")
        old = {k: v for k, v in RULES.items() if k != "bindings"}
        self.assertTrue(check(swapped, old)["ok"])
        report = check(swapped, RULES)
        self.assertFalse(report["ok"])
        self.assertEqual(report["bindings_verified"], 2)

    def test_position_changes(self):
        for before, after in [
            (b"<path d=", b'<path transform="translate(6)" d='),
            (b"translate(0 2)", b"translate(0 2.02)"),
            (b"translate(50, 10)", b"translate(51 10)"),
            (b'L 18 24', b'L 22 24'),
            (b'L 9 7', b'L 10 7'),
            (b'y="9"', b'y="8"'),
        ]:
            with self.subTest(after=after):
                self.assertFalse(check(SVG.replace(before, after), RULES)["ok"])
        self.assertTrue(check(SVG.replace(b"0 2)", b"0 2.009)"), RULES)["ok"])

    def test_missing_ambiguous_or_unsupported(self):
        for before, after in [
            (b'id="bar"', b'id="other"'),
            (b'</svg>', b'<path id="bar" d="M 0 0 L 1 1"/></svg>'),
            (b'<path d=', b'<path d="M 0 0 L 1 1"/><path d='),
            (b"translate(0 2)", b"scale(1.1)"),
            (b"L 9 7", b"l 6 0"),
            (b'L 9 7', b'L 9 7 C 1 1 2 2 3 3'),
        ]:
            with self.subTest(after=after):
                self.assertFalse(check(SVG.replace(before, after), RULES)["ok"])

    def test_invalid_specs_fail_closed(self):
        for bad in [{}, {"value": "3"}, {"points": []},
                    {"points": [[False, 0], [1, 2]]},
                    {"points": [[float("nan"), 19], [59, 19]]}]:
            rules = deepcopy(RULES)
            rules["bindings"]["interval"] = bad
            self.assertFalse(check(SVG, rules)["ok"])

    def test_partial_plate_does_not_certify_bindings(self):
        report = check(b'<svg><text>1.40</text></svg>', RULES, partial=True)
        self.assertTrue(report["ok"] and report["partial"])
        self.assertEqual(report["bindings_verified"], 0)

    def test_forbidden_edits(self):
        for before, after in [
            (b"#68BED9", b"#ff00ff"),
            (b'#68BED9"', b'#68BED9" opacity="0.4"'),
            (b"1.81", b"1.88"),
            (b"</svg>", b"<text>Extra note</text></svg>"),
            (b"</svg>", b"<style>text{fill:red}</style></svg>"),
            (b"</svg>", b'<image href="data:image/png;base64,AA=="/></svg>'),
        ]:
            with self.subTest(after=after):
                self.assertFalse(check(SVG.replace(before, after), dict(RULES, strict_colors=True))["ok"])

    def test_command_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            plate, rules = Path(tmp) / "fig.svg", Path(tmp) / "rules.json"
            rules.write_text(json.dumps(RULES), encoding="utf-8")
            for payload, code in [(SVG, 0), (SVG.replace(b"3 7", b"3 8"), 1)]:
                plate.write_bytes(payload)
                process = subprocess.run(
                    [sys.executable, "-B", SCRIPTS / "style_guard.py", plate, rules],
                    capture_output=True,
                )
                self.assertEqual(process.returncode, code, process.stderr)
                self.assertEqual(json.loads(process.stdout)["ok"], code == 0)


if __name__ == "__main__":
    unittest.main()
