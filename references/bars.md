# 从零比较类别数量和分组水平

[柱图入口](../scripts/bars.py)适合类别总量、时间点上的组间水平、带独立重复点的均值，以及相对共同基准的增减。问“哪类数量多”时先看单柱。问“不同处理下每一类相差多少”时先排并列柱。用户明确要柱图时，优先保留其意图并画出有依据的误差和原始值。

| 读者要找的关系 | 图面处理 | 换图条件 |
|---|---|---|
| 六类中哪个计数最高 | 单色柱从零起，保留类别原序，查数版在柱端标值 | 比较构成需先核对分母与互斥性 |
| 多组产率如何跨条件变化 | 柱内按系列固定位置，类别放下层标签，处理条件用括线和间距分段 | 连续采样关注走势时保留真实时间间距 |
| 控制组和处理组的均值及波动 | 均值柱上显示独立重复点和明确误差，点只沿类别方向避让 | 同一人的多次观测改追踪配对。分布偏斜、多峰或重复点过密时改画分布 |
| 相对同一基线的增减方向和大小 | 对称的发散横柱，长标签靠左，精确零只标 0 | 可相加且有先后顺序的变动可用[桥式瀑布](../scripts/waterfall.py)。若比较模型区间与零的关系，保留森林图 |

## 复现和转用

当目的是兼顾均值、试样间变异和逐条核对，先试浅柱、误差线与原色观测点叠加。独立重复表的原始编号可随数据另交。不要默认把全表重复贴在图旁。

下列 CSV 均为制图教学模拟，分别用于[单柱](inputs/bars.csv)、[多层分组](inputs/bars_grouped.csv)、[独立重复](inputs/bars_replicates.csv)、[有向横柱](inputs/bars_signed.csv)、[系列样本量固定](inputs/uptake.csv)和[样本量与方差都变化的吸附量](inputs/sorption.csv)。从新的输出目录执行，替换技能路径。同名输出会覆盖。环境依赖见[复现说明](production.md)。

## 主图与详图

命令行和 Python 的 `render()` 均默认生成主图 `main`。主图优先让读者看到组间比较、观测分布和误差范围。指定 `--edition detail` 保留带描边的柱、逐项汇总读数和空心观测点。两版都从零起柱，使用同一组原始值、顺序、刻度和区间定义。两版均可指定 `--estimate-digits` 精度和 `--strict-colors` 原色约束。

```sh
python /path/to/skill/scripts/bars.py /path/to/skill/references/inputs/sorption.csv --name D01 --unit "Sorption (mg/g)" --error sd --width 180 --edition main
python /path/to/skill/scripts/bars.py /path/to/skill/references/inputs/bars_grouped.csv --name D02 --unit "Yield (%)" --width 180 --edition main
python /path/to/skill/scripts/bars.py /path/to/skill/references/inputs/bars_signed.csv --name D03 --unit "Change (pp)" --horizontal --width 89 --edition main
```

- **独立重复**。主图用较窄的浅色柱、原色实心点和细端帽。有系列名时，图例把点与柱放在同一色块中。若各系列内每柱样本量固定，系列名旁各写一次 n。只要有系列的样本量随类别改变，就在每柱下标明。D01 的 40 个模拟单位分布在 8 柱中，每柱 4–6 个。复现逐柱数值详图时，将 `main` 改为 `detail` 并加 `--estimate-digits 1`。
- **分层比较**。主图缩小同组柱的间距，区段间留白，括线端点对齐首末柱。纵柱保留显式零标记，省略其余汇总端值。需要逐项查数时用详图。已有观测和误差资料始终保留。
- **有方向的变化**。主图用瘦横柱和带符号的端值，在数轴下标短单位。单系列有正负值时使用对称刻度。过长的类别可按词分成两行，不能完整排下时需扩宽、缩短标签或拆面。
- **配色和对比**。先根据比较对象和实际参考，从同一张合适的色板里取少量原色。必要时才补色。没有组别颜色语义时，试原色点叠同源浅柱，保留误差线端帽。常规主图白底上按 40% 原色绘制重复观测柱，汇总柱用 80%，详图用原色。混色为不透明填充，配方保存在规则文件的 `tints`。加 `--strict-colors` 保留版式，仅用所选原色及黑白。深色柱内的点轮廓和误差线反白，柱外保留黑色轮廓和线。按最终尺寸检查最密集的重复点、柱边与端帽。

