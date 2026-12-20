"""Average-linkage membership atlas. UTF-8 CSV: id + 3–5 binary sets.

python <skill>/scripts/membership_plate.py data.csv --name B02
All observed nonempty masks have equal weight in the pattern tree. Method
distances and all coverage summaries use individual members, including ties.
"""
import argparse
from collections import Counter
import csv
from itertools import combinations
import json
import math
from pathlib import Path
import platform
import re

import numpy as np
import scipy
from scipy.cluster.hierarchy import leaves_list, linkage
from scipy.spatial.distance import pdist

import layout_guard
from palettes import resolve
import studio as st
from style_guard import NUMBER
from upset import BLACK, Plan, points, read_csv
from matplotlib.textpath import TextToPath


WHITE = "#FFFFFF"


def analyse(data):
    k = len(data.labels)
    if not 3 <= k <= 5 or not 4 <= len(data.groups) <= 24:
        raise ValueError("Expected 3–5 sets with 4–24 nonempty exact patterns. No truncation.")
    if data.n + len(data.excluded) > 9999 or any(len(v) > 999 for v in data.groups.values()):
        raise ValueError("Use at most 9999 members and 999 per observed pattern")
    prop = st.mpl.font_manager.FontProperties(size=st.READOUT)
    font = st.mpl.ft2font.FT2Font(st.mpl.font_manager.findfont(prop))
    for label in data.labels:
        if (not label.isprintable() or any(not font.get_char_index(ord(c)) for c in label)
                or TextToPath().get_text_width_height_descent(label, prop, False)[0] > 16*st.mm):
            raise ValueError(f"Set labels must fit 16 mm in the plotting font: {label!r}")
    masks = sorted(data.groups)
    x = np.array([list(map(int, m)) for m in masks])
    counts = np.array([len(data.groups[m]) for m in masks])
    full = np.repeat(x, counts, axis=0)
    if not full.any(axis=0).all():
        raise ValueError("Each set must have at least one member")
    tree = linkage(pdist(x, "jaccard"), method="average", optimal_ordering=True)
    method_tree = linkage(pdist(full.T, "jaccard"), method="average")
    order = leaves_list(method_tree).tolist()
    if method_tree[-1, 2] == 0:
        raise ValueError("The method tree needs distinct memberships")
    obs = full[:, order]
    shared = obs.T @ obs
    totals = shared.diagonal()
    both = totals[:, None] + totals[None, :] - shared
    degree = np.array([obs[obs.sum(axis=1) == d].sum(axis=0) for d in range(1, k+1)]).T
    panels = []
    for size in range(1, k+1):
        candidates = [(list(c), int(obs[:, c].any(axis=1).sum()))
                      for c in combinations(range(k), size)]
        panels.append(sorted(candidates, key=lambda a: (-a[1], a[0])))
    return dict(sets=[data.labels[i] for i in order], set_permutation=order,
                patterns=["".join(map(str, row)) for row in x[:, order]],
                counts=counts.tolist(), tree=tree.tolist(), leaves=leaves_list(tree).tolist(),
                method_tree=method_tree.tolist(), shared=shared.tolist(),
                jaccard=(shared / both).tolist(), degree=degree.tolist(), combinations=panels,
                union=data.n, all_rows=data.n+len(data.excluded), excluded=len(data.excluded))


