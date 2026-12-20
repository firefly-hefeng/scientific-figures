"""Plot every observed nonempty exact intersection from id + 3–6 binary sets.

Run in a project directory: python <skill>/scripts/upset.py data.csv --name A02
Rows keep the CSV set order. Columns descend by count, then by binary mask.
All-zero records are excluded from the union and listed in the audit.
"""
import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
import json
import math
from pathlib import Path
import platform
import re

import layout_guard
from palettes import resolve_roles
import studio as st
from style_guard import NUMBER
from matplotlib.textpath import TextToPath


WIDTH = 180
BLACK = "#000000"


@dataclass
class Counts:
    labels: list
    groups: dict
    excluded: list

    @property
    def n(self):
        return sum(map(len, self.groups.values()))

    def totals(self):
        """Count exact masks once per included row, partitioned by degree."""
        for i, label in enumerate(self.labels):
            sizes = Counter()
            for mask, members in self.groups.items():
                if mask[i] == "1":
                    sizes[mask.count("1") == 1] += len(members)
            yield label, sizes[True], sizes[False]


def read_csv(source):
    groups = defaultdict(list)
    seen = set()
    with Path(source).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        head = [s.strip() for s in next(reader, [])]
        if not 4 <= len(head) <= 7 or head[0] != "id":
            raise ValueError("Expected id followed by 3–6 set names")
        if len(set(head)) != len(head) or any(not s or " ".join(s.split()) != s for s in head):
            raise ValueError("Use unique nonempty set names with single spaces")
        for row in reader:
            fields = [s.strip() for s in row]
            if len(fields) != len(head) or any(s not in {"0", "1"} for s in fields[1:]):
                raise ValueError(f"Line {reader.line_num}: expected one literal 0 or 1 per set")
            if not fields[0] or fields[0] in seen:
                raise ValueError(f"Line {reader.line_num}: missing or duplicate id")
            seen.add(fields[0])
            groups["".join(fields[1:])].append(fields[0])
    excluded = groups.pop("0" * (len(head) - 1), [])
    if not groups:
        raise ValueError("No members in the union")
    order = sorted(groups, key=lambda m: (len(groups[m]), m), reverse=True)
    return Counts(head[1:], {m: groups[m] for m in order}, excluded)


def check_fit(data):
    prop = st.mpl.font_manager.FontProperties(size=st.LABEL)
    metric = TextToPath()
    font = st.mpl.ft2font.FT2Font(st.mpl.font_manager.findfont(prop))
    for s in data.labels:
        if (not s.isprintable() or any(not font.get_char_index(ord(c)) for c in s)
                or metric.get_text_width_height_descent(s, prop, False)[0] > 20 * st.mm):
            raise ValueError(f"Use a shorter set label fitting 20 mm in the plotting font: {s!r}")
    if data.n > 999999:
        raise ValueError("At most six digits fit the total column")
    digits = max(len(str(len(v))) for v in data.groups.values())
    spacing = metric.get_text_width_height_descent("0" * digits, prop, False)[0] / st.mm
    # Leave room for the largest printed tick, which can exceed the maximum.
    axis = 68 if digits >= 5 else 64
    limit = math.floor((178-axis) / max(5.7, spacing + 1.5))
    if len(data.groups) > limit:
        raise ValueError(f"{len(data.groups)} exact combinations exceed the {limit}-column "
                         "limit at 180 mm. Redesign the plate or select fewer sets. No truncation.")
    return axis


