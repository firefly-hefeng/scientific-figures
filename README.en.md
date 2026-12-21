<p align="center">
  <img src="docs/cover.png" width="100%" alt="Scientific Figures. Cyan light traces a firefly’s wings against black. Its green glow illuminates a field of dotted curves.">
</p>

<p align="center">
  <strong>Scientific palettes, visual references and editable multi-panel figures</strong><br>
  <sub>Agent Skill　·　V5.1　·　SVG / PDF / PNG</sub>
</p>

<p align="center">
  <a href="#install"><img src="docs/buttons/install-en.svg" height="33" alt="Install"></a>&thinsp;
  <a href="#reproduce"><img src="docs/buttons/render-en.svg" height="33" alt="Reproduce"></a>&thinsp;
  <a href="gallery/palettes/overview.png"><img src="docs/buttons/colors-en.svg" height="33" alt="Palettes"></a>&thinsp;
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

Scientific Figures helps agents plan, draw and refine research figures from tables, microscopy and study designs. Begin with what readers need to compare, then choose the chart, layout and tools.

- **Colour**　[Eight palettes and 44 source colours](gallery/palettes/index.md) preview marks, strokes, intervals and adjacent fills. Adapt them to your data or use your own colours.
- **Learning from a reference**　When you supply a visual example, the [reference guide](references/design/inspiration.md) walks through the whole page, a distinctive technique, its scientific meaning in the new figure and a side-by-side review. No reference is required for free design.
- **Refinement**　The [refinement guide](references/design/refinement.md) and [asset guide](assets/catalog/index.md) connect original images, details and quantitative marks while keeping annotations editable.

[![Eight palettes with points, strokes and light fills](gallery/palettes/overview.png)](gallery/palettes/index.md)

## Learn from four examples

The [gallery](gallery/index.md) retains the V4 plates and their source code. The layouts illustrate choices for specific studies. Adapt them to your own question.

<a id="gallery"></a>

## 01　Common statistical plots

[![Aligned heatmap, ridgelines and intervals above a network, paired observations and a regression with marginal densities](gallery/F1.png)](docs/plates/F1.pdf)

**Simulated data**　·　[PDF](docs/plates/F1.pdf)　 [Layered SVG](docs/plates/F1.svg)　 [Input](scripts/examples/pairs.csv)　 [Source](scripts/examples/v4/quant.py)

<a id="details"></a>

## 02　Fine control of figure details

[![A single immunohistochemistry field, three registered windows, an RGB line scan and channel histograms](gallery/F2.png)](docs/plates/F2.pdf)

**Microscopy**　·　[PDF](docs/plates/F2.pdf)　 [Layered SVG](docs/plates/F2.svg)　 [Original image](scripts/examples/v4/ihc.png)　 [Source](scripts/examples/v4/microscopy.py)

<a id="illustration"></a>

## 03　Controlled generation of biological illustrations, natural forms and visual assets

[![A colonic crypt in cross section and an unfolded detail of epithelial cells, the basement membrane and lamina propria](gallery/F3.png)](docs/plates/F3.pdf)

**Schematic, not to scale**　·　[PDF](docs/plates/F3.pdf)　 [Layered SVG](docs/plates/F3.svg)　 [Source](scripts/examples/v4/tissue.py)

<a id="layout"></a>

## 04　Complex multi-panel layouts

[![A 180 by 208 mm plate with sixteen panels including a tall paired comparison, resampling distributions and a correlation matrix](gallery/F4.png)](docs/plates/F4.pdf)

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
git archive --format=zip --prefix=scientific-figures/ --output=scientific-figures.zip HEAD SKILL.md agents assets gallery requirements.txt scripts references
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

## Make a figure for your study

Start with the [design guide](references/design/studio.md) and [visual principles](references/design/visual.md). Consult the guides for [statistics](references/domains/statistics.md), [omics](references/domains/omics.md) or [spatial images](references/domains/spatial.md) as needed. The [tools guide](references/tools/workbench.md) covers Python and optional R renderers. Use [assembly](references/tools/assembly.md) for physical placement and [review](references/production/review.md) to check the rendered output.

Choose the commands you need. Substitute authorised inputs and fresh output directories.

~~~sh
python -B scripts/palettes.py --list --contrast
python -B scripts/reference.py compare reference.png figures/F.pdf --out proof/comparison
python -B scripts/review.py figures --out proof/figures --geometry
python -B scripts/r_plots.py --probe
~~~

Back up private configuration and install into a clean directory when upgrading. In V5.1, scripts/review.py inspects a single figure or paired PDF and SVG files in one directory. It replaces the old batch_review.py and series_review.py workflow. Pass --min-pt for a required type size and enable strict colour controls when your project needs them. Colour vision simulations need colorspacious. For unrotated opaque single-frame 8-bit grayscale or RGB PNGs, scripts/specimen.py records original pixel windows and provenance. Use native image tools for other bit depths and formats.

Run development checks from the repository root. The tests cover scientific definitions, mark bindings, assembly and review. The cross-language check requires R and the packages in the tools guide. Compact installations can omit tests and docs.

~~~sh
python -B -m unittest discover -s tests
python -B tests/interop.py
~~~

## Data and artwork

- Figures 01 and 04 use the same 24 simulated pairs to demonstrate statistical graphics.
- Figure 02 uses a [CMMI image distributed with scikit-image](scripts/examples/v4/source.txt). Bars measure source pixels. All windows come from one field. See the [upstream notices](scripts/examples/v4/LICENSE.txt).
- Figure 03 is a programmatic illustration independent of the field in figure 02. The anatomical reference is the [University of Michigan histology teaching material](https://open.umich.edu/sites/default/files/downloads/01.14.09-hist-velkey-intestines.pdf#page=46).
- The firefly masthead is AI-generated cover art. The four scientific plates are reproducible from the supplied code.

<p align="center"><sub>Scientific Figures　 ·　 <a href="https://github.com/firefly-hefeng">firefly-hefeng</a></sub></p>
