<p align="center">
  <img src="docs/cover.png" width="100%" alt="Scientific Figures. Cyan light traces a firefly’s wings against black. Its green glow illuminates a field of dotted curves.">
</p>

<p align="center">
  <strong>Scientific palettes, detailed graphics and precise multi-panel layouts</strong><br>
  <sub>Agent Skill　·　V4　·　SVG / PDF / PNG</sub>
</p>

<p align="center">
  <a href="#install"><img src="docs/buttons/install-en.svg" height="33" alt="Install"></a>&thinsp;
  <a href="#reproduce"><img src="docs/buttons/render-en.svg" height="33" alt="Reproduce"></a>&thinsp;
  <a href="references/palettes.png"><img src="docs/buttons/colors-en.svg" height="33" alt="Palettes"></a>&thinsp;
  <a href="https://github.com/firefly-hefeng/scientific-figures/archive/refs/heads/main.zip"><img src="docs/buttons/download-en.svg" height="33" alt="Download ZIP"></a>&thinsp;
  <a href="README.md"><img src="docs/buttons/language-en.svg" height="33" alt="中文"></a>
</p>

<p align="center">
  <a href="#gallery"><img src="docs/badges/statistics-en.svg" height="24" alt="Statistics"></a>&thinsp;
  <a href="#details"><img src="docs/badges/details-en.svg" height="24" alt="Details"></a>&thinsp;
  <a href="#illustration"><img src="docs/badges/art-en.svg" height="24" alt="Illustration"></a>&thinsp;
  <a href="#layout"><img src="docs/badges/panels-en.svg" height="24" alt="Layout"></a>&thinsp;
  <a href="SKILL.md"><img src="docs/badges/guide-en.svg" height="24" alt="Skill guide"></a>
</p>

**Colour**　Start with one of [eight palettes with 44 inks](references/palettes.png), supplement it when needed and keep group colours consistent across panels.<br>
**Layers**　Add confidence bands and marginal densities to plots. Edit illustrations layer by layer.<br>
**Layout**　Place panels in millimetres and align heatmaps, ridgelines and forest plots row by row.

---

<a id="gallery"></a>

## 01　Common statistical plots

[![Aligned heatmap, ridgelines and intervals above a network, paired observations and a regression with marginal densities](references/V4-F1.png)](docs/plates/F1.pdf)

**Simulated data**　·　[PDF](docs/plates/F1.pdf)　 [Layered SVG](docs/plates/F1.svg)　 [Input](scripts/examples/pairs.csv)　 [Source](scripts/examples/v4/quant.py)

<a id="details"></a>

## 02　Fine control of figure details

[![A single immunohistochemistry field, three registered windows, an RGB line scan and channel histograms](references/V4-F2.png)](docs/plates/F2.pdf)

**Microscopy**　·　[PDF](docs/plates/F2.pdf)　 [Layered SVG](docs/plates/F2.svg)　 [Original image](scripts/examples/v4/ihc.png)　 [Source](scripts/examples/v4/microscopy.py)

<a id="illustration"></a>

## 03　Controlled generation of biological illustrations, natural forms and visual assets

[![A colonic crypt in cross section and an unfolded detail of epithelial cells, the basement membrane and lamina propria](references/V4-F3.png)](docs/plates/F3.pdf)

**Schematic, not to scale**　·　[PDF](docs/plates/F3.pdf)　 [Layered SVG](docs/plates/F3.svg)　 [Source](scripts/examples/v4/tissue.py)

<a id="layout"></a>

## 04　Complex multi-panel layouts

[![A 180 by 208 mm plate with sixteen panels including a tall paired comparison, resampling distributions and a correlation matrix](references/V4-F4.png)](docs/plates/F4.pdf)

**Same simulated data as figure 01**　·　[PDF](docs/plates/F4.pdf)　 [Layered SVG](docs/plates/F4.svg)　 [Source](scripts/examples/v4/dense.py)

---

<a id="install"></a>

## Use with your agent

