"""Review actual vector marks, without declared chart types or SVG object names."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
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

    def test_cubic_ribbons_need_matching_thickness_and_nodes(self):
        from matplotlib.patches import PathPatch
        from matplotlib.path import Path as Curve
        def draw(nodes, thickness):
            fig = Figure(figsize=(4,3))
            ax = fig.subplots()
            ax.set(xlim=(0,10),ylim=(0,10))
            for y,z in ((1,6),(5,2),(7,4)):
                verts = [(2,y),(5,y),(5,z),(8,z),(8,z+thickness),
                         (5,z+thickness),(5,y+1),(2,y+1),(2,y)]
                ax.add_patch(PathPatch(Curve(verts,[1,4,4,4,2,4,4,4,2])))
            if nodes:
                for x in (1,8):
                    for y in (1,5):
                        ax.add_patch(Rectangle((x,y),1,4))
            fig.savefig(self.file)
            return profile(self.file)
        self.assertEqual(draw(True,1)['family'],'flow')
        self.assertEqual(draw(True,1)['ribbons'],3)
        self.assertEqual(draw(False,1)['ribbons'],0)
        self.assertEqual(draw(True,.5)['ribbons'],0)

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
        columns, rows = self.draw('bar'), self.draw('barh')
        self.assertEqual((columns['bar_orientation'], rows['bar_orientation']), ('vertical', 'horizontal'))
        self.assertFalse(different(columns,rows))

    def test_linked_membership_matrix_and_count_axis_share_centres(self):
        def matrix(shift=0, rotate=False, links=True):
            def xy(x,y):
                return (y,x) if rotate else (x,y)
            with pdf.open() as doc:
                page = doc.new_page(width=300,height=300)
                for i,count in enumerate([4,7,9,5,11]):
                    y = 60+i*28
                    page.draw_rect((*xy(140,y-8),*xy(140+count*10,y+8)), fill=(0,.4,.5))
                    y += shift
                    if links and i>1:
                        page.draw_line(xy(30,y),xy(90,y))
                    for x in (30,60,90):
                        page.draw_circle(xy(x,y),3,fill=(0,0,0) if x!=60 else (1,1,1))
                doc.save(self.file)
            return profile(self.file)
        linked = matrix()
        self.assertEqual(linked['components'], ['upset'])
        self.assertEqual(linked['horizontal_intervals'], 0)
        self.assertFalse(different(linked,matrix(rotate=True)))
        self.assertTrue(different(linked,self.draw('barh')))
        self.assertNotEqual(matrix(shift=7)['family'],'upset')
        self.assertNotEqual(matrix(links=False)['family'],'upset')

    def test_marginal_strips_and_legend_swatches_do_not_replace_cloud(self):
        def build(option):
            fig = Figure(figsize=(4,4))
            x = list(range(1,23))
            y = [(i*7)%13 for i in x]
            fig.add_axes([.1,.1,.65,.65]).scatter(x,y)
            if option == 'hist':
                fig.add_axes([.1,.8,.65,.15]).bar(x,y)
                fig.add_axes([.8,.1,.15,.65]).barh(x,y)
            elif option == 'density':
                fig.add_axes([.1,.8,.65,.15]).fill_between(x,y)
            elif option == 'legend':
                for i in range(3):
                    fig.add_artist(Rectangle(
                        (.15+i*.2,.85),.05,.025, transform=fig.transFigure))
            fig.savefig(self.file)
            return profile(self.file)
        alone = build(None)
        for option, expected in [('hist',['bar']),('density',['distribution']),('legend',[])]:
            result = build(option)
            self.assertEqual(result['marginals'],expected)
            self.assertEqual(result['family'],'scatter')
            self.assertFalse(different(alone,result))

    def test_step_legend_keeps_original_and_cased_lines_out_of_intervals(self):
        for caps in (False, True):
            fig = Figure(figsize=(5,4))
            ax = fig.add_axes([.1,.1,.6,.8])
            ax.step([0,1,2,3,4],[1,.85,.7,.65,.4],where='post', color='black', lw=2)
            ax.step([0,1,2,3,4],[1,.85,.7,.65,.4],where='post', color='#92B4C8')
            legend = fig.add_axes([.75,.1,.2,.8])
            legend.set_axis_off()
            legend.set(xlim=(0,1), ylim=(0,1))
            for y in (.3,.6):
                legend.errorbar(.5,y,xerr=.18,fmt='o',capsize=3 if caps else 0)
            fig.savefig(self.file)
            result=profile(self.file)
            self.assertEqual(result['horizontal_intervals'],2 if caps else 0)
            if not caps:
                self.assertEqual(result['family'],'line')

    def test_step_paths_and_white_facet_backgrounds(self):
        fig = Figure(figsize=(5,4))
        for y in (.1,.25,.4):
            for x in (.06,.55):
                ax = fig.add_axes([x,y,.41,.1])
                ax.step([0,1,2,3,4],[1,.85,.7,.65,.4],where='post')
        fig.savefig(self.file)
        result = profile(self.file)
        self.assertEqual(result['components'],['line'])
        self.assertEqual(result['step_paths'],6)
        self.assertEqual(result['matrix_cells'],0)
        self.assertEqual(result['horizontal_intervals'],0)
        self.assertFalse(different(result,self.draw('line')))

    def test_paired_slopes_need_two_repeated_anchored_endpoints(self):
        def render(mode='', flip=False):
            with pdf.open() as doc:
                page = doc.new_page(width=300,height=300)
                def xy(x,y):
                    return (y,x) if flip else (x,y)
                for i in range(12):
                    y0, y1 = 30+18*i, 32+18*((7*i)%12)
                    x1 = 230+i if mode=='vary' else 230
                    if mode=='fan':
                        y0 = 30
                    if mode!='dots' and (mode!='few' or i < 3):
                        page.draw_line(xy(45,y0),xy(x1,y1+(2 if mode=='miss' else 0)))
                    page.draw_circle(xy(45,y0),2,fill=(0,0,0))
                    page.draw_circle(xy(x1,y1),2,fill=(.4,.5,.1))
                doc.save(self.file)
            return profile(self.file)
        paired = render()
        self.assertEqual((paired['family'],paired['paired_links']), ('paired',12))
        self.assertFalse(different(paired,render(flip=True)))
        self.assertTrue(different(paired,render('dots')))
        for mode in ('few','miss','fan','vary'):
            self.assertEqual(render(mode)['paired_links'],0)
        for mode in ('miss','vary'):
            self.assertFalse(different(paired,render(mode)))

    def test_facets_require_equal_pooled_locations_and_a_new_frame_count(self):
        def render(count, *, order=False, drop=False, shift=0, swap=False, colour=False,
                   zoom=False, jitter=False, rotate=False, ax_width=110):
            with pdf.open() as doc:
                page = doc.new_page(width=count*(ax_width+25)+10,height=300)
                for i in range(count):
                    left = 18 + (count-1-i if order else i)*(ax_width+25)
                    page.draw_line((left,20),(left,150))
                    page.draw_line((left,150),(left+ax_width,150))
                    for j in range(i,72,count):
                        if drop and j==0:
                            continue
                        x = ((j*7)%73+1)/74
                        y = (((j+(1 if swap else 0))**2)%79+1)/81
                        if rotate:
                            x,y = 1-y,x
                        if jitter:
                            x += .002*(j%3-1)
                        page.draw_circle((left+ax_width*x,20+130*y+shift),1.3,
                                         fill=(.7,.5,.2) if colour else (0,0,0))
                    if zoom:
                        page.draw_line((left,190),(left,260))
                        page.draw_line((left,260),(left+ax_width,260))
                        for k in range(8):
                            page.draw_circle((left+7*k+4,207+6*k),2,fill=(0,0,0))
                doc.save(self.file)
            return profile(self.file)
        combined = render(2, zoom=True)
        split = render(6, ax_width=95)
        self.assertEqual(combined['facets']['points'],72)
        self.assertEqual(split['facets']['frames'],6)
        self.assertTrue(different(combined,split))
        self.assertTrue(different(render(1),split))
        for option in (render(2,order=True),render(2,ax_width=150,colour=True),
                       render(2,jitter=True),render(2,rotate=True),render(2,swap=True),
                       render(6,drop=True),render(6,shift=1.2),render(6,swap=True)):
            self.assertFalse(different(combined,option))

    def test_bands_do_not_replace_steps_or_scatter_with_fitted_line(self):
        for case in ('step','scatter','connected'):
            fig = Figure(figsize=(4,3))
            ax = fig.subplots()
            x = list(range(20))
            values = [(i*7)%11 for i in x]
            trend = [i*.5 for i in x]
            if case == 'step':
                ax.step(x,trend,where='post')
            elif case == 'connected':
                ax.plot(x,values,'o-')
            else:
                ax.scatter(x,values)
                ax.plot(x,trend)
            if case != 'connected':
                ax.fill_between(x,[v-.5 for v in trend],[v+.5 for v in trend],
                                step='post' if case=='step' else None)
            fig.savefig(self.file)
            result = profile(self.file)
            self.assertEqual(result['family'],'scatter' if case=='scatter' else 'line')
            self.assertEqual(result['density_shapes'],0)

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
