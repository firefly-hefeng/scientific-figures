<p align="center">
  <img src="docs/cover.png" width="100%" alt="Scientific Figures. A firefly with translucent wings above tissue cross sections, matrix tiles and contour lines.">
</p>

<p align="center">
  <strong>A Codex skill for drawing and assembling scientific figures</strong><br>
  <sub>V4　·　Statistics　 /　Microscopy　 /　Illustration　 /　Multi-panel plates</sub>
</p>

<p align="center">
  <a href="README.md">中文</a>　 ·　<a href="#gallery">Gallery</a>　 ·　<a href="#install">Install</a>　 ·　<a href="#reproduce">Reproduce</a>　 ·　<a href="SKILL.md">Skill instructions</a>
</p>

---

<a id="gallery"></a>

## 01　Read across a row

Follow **F01** from left to right. Each heatmap cell represents a change within one of 24 pairs. The ridge shows the distribution of those changes. The forest plot estimates their mean and 95% confidence interval. Panel **e** brings the original pairs back into view.

[![Aligned heatmap, ridgelines and intervals above a network, paired observations and a regression with marginal densities](references/V4-F1.png)](docs/plates/F1.pdf)

**Simulated data**　·　[PDF](docs/plates/F1.pdf)　 [Layered SVG](docs/plates/F1.svg)　 [Input](scripts/examples/pairs.csv)　 [Source](scripts/examples/v4/quant.py)

## 02　Trace a curve back to tissue

Find window **II** in panel **b**. It corresponds to the middle crop in **c**, the middle shaded interval in **d** and the middle histogram in **e**. All three histograms use the same bins and axes. Each window contains 1,024 pixels.

[![A single immunohistochemistry field, three registered windows, an RGB line scan and channel histograms](references/V4-F2.png)](docs/plates/F2.pdf)

**Microscopy**　·　[PDF](docs/plates/F2.pdf)　 [Layered SVG](docs/plates/F2.svg)　 [Original image](scripts/examples/v4/ihc.png)　 [Source](scripts/examples/v4/microscopy.py)

## 03　From lumen to cell

The left panel follows the epithelial ring around a crypt lumen. The right panel unfolds a segment to show the apical surface, mucin granules and basal structures. In the SVG, individual cells and tissue layers can be selected separately from the labels and leaders.

[![A colonic crypt in cross section and an unfolded detail of epithelial cells, the basement membrane and lamina propria](references/V4-F3.png)](docs/plates/F3.pdf)

**Schematic, not to scale**　·　[PDF](docs/plates/F3.pdf)　 [Layered SVG](docs/plates/F3.svg)　 [Source](scripts/examples/v4/tissue.py)

## 04　Sixteen panels, one set of observations

The upper heatmaps keep the same column order. The middle columns follow sets A, B and C through paired measurements, bootstrap distributions and leave-one-out estimates. Panel **f** spans three rows so that every pair remains identifiable. The last row compares associations across sets and features.

[![A 180 by 208 mm plate with sixteen panels including a tall paired comparison, resampling distributions and a correlation matrix](references/V4-F4.png)](docs/plates/F4.pdf)

**Same simulated data as figure 01**　·　[PDF](docs/plates/F4.pdf)　 [Layered SVG](docs/plates/F4.svg)　 [Source](scripts/examples/v4/dense.py)

---

<a id="install"></a>

## Install for Codex

Clone the repository into your local skills directory. This example uses the default path. If a copy already exists, preserve any local edits before updating.

```sh
git clone https://github.com/firefly-hefeng/scientific-figures.git "$HOME/.codex/skills/scientific-figures"
```

Invoke `$scientific-figures` in a new session. Include the data, the question and the intended print size.

> Use $scientific-figures to make a 180 mm plate for a paired study. Match records by participant ID and show the observations. Align the heatmap, change distributions and effect estimates by feature. Use thin black axes and a shared key. Put the methods in the caption. Include layered SVG, PDF, plotting code and a review log.

<a id="reproduce"></a>

## Reproduce the gallery

The Python examples run independently of Codex. From the repository root in a fresh Python 3.11 environment, run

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

Explore the [production notes in Chinese](references/production.md), [eight palettes](references/palettes.png) and [assembly code](scripts/studio.py).

## Data and artwork

- Figures 01 and 04 use the same 24 simulated pairs to demonstrate statistical graphics.
- Figure 02 uses a [CMMI image distributed with scikit-image](scripts/examples/v4/source.txt). Bars measure source pixels. All windows come from one field. See the [upstream notices](scripts/examples/v4/LICENSE.txt).
- Figure 03 is a programmatic illustration independent of the field in figure 02. The anatomical reference is the [University of Michigan histology teaching material](https://open.umich.edu/sites/default/files/downloads/01.14.09-hist-velkey-intestines.pdf#page=46).
- The firefly masthead is AI-generated cover art. The four scientific plates are reproducible from the supplied code.

<p align="center"><sub>Scientific Figures　 ·　 <a href="https://github.com/firefly-hefeng">firefly-hefeng</a></sub></p>