Scientific Figures follows the [Agent Skills](https://agentskills.io/specification) format. Every client uses the same [SKILL.md](SKILL.md), reference images, example data and plotting scripts.

### Install

Run the [Skills CLI](https://github.com/vercel-labs/skills) from your project directory and select the agents and installation scope when prompted.

```sh
npx skills add firefly-hefeng/scientific-figures --skill scientific-figures
```

For manual installation, clone or extract the repository into one of these project directories. Place `SKILL.md` directly inside `scientific-figures/`. Choose one installation method per client.

| Agent | Project skill directory |
| --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) · [Gemini CLI](https://geminicli.com/docs/cli/skills/) · [Cursor](https://cursor.com/docs/skills) | `.agents/skills/scientific-figures/` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/scientific-figures/` |
| [OpenClaw](https://docs.openclaw.ai/tools/skills) | `skills/scientific-figures/` |

### Use

Start a new session and describe your data, research question and print dimensions. If your client lacks skill discovery, give it the local path to `SKILL.md` and ask it to read the instructions and relevant files alongside it.

> Use scientific-figures to make a 180 mm plate for a paired study. Match records by participant ID and show the observations. Align the heatmap, change distributions and effect estimates by feature. Use thin black axes and a shared key. Put the methods in the caption. Include layered SVG, PDF, plotting code and a review log.

Rendering needs a working plotting environment. An agent without code execution can prepare scripts. Visual review requires access to the rendered figures.

<details>
<summary>Build a compact ZIP for clients that import skills</summary>

Run this from the root of a Git clone. The archive contains the committed instructions, scripts, dependency list, reference images and example inputs under a single directory.

```sh
git archive --format=zip --prefix=scientific-figures/ --output=scientific-figures.zip HEAD SKILL.md requirements.txt scripts references
```

</details>

<a id="reproduce"></a>

## Reproduce the gallery

The examples run independently of any agent. From the skill directory in a fresh Python 3.11 environment, run

```sh
python -m pip install -r requirements.txt
python scripts/render.py all --out build
```

For one plate, replace `all` with `quant`, `microscopy`, `tissue` or `dense`. Choose a new or empty directory each time. The examples use fixed input schemas and layouts. Adapt fields, axis limits and statistical methods before applying them to other data.

| Folder | Contents |
| --- | --- |
| `figures/` | Four plates and 29 panels, each in SVG, PDF and 300 dpi PNG |
| `layers/` | Original vector exports and transparent annotations |
| `code/` · `data/` | Run-specific scripts, inputs and derived tables |
| `lab-notebook/` | Millimetre coordinates, file hashes and previews |

Run `python scripts/palettes.py --list` and inspect the reference. Use the original HEX values printed on the reference. Bars, distribution fills and ribbons keep full-strength inks. Pass the same local image via `--reference` at planning and final review. The optional local index binds marked originals to cards by SHA-256. Check every selected ink in the SVG and PDF and inspect the rendered pair. Preserve established group colours and record exceptions. Only use `--allow-tints` with explicit endpoints when a measured scale needs intermediate bins. Use `--targets` to match reference anchors, a [named colour key](references/style-check.md#按名称复用项目配色) via `--color-map states.json` to preserve groups, or `--palette` with a quoted, comma-separated HEX sequence. Record the reference, rationale and source inks in the [design](references/series-review.md) under `color`. Unassigned legacy renders are proofs only. Check contrast and similar fills in the [proof reports](references/finishing.md).

New plots start at 8 pt for values, 8.5 pt for ticks and legends, and 9 pt for axis labels at final size. Check the embedded font and physical sizes in the layout report. With an existing R installation, run `python scripts/r_plots.py --probe` for [optional R renderers](references/r-plots.md) using ComplexHeatmap, ggridges, ggbeeswarm and ggalluvial.

Explore the [production notes in Chinese](references/production.md), [eight palettes](references/palettes.png) and [assembly code](scripts/studio.py).

### Check a new figure

**One figure per session.** Start each figure in the same manuscript directory. Before choosing a chart, use the read-only query below with the relevant [task name](references/series-review.md). Inspect previous main and supporting panels separately. Look for [linked observations across reference panels](references/reference-plates.md#从面板之间的对应关系开始). Record the question, unit, readout, main family and alternative in `design.json`. Save the plan before drawing and register the final pair after visual review. Use the installed script path.

```sh
python -B scripts/batch_review.py --consider distribution
python -B scripts/batch_review.py --plan design.json --out lab-notebook/F01-plan
python -B scripts/batch_review.py figures/F01.svg --design lab-notebook/F01-plan/plan.json --out lab-notebook/F01-check --strict-print
```

The default project journal is `lab-notebook/figure-series.json`. Pass the same explicit `--series` file to each command if working directories change. Important figures and repetition signals require a rendered alternative with a different structure and a selection rationale, or a justified exception such as an interval comparison. Failed reviews do not enter the journal. Check the underlying data and rendered pages visually.

With permission to view all locally indexed colour references, run `python scripts/batch_review.py --reference-board lab-notebook/F01-refs.png` to compare equal-size previews and printed swatches. Inspect the original panels for new roles, keep existing group colours and check actual marks in both exports. The typography-only `studio.publication()` context now uses black marks. Pass an explicit palette or colour map for colour figures. For distinct named colours the planning command writes a ready-to-use `colors.json` next to the plan.

Input tables and runnable examples cover [bars](references/bars.md), [composition and flows](references/composition.md), [profiles](references/profile-matrix.md) and [distributions](references/distribution.md). These four CLIs and their Python `render()` functions default to `--edition main`. Request `--edition detail` for a reading copy in a separate directory. Add `--strict-colors` to restrict these four scripts to original swatches, black and white. For a set of figures, prepare a [review plan](references/series-review.md) and run `python scripts/batch_review.py plan.json --out lab-notebook/review-01 --strict-print`. Check the counts and panel assignments, then inspect the rendered plates.

For custom plots, use [a shared style](references/production.md) with Matplotlib and [ggplot2](references/r-plots.md). Inspect an existing pair without registration with `python scripts/batch_review.py Fig.svg --standalone --out proof --strict-print --print-width-mm 89 --fonts Arial`. Substitute the actual placement width and agreed font. Historical examples retain their original typography.

Use `assemble_checked` for new plates or run the command below on an exported SVG. Prepare the [rules](references/style-check.md) from the data and layout before rendering. The checker compares colors, labels, numeric inventories and embedded image digests. Add `bindings` keyed by SVG ID to verify individual labels, interval endpoints and bar vertices. Review any marks outside the declared coverage separately.

```sh
python scripts/style_guard.py figures/F01.svg lab-notebook/rules/F01.json
python scripts/layout_guard.py figures/F01.pdf figures/F01.svg --width-mm 180 --report lab-notebook/F01-layout.json
```

Use `uses` to check ordered SVG marker origins against planned data positions. The second command uses PyMuPDF to compare dimensions and character counts across a single-page PDF and its SVG. Set the intended width, investigate warnings and visually inspect both exports for clipping, collisions and correct legend keys.

## Data and artwork

- Figures 01 and 04 use the same 24 simulated pairs to demonstrate statistical graphics.
- Figure 02 uses a [CMMI image distributed with scikit-image](scripts/examples/v4/source.txt). Bars measure source pixels. All windows come from one field. See the [upstream notices](scripts/examples/v4/LICENSE.txt).
- Figure 03 is a programmatic illustration independent of the field in figure 02. The anatomical reference is the [University of Michigan histology teaching material](https://open.umich.edu/sites/default/files/downloads/01.14.09-hist-velkey-intestines.pdf#page=46).
- The firefly masthead is AI-generated cover art. The four scientific plates are reproducible from the supplied code.

<p align="center"><sub>Scientific Figures　 ·　 <a href="https://github.com/firefly-hefeng">firefly-hefeng</a></sub></p>
