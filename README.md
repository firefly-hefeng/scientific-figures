<p align="center">
  <img src="docs/cover.png" width="100%" alt="Scientific Figures · 黑色背景上，青色轮廓勾勒萤火虫的双翅，荧光绿的尾光照亮下方的点阵曲线">
</p>

<p align="center">
  <strong>美观科学配色方案， 高质量图表呈现方案， 复杂组图和复合图表拼接控制</strong><br>
  <sub>Agent Skill　·　V4　·　SVG / PDF / PNG</sub>
</p>

<p align="center">
  <a href="#install"><img src="docs/buttons/install-zh.svg" height="33" alt="安装技能"></a>&thinsp;
  <a href="#reproduce"><img src="docs/buttons/render-zh.svg" height="33" alt="复现示例"></a>&thinsp;
  <a href="references/palettes.png"><img src="docs/buttons/colors-zh.svg" height="33" alt="配色参考"></a>&thinsp;
  <a href="https://github.com/firefly-hefeng/scientific-figures/archive/refs/heads/main.zip"><img src="docs/buttons/download-zh.svg" height="33" alt="下载 ZIP"></a>&thinsp;
  <a href="README.en.md"><img src="docs/buttons/language-zh.svg" height="33" alt="English"></a>
</p>

<p align="center">
  <a href="#gallery"><img src="docs/badges/statistics-zh.svg" height="24" alt="统计绘图"></a>&thinsp;
  <a href="#details"><img src="docs/badges/details-zh.svg" height="24" alt="细节控制"></a>&thinsp;
  <a href="#illustration"><img src="docs/badges/art-zh.svg" height="24" alt="素材生成"></a>&thinsp;
  <a href="#layout"><img src="docs/badges/panels-zh.svg" height="24" alt="复杂拼版"></a>&thinsp;
  <a href="SKILL.md"><img src="docs/badges/guide-zh.svg" height="24" alt="技能规范"></a>
</p>

本skill涵盖了图表设计、绘制和组图拼接的完整工作流，可以接入科研/汇报/展示等场景制图的任一阶段，并通过学习顶尖期刊中代表性图表绘制特点和工作流，达到发表级的美观程度和质量。同时产出矢量可编辑图表，可以便捷衔接后续改进和优化。