class Plate(Plan):
    """Local geometry for a separately exported panel, declared before drawing."""
    def __init__(self, palette, inks, summary_ink):
        super().__init__(palette)
        self.inks = inks
        self.summary_ink = summary_ink

    def draw(self, panel):
        panel.index_at = (.8, 3.15)
        super().draw(panel)

    def tile(self, layer, key, x, y, w, h, ink, width=.23):
        self.path(layer, key, [(x,y), (x+w,y), (x+w,y+h), (x,y+h)], ink, width)

    def path(self, layer, key, coords, fill=None, width=.45):
        paint = {"stroke": BLACK, "stroke-width": width}
        if fill:
            paint["fill"] = fill

        def draw(a):
            if fill:
                a.add_patch(st.Polygon(coords, closed=True, ec=BLACK, fc=fill,
                                       lw=width, gid=key, joinstyle="round"))
            else:
                a.plot(*zip(*coords), lw=width, color=BLACK, gid=key, solid_capstyle="butt")
        self.mark(layer, key, dict(points=points(coords)), paint, draw)

    def label(self, key, x, y, value, align="center", bold=False, size=st.READOUT):
        s = str(value)
        if NUMBER.fullmatch(s):
            self.rules["numbers"] += 1
            self.rules["numeric_values"].append(s)
        else:
            self.rules["labels"][s] += 1
        y += .35*size/st.mm
        name = "item0_item1_" + key
        self.rules["bindings"][name] = dict(text=s, at=[x*st.mm, y*st.mm])
        self.rules["appearance"][name] = {"font-size": size}
        self.notes.append(lambda a: a.text(x, y, s, fontsize=size, va="baseline", ha=align,
                          weight="bold" if bold else "normal", parse_math=False, gid=key))

    def collect(self, rules, index, x, y, letter):
        rules["labels"].update(self.rules["labels"])
        rules["labels"][letter] += 1
        rules["numbers"] += self.rules["numbers"]
        rules["numeric_values"] += self.rules["numeric_values"]
        for field in ("bindings", "appearance"):
            for key, item in self.rules[field].items():
                if field == "bindings":
                    for prop in ("points", "uses", "at"):
                        if prop in item:
                            for xy in ([item[prop]] if prop == "at" else item[prop]):
                                xy[0] += x*st.mm
                                xy[1] += y*st.mm
                rules[field][key.replace("item0_", f"item{index}_", 1)] = item


def polar(r, angle):
    ang = math.radians(angle)
    return (49.7 + r*math.cos(ang), 50.2 + r*math.sin(ang))


def arc(r, a, b):
    return [polar(r, t) for t in np.linspace(a, b, math.ceil(abs(a-b)/2)+1)]


def sector(r, out, start, end):
    return arc(out, start, end) + arc(r, end, start)


def radial(p, d):
    k = len(d["sets"])
    n = len(d["leaves"])
    pitch = 300/n
    angles = {i: 30+(pos+.5)*pitch for pos, i in enumerate(d["leaves"])}
    radii = {i: 23 for i in range(n)}
    # A zero-distance leaf is outermost. Distances increase toward the root.
    for i, (left, right, dist, _) in enumerate(d["tree"]):
        r = radii[n+i] = 23-20*dist
        a, b = angles[left], angles[right]
        angles[n+i] = (a+b)/2
        p.path("Pattern dendrogram", f"fork-{i}",
               [polar(radii[left], a)] + arc(r, a, b) + [polar(radii[right], b)], width=.56)
    maximum = max(d["counts"])
    length = 7.6 if maximum < 100 else 6.7
    for i in d["leaves"]:
        mask, count, a = d["patterns"][i], d["counts"][i], angles[i]
        for j, bit in enumerate(mask):
            inside = 23.5+14*j/k
            p.path("Membership "+str(j+1), f"tile-{mask}-{j}",
                   sector(inside, inside+14/k-.12, a-.484*pitch, a+.484*pitch),
                   p.inks[j] if bit == "1" else WHITE, .22)
        p.path("Exact counts", "radial-"+mask,
               sector(38.1, 38.1+length*count/maximum, a-.38*pitch, a+.38*pitch), p.summary_ink, .34)
        if count < .86*maximum:
            p.line("leader-"+mask, *polar(38.8+length*count/maximum, a), *polar(38.1+length, a),
                   .24, "Count guides")
        p.label("n-"+mask, *polar(47.6 if maximum < 100 else 47, a), count, bold=True)
    p.path("Count origin", "zero", arc(38.1, 30, 330), width=.42)
    p.line("distance", 62.7, 50.2, 72.7, 50.2)
    for j, val in enumerate(["0.5", "0"]):
        x = 62.7+10*j
        p.line("distance-tick-"+str(j), x, 49.55, x, 50.85)
        p.label("distance-value-"+str(j), x, 53.1, val, size=st.READOUT)
    p.label("distance-key", 67.7, 46.8, "1 − J")
    p.label("ring-key", 78, 37.4, "Inner to outer", "left", True)
    for j, label in enumerate(d["sets"]):
        y = 41.7+j*4.25
        p.bar("Method key", f"key-{j}", 78, y-1.3, 3.3, 2.6, p.inks[j])
        p.label(f"method-{j}", 83, y, label, "left")
    p.bar("Method key", "key-n", 78, 61.65, 3.3, 2.6, p.summary_ink)
    p.label("count-key", 83, 62.95, "Exact n", "left")
    p.label("union", 1.1, 97.2, "Union", "left", True)
    p.label("union-size", 11, 97.2, f"{d['union']} / {d['all_rows']}", "left")


