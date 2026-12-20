"""Exercise each optional R renderer through the public CSV interface."""
from collections import Counter
import csv
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

from PIL import Image
import pymupdf as pdf


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import r_plots
from palettes import foreground, palettes, signed_scale


CLI = [sys.executable, '-B', str(ROOT / 'scripts/r_plots.py')]
INPUTS = ROOT / 'references/inputs'
LIBS = {'heatmap': ['ComplexHeatmap'], 'upset': ['ComplexHeatmap'],
        'ridge': ['ggplot2', 'ggridges'], 'swarm': ['ggplot2', 'ggbeeswarm'],
        'alluvial': ['ggplot2', 'ggalluvial']}


def invoke(cwd, *args):
    return subprocess.run([*CLI, *args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding='utf8', errors='replace', timeout=120)


class ColorSelection(unittest.TestCase):
    """Exercise the colour contract even when a site has no R installation."""

    def test_typography_only_plan_rejects_colour_overrides_and_unboxed_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / 'figures').mkdir()
            book = out / 'lab-notebook'
            book.mkdir()
            plan = dict(palette=None, card=['#000000'], colors=[], color_key_sha256=None,
                        tints=[], labels=['Signal'])
            for override in (dict(card='#000000'), dict(card=['#257D8B']),
                             dict(colors={'Signal': '#257D8B'}), dict(color_key_sha256='a'*64),
                             dict(tints={'#808080': ['#000000', 50]})):
                with self.subTest(override=override):
                    (book / 'plan.json').write_text(json.dumps(dict(plan, **override)), 'utf8')
                    with self.assertRaisesRegex(ValueError, 'verified colours'):
                        r_plots.finish(out, 'Fig', True)
                    self.assertFalse((book / 'Fig-rules.json').exists())

    def test_no_upset_whitelist_and_no_fixed_sign_order(self):
        for name, inks in palettes.items():
            with self.subTest(name=name):
                result = r_plots.plot_colors('upset', [], name)
                self.assertEqual(set(result['colors']), {'single', 'shared'})
                self.assertTrue(set(result['colors'].values()) <= set(inks))
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp) / 'project.json'
            key.write_text(json.dumps({'colors': {
                'positive': '#257D8B', 'negative': '#4E1945', 'Context': '#DDDDDD'}}), 'utf8')
            with self.assertRaisesRegex(ValueError, 'allow-tints'):
                r_plots.plot_colors('heatmap', [], color_map=key)
            result = r_plots.plot_colors('heatmap', [], color_map=key, allow_tints=True)
            self.assertEqual(result['scale'][::5], ['#4E1945', '#257D8B'])
            with self.assertRaises(ValueError):
                r_plots.plot_colors('upset', [], color_map=key)

    def test_explicit_cross_card_order_and_filtered_project(self):
        paths = [['count', 'Start', 'End'], ['8', 'Up', 'Down'], ['7', 'Flat', 'Up']]
        chosen = ['#E6B745', '#3E4F94', '#257D8B']
        result = r_plots.plot_colors('alluvial', paths, ','.join(chosen))
        self.assertEqual(result['colors'], dict(zip(['Up', 'Down', 'Flat'], chosen)))
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp) / 'project.json'
            key.write_text(json.dumps({'colors': result['colors']}), 'utf8')
            subset = [['id', 'group', 'value'], ['a', 'Flat', '1'], ['b', 'Up', '2']]
            for kind in ['ridge', 'swarm']:
                filtered = r_plots.plot_colors(kind, subset, color_map=key)
                self.assertEqual(filtered['colors'], result['colors'])
                self.assertTrue(filtered['key_sha256'])