89 mm 单栏的单系列主图在没有额外估计标签时，四类以上的重复观测柱取组距的四分之三，上限 15 mm。较大的点放不下时，试排半径到 0.8 mm 后先把数据区从 43 mm 加高至 51 mm。逐点避让先沿数值从小到大试排，遇阻时反向再排。主图的点半径从 1 mm 开始，按需试 0.9、0.8、0.72、0.62、0.56 mm。查数版从 0.72 mm 开始。整图与图例共用半径。主图的误差帽全宽取柱宽一半。仍然过密会停止出图，保留原表并考虑展开为[分布图](distribution.md)。无随机抖动，观测的数值坐标不变。

**少量柱的单栏主图**　89 mm 竖图中，类别不超过三类且共 2、3、4 根柱时，柱宽上限分别为 16、15、14 mm。逐柱读数与并列系列需要空间时会收窄。未分段、单系列的两三类柱，左右两端的柱心各向内移至多 2 mm，保留完整横轴和标签间距。横柱、180 mm 图和查数版沿用各自的原布局。

## 准备输入

**最短调用**　准备两列 UTF-8 CSV，在工作目录执行 `python /path/to/skill/scripts/bars.py data.csv --unit "Count"`。输出名默认为 `bars`。

```csv
category,value
A,14
B,0
C,23
```

**字段**　列序任意，使用下列名称。没有提供的列直接省略。按各层级首次出现的顺序绘制，保持各类别系列完整。缺项、空值、非有限值、重复的汇总行均需先处理。显式零保留原位。

| 列名 | 含义和约束 |
|---|---|
| `category,value` | 必填。类别和数值。各柱单位相同，具有可解释的零点，百分数使用 0–100 量纲时应在输入中先换算。脚本不推断分母或比例 |
| `series` | 同一类别内并列比较的系列。单个系列可直接省略 |
| `group` | 将若干类别划入同一水平的外层区段。不同区段可重复类别名称，各区段数据连续排列 |
| `replicate` | 每个独立单位一行，ID 全表唯一。务必核对独立性，不能将技术重复改名充数。带此列时显式指定 `--error sd`、`--error sem` 或 `--error none` |
| `lower,upper` | 已有汇总不确定性时一并提供，要求下界 ≤ 数值 ≤ 上界，单位与数值相同。加 `--interval "95% CI"` 等真实定义。采用实际端点，可非对称。与 `replicate` 互斥 |

**统计约定**　重复值模式用算术均值，每柱对应一个独立样本组。SD 以 n−1 为分母求样本方差再开方。SEM 为 SD 除以 √n。二者均要求各柱至少两个独立单位。详图中全图共用的 n 在单位旁标一次，不同 n 在每柱下标明。只有汇总值时不推算原始点或误差。汇总柱端数值用最多五位有效数字，原始 CSV 和审计表可查完整值。精确零没有面积，小于 0.55 mm 的非零柱单独提示复查，绝不延长。

**在重复点旁标注均值和误差**　当读者需要直接引用各柱读数时，指定 `--estimate-digits 1`。详图图例增加空心圆 Sample，均值与误差统一保留一位小数。仅适用于有 `replicate` 的竖柱，须同时指定 `--error sd` 或 `--error sem`。C14 中的 Quartz 标准组有五个独立观测，读数为 44.0 ± 3.2 mg/g，改性组有四个，读数为 54.0 ± 3.7 mg/g。读数和误差线均使用样本标准差。若要表达均值的标准误，改用 `--error sem`。

可选精度为 0–4 位小数。省略 `--estimate-digits` 即保留原先的逐点图。标注放在观测和误差线最外端的上方，负均值向下标。脚本会检查组距和文字宽度。空间不足时可将宽度改为 180 mm 或拆分图面。若非零均值或误差经舍入会显示为零，须增加小数位或先统一换算单位。零均值不画柱面积，零误差不画虚构的端帽，保留全部原始观测。审计表逐柱记录 `n`、未舍入的 `error_radius`、读数 `estimate` 及其定位依据 `estimate_limit` 和 `estimate_y_mm`。

