# 按读数选择 R 绘图库

作图前在稿件根目录运行[单张连续出图](series-review.md)的计划步骤。下列 R 命令负责原生渲染。回到稿件根目录，指向对应输出目录里的 SVG，用同一计划执行最终登记。保留同级 `code/options.json`、`lab-notebook/` 和 `figures/` 以便核对两稿来源。与 Python 交替出图时共用历史和名称配色表。

在技能目录运行 `python scripts/r_plots.py --probe`。本机已有 R 时，入口按给定的 `--rscript`、PATH、Windows 的 R 注册信息依次定位。每次以独立的 `Rscript --vanilla` 运行，不读取项目启动脚本，不自动安装包或修改库。仅在选用 R 入口时需要下列包。依赖只在项目启动脚本可见时，请在该项目已配置的环境中运行并重新检查可用性。

所有图共用 `jsonlite`、`svglite`、`systemfonts` 与 R 的 Cairo PDF 设备，Python 使用项目原有的 lxml 与 PyMuPDF。验证组合为 R 4.6.1、jsonlite 2.0.0、svglite 2.2.2、systemfonts 1.3.2、ComplexHeatmap 2.28.0、ggplot2 4.0.3、ggridges 0.5.7、ggbeeswarm 0.7.3、ggalluvial 0.12.6。版本号为复现实测记录。遇到不同 SVG 样式声明会停止并保留原件供核对。

| 问题 | 调用的脚本与库 | 如何读与核对 |
|---|---|---|
| 哪些行列相似，哪些值缺测 | [r_heatmap.R](../scripts/r_heatmap.R) · ComplexHeatmap | 原量纲欧氏距离，平均连接。只用完整行建两棵树。部分缺测行按原序另放，× 表示缺测。右侧分子为正值数，分母含真零。导出叶序、合并和树高。|
| 哪些集合组合精确共现 | [r_upset.R](../scripts/r_upset.R) · ComplexHeatmap UpSet | 按集合个数分段，再按精确组合数降序。集合总量拆成独占和共享。全零成员单列 None，保留 ID。用并集核对横向各柱之和。|
| 批次分布的峰和尾部如何变化 | [r_distribution.R](../scripts/r_distribution.R) · ggplot2 + ggridges | 分组顺序取首次出现。共用指定高斯核带宽、481 点网格及纵向倍率。短刻痕标原始值，较长刻痕标重复值，核密度尾部不代表超限人数。|
| 各组有哪些真实观测 | 同一分布脚本 · ggplot2 + ggbeeswarm | 每个 ID 一个点，只横向避让。按每组点云与窄箱的总宽度对齐组名中心。右侧窄箱为 Q1 到 Q3，横线为中位数，按 R type 7 插值。导出最终逐点位置、箱体左右边界与各组分位数。|
| 同一对象贯穿哪些阶段 | [r_alluvial.R](../scripts/r_alluvial.R) · ggplot2 + ggalluvial | 每条带表示一条完整路径，色调始终对应起点。各阶段节点按当前状态着色。下表每列一种路径，连续同状态合并，最底行是次数。带交叉时查下表。只有分阶段总数时不能还原个体流向。|

## 用随附模拟表试绘

在技能目录执行，`--out` 指向新目录或空目录。每个案例都有独立的源文件、表格及输出。若要在其他目录执行，请替换程序与输入路径。

```sh
python scripts/r_plots.py heatmap references/inputs/profile.csv --unit "Pearson r" --out trial/R01
python scripts/r_plots.py ridge references/inputs/deviation.csv --unit "Thickness deviation (nm)" --bw 0.28 --out trial/R02
python scripts/r_plots.py swarm references/inputs/film.csv --unit "Film thickness (nm)" --out trial/R03
python scripts/r_plots.py alluvial references/inputs/composition_paths.csv --unit Channels --out trial/R04
python scripts/r_plots.py upset references/inputs/upset.csv --unit Particles --out trial/R05
```

## 从参考图确定颜色

