"""Review actual vector marks, without declared chart types or SVG object names."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

from matplotlib import rc_context
from matplotlib.figure import Figure
import pymupdf as pdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mark_profile import different, profile


class MarkProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name) / 'chart.pdf'

    def draw(self, *kinds, color='#3E608D', size=5, scale=1., spacing=.25):
        fig = Figure(figsize=(3.6*scale*len(kinds), 2.8*scale))
        axes = fig.subplots(1, len(kinds), squeeze=False)[0]
        fig.subplots_adjust(wspace=spacing)
        for ax, kind in zip(axes, kinds):
            x, y = [1,2,3,4,5], [4,6,5,9,7]
            err = [.8,.6,1,.9,1.2]
            if kind in ('interval', 'caps', 'grid'):
                ax.errorbar(y, x, xerr=err, fmt='o', color=color, markersize=size,
                            capsize=0 if kind == 'interval' else 4)
                if kind == 'grid':
                    ax.grid()
            elif kind == 'bar':
                ax.bar(x, y, yerr=err, capsize=4, color=color)
            elif kind == 'barh':
                ax.barh(x, y, xerr=err, capsize=4, color=color)
            elif kind == 'matrix':
                ax.pcolormesh([[i+j for i in x] for j in y])
            elif kind == 'box':
                ax.boxplot([x,y,err], patch_artist=True)
            elif kind == 'violin':
                ax.violinplot([x,y,err])
            elif kind == 'scatter':
                ax.scatter(x, y, color=color, s=size**2)
                ax.grid()
            elif kind == 'line':
                ax.plot(x,y,'o-',color=color,markersize=size)
            ax.set_xlabel(kind, fontsize=8 if size < 8 else 11)
        fig.savefig(self.file)
        return profile(self.file)

    def test_interval_rows_with_caps_grid_and_facets(self):
        base = self.draw('interval')
        self.assertEqual(base['family'], 'interval')
        self.assertEqual(base['horizontal_intervals'], 5)
        for variant in ('caps', 'grid'):
            row = self.draw(variant)
            self.assertEqual(row['horizontal_intervals'], 5)
            self.assertFalse(different(base, row))
        multiple = self.draw('grid', 'interval', color='#8D2F25', size=9, scale=1.4, spacing=.4)
        self.assertEqual(multiple['horizontal_intervals'], 10)
        self.assertFalse(different(multiple, base))

    def test_plain_lines_and_circles_and_independent_panel(self):
        with pdf.open() as doc:
            page = doc.new_page(width=400, height=160)
            for i in range(4):
                y = 25 + 30*i
                page.draw_line((30+i*8,y), (100+i*10,y))
                page.draw_circle((60+i*9,y),3,fill=(0,0,0))
            doc.save(self.file)
            first = profile(self.file)
            for i in range(4):
                page.draw_rect((240+30*i,20+i*12,260+30*i,135), fill=(.1,.3,.7))
            combined = self.file.with_name('combined.pdf')
            doc.save(combined)
            second = profile(combined)
        self.assertEqual(first['horizontal_intervals'], 4)
        self.assertEqual(set(second['components']), {'bar','interval'})
        self.assertTrue(different(first,second))
        json.dumps(second,allow_nan=False)

    def test_grid_of_four_interval_axes_is_not_a_matrix(self):
        fig = Figure(figsize=(6,5))
        for ax in fig.subplots(2,2).flat:
            ax.errorbar([1,2,3], [1,2,3], xerr=.35, fmt='o', capsize=3)
        fig.savefig(self.file)
        result = profile(self.file)
        self.assertEqual(result['components'], ['interval'])
        self.assertEqual(result['horizontal_intervals'], 12)

    def test_bars_with_whiskers_are_not_forests(self):
        forest = self.draw('caps')
        for name in ('bar', 'barh'):
            bars = self.draw(name)
            self.assertEqual(bars['family'],'bar')
            self.assertEqual(bars['bars'],5)
            self.assertEqual(bars['horizontal_intervals'],0)
            self.assertTrue(different(bars,forest))
            self.assertFalse(different(bars,self.draw(name,color='#4E1945',scale=.8)))

    def test_full_stacks_vs_separate_bar_columns(self):
        def plot(*, split=False, recolor=False, rows=6, fixed=False, gap=0, vertical=False, scale=1.):
            with pdf.open() as doc:
                page = doc.new_page(width=340, height=340)
                for i in range(rows):
                    y, left = 30 + 24*i, 20
                    j = 0 if fixed else i
                    for k, count in enumerate((12+3*j, 18+j, 31-2*j, 39-2*j)):
                        if split:
                            left = 20 + 75*k
                        right = left + count*(1.5 if split else 3)
                        rect = (left, y, right-gap, y+16)
                        if vertical:
                            rect = (y, left, y+16, right-gap)
                        ink = (.2, .8-.1*k, .4) if recolor else (.2*k, .4, .7)
                        page.draw_rect(tuple(v*scale for v in rect), fill=ink)
                        left = right
                doc.save(self.file)
            return profile(self.file)

        stack, columns = plot(), plot(split=True)
        self.assertEqual(stack['family'], 'stack')
        self.assertEqual(columns['family'], 'bar')
        self.assertEqual(stack['bars'], columns['bars'])
        self.assertTrue(different(stack, columns))
        self.assertFalse(different(stack, plot(recolor=True)))
        self.assertEqual(plot(vertical=True, scale=.7)['family'], 'stack')
        for variant in (plot(rows=2), plot(fixed=True), plot(gap=.4)):
            self.assertNotIn('stack', variant['components'])

    def test_distinct_marks_and_unknown(self):
        matrix = self.draw('matrix')
        self.assertEqual(matrix['family'],'matrix')
        self.assertEqual(matrix['matrix_cells'],25)
        self.assertTrue(different(matrix,self.draw('interval')))
        for option in ('box','violin'):
            groups = self.draw(option)
            self.assertEqual(groups['family'],'distribution')
            self.assertTrue(different(groups,self.draw('bar')))
        self.assertEqual(self.draw('line')['family'],'line')
        self.assertEqual(self.draw('scatter')['family'],'scatter')
        self.assertTrue(different(self.draw('interval'),self.draw('interval','scatter')))
        empty = self.draw('empty')
        self.assertEqual(empty['family'],'other')
        self.assertFalse(different(matrix,empty))
        self.assertFalse(different({},matrix))

    def test_flow_band_vs_density_and_quartiles(self):
        import composition
        import distribution

        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.file.parent)
        source = self.file.with_suffix('.csv')
        with rc_context():
            source.write_text('count,Start,Mid,End\n10,X,X,X\n4,X,X,Y\n4,Y,X,X\n14,Y,Y,Y\n7,Y,Y,X\n',
                              encoding='utf8')
            composition.render(source, 'Flow', 'flow')
            flow = profile('figures/Flow.pdf')
            self.assertEqual(flow['family'], 'flow')
            self.assertEqual(flow['ribbons'], 7)
            source.write_text('id,group,value\n' + ''.join(
                f'{g}{j},{g},{j+v}\n' for g,v in [('Ref',3),('Test',4),('High',6)] for j in range(10)),
                encoding='utf8')
            distribution.render(source, 'Rain', view='rain', unit='Time (s)', bw=1)
            rain = profile('figures/Rain.pdf')
            self.assertEqual(rain['family'], 'distribution')
            self.assertEqual(rain['horizontal_intervals'], 0)
            self.assertTrue(different(flow, rain))

    def test_multiple_pages_are_ambiguous(self):
        with pdf.open() as doc:
            doc.new_page()
            doc.new_page()
            doc.save(self.file)
        with self.assertRaisesRegex(ValueError,'single-page'):
            profile(self.file)