class RPlots(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            probe = invoke(tmp, '--probe')
        if 'Rscript not found' in probe.stdout or 'Cairo: FALSE' in probe.stdout:
            raise unittest.SkipTest('Rscript with Cairo is unavailable')
        if probe.returncode or 'Cairo: TRUE' not in probe.stdout:
            raise AssertionError(probe.stdout)
        cls.packages = dict(parts for row in probe.stdout.splitlines()
                            if len(parts := row.split()) == 2)

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.temp = Path(directory.name)
        self.out = self.temp / 'New figures'

    def run_plot(self, kind, source, unit, *options):
        for pkg in ['svglite', 'systemfonts', 'jsonlite', *LIBS[kind]]:
            if self.packages[pkg] == 'missing':
                self.skipTest(f'{pkg} is unavailable')
        return invoke(self.temp, kind, str(source), '--name', 'Fig', '--out', str(self.out),
                      '--unit', unit, *options)

    def draw(self, kind, sample, unit, *options):
        source = INPUTS / (sample + '.csv')
        proc = self.run_plot(kind, source, unit, *options)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        with source.open(encoding='utf-8-sig', newline='') as f:
            self.rows = list(csv.DictReader(f))
        book = self.out / 'lab-notebook'
        figures = self.out / 'figures'
        for name in ('Fig-style', 'Fig-layout', 'Fig-print'):
            report = json.loads((book / (name + '.json')).read_text('utf8'))
            self.assertTrue(report['ok'], report['errors'])
        self.plan = json.loads((book / 'plan.json').read_text('utf8'))
        self.svg = ET.parse(figures / 'Fig.svg')
        self.assertFalse(self.svg.findall('.//{*}image'))
        labels = [''.join(node.itertext()) for node in self.svg.findall('.//{*}text')]
        self.assertCountEqual(labels, self.plan['labels'])
        self.assertIn(unit, labels)
        with pdf.open(figures / 'Fig.pdf') as doc:
            self.assertEqual(len(doc), 1)
            page = doc[0]
            self.assertFalse(page.get_images())
            self.assertTrue(page.get_drawings())
            self.assertTrue(page.get_fonts())
            for font in page.get_fonts():
                self.assertTrue(doc.extract_font(font[0])[3], font)
            sizes = [span['size'] for block in page.get_text('dict', flags=0)['blocks']
                     for line in block['lines'] for span in line['spans']]
            self.assertGreaterEqual(min(sizes), 8)
            self.assertEqual([page.rect.width, page.rect.height], self.plan['pt'])
        with Image.open(figures / 'Fig.png') as preview:
            for pixels, pt in zip(preview.size, self.plan['pt']):
                self.assertAlmostEqual(pixels, pt * 300 / 72, delta=1)
            preview.verify()
        return json.loads((book / 'readings.json').read_text('utf8'))

    def test_heatmap_partial_profiles_and_zero(self):
        info = self.draw('heatmap', 'profile', 'Pearson r')
        self.assertEqual(info['partial'], ['A10', 'A17'])
        self.assertFalse(self.plan['tints'])
        self.assertEqual(info['row_order'], info['row_tree']['order'] + info['partial'])
        original = {row['Assay']: row for row in self.rows}
        self.assertCountEqual(info['row_order'], original.keys())
        self.assertEqual(self.plan['labels'].count('×'), 2)
        for i, key in enumerate(info['row_order']):
            values = [float(original[key][col]) if original[key][col] else None
                      for col in info['column_order']]
            self.assertEqual(info['values'][i], values)
            self.assertEqual(info['observed'][i], sum(v is not None for v in values))
            self.assertEqual(info['positive'][i], sum(v > 0 for v in values if v is not None))

    def test_heatmap_uses_python_signed_inks_and_tints(self):
        key = self.temp / 'signs.json'
        key.write_text('{"colors":{"positive":"#257D8B","negative":"#4E1945"}}', 'utf8')
        info = self.draw('heatmap', 'profile', 'Pearson r', '--color-map', str(key), '--allow-tints')
        _, inks, tints = signed_scale('#4E1945,#257D8B', allow_tints=True)
        self.assertEqual(info['inks'], list(inks))
        self.assertEqual(self.plan['tints'], tints)
        self.assertEqual(self.plan['colors']['positive'], '#257D8B')
        actual = ET.tostring(self.svg.getroot(), encoding='unicode')
        for ink in inks:
            self.assertIn('fill: '+ink, actual)

    def test_distributions_support_deliberate_monochrome(self):
        info = self.draw('ridge', 'deviation', 'Thickness (nm)', '--bw', '0.28',
                         '--palette', '#719AAC')
        self.assertEqual(self.plan['card'], ['#719AAC'])
        self.assertEqual({group['fill'] for group in info['groups']}, {'#719AAC'})

    def test_swarm_median_contrasts_with_each_strict_fill(self):
        inks = ['#3E4F94', '#FAC795', '#257D8B', '#FAF9CB', '#9D9EA3']
        info = self.draw('swarm', 'film', 'Thickness (nm)', '--strict-colors',
                         '--palette', ','.join(inks))
        self.assertEqual([g['box'] for g in info['groups']], inks)
        medians = self.svg.findall('.//{*}line')
        self.assertEqual(len(medians), len(inks))
        for line, fill in zip(medians, inks):
            self.assertIn(foreground(fill), line.get('stroke') or line.get('style'))

    def test_upset_mixed_role_colours(self):
        key = self.temp / 'roles.json'
        key.write_text('{"colors":{"shared":"#4E1945","single":"#257D8B"}}', 'utf8')
        info = self.draw('upset', 'upset', 'Particles', '--color-map', str(key))
        self.assertEqual(self.plan['colors'], {'shared': '#4E1945', 'single': '#257D8B'})
        for row in info['intersections']:
            self.assertEqual(row['fill'], '#257D8B' if row['degree'] == 1 else '#4E1945')

    def test_ridges_count_ties_and_preserve_bandwidth(self):
        info = self.draw('ridge', 'deviation', 'Thickness deviation (nm)', '--bw', '0.28')
        self.assertEqual(info['bw'], .28)
        groups = info['groups']
        self.assertEqual(len(self.svg.findall('.//{*}polygon')), len(groups))
        observed = Counter((r['group'], float(r['value'])) for r in self.rows)
        ticks = {(groups[t['i']-1]['group'], t['value']): t['count'] for t in info['ticks']}
        self.assertEqual(ticks, observed)

    def test_swarm_preserves_measurements_and_quartiles(self):
        info = self.draw('swarm', 'film', 'Film thickness (nm)')
        dots = self.svg.findall('.//{*}circle')
        labels = {label.text: label for label in self.svg.findall('.//{*}text')}
        medians = self.svg.findall('.//{*}line')
        self.assertEqual(len(dots), len(self.rows))
        self.assertCountEqual([(r['id'], float(r['value'])) for r in self.rows],
                              [(p['id'], p['value']) for p in info['points']])
        start = 0
        for group, line in zip(info['groups'], medians, strict=True):
            self.assertEqual(group['box'], group['fill'])
            cloud = dots[start:start+group['n']]
            start += group['n']
            left = min(float(c.get('cx')) - float(c.get('r')) for c in cloud)
            right = float(line.get('x2'))
            tick = float(labels[group['group']].get('x'))
            self.assertAlmostEqual((left + right) / 2, tick, delta=.65)
            self.assertLess(max(float(c.get('cx')) + float(c.get('r')) for c in cloud),
                            float(line.get('x1')))
            values = [float(r['value']) for r in self.rows if r['group'] == group['group']]
            expected = statistics.quantiles(values, method='inclusive')
            for name, q in zip(('q1', 'median', 'q3'), expected):
                self.assertAlmostEqual(group[name], q)

    def test_alluvial_full_weighted_routes_and_fixed_colours(self):
        key = self.temp / 'states.json'
        colors = {'Mixed': '#8CBF87', 'Laminar': '#3E608D', 'Turbulent': '#4E1945'}
        key.write_text(json.dumps(dict(palette='Garnet', colors=colors)), 'utf8')
        info = self.draw('alluvial', 'composition_paths', 'Channels', '--color-map', str(key))
        self.assertEqual(dict(zip(info['states'], info['colors'])), colors)
        self.assertEqual(info['ribbon_colors'], info['colors'])
        expected = Counter()
        for row in self.rows:
            expected[tuple(row[s] for s in info['stages'])] += int(row['count'])
        self.assertEqual(dict(zip(map(tuple, info['paths']), info['frequencies'])), expected)
        # Measure each actual band at every stage, including the middle stages.
        polygons = self.svg.findall('.//{*}polygon')
        self.assertEqual(len(polygons), len(expected))
        layout = info['layout_mm']
        sx, sy = [pt / mm for pt, mm in zip(self.plan['pt'], self.plan['requested_mm'])]
        for polygon, idx in zip(polygons, info['paths_in_paint_order']):
            self.assertIn(colors[info['paths'][idx-1][0]], polygon.get('style'))
            points = [tuple(map(float, pair.split(','))) for pair in polygon.get('points').split()]
            target = expected[tuple(info['paths'][idx-1])] * layout['height_per_unit'] * sy
            for axis in layout['axes']:
                bounds = [y for (x, y), (xx, _) in zip(points, points[1:])
                          if min(x, xx) < sx * axis < max(x, xx)]
                self.assertEqual(len(bounds), 2)
                self.assertAlmostEqual(abs(bounds[1] - bounds[0]), target, delta=.02)

    def test_upset_exact_patterns_and_exclusions(self):
        info = self.draw('upset', 'upset', 'Particles')
        patterns = Counter(''.join(v for k, v in r.items() if k != 'id') for r in self.rows)
        self.assertEqual(len(info['excluded_zero_ids']), patterns.pop('00000'))
        self.assertEqual(info['union'], sum(patterns.values()))
        self.assertEqual({r['mask']: r['n'] for r in info['intersections']}, patterns)
        # Small reference dots may be painted over empty cells outside a join.
        dots = self.svg.findall('.//{*}circle')
        largest = max(float(dot.get('r')) for dot in dots)
        grid = {(float(c.get('cx')), float(c.get('cy'))): c.get('style')
                for c in dots if float(c.get('r')) == largest}
        columns = sorted({x for x, _ in grid})
        rows = sorted({y for _, y in grid})
        self.assertEqual((len(columns), len(rows)), (len(patterns), len(info['sets'])))
        for x, row in zip(columns, info['intersections']):
            for y, expected in zip(rows, row['mask']):
                colour = row['fill'] if expected == '1' else '#FFFFFF'
                self.assertIn('fill: '+colour, grid[x, y])

    def test_bad_paths_do_not_produce_a_figure(self):
        bad = self.temp / 'invalid.csv'
        bad.write_text('id,A,B\nx,P,Q\nx,Q,P\n', 'utf8')
        proc = self.run_plot('alluvial', bad, 'Channels')
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('Duplicate object ID', proc.stdout)
        self.assertFalse(list(self.out.rglob('Fig.*')))

    def test_custom_typography_only_round_trip(self):
        for pkg in ('ggplot2', 'svglite', 'systemfonts', 'jsonlite'):
            if self.packages[pkg] == 'missing':
                self.skipTest(f'{pkg} is unavailable')
        subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/studio.py'),
                        '--style-out', 'style.json'], cwd=self.temp, check=True)
        style = json.loads((self.temp / 'style.json').read_text('utf8'))
        (self.temp / 'wrong.json').write_text(json.dumps(dict(style, card=['#257D8B'])), 'utf8')
        del style['palette']
        (self.temp / 'missing.json').write_text(json.dumps(style), 'utf8')
        script = self.temp / 'mono.R'
        script.write_text('''
library(ggplot2)
source(commandArgs(trailingOnly = TRUE)[1], encoding = "UTF-8")
s <- figure_style("style.json")
ink <- figure_colours(s, "Signal")
stopifnot(identical(ink, c(Signal = "#000000")),
          inherits(try(figure_colours(s, c("A", "B")), silent = TRUE), "try-error"),
          inherits(try(figure_style("wrong.json"), silent = TRUE), "try-error"),
          inherits(try(figure_style("missing.json"), silent = TRUE), "try-error"))
d <- data.frame(x = 1:3, y = c(1, 3, 2))
p <- ggplot(d, aes(x, y)) + geom_point(colour = unname(ink), size = 2) +
  scale_x_continuous(NULL, breaks = NULL) + scale_y_continuous("Signal", breaks = NULL) +
  figure_theme(s)
figure_export(p, s, "New figures", 89, 57, labels = "Signal", evidence = d)
''', 'utf8')
        r_plots.run(r_plots.rscript(None), script, str(ROOT / 'scripts/r_style.R'), self.temp)
        book = self.out / 'lab-notebook'
        plan = json.loads((book / 'plan.json').read_text('utf8'))
        self.assertIsNone(plan['palette'])
        self.assertEqual(plan['card'], ['#000000'])
        self.assertEqual(plan['labels'], ['Signal'])
        result = invoke(self.temp, '--custom', str(self.out), '--name', 'Fig')
        self.assertEqual(result.returncode, 0, result.stdout)
        report = json.loads((book / 'Fig-style.json').read_text('utf8'))
        self.assertIsNone(report['palette'])
        self.assertTrue(report['ok'], report)

    def test_custom_ggplot_from_other_directory(self):
        for pkg in ('ggplot2', 'svglite', 'systemfonts', 'jsonlite'):
            if self.packages[pkg] == 'missing':
                self.skipTest(f'{pkg} is unavailable')
        inks = {'Alpha': '#8D2F25', 'Beta': '#257D8B', 'Gamma': '#3E608D'}
        (self.temp / 'key.json').write_text(json.dumps(dict(colors=inks)), 'utf8')
        subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/studio.py'),
                        '--style-out', 'style.json', '--color-map', 'key.json'], cwd=self.temp, check=True)
        for name, palette in [('explicit', '#257D8B,#8D2F25'), ('named', 'Garnet')]:
            subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/studio.py'),
                            '--style-out', name+'.json', '--palette', palette], cwd=self.temp, check=True)
        script = self.temp / 'custom.R'
        script.write_text('''
if (.Platform$OS.type == "windows") stopifnot(nzchar(Sys.getenv("PROCESSOR_ARCHITECTURE")))
library(ggplot2)
original <- theme_get()
source(commandArgs(trailingOnly = TRUE)[1], encoding = "UTF-8")
s <- figure_style("style.json")
d <- data.frame(batch = c("Beta", "Alpha"), x = c(1, 2), y = c(1, 2))
inks <- figure_colours(s, d$batch)
chosen <- c("#3E608D", "#8D2F25")
named <- figure_style("named.json")
stopifnot(identical(unname(inks), c("#257D8B", "#8D2F25")),
          identical(figure_colours(figure_style("explicit.json"), d$batch), inks),
          identical(unname(figure_colours(named, d$batch, chosen)), chosen),
          inherits(try(figure_colours(named, d$batch), silent = TRUE), "try-error"),
          inherits(try(figure_colours(named, d$batch, unname(inks)), silent = TRUE), "try-error"),
          inherits(try(figure_colours(s, d$batch, chosen), silent = TRUE), "try-error"),
          identical(figure_colours(s, "Beta"), inks["Beta"]),
          inherits(try(figure_colours(s, "Absent"), silent = TRUE), "try-error"))
p <- ggplot(d, aes(x, y, colour = batch)) +
  geom_point(size = 2) + scale_colour_manual(values = inks) +
  figure_text(s, aes(label = batch), nudge_y = .15, role = "readout") +
  scale_x_continuous(NULL, limits = c(.5, 2.5), breaks = 1:2, labels = c("Start", "Finish")) +
  scale_y_continuous("Count", limits = c(0, 3), breaks = 0:3) +
  figure_theme(s, angle = 35) + theme(legend.position = "none")
set.seed(18)
seed <- .Random.seed
previous <- ggplot()
set_last_plot(previous)
figure_export(p, s, "New figures", 89, 57, labels = c("Count", 0:3, "Start", "Finish", d$batch),
              evidence = d)
stopifnot(identical(theme_get(), original), identical(seed, .Random.seed),
          identical(last_plot(), previous), dev.cur() == 1)
''', 'utf8')
        r_plots.run(r_plots.rscript(None), script, str(ROOT / 'scripts/r_style.R'), self.temp)
        self.assertFalse((self.temp / 'Rplots.pdf').exists())
        args = ('--custom', str(self.out), '--name', 'Fig')
        result = invoke(self.temp, *args)
        self.assertEqual(result.returncode, 0, result.stdout)
        book = self.out / 'lab-notebook'
        plan = json.loads((book / 'plan.json').read_text('utf8'))
        self.assertEqual(plan['colors'], inks)
        printed = json.loads((book / 'Fig-print.json').read_text('utf8'))
        self.assertTrue(printed['ok'], printed)
        self.assertAlmostEqual(printed['min_pt'], 8, delta=.01)
        svg = ET.parse(self.out / 'figures/Fig.svg')
        labels = {t.text: t for t in svg.findall('.//{*}text')}
        self.assertIn('rotate(-35', labels['Start'].get('transform', ''))
        for group in ('Alpha', 'Beta'):
            self.assertIn(inks[group], labels[group].get('style'))
        self.assertNotEqual(invoke(self.temp, *args).returncode, 0)


if __name__ == '__main__':
    unittest.main()