class Plan:
    """Keep all positions in mm from top left. Declare checks before rendering."""

    def __init__(self, palette):
        self.art = defaultdict(list)
        self.notes = []
        self.rules = dict(palette=palette, labels=Counter(), numbers=0, numeric_values=[],
                          images=[], bindings={}, appearance={})

    def mark(self, layer, key, binding, paint, draw):
        name = "item0_item0_" + key
        self.rules["bindings"][name] = binding
        if paint:
            self.rules["appearance"][name] = paint
        self.art[layer].append(draw)

    def bar(self, layer, key, x, y, w, h, color):
        if not w or not h:
            return
        corners = [(x, y), (x+w, y), (x+w, y+h), (x, y+h)]
        self.mark(layer, key, dict(points=points(corners)),
                  {"fill": color, "stroke": BLACK, "stroke-width": .4},
                  lambda a: st.rect(a, x, y, w, h, color, BLACK, .4, gid=key))

    def line(self, key, x, y, u, v, width=.55, layer="Axes"):
        self.mark(layer, key, dict(points=points([(x, y), (u, v)])),
                  {"stroke": BLACK, "stroke-width": width},
                  lambda a: st.line(a, x, y, u, v, lw=width, gid=key))

    def dots(self, key, x, rows, active, color):
        if not rows:
            return
        ink = color if active else "#FFFFFF"
        self.mark("Membership", key, dict(uses=points([(x, y) for y in rows]), fill=ink), {},
                  lambda a: a.plot([x]*len(rows), rows, linestyle="none", marker="o",
                                   markersize=8.5 if active else 2.5, markerfacecolor=ink,
                                   markeredgecolor=BLACK, markeredgewidth=.46 if active else .32,
                                   gid=key))

    def text(self, key, x, y, value, align="left", bold=False):
        s = str(value)
        if NUMBER.fullmatch(s):
            self.rules["numbers"] += 1
            self.rules["numeric_values"].append(s)
        else:
            self.rules["labels"][s] += 1
        size = st.HEADING if bold else st.LABEL
        baseline = y + .35 * size / st.mm
        name = "item0_item1_" + key
        self.rules["bindings"][name] = dict(text=s, at=[x * st.mm, baseline * st.mm])
        self.rules["appearance"][name] = {"font-size": size}
        self.notes.append(lambda a: a.text(x, baseline, s, ha=align, va="baseline",
                          fontsize=size, weight="bold" if bold else "normal",
                          parse_math=False, gid=key))

    def draw(self, panel):
        # A singleton may sort first. Always paint every marker over all links.
        for label in sorted(self.art, key=lambda label: label == "Membership"):
            a = panel.layer(label)
            for draw in self.art[label]:
                draw(a)

    def annotate(self, panel):
        a = panel.layer("Counts and labels")
        for draw in self.notes:
            draw(a)


def points(coords):
    return [[x * st.mm, y * st.mm] for x, y in coords]