def pairs(p, d):
    k = len(d["sets"])
    lo, cell = 12, 44/k
    order = d["set_permutation"]
    pos = {j: lo+(i+.5)*cell for i, j in enumerate(order)}
    base = {i: 9.6 for i in order}
    for i, (l, r, dist, _) in enumerate(d["method_tree"]):
        h = base[k+i] = 9.6-8.4*dist/d["method_tree"][-1][2]
        pos[k+i] = (pos[l]+pos[r])/2
        coords = [(pos[l], base[l]), (pos[l], h), (pos[r], h), (pos[r], base[r])]
        p.path("Column tree", f"up-{i}", coords, width=.5)
        p.path("Row tree", f"left-{i}", [(y, x) for x, y in coords], width=.5)
    for i, name in enumerate(d["sets"]):
        y = lo+i*cell
        p.bar("Row key", f"row-{i}", 9.9, y, 1.65, cell, p.inks[i])
        p.bar("Column key", f"col-{i}", y, 9.9, cell, 1.65, p.inks[i])
        p.label(f"set-{i}", 57.7, y+cell/2, name, "left")
        for j in range(k):
            x, ref = lo+j*cell, f"{i}-{j}"
            count, jac = d["shared"][i][j], d["jaccard"][i][j]
            if i > j:
                radius = .28*cell*math.sqrt(jac)
                if radius:
                    coords = [(x+cell/2+radius*math.cos(a), y+cell*.32+radius*math.sin(a))
                              for a in np.arange(64)*(math.pi/32)]
                    p.path("Jaccard area", "j-"+ref, coords, p.summary_ink, .32)
                p.label("jac-"+ref, x+cell/2, y+cell*.778, f"{jac:.2f}")
            else:
                p.label("n-"+ref, x+cell/2, y+.41*cell, count, bold=i == j)
                p.bar("Shared counts", "nbar-"+ref, x+.11*cell, y+.7*cell,
                      .78*cell*count/max(map(max, d["shared"])), .13*cell, p.inks[i] if i == j else p.summary_ink)
    for j in range(k+1):
        coord = lo+j*cell
        p.line(f"v-{j}", coord, lo, coord, 56, .18, "Grid")
        p.line(f"h-{j}", lo, coord, 56, coord, .18, "Grid")
    p.label("key-lower", 11.5, 59.8, "Jaccard (lower)", "left")
    p.label("key-upper", 36, 59.8, "Shared n (upper)", "left")


def degree(p, d):
    k = len(d["sets"])
    # Reserve enough room for the heading in the wider fallback font.
    centers = [33+(i+.5)*41/k for i in range(k)]
    p.label("key", 7, 2.65, "Sets per member", "left", True)
    for i, x in enumerate(centers):
        p.label(f"degree-{i}", x, 2.65, i+1, bold=True)
    p.line("rule", 7, 5.25, 74, 5.25)
    for i, name in enumerate(d["sets"]):
        y = 5.8+(i+.5)*30/k
        p.label(f"set-{i}", 7, y, name, "left")
        for j, count in enumerate(d["degree"][i]):
            x, ref = centers[j], f"{i}-{j}"
            p.label("count-"+ref, x, y-.9, count)
            p.bar("Degree counts", "bar-"+ref, x-19/k, y+.7,
                  (38/k)*count/max(map(max, d["degree"])), 1.1, p.inks[i])