五个入口均从[全部内置原色](style-check.md#按名称复用项目配色)中选色。优先核对参考图的标注色号，从对应色板选择原色，保留相邻面板的同名映射。按项目分组名传入 `--color-map groups.json`，或按本图的语义顺序传入 `--palette "#RRGGBB,#RRGGBB"`，将占位值换成真实的内置色号。不同色卡的原色可组合。传入单个色卡名称会主动限制可选范围。未指定颜色的试绘使用与 Python 共用的技术筛选，只供初看。正式出图应记录选择依据并在实际图上复核。

| 入口 | 颜色含义与顺序 |
|---|---|
| ridge、swarm | 按组名绑定。显式颜色列表遵循表中组名首次出现顺序。仅传一个 HEX 可让各组使用同色，由位置和文字区分。 |
| alluvial | 按状态名绑定，首次出现顺序按行读取各阶段。色带采用起始状态的颜色，节点采用当前状态的颜色。 |
| upset | `single` 对应仅一个集合，`shared` 对应多个集合。传两个原色时按此顺序。 |
| heatmap | 两端用 `negative`、`positive`，或给出 `-3`、`-2`、`-1`、`1`、`2`、`3` 六档。负值在前，两侧向零靠近时逐渐变浅。白色零点独立，缺测用 ×。同一映射中不得混用两种键。 |

在名称表中用 `colors` 对象保存各名称与原始 HEX 值。表中的其他分类可保留供下一幅图使用。山脊、蜂群、四分位箱、节点、流带与交集柱均直接使用原色。热图默认采用六个原色。只有定量量表明确固定两个端点并加 `--allow-tints` 时，才会由两端向零派生 60% 和 25% 填色。其他图型与 `--strict-colors` 均不接受此选项。热图和流图的文字、蜂群图的中位线都按所在底色亮度选黑或白。各图原稿保留 `code/options.json` 中的颜色、派生配方或映射文件摘要，便于跨次复验。

## 替换数据

- 通用参数包括 `--name`、`--font`、`--width`（89–180 mm）、`--palette` 和 `--strict-colors`。使用 UTF-8 单行记录、互异的列名和简短标签。默认字体优先 Arial，其次 Liberation Sans 或 DejaVu Sans。先确认字形和粗体可用。宽度不够时调整栏宽或分面。Cairo 画幅取最近的整点，两种设备使用同一尺寸，宽高与指定值各差至多约 0.18 mm。
- 矩阵首列为唯一行名，后接 2–8 列同量纲数值。3–30 行，至少三行完整，空格位用空字段，最多三位小数。`--step` 指定每侧三档的单档宽度，绝对值不超过其三倍。空间紧时列名转 55°。树的左右排列可能有等价解，跨图核对通过 ID 追踪。
- 集合表首列 id，后接 3–6 列严格的 0 或 1。组合塞不下时拆面，避免暗中截掉小组合。
- 分布表用 id,group,value，连续测量，每个独立单位出现一次，最多六组，每组不超过 250 条。山脊每组至少八条、三个不同值。`--bw` 用测量单位指定。保留有意义的组序，名义分类不默认暗示趋势。
- 流向表首列为唯一 id 或正整数 count，随后是 2–5 个阶段，2–4 种状态，每行一条完整路径。相同路径加总。至少两条不同路径。若对象在中间失访，应事先明确定义状态与分母。分布和流向都能复用[按名称固定的色表](style-check.md#按名称复用项目配色)。
- 项目已有合适的 R 包时保留对象和统计定义。网络可按已有节点与边表检查 ggraph/igraph，系统树可按原树检查 ggtree，环形连接可按原始配对权重检查 circlize。它们没有接入上述五个入口。调用前另查已装版本的帮助、对象结构和坐标，保留直接的数量对照。不得用默认配色和标签替代排版复核。

## 项目自写 ggplot2 图

从[共用设置](production.md)读取项目的 `style.json`。使用 [r_style.R](../scripts/r_style.R) 给局部图对象加主题，保留原生统计图层。下例假定 `d` 有 `group`、`time` 和 `signal` 列，组名已登记。先从设计确定整数刻度 `xt`、`yt`，用命名向量 `shapes` 区分各组。时间点间有连续观测依据时才连线。

只运行 `studio.py --style-out style.json` 时，样式保留字体和版式，绘图限黑白。`figure_colours(s, "Signal")` 返回单组黑色。多组黑白图可用形状、线型或分面区分，无需映射组别到颜色。

未使用名称表时，可在生成样式时用 `--palette` 指定与组数相同的 HEX 列表，按首次出现顺序绑定。若只选了色卡，先查看 `s$card`，用 `figure_colours(s, d$group, swatches = chosen)` 传入自行选好的无名称 HEX 向量。将返回的命名颜色随读数保存。跨轮次遇到组序变化或子集时，改用名称表。已登记的映射不允许被 `swatches` 覆盖。

```r
source("/path/to/skill/scripts/r_style.R")
library(ggplot2)
s <- figure_style("style.json")
inks <- figure_colours(s, d$group)
p <- ggplot(d, aes(time, signal, colour = group, shape = group)) +
  geom_line() + geom_point(size = s$point_pt / .75 / .pt) +
  scale_colour_manual(NULL, values = inks) +
  scale_shape_manual(NULL, values = shapes) +
  scale_x_continuous("Time (s)", breaks = xt) +
  scale_y_continuous("Signal (mV)", breaks = yt) +
  figure_theme(s, angle = 35)
figure_export(p, s, "build", width = 120, height = 70,
              labels = c("Time (s)", "Signal (mV)", xt, yt, names(inks)),
              evidence = list(data = d, channels = as.list(inks)))
```

`figure_theme(s)` 默认水平排列。按实际拥挤程度给出角度。直接标注用 `figure_text(s, aes(label = group), data = ends, role = "label")`，确认对应位置，清除重复图例。图层可覆盖主题，重点检查轴外文字、分面和图例。对误差帽按离散间距或连续轴单位换算实物宽度。自写图使用原色与黑白，保留脚本、源数据、样式、名称表与所用库版本。

Windows 的独立运行环境有时缺少处理器信息，或把中文路径按错误编码传给 R。若有此情况，在项目脚本中导入 `scripts` 下的 `r_plots`，用 `r_plots.run(r_plots.rscript(None), "plot.R", str(r_plots.HERE), project_dir)` 启动本项目已审阅的 R 脚本。`plot.R` 用 `source(file.path(commandArgs(trailingOnly = TRUE)[1], "r_style.R"), encoding = "UTF-8")` 加载样式。兼容设置只作用于该 R 子进程。

在项目根目录运行 `python /path/to/skill/scripts/r_plots.py --custom build --name Fig1`。命令读取 `figure_export` 输出的新目录，整理可编辑层并按预先声明的标签、色卡、嵌字和印刷字号检查。每次重画换空目录。外部库生成的非 ggplot 对象保留原有导出方式，主动设置相同字体与线宽，再审查成图。

## 交付和复查

[Python 入口](../scripts/r_plots.py)保存数据和配置，核验读数文字、色卡、SVG 与 PDF 字符、画幅和字级。[R 入口](../scripts/r_plots.R)按图型调用库，建图前确定标签、测字、记录版本和数值。新图从 8 pt 辅助读数、约 8.5 pt 刻度、9–9.5 pt 轴名起排。彩色图块检查黑白文字对比。按用户指定栏宽重算空间。

- 五个内置入口的 `data/input.csv` 为去掉 UTF-8 BOM 的输入副本。使用名称表时另存 `data/colors.json`。原输入摘要记录在 `code/options.json`。
- 五个内置入口的 `code/` 保存所用 R 模块、入口与检查程序。在输出目录用同一组选项运行 `python code/r_plots.py 图型 data/input.csv --unit "原单位" --out rebuild`，带宽、色表、分档等照原值重传。独立修改 R 代码时保留原件，在副本中运行。只重画底图可在副本根目录执行 `Rscript --vanilla code/r_plots.R 图型`，将覆盖副本底图和记录，须再运行完整版以更新交付件。
- `layers/` 存原始 svglite 和 Cairo 输出。`figures/` 存按绘制次序分组的可编辑 SVG、嵌字 PDF 和 300 dpi PNG。SVG 保留系统字体名称，跨机器传递应提供同款字体的安装说明。
- `lab-notebook/` 存 plan、readings、rules、style、layout 与 print。R 图的样式检查核对完整标签及色卡，复杂几何需对照 readings 与原表单独抽查。位置和颜色之外，检查相邻形状、最小字、最窄流带、数值与行序。流带的白边可能在节点下方穿行，有线穿字提示时须核对叠放顺序和实际笔画。最后运行[精修与校样](finishing.md)，重开 SVG 并检查重导结果。
