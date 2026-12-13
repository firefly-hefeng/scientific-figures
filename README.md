<p align="center">
  <img src="docs/cover.png" width="100%" alt="Scientific Figures · 一只萤火虫展开双翅，细密的翅脉与组织切面、矩阵色块和等高线相接">
</p>

<p align="center">
  <strong>面向 Codex 的科研绘图与主图拼版技能</strong><br>
  <sub>V4　·　统计图　 /　显微影像　 /　科学插画　 /　多分面主图</sub>
</p>

<p align="center">
  <a href="README.en.md">English</a>　 ·　<a href="#gallery">作品</a>　 ·　<a href="#install">安装</a>　 ·　<a href="#reproduce">复现</a>　 ·　<a href="SKILL.md">技能规范</a>
</p>

---

<a id="gallery"></a>

## 01　沿着一行读数据

选中下图的 **F01**，从左往右看。热图里是 24 对观测的变化，山脊图把变化排成分布，森林图给出均值和 95% 置信区间。视线移到下方的 **e**，还能逐对查看原始数值。

[![配对数据主图，包含共享行序的热图、山脊图和森林图，以及关联网络、配对观测和回归图](references/V4-F1.png)](docs/plates/F1.pdf)

**模拟数据**　·　[查看 PDF](docs/plates/F1.pdf)　 [分层 SVG](docs/plates/F1.svg)　 [原始表](scripts/examples/pairs.csv)　 [绘图代码](scripts/examples/v4/quant.py)

## 02　把一条曲线放回组织中

在 **b** 找到窗口 Ⅱ。它对应 **c** 中间的裁片、**d** 中间的灰色区间和 **e** 中间的直方图。三幅直方图共用分箱与坐标范围，每个窗口各含 1,024 个像素。

[![同一张结肠免疫组化图像的三个窗口、RGB 扫描线与直方图](references/V4-F2.png)](docs/plates/F2.pdf)

**显微影像**　·　[查看 PDF](docs/plates/F2.pdf)　 [分层 SVG](docs/plates/F2.svg)　 [原图](scripts/examples/v4/ihc.png)　 [绘图代码](scripts/examples/v4/microscopy.py)

## 03　从腺腔到细胞

左侧沿腺腔观察上皮的排列，右侧将局部转向、展开。细胞轮廓、核内颗粒、黏液和间质纤维均由矢量路径绘制。打开 SVG，可以分别选取各层，也可以隐藏引线与文字。

[![结肠隐窝横切和展开的柱状细胞、杯状细胞、基底膜与固有层](references/V4-F3.png)](docs/plates/F3.pdf)

**结构示意，非等比例**　·　[查看 PDF](docs/plates/F3.pdf)　 [分层 SVG](docs/plates/F3.svg)　 [绘图代码](scripts/examples/v4/tissue.py)

## 04　十六个分面，一套坐标关系

上方的两张热图共用列序。中间的三列按 A、B、C 分组，依次展示配对观测、重采样分布和逐一剔除的影响。右侧 **f** 跨三行，保留每一对观测的编号，便于回查。底部汇总组间与特征间的关联。

[![180 × 208 mm 的十六分面主图，含跨行个体比较、配对重采样及相关矩阵](references/V4-F4.png)](docs/plates/F4.pdf)

**与图 01 共用模拟数据**　·　[查看 PDF](docs/plates/F4.pdf)　 [分层 SVG](docs/plates/F4.svg)　 [绘图代码](scripts/examples/v4/dense.py)

---

<a id="install"></a>

## 在 Codex 中使用

将仓库克隆到本机技能目录。以下命令适用于默认路径，已安装同名技能时请先保留自己的修改。

```sh
git clone https://github.com/firefly-hefeng/scientific-figures.git "$HOME/.codex/skills/scientific-figures"
```

在新会话里输入 `$scientific-figures`，给出数据、研究问题和目标尺寸。可以这样写。

> 用 $scientific-figures 绘制一张宽 180 mm 的配对研究主图。按受试者 ID 配对，保留个体观测。把热图、差值分布和效应量按特征对齐。用黑色细轴线，共享图例，方法写入图注。交付可编辑 SVG、PDF、绘图代码和复核记录。

<a id="reproduce"></a>

## 在本地重画

无需 Codex 即可运行示例。进入仓库目录，在独立的 Python 3.11 环境中运行下列命令。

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

更多细节见 [绘图与验收方法](references/production.md)、[八组配色](references/palettes.png) 和 [拼版程序](scripts/studio.py)。

## 数据与图像来源

- 图 01 和 04 采用 24 对模拟观测，供演示统计表达和版面设计使用。
- 图 02 使用 CMMI 拍摄、由 scikit-image 收录的 [免疫组化图像](scripts/examples/v4/source.txt)。标尺用源像素表示，像素来自同一视野。参见[原始许可说明](scripts/examples/v4/LICENSE.txt)。
- 图 03 是代码绘制的组织结构示意，与图 02 没有空间配准关系。结构参考[密歇根大学肠道组织学讲义](https://open.umich.edu/sites/default/files/downloads/01.14.09-hist-velkey-intestines.pdf#page=46)。
- 萤火虫封面由 AI 生成，仅作项目题图。上方四张样图均可由仓库中的代码重绘。

<p align="center"><sub>Scientific Figures　 ·　 <a href="https://github.com/firefly-hefeng">firefly-hefeng</a></sub></p>