def coverage(p, d):
    groups, k = d["combinations"], len(d["sets"])
    pitch = (90-1.6*(k-1))/sum(map(len, groups))
    step = 10**max(0, math.floor(math.log10(d["union"]/4)))
    step *= next(m for m in (1,2,3,4,5,10) if 4*step*m >= d["union"])
    ymax = step*math.ceil(d["union"]/step)
    def height(n):
        return 29 - n*22/ymax
    def symbol(key, mid, y, best):
        if best:
            pts = [(mid,y-1.15),(mid+1.15,y),(mid,y+1.15),(mid-1.15,y)]
        else:
            pts = [(mid+.83*math.cos(a), y+.83*math.sin(a)) for a in np.arange(32)*math.pi/16]
        p.path("Coverage points", key, pts, WHITE if best else p.summary_ink, .52 if best else .36)
    p.label("key", 10, 3, "Covered (n)", "left", True)
    p.label("max", 39.5, 3, "Maximum", "left")
    p.label("size", 79, 3, "Sets selected", "left")
    p.line("base", 10, 29, 101, 29)
    p.line("axis", 10, 7, 10, 29)
    for n in range(0, ymax+1, step):
        p.line(f"tick-{n}", 9.1, height(n), 10, height(n))
        p.label(f"value-{n}", 8.3, height(n), n, "right")
    x = 10.5
    for g, group in enumerate(groups):
        p.label(f"size-{g}", x+len(group)*pitch/2, 46, g+1, bold=True)
        for i, (combo, count) in enumerate(group):
            ref = f"{g}-{i}"
            mid = x+pitch/2
            p.line("stem-"+ref, mid, height(count), mid, 29, .38, "Coverage")
            symbol("dot-"+ref, mid, height(count), count == group[0][1])
            for j in range(k):
                p.tile("Subset matrix", f"choice-{ref}-{j}", x, 30.6+j*12.5/k,
                       pitch, 12.5/k, p.inks[j] if j in combo else WHITE, .19)
            x += pitch
        x += 1.6
    symbol("best", 37, 3, True)


def best(p, d):
    k = len(d["sets"])
    for x, label in [(8, "Size"), (27, "Best subset"), (48, "Covered"), (66, "Missed")]:
        p.label("head-"+str(x), x, 2.65, label, bold=True)
    p.line("rule", 6, 5.25, 74, 5.25)
    for i, group in enumerate(d["combinations"]):
        combo, count = group[0]
        y = 6+(i+.5)*40/k
        p.label(f"size-{i}", 8, y, i+1, bold=True)
        for j in range(k):
            x = 15+(j+.5)*24/k
            p.bar("Selected methods", f"choice-{i}-{j}", x-2, y-1.8, 4, 3.6,
                  p.inks[j] if j in combo else WHITE)
        p.label(f"n-{i}", 48, y, count)
        p.label(f"missed-{i}", 66, y, d["all_rows"]-count)


def render(source, name, palette=None):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
        raise ValueError("Use a short filename stem with letters, digits, _ or -")
    st.defaults()
    data = read_csv(source)
    d = analyse(data)
    palette, inks = resolve(palette, len(data.labels) + 1)
    # Bind by input column before applying the dendrogram permutation.
    d["set_colors"] = dict(zip(data.labels, inks[:-1]))
    d["summary_ink"] = inks[-1]
    ordered = tuple(d["set_colors"][label] for label in d["sets"])
    rules = dict(palette=palette, labels=Counter(), numbers=0, numeric_values=[],
                 images=[], bindings={}, appearance={})
    panels = []
    for letter, x, y, w, h, plot in [
        ("a", 0, 0, 102, 101, radial), ("b", 104, 0, 76, 63, pairs),
        ("c", 104, 64, 76, 37, degree), ("d", 0, 103, 102, 49, coverage),
        ("e", 104, 103, 76, 49, best)
    ]:
        p = Plate(palette, ordered, inks[-1])
        plot(p, d)
        p.collect(rules, len(panels), x, y, letter)
        panels.append((letter, x, y, w, h, p.draw, p.annotate))
    st.mpl.rcParams["path.simplify"] = False
    result = st.assemble_checked(name, 180, 152, panels, rules=rules)
    f = Path("figures") / name
    layout = layout_guard.check(f.with_suffix(".pdf"), f.with_suffix(".svg"), 180)
    d.update(sha256=st.sha(source), script_sha256=st.sha(__file__), python=platform.python_version(),
             matplotlib=st.mpl.__version__, scipy=scipy.__version__, palette=palette)
    for kind, record in (("analysis", d), ("layout", layout)):
        (Path("lab-notebook") / f"{name}-{kind}.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    if not layout["ok"]:
        raise ValueError(layout["errors"])
    return dict(union=d["union"], excluded=d["excluded"], patterns=len(d["leaves"]),
                bindings=result["bindings_verified"], appearance=result["appearance_verified"],
                review=layout["review"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--name", default="Membership")
    parser.add_argument("--palette", help="Card name or comma-separated source HEX values in CSV "
                                          "set order followed by the summary ink")
    args = parser.parse_args()
    try:
        print(json.dumps(render(args.csv, args.name, args.palette)))
    except (OSError, csv.Error, ValueError) as exc:
        parser.error(str(exc))
