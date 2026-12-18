# 从零比较类别数量和分组水平

[柱图入口](../scripts/bars.py)适合类别总量、时间点上的组间水平、带独立重复点的均值，以及相对共同基准的增减。问“哪类数量多”时先看单柱。问“不同处理下每一类相差多少”时先排并列柱。用户明确要柱图时，优先保留其意图并画出有依据的误差和原始值。

| 读者要找的关系 | 图面处理 | 换图条件 |
|---|---|---|
| 六类中哪个计数最高 | 单色柱从零起，柱端直接标值，保留类别原序 | 比较构成需先核对分母与互斥性 |
| 多组产率如何跨条件变化 | 柱内按系列固定位置，类别放下层标签，处理条件用括线和间距分段 | 连续采样关注走势时保留真实时间间距 |
| 控制组和处理组的均值及波动 | 均值柱上显示独立重复点和明确误差，点只沿类别方向避让 | 同一人的多次观测改追踪配对。分布偏斜、多峰或重复点过密时改画分布 |
| 相对同一基线的增减方向和大小 | 对称的发散横柱，长标签靠左，精确零只标 0 | 可相加且有先后顺序的变动可用[桥式瀑布](../scripts/waterfall.py)。若比较模型区间与零的关系，保留森林图 |

## 复现和转用

下列五份 CSV 均为制图教学模拟，分别用于[单柱](inputs/bars.csv)、[多层分组](inputs/bars_grouped.csv)、[独立重复](inputs/bars_replicates.csv)、[有向横柱](inputs/bars_signed.csv)和[各组样本量不同的均值读数](inputs/uptake.csv)。从新的输出目录执行，替换技能路径。同名输出会覆盖。环境依赖见[复现说明](production.md)。

```sh
python /path/to/skill/scripts/bars.py /path/to/skill/references/inputs/bars.csv --name C01 --unit "Fragments (n)"
python /path/to/skill/scripts/bars.py /path/to/skill/references/inputs/bars_grouped.csv --name C02 --unit "Yield (%)"
python /path/to/skill/scripts/bars.py /path/to/skill/references/inputs/bars_replicates.csv --name C03 --unit "Activity (U/ml)" --error sd
python /path/to/skill/scripts/bars.py /path/to/skill/references/inputs/bars_signed.csv --name C04 --unit "Change (pp)" --horizontal
python /path/to/skill/scripts/bars.py /path/to/skill/references/inputs/uptake.csv --name C14 --unit "Uptake (mg/g)" --error sd --estimate-digits 1 --width 180 --palette Estuary
```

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

**统计约定**　重复值模式用算术均值，每柱对应一个独立样本组。SD 以 n−1 为分母求样本方差再开方。SEM 为 SD 除以 √n。二者均要求各柱至少两个独立单位。相同 n 只在单位旁标一次，不同 n 在每柱下标明。只有汇总值时不推算原始点或误差。汇总柱端数值用最多五位有效数字，原始 CSV 和审计表可查完整值。精确零没有面积，小于 0.55 mm 的非零柱单独提示复查，绝不延长。

**在重复点旁标注均值和误差**　当读者需要直接引用各柱读数时，指定 `--estimate-digits 1`。图例增加空心圆 Sample，均值与误差统一保留一位小数。仅适用于有 `replicate` 的竖柱，须同时指定 `--error sd` 或 `--error sem`。C14 中的 Quartz 标准组有五个独立观测，读数为 44.0 ± 3.2 mg/g，改性组有四个，读数为 54.0 ± 3.7 mg/g。读数和误差线均使用样本标准差。若要表达均值的标准误，改用 `--error sem`。

可选精度为 0–4 位小数。省略 `--estimate-digits` 即保留原先的逐点图。标注放在观测和误差线最外端的上方，负均值向下标。脚本会检查组距和文字宽度。空间不足时可将宽度改为 180 mm 或拆分图面。若非零均值或误差经舍入会显示为零，须增加小数位或先统一换算单位。零均值不画柱面积，零误差不画虚构的端帽，保留全部原始观测。审计表逐柱记录 `n`、未舍入的 `error_radius`、读数 `estimate` 及其定位依据 `estimate_limit` 和 `estimate_y_mm`。

**版面**　`--width 89` 或 `--width 180` 指定毫米栏宽。默认横柱或总数不超过六柱用 89 mm，其他用 180 mm。横柱支持汇总值与 `series`，外层分段和逐点模式用纵柱。可选 `--palette` 为 Estuary、Canopy、Porcelain、Pollen、Garnet、Lilac。默认逐点模式用 Pollen，汇总用 Estuary。一个面最多 36 类、每类四系列，Pollen 上限为三系列。若标签长、点密或实际排不下，分面或改宽度后重试。文字须能被本机 Arial 或 DejaVu Sans 支持。原值非零时允许绝对值 10⁻⁹ 至 10¹²，极端量级应先换单位。

## 检查母版

`bars.py` 复用 [waterfall.py](../scripts/waterfall.py) 的图层、文本测量与标注工具。由 [studio.py](../scripts/studio.py) 输出 `figures/` 中的 SVG、PDF 和 300 dpi PNG，`layers/` 中有底图和文字层。按对象生成的规则与样式、版面报告保存在 `lab-notebook/`。核对同目录下 `<name>-bars.json` 的输入摘要、刻度、系列、原始点及位置。颜色之外还应依靠固定系列顺序、方向及数字核查。重开 SVG 和 PDF，按[精修与打样](finishing.md)复看最小柱、端帽、符号和灰度。测试用例覆盖分组间距、区间定义、独立重复、负值及改动顶点后的拒绝行为。