**科学配色**　对照参考图标色，从 [8 组色板的 44 个原色](references/palettes.png) 中优先取对应色板的原色，柱面、分布和流带保持原色，用[名称配色表](references/style-check.md#按名称复用项目配色)让同一组别跨图同色。有序水平按明度排列，正负变化围绕零点分色。<br>
**分层绘图**　用代码从原始数据绘制散点、置信带和边缘分布。插画的轮廓、纹理与标注可分别编辑。<br>
**精细拼版**　按毫米定位子图，逐行对齐热图、山脊图和森林图等数据驱动型子图。跨行、跨列组合时保留坐标范围与色阶。解决agent机械分区排版问题。<br>
**风格控制**  固定了来自顶级刊物代表性图表的隐性经验，比如极少图注、淡黑色细线勾线、子图的二次面板扩充、可视化素材与固定统计图表的拼接。

---

<a id="gallery"></a>

## 01　常见统计图绘制效果展示

[![配对数据主图，包含共享行序的热图、山脊图和森林图，以及关联网络、配对观测和回归图](references/V4-F1.png)](docs/plates/F1.pdf)

**模拟数据**　·　[查看 PDF](docs/plates/F1.pdf)　 [分层 SVG](docs/plates/F1.svg)　 [原始表](scripts/examples/pairs.csv)　 [绘图代码](scripts/examples/v4/quant.py)

<a id="details"></a>

## 02　图表细节控制效果展示

[![同一张结肠免疫组化图像的三个窗口、RGB 扫描线与直方图](references/V4-F2.png)](docs/plates/F2.pdf)

**显微影像**　·　[查看 PDF](docs/plates/F2.pdf)　 [分层 SVG](docs/plates/F2.svg)　 [原图](scripts/examples/v4/ihc.png)　 [绘图代码](scripts/examples/v4/microscopy.py)

<a id="illustration"></a>

## 03　生物、自然与可视化素材的可控生成展示

[![结肠隐窝横切和展开的柱状细胞、杯状细胞、基底膜与固有层](references/V4-F3.png)](docs/plates/F3.pdf)

**结构示意，非等比例**　·　[查看 PDF](docs/plates/F3.pdf)　 [分层 SVG](docs/plates/F3.svg)　 [绘图代码](scripts/examples/v4/tissue.py)

<a id="layout"></a>

## 04　复杂多面板组图排版效果展示

[![180 × 208 mm 的十六分面主图，含跨行个体比较、配对重采样及相关矩阵](references/V4-F4.png)](docs/plates/F4.pdf)

**与图 01 共用模拟数据**　·　[查看 PDF](docs/plates/F4.pdf)　 [分层 SVG](docs/plates/F4.svg)　 [绘图代码](scripts/examples/v4/dense.py)

---

<a id="install"></a>

## 在不同 Agent 中使用

Scientific Figures 采用 [Agent Skills](https://agentskills.io/specification) 格式。绘图规范、参考图、示例数据和脚本随技能一起安装。各客户端共用同一份 [SKILL.md](SKILL.md)。

### 安装
直接复制如下部分给agent：
```text
请从 https://github.com/firefly-hefeng/scientific-figures
为当前项目安装 scientific-figures 技能。

先检查是否已有可用的同名技能。若已安装，请直接复用并保留本地修改。
若未安装，请把完整仓库安装到你支持的项目级技能目录，
确保 scientific-figures 文件夹下直接包含 SKILL.md。

请读取 SKILL.md，检查 scripts/render.py、references/palettes.png
和 requirements.txt 是否齐全。告诉我安装路径、验证结果、
是否需要开启新会话，并给我一条可以直接试用的绘图指令。
```

在项目目录中运行 [Skills CLI](https://github.com/vercel-labs/skills)，按提示选择要使用的 Agent 和安装范围。

```sh
npx skills add firefly-hefeng/scientific-figures --skill scientific-figures
```

也可以将仓库克隆或解压到下列任一项目目录，确保 `SKILL.md` 直接位于 `scientific-figures/` 下。同一客户端选择一种安装方式即可。

| Agent | 项目内的技能目录 |
| --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) · [Gemini CLI](https://geminicli.com/docs/cli/skills/) · [Cursor](https://cursor.com/docs/skills) | `.agents/skills/scientific-figures/` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/scientific-figures/` |
| [OpenClaw](https://docs.openclaw.ai/tools/skills) | `skills/scientific-figures/` |

### 使用

在新会话里用自然语言说明数据、研究问题与印刷尺寸。如果客户端没有技能发现功能，可以直接指定本地 `SKILL.md` 的路径，让 Agent 读取并按需打开相邻目录里的资源。

> 请用 scientific-figures 绘制一张宽 180 mm 的配对研究主图。按受试者 ID 配对，保留个体观测。把热图、差值分布和效应量按特征对齐。用黑色细轴线，共享图例，方法写入图注。交付可编辑 SVG、PDF、绘图代码和复核记录。

实际绘图需要可用的绘图环境。没有代码执行权限时，Agent 可以准备脚本。目视复核需要查看渲染后的图件。

<details>
<summary>打包成可导入的轻量 ZIP</summary>

在克隆的仓库根目录运行下列命令。压缩包包含已提交的技能指令、脚本、依赖清单、参考图和示例输入，保留单一顶层目录。

```sh
git archive --format=zip --prefix=scientific-figures/ --output=scientific-figures.zip HEAD SKILL.md requirements.txt scripts references
```

</details>

<a id="reproduce"></a>

## 在本地重画

四张示例可独立运行。进入技能目录，在独立的 Python 3.11 环境中运行下列命令。

```sh
python -m pip install -r requirements.txt
python scripts/render.py all --out build
```

只画一张时，把 `all` 换为 `quant`、`microscopy`、`tissue` 或 `dense`。每次使用新目录或空目录。示例使用随仓库提供的数据和预设布局，换用自己的数据时需要调整字段、坐标范围和统计方法。

| 输出目录 | 可检查的内容 |
| --- | --- |
| `figures/` | 4 张主图与 29 张分面，每张均有 SVG、PDF 和 300 dpi PNG |
| `layers/` | 代码直接导出的底图和独立透明标注层 |
| `code/` · `data/` | 本次运行使用的脚本、原始输入与派生数据 |
| `lab-notebook/` | 毫米坐标、文件校验值和组图预览 |

先用 `python scripts/palettes.py --list` 看全库。本机已登记且允许读取全部标色原图时，用 `python scripts/batch_review.py --reference-board lab-notebook/F01-refs.png` 并排比较原图、色块和色号。分开检查新角色和既有组色。无参 `studio.publication()` 仅用黑白。先打开原图，读取图下标色，优先试对应卡内与当前数据角色相符的组合。既有同名组保留颜色。规划与单图验收均传 `--reference 原图`，核查两次文件摘要、每种原色和实际 SVG、PDF。索引可按文件内容绑定色板，规则见[连续出图](references/series-review.md)。主数据不自动混白。确需定量中间档才显式启用 `--allow-tints`，同时写清原因。按名称复用时，可直接用计划目录生成的 `--color-map colors.json`，或用 `--palette` 指定带引号、逗号分隔的原色序列。可用 `--targets` 辅助匹配参考色。彩色图在[逐张计划](references/series-review.md)的 `color` 中记录参考、取舍和原色。未指定配色的旧调用只供试绘。核对[校样报告](references/finishing.md)中的文字对比与近色提示。

新图默认按最终尺寸选择 Arial 等专业无衬线字体，辅助读数从 8 pt 起，刻度和图例约 8.5 pt，轴名约 9 pt。导出后[复核实际字体与字号](references/style-check.md)。已有 R 环境可用 `python scripts/r_plots.py --probe`，按任务调用 [ComplexHeatmap、ggridges、ggbeeswarm 与 ggalluvial](references/r-plots.md)。只有对应的 R 图型需要这些包。

更多细节见 [绘图与验收方法](references/production.md)、[八组配色](references/palettes.png) 和 [拼版程序](scripts/studio.py)。

### 检查新图

**每轮只交一张图**也先看同稿最近的主图和辅助面。未确定图型时用 `--consider` 只读查询，下面以分布问题为例。按[任务和历史说明](references/series-review.md)选择实际任务，结合[参考图的跨面关系](references/reference-plates.md#从面板之间的对应关系开始)比较两种读法。按本稿根目录运行，脚本路径换成实际安装位置。先咨询并保存计划，成图目检后登记。

```sh
python -B scripts/batch_review.py --consider distribution
python -B scripts/batch_review.py --plan design.json --out lab-notebook/F01-plan
python -B scripts/batch_review.py figures/F01.svg --design lab-notebook/F01-plan/plan.json --out lab-notebook/F01-check --strict-print
```

默认记录在该项目的 `lab-notebook/figure-series.json`。换工作目录时各步都用 `--series` 指向同一文件。重要图或重复提示需要提交结构不同的实绘备选和取舍依据。有明确统计理由时可说明为何保留同一图型。登记失败不计入历史，图形识别只辅助目检。

用户数据的命令和输入表见[柱状图](references/bars.md)、[组成与转移](references/composition.md)、[多来源矩阵](references/profile-matrix.md)和[分布](references/distribution.md)。这四组脚本的命令行与 Python `render()` 默认绘主图（`--edition main`）。用 `--edition detail` 绘查数版，分别存入独立目录。加 `--strict-colors` 可锁定原色。批量交付时按[整组审校](references/series-review.md)准备清单，运行 `python scripts/batch_review.py plan.json --out lab-notebook/review-01 --strict-print`，核对计数与分面并查看实际渲染。

自写绘图或改已有稿件，见[跨图复用样式](references/production.md)与[自写 R 图层](references/r-plots.md)。一份 `style.json` 可供 Matplotlib 和 ggplot2 共用。只检查外来图件可运行 `python scripts/batch_review.py Fig.svg --standalone --out proof --strict-print --print-width-mm 89 --fonts Arial`，用实际插入宽度和约定字体替换示例参数。此命令不登记新图。

新图可用 `assemble_checked` 拼版，或在导出后运行下方命令。[验收清单](references/style-check.md)从输入和设计生成，核对原始色值与登记的浅色配方、标签、数字及内嵌图像指纹。用 `bindings` 按 SVG 对象 ID 进一步核对数据标签、区间端点和条形顶点。未登记的对象仍需独立复核。

```sh
python scripts/style_guard.py figures/F01.svg lab-notebook/rules/F01.json
python scripts/layout_guard.py figures/F01.pdf figures/F01.svg --width-mm 180 --report lab-notebook/F01-layout.json
```

用 `uses` 登记散点系列，按绘图顺序核对每个引用符号的锚点。第二条命令用 PyMuPDF 比对单页 PDF 与 SVG 的尺寸和字符计数。按目标栏宽检查预警，再分别打开两种成图核对图例、裁切和遮挡。

## 数据与图像来源

- 图 01 和 04 采用 24 对模拟观测，供演示统计表达和版面设计使用。
- 图 02 使用 CMMI 拍摄、由 scikit-image 收录的 [免疫组化图像](scripts/examples/v4/source.txt)。标尺用源像素表示，像素来自同一视野。参见[原始许可说明](scripts/examples/v4/LICENSE.txt)。
- 图 03 是代码绘制的组织结构示意，与图 02 没有空间配准关系。结构参考[密歇根大学肠道组织学讲义](https://open.umich.edu/sites/default/files/downloads/01.14.09-hist-velkey-intestines.pdf#page=46)。
- 萤火虫封面由 AI 生成，仅作项目题图。上方四张样图均可由仓库中的代码重绘。

<p align="center"><sub>Scientific Figures　 ·　 <a href="https://github.com/firefly-hefeng">firefly-hefeng</a></sub></p>
