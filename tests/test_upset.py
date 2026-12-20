"""Regression tests for binary memberships, exact masks and exported geometry."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import upset
from style_guard import check


class UpSetTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        self.source = Path("data.csv")

    def table(self, text):
        self.source.write_text(text, encoding="utf-8-sig")
        return upset.read_csv(self.source)

    def test_exact_patterns_including_rare_and_excluded(self):
        data = self.table("id,A,B,C\nm1,1,1,1\nm2,1,1,0\nm3,1,1,0\nm4,0,0,0\nm5,0,1,0\n")
        self.assertEqual(data.excluded, ["m4"])
        self.assertEqual(data.n, 4)
        self.assertEqual(list(data.groups.items()),
                         [("110", ["m2", "m3"]), ("111", ["m1"]), ("010", ["m5"])])
        self.assertEqual(list(data.totals()), [("A", 0, 3), ("B", 1, 3), ("C", 0, 1)])

    def test_invalid_input(self):
        for text in ["", "id,A,B\n", "id,A,B,C,D,E,F,G\n", "id,A,A,C\n", "id,A,,C\n",
                     "ID,A,B,C\n", "id,A,B,C\nx,0,0,0\n", "id,A,B,C\nx,1,0,1\nx,0,0,0\n",
                     "id,A,B,C\n,1,0,1\n", "id,A,B,C\nx,1,,1\n", "id,A,B,C\nx,0,1\n",
                     "id,A,B,C\nx,1,0,2\n", "id,A,B,C\nx,1,0.0,1\n"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.table(text)
        with self.assertRaises(ValueError):
            upset.render(self.source, "../elsewhere")

    def test_density_guard_before_output(self):
        text = "id,A,B,C,D,E,F\n" + "".join(
            str(i) + "," + ",".join(f"{i:06b}") + "\n" for i in range(1, 21))
        upset.st.defaults()
        upset.check_fit(self.table(text))
        self.table(text + "21,0,1,0,1,0,1\n")
        with self.assertRaisesRegex(ValueError, "21 exact combinations"):
            upset.render(self.source, "dense")
        self.assertFalse(Path("figures").exists())
        with self.assertRaisesRegex(ValueError, "shorter set label"):
            upset.check_fit(self.table("id,Much too long to fit this plate,B,C\nx,1,0,0\n"))

    def test_one_column_and_empty_sets(self):
        self.table("id,A,B,C,D,E,F\nx,0,0,1,0,0,0\n")
        report = upset.render(self.source, "small", "Canopy")
        self.assertEqual(report["review"], [])
        self.assertEqual(report["intersections"], 1)
        self.assertEqual(report["union"], 1)

    def test_named_roles_match_in_keys_bars_and_members(self):
        data = self.table("id,A,B,C\nx,1,0,0\ny,1,0,1\n")
        key = Path("key.json")
        key.write_text('{"colors":{"shared":"#8D2F25","single":"#58B6E9"}}', "utf8")
        upset.render(self.source, "Mapped", color_map=key)
        rules = json.loads(Path("lab-notebook/rules/Mapped.json").read_bytes())
        self.assertEqual(rules["color_key"]["sha256"], upset.st.sha(key))
        explicit, _ = upset.make_plan(data, "#58B6E9,#8D2F25")
        for i, (mask, ink) in enumerate([("100", "#58B6E9"), ("101", "#8D2F25")]):
            for spec in (rules, explicit.rules):
                self.assertEqual(spec["appearance"][f"item0_item0_key-{i}"]["fill"], ink)
                self.assertEqual(spec["appearance"]["item0_item0_bar-"+mask]["fill"], ink)
                self.assertEqual(spec["bindings"]["item0_item0_in-"+mask]["fill"], ink)
        self.assertTrue(check("figures/Mapped.svg", rules)["ok"])
        key.write_text('{"colors":{"single":"#58B6E9"}}', "utf8")
        with self.assertRaises(ValueError):
            upset.render(self.source, "Unresolved", color_map=key)
        self.assertFalse(Path("figures/Unresolved.svg").exists())

    def test_bindings_for_text_dots_bar_and_skip(self):
        self.table("id,A,B,C\nx,1,0,1\ny,1,0,1\nz,0,0,0\nw,0,1,0\n")
        report = upset.render(self.source, "case")
        self.assertEqual(report["review"], [])
        self.assertEqual((report["union"], report["excluded"]), (3, 1))
        rules = json.loads(Path("lab-notebook/rules/case.json").read_text(encoding="utf-8"))
        svg = Path("figures/case.svg")
        self.assertTrue(check(svg, rules)["ok"])
        marks = rules["bindings"]
        self.assertEqual(marks["item0_item1_count-101"]["text"], "2")
        self.assertEqual(marks["item0_item1_degree-pct-2"]["text"], "66.7")
        bar = marks["item0_item0_bar-101"]["points"]
        active = marks["item0_item0_in-101"]["uses"]
        self.assertEqual(marks["item0_item0_join-101"]["points"], active)
        self.assertAlmostEqual((bar[0][0]+bar[1][0])/2, active[0][0])
        self.assertAlmostEqual(active[0][1]/upset.st.mm, 51)
        self.assertAlmostEqual(active[1][1]/upset.st.mm, 64.2)
        self.assertAlmostEqual(marks["item0_item0_out-101"]["uses"][0][1]/upset.st.mm, 57.6)
        active[0][0] += 1
        self.assertFalse(check(svg, rules)["ok"])

    def test_singleton_first_does_not_put_lines_on_top_of_dots(self):
        self.table("id,A,B,C\nx,1,0,0\ny,1,0,0\nz,1,0,1\n")
        upset.render(self.source, "order")
        svg = Path("figures/order.svg").read_text(encoding="utf-8")
        self.assertLess(svg.index("item0_item0_join-101"), svg.index("item0_item0_in-100"))
        self.assertLess(svg.index("item0_item0_join-101"), svg.index("item0_item0_out-101"))


if __name__ == "__main__":
    unittest.main()