**版面**　`--width 89` 或 `--width 180` 指定毫米栏宽。省略栏宽时，横柱或总数不超过六柱先用 89 mm。更多柱的主图按系列数和类别数自动收紧画幅，最多 180 mm。逐柱统计标注和查数版的多柱图保留 180 mm。主图同一类内的相邻柱间距约为单柱宽的 9.5%，类别间约 50%，跨分段约 125%，柱宽达到上限或需给文字留位时按实际版面复核。横柱支持汇总值与 `series`，外层分段和逐点模式用纵柱。无系列名时省去单独的 Sample 图例。各柱样本量相等时只列一次，否则按柱列出。一个面最多 36 类、每类四系列。若标签长、点密或实际排不下，分面或改宽度后重试。文字须能被本机 Arial 或 DejaVu Sans 支持。原值非零时允许绝对值 10⁻⁹ 至 10¹²，极端量级应先换单位。

## 核对早期样图

以下 C 系列命令显式选查数版，便于核对[早期样图](series-gallery.png)的 C02 和 C14。对同一数据试画主图时去掉 `--edition detail`，另存到新目录。

```sh
python /path/to/skill/scripts/bars.py /path/to/skill/references/inputs/bars.csv --name C01 --unit "Fragments (n)" --edition detail
python /path/to/skill/scripts/bars.py /path/to/skill/references/inputs/bars_grouped.csv --name C02 --unit "Yield (%)" --edition detail
python /path/to/skill/scripts/bars.py /path/to/skill/references/inputs/bars_replicates.csv --name C03 --unit "Activity (U/ml)" --error sd --edition detail
python /path/to/skill/scripts/bars.py /path/to/skill/references/inputs/bars_signed.csv --name C04 --unit "Change (pp)" --horizontal --edition detail
python /path/to/skill/scripts/bars.py /path/to/skill/references/inputs/uptake.csv --name C14 --unit "Uptake (mg/g)" --error sd --estimate-digits 1 --width 180 --edition detail
```

## 检查母版

**为本图选色**　`--palette` 可接带引号的逗号分隔 HEX 序列，允许跨卡。顺序按系列首次出现的次序。无系列名时可传一种原色统一各柱，也可按类别首次出现的次序逐一指定。仅在需要限定范围时传单张卡名。省略颜色参数的命令用于检查数据和排版，正式出图前应对照参考图选定角色和原色。

**按名称复用颜色**　`--color-map names.json` 采用[项目名称配色表](style-check.md#按名称复用项目配色)。有 `series` 按系列绑定，无系列名按 `category` 绑定。主图原始点保留所选原色。无系列且含负值的汇总柱在没有类别名称表时按方向着色，显式两色顺序为负、正，方向表用 `negative`、`positive`，也可复用[有符号矩阵](profile-matrix.md#配色和辨读)六档的两端。覆盖当前所有类别的名称表优先，数值跨零也保持类别色。使用方向表时，即使筛选后只剩正值，仍沿用正端色。横向端值保留正负号，白底对比充足时沿用该方向的原色，零值用黑。

**单组强调**　例如给 D02 加 `--highlight "Batch B"`，同时用 `--palette` 明确指定背景与重点两种原色，顺序为背景、重点。强调与名称表互斥。主图重点组的观测点保留原色，带点的柱用 80% 原色。若存在多个背景系列，图例与柱体用同一背景原色的不同明度来区分，保持数据顺序。严格原色下多个背景系列须改用每系列独立原色的名称表。

`bars.py` 复用 [waterfall.py](../scripts/waterfall.py) 的图层、文本测量与标注工具。由 [studio.py](../scripts/studio.py) 输出 `figures/` 中的 SVG、PDF 和 300 dpi PNG，`layers/` 中有底图和文字层。按对象生成的规则与样式、版面报告保存在 `lab-notebook/`。核对同目录下 `<name>-bars.json` 的版本 `edition`、输入摘要、刻度、系列、原始点及位置。颜色之外还应依靠固定系列顺序、方向及数字核查。重开 SVG 和 PDF，按[精修与打样](finishing.md)复看最小柱、端帽、符号和灰度。测试用例覆盖分组间距、区间定义、独立重复、负值及改动顶点后的拒绝行为。