def make_plan(data, palette=None, *, color_map=None):
    axis = check_fit(data)
    palette, (single, shared), mapping = resolve_roles(palette, ("single", "shared"), color_map)
    p = Plan(palette)
    if mapping:
        p.rules["color_key"] = mapping
    degree = Counter()
    for mask, ids in data.groups.items():
        degree[mask.count("1")] += len(ids)
    total = data.n
    k = len(data.labels)
    rows = [51 + 6.6*i for i in range(k)]
    totals = list(data.totals())
    # The two left panels share text columns, but use separate zero-based scales.
    for key, x, value, align in [("degree", 1.5, "Sets per member", "left"), ("amount", 41, "n", "right"),
                                 ("fraction", 54, "%", "right")]:
        p.text(key, x, 3.6, value, align, True)
    p.line("degree-rule", 1.5, 7, 54, 7)
    for d in range(1, k+1):
        y = 11 + 24 * (d-1)/(k-1)
        count = degree[d]
        p.text(f"degree-{d}", 5, y, d, "center")
        p.bar("Degree", f"degree-bar-{d}", 10, y-1.35, 19*count/max(degree.values()), 2.7,
              single if d == 1 else shared)
        p.text(f"degree-n-{d}", 41, y, count, "right")
        p.text(f"degree-pct-{d}", 54, y, f"{100*count/total:.1f}", "right")
    p.text("set", 1.5, 42.5, "Set", bold=True)
    p.text("total", 54, 42.5, "Total", "right", True)
    p.line("sets-rule", 1.5, 46, 54, 46)
    unit = 19 / max(one+many for _, one, many in totals)
    for i, (label, one, many) in enumerate(totals):
        y = rows[i]
        p.text(f"name-{i}", 1.5, y, label)
        p.text(f"total-{i}", 54, y, one+many, "right", True)
        p.bar("Set totals", f"single-{i}", 23, y-1.7, unit*one, 3.4, single)
        p.bar("Set totals", f"shared-{i}", 23+unit*one, y-1.7, unit*many, 3.4, shared)

    p.text("exact", 61, 3.6, "Exact intersection (n)", bold=True)
    p.text("union", 102, 3.6, f"Union = {total}")
    for j, (label, color) in enumerate([("One set", single), ("Multiple sets", shared)]):
        x = 130 + 21*j
        p.bar("Key", f"key-{j}", x, 2.2, 4.3, 2.8, color)
        p.text(f"key-label-{j}", x+5.9, 3.6, label)
    peak = max(map(len, data.groups.values()))
    step = 10**max(0, math.floor(math.log10(peak / 4)))
    step *= next(m for m in (1, 2, 3, 4, 5, 10) if 4*step*m >= peak)
    scale = 34 / (step * math.ceil(peak / step))
    p.line("x-axis", axis, 46, 178, 46)
    p.line("y-axis", axis, 46, axis, 12)
    for tick in range(0, peak+step, step):
        y = 46-tick*scale
        p.line(f"tick-{tick}", axis-1, y, axis, y)
        p.text(f"tick-n-{tick}", axis-2, y, tick, "right")
    pitch = (178-axis) / len(data.groups)
    width = min(9, .68*pitch)
    for col, (mask, ids) in enumerate(data.groups.items()):
        x = axis + (col+.5)*pitch
        h = len(ids)*scale
        color = single if mask.count("1") == 1 else shared
        p.bar("Intersections", "bar-"+mask, x-width/2, 46-h, width, h, color)
        p.text("count-"+mask, x, 43.7-h, len(ids), "center")
        active = [y for bit, y in zip(mask, rows) if bit == "1"]
        absent = [y for bit, y in zip(mask, rows) if bit == "0"]
        if len(active) > 1:
            p.line("join-"+mask, x, min(active), x, max(active), 1.4, "Connectors")
        p.dots("in-"+mask, x, active, True, color)
        p.dots("out-"+mask, x, absent, False, color)
    return p, rows[-1] + 4


def render(source, name, palette=None, *, color_map=None):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
        raise ValueError("Use a short filename stem with letters, digits, _ or -")
    data = read_csv(source)
    st.defaults()
    plan, height = make_plan(data, palette, color_map=color_map)
    result = st.assemble_checked(name, WIDTH, height,
             [("", 0, 0, WIDTH, height, plan.draw, plan.annotate)], rules=plan.rules)
    book = Path("lab-notebook")
    figure = Path("figures") / name
    layout = layout_guard.check(figure.with_suffix(".pdf"), figure.with_suffix(".svg"), WIDTH)
    audit = dict(input=Path(source).name, sha256=st.sha(source), python=platform.python_version(),
                 matplotlib=st.mpl.__version__, font=st.mpl.rcParams["font.family"],
                 code_sha256=st.sha(__file__), union=data.n, excluded_zero_ids=data.excluded,
                 color_key=plan.rules.get('color_key'),
                 palette=plan.rules["palette"], set_order=data.labels, exact_masks=data.groups,
                 totals=[dict(label=s, single=u, shared=v, total=u+v) for s,u,v in data.totals()])
    for suffix, payload in [("layout", layout), ("members", audit)]:
        (book / f"{name}-{suffix}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not layout["ok"]:
        raise ValueError(", ".join(layout["errors"]))
    return dict(name=name, union=data.n, excluded=len(data.excluded), intersections=len(data.groups),
                bindings=result["bindings_verified"], appearance=result["appearance_verified"],
                review=layout["review"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--name", default="UpSet")
    parser.add_argument("--palette", help="Card name or two comma-separated built-in HEX values for single, shared")
    parser.add_argument("--color-map", type=Path, help="JSON colour key for single and shared")
    args = parser.parse_args()
    try:
        print(json.dumps(render(args.csv, args.name, args.palette, color_map=args.color_map)))
    except (OSError, csv.Error, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
