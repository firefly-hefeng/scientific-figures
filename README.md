<p align="center">
  <img src="docs/cover.png" width="100%" alt="Scientific Figures · 黑色背景上，青色轮廓勾勒萤火虫的双翅，荧光绿的尾光照亮下方的点阵曲线">
</p>

<p align="center">
  <strong>科研配色、参考图学习与可编辑多面板组图</strong><br>
  <sub>Agent Skill　·　V5.1　·　SVG / PDF / PNG</sub>
</p>

<p align="center">
  <a href="#install"><img src="docs/buttons/install-zh.svg" height="33" alt="安装技能"></a>&thinsp;
  <a href="#reproduce"><img src="docs/buttons/render-zh.svg" height="33" alt="复现示例"></a>&thinsp;
  <a href="gallery/palettes/overview.png"><img src="docs/buttons/colors-zh.svg" height="33" alt="配色参考"></a>&thinsp;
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

Scientific Figures 帮助 Agent 从数据、显微影像和研究设计出发，先确定要让读者看到的关系，再选择合适的画法。图型、画幅、颜色和拼版由任务决定。

- **配色**　[八套色板与 44 个原色](gallery/palettes/index.md)展示点、线、区间和相邻色块。结合真实标记大小和项目已用颜色选择，可以派生深浅或使用自己的颜色。
- **借鉴作品**　提供学习对象时，按[看图手记](references/design/inspiration.md)观察整页、拆解局部技法、联系本次数据，最后把新稿与原作并排复看。自由设计时无需提供参考图。
- **二次加工**　[精修手记](references/design/refinement.md)和[素材目录](assets/catalog/index.md)介绍如何关联实测影像、局部放大与定量读数，保留可复现的数据图层与可编辑的解释层。

[![八套色板的原色、浅填充、线与点](gallery/palettes/overview.png)](gallery/palettes/index.md)

## 从四幅作品学习

[案例画廊](gallery/index.md)保留 V4 原作、局部分析和重绘代码。这些作品示范具体的设计选择，每次作图都可以重新组织版面。

<a id="gallery"></a>

## 01　常见统计图绘制效果展示

[![配对数据主图，包含共享行序的热图、山脊图和森林图，以及关联网络、配对观测和回归图](gallery/F1.png)](docs/plates/F1.pdf)

**模拟数据**　·　[查看 PDF](docs/plates/F1.pdf)　 [分层 SVG](docs/plates/F1.svg)　 [原始表](scripts/examples/pairs.csv)　 [绘图代码](scripts/examples/v4/quant.py)

<a id="details"></a>

## 02　图表细节控制效果展示

[![同一张结肠免疫组化图像的三个窗口、RGB 扫描线与直方图](gallery/F2.png)](docs/plates/F2.pdf)

**显微影像**　·　[查看 PDF](docs/plates/F2.pdf)　 [分层 SVG](docs/plates/F2.svg)　 [原图](scripts/examples/v4/ihc.png)　 [绘图代码](scripts/examples/v4/microscopy.py)

<a id="illustration"></a>

## 03　生物、自然与可视化素材的可控生成展示

[![结肠隐窝横切和展开的柱状细胞、杯状细胞、基底膜与固有层](gallery/F3.png)](docs/plates/F3.pdf)

**结构示意，非等比例**　·　[查看 PDF](docs/plates/F3.pdf)　 [分层 SVG](docs/plates/F3.svg)　 [绘图代码](scripts/examples/v4/tissue.py)

<a id="layout"></a>

## 04　复杂多面板组图排版效果展示

[![180 × 208 mm 的十六分面主图，含跨行个体比较、配对重采样及相关矩阵](gallery/F4.png)](docs/plates/F4.pdf)

**与图 01 共用模拟数据**　·　[查看 PDF](docs/plates/F4.pdf)　 [分层 SVG](docs/plates/F4.svg)　 [绘图代码](scripts/examples/v4/dense.py)

---

<a id="install"></a>

## 在不同 Agent 中使用

Scientific Figures 采用 [Agent Skills](https://agentskills.io/specification) 格式。绘图规范、参考图、示例数据和脚本随技能一起安装。各客户端共用同一份 [SKILL.md](SKILL.md)。

### 安装
可将以下安装请求发给 Agent。
```text
请从 https://github.com/firefly-hefeng/scientific-figures
为当前项目安装 scientific-figures 技能。

先检查是否已有可用的同名技能。若已安装，请先备份本地修改，再按需替换整个目录，以免混入旧版脚本。
若未安装，请把完整仓库安装到你支持的项目级技能目录，
确保 scientific-figures 文件夹下直接包含 SKILL.md。

请读取 SKILL.md，检查 scripts/render.py、gallery/palettes/overview.png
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
git archive --format=zip --prefix=scientific-figures/ --output=scientific-figures.zip HEAD SKILL.md agents assets gallery requirements.txt scripts references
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

## 用于自己的研究

阅读[设计手记](references/design/studio.md)和[视觉设计](references/design/visual.md)，再按需要打开[统计与模型](references/domains/statistics.md)、[组学与网络](references/domains/omics.md)或[影像与空间](references/domains/spatial.md)。[专业工具与示例输入](references/tools/workbench.md)包括 Python 与可选 R 图层。[跨软件拼版](references/tools/assembly.md)按物理尺寸放置图形。实际导出后按[交付审校](references/production/review.md)检查读数、字号、图例和编辑性。

以下工具按需调用。替换为获准查看的文件和新的输出目录。

~~~sh
python -B scripts/palettes.py --list --contrast
python -B scripts/reference.py compare reference.png figures/F.pdf --out proof/comparison
python -B scripts/review.py figures --out proof/figures --geometry
python -B scripts/r_plots.py --probe
~~~

从早期版本升级时，请先备份私人配置并切换到干净目录。V5.1 使用 scripts/review.py 对单图或同目录下的 PDF 与 SVG 配对审校。旧的 batch_review.py、series_review.py 和历史登记流程已退出。可用 --min-pt 指定实际字号下限。颜色约束由具体项目显式启用。色觉模拟另需 colorspacious。scripts/specimen.py 适用于未旋转、不透明的 8 位灰度或 RGB 单帧 PNG，输出原始像素裁片与来源记录。其他位深与复杂格式请使用原生工具。

开发验证在仓库根目录运行。tests 包含数据定义、图形绑定、拼版和审校测试。跨语言测试需要 R 与工具手记中的相应包。小型安装包无需包含 tests 和 docs。

~~~sh
python -B -m unittest discover -s tests
python -B tests/interop.py
~~~

## 数据与图像来源

- 图 01 和 04 采用 24 对模拟观测，供演示统计表达和版面设计使用。
- 图 02 使用 CMMI 拍摄、由 scikit-image 收录的 [免疫组化图像](scripts/examples/v4/source.txt)。标尺用源像素表示，像素来自同一视野。参见[原始许可说明](scripts/examples/v4/LICENSE.txt)。
- 图 03 是代码绘制的组织结构示意，与图 02 没有空间配准关系。结构参考[密歇根大学肠道组织学讲义](https://open.umich.edu/sites/default/files/downloads/01.14.09-hist-velkey-intestines.pdf#page=46)。
- 萤火虫封面由 AI 生成，仅作项目题图。上方四张样图均可由仓库中的代码重绘。

<p align="center"><sub>Scientific Figures　 ·　 <a href="https://github.com/firefly-hefeng">firefly-hefeng</a></sub></p>
