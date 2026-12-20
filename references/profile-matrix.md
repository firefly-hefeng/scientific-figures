# 多来源同尺度矩阵

同一批对象在多个来源有同单位的有符号读数时，根据读者的问题选择画法。使用 [profile_matrix.py](../scripts/profile_matrix.py) 和同一份[模拟试剂表](inputs/profile.csv)可以比较以下成图。示例提供人为设定的相关系数，只测试制图，不支持统计推断。

| 需要先看什么 | 选项 | 从图上核对 |
|---|---|---|
| 每项在不同来源的实测值、方向和量级 | `--view heat --annotations none` | 单纯比较数值时优先选用。原序逐格标值，真零保留数字，缺测标 ×。省去行最低值框和正向比例栏 |
| 每项在哪个来源最低，有多少来源方向为正 | `--view heat` | 保留行列原序，粗框与粗体标出行内全部最低值。右侧色条长度为正值占已观测项的比例，旁列准确分子和分母 |
| 各来源的方向和量级 | `--view bars` | 每列共用对称横轴，正值柱向右，负值柱向左。查数版把读数放在零线空着的一侧。空心圆表示零，断轴处叉号表示缺测 |
| 哪些对象在来源间的取值相似，哪些跨零 | `--view cluster` | a 同时显示行列树与原始读数的色阶，b 沿同一行序从可用最小值画至最大值，主图用两端实测值标范围，查数版按值域分档填色、两端写准确读数 |
| 如何追到每个站点的个体分布 | `--view atlas` | a、b 使用聚类行序，c 按相同列序、相同中心画出逐项实测点、各列的 n 与中位数。指定行在 a 加粗，在 c 以菱形显示 |

## 数据和命令

CSV 使用 UTF-8。首列写对象短名，后续 2–6 列为同一量纲的数值，含义清楚的列名将直接印在图上。用 3–30 个唯一行名和互异列名，单行纯文本，优先用短英文与编号。每行、每个数值列至少保留一个有效值。空单元格表示缺测，显式 0 表示真零。小数最多三位，整数部分最多四位，保留统一精度。短标签仍须适配毫米版面。

在独立输出目录执行下列命令，将 `/path/to/skill` 替换成实际技能目录。命令行和 Python 的 `render()` 均默认生成主图 `main`。每次选择所需视图，重用名称会覆盖同名输出。

```sh
python /path/to/skill/scripts/profile_matrix.py /path/to/skill/references/inputs/profile.csv --view heat --annotations none --name Readings --unit "Pearson r"
python /path/to/skill/scripts/profile_matrix.py /path/to/skill/references/inputs/profile.csv --view heat    --name D10 --unit "Pearson r"
python /path/to/skill/scripts/profile_matrix.py /path/to/skill/references/inputs/profile.csv --view bars    --name D11 --unit "Pearson r"
python /path/to/skill/scripts/profile_matrix.py /path/to/skill/references/inputs/profile.csv --view cluster --name D12 --unit "Pearson r"
python /path/to/skill/scripts/profile_matrix.py /path/to/skill/references/inputs/profile.csv --view atlas --edition main --focus A09 --name D13 --unit "Pearson r"
python /path/to/skill/scripts/profile_matrix.py /path/to/skill/references/inputs/profile.csv --view atlas --edition main --focus A09 --step 0.3 --name D13Step --unit "Pearson r"
```

- `--annotations none` 仅适用于 `heat`，主图与查数版均保留全部原始读数。按行名、列数、数字和色阶标签的实测宽度从 89 mm 起排，在 `*-matrix.json` 中记录 `width_mm`。按实际画幅检查，避免把单栏图强行拉伸到双栏。仅在需要比较最低值和正向比例时使用带汇总的热图。
- 默认主图用于比较结构。带汇总的热图只给行最低值与真零标数，负值格保留减号或带符号读数。柱列按长度和方向读。小于 0.45 mm 的非零柱补上读数，不拉长柱身。≥4 列且 ≥10 行时，长度不超过 10 mm 的短行名在两端各印一次。聚类图右侧标出范围两端与正值数 / 观测数。用 `--edition detail` 查逐格值与范围端点。主图和查数版分开目录保存。锁定原色时加 `--strict-colors`。
- `--focus` 只用于 atlas，传表内一个真实行名。例中 A09 在 Central 为真零，菱形中心落在零线上。c 包括没有参与聚类的行的已观测值，仅作水平避让，不改变纵坐标。缺测不补点。逐列中位数由各列全部可用值计算，偶数取中间两值的算术平均。若点实在排不开会停止，可用 cluster 单独显示。放入版芯前核对实际高度，行数多时应分页或改选视图。
- `--unit` 默认为 `Value`。标为 `Pearson r` 时拒绝超出 [−1, 1] 的数值。程序从已算好的读数出发，不从原始数据计算系数。若估计精度是主问题，应另给区间和样本量，不宜单交本图。
- `--step` 为正数，零点两侧各三档的边界分别为一步、两步、三步。未给时选择足以容纳全部值的档宽，示例为 0.3。跨图比较应显式固定相同步长。绝对值精确命中边界归入靠零的一档。矩阵负值与正值分侧编码，真零留白并在查数版标值，叉号表示缺测。发散条视图按方向着色，长度编码绝对值。
- 每项最低值和正值比例按已观测项计算，真零进入分母。严禁把不同覆盖下的最低值理解成同等证据。例中 A17 有两个并列最低值 −0.11，正值为 2/4，West 缺测。

## 核对早期样图

下面的查数版命令可核对 C08–C10 的逐格值，以及 C10 的 17 对范围端点。

```sh
python /path/to/skill/scripts/profile_matrix.py /path/to/skill/references/inputs/profile.csv --view heat    --name C08 --unit "Pearson r" --edition detail
python /path/to/skill/scripts/profile_matrix.py /path/to/skill/references/inputs/profile.csv --view bars    --name C09 --unit "Pearson r" --edition detail
python /path/to/skill/scripts/profile_matrix.py /path/to/skill/references/inputs/profile.csv --view cluster --name C10 --unit "Pearson r" --edition detail
```

[旧图 C10](series-gallery.png) 的行名靠近范围表，当前聚类图的行名靠近色块。仅在需要旧位置时，在另一目录中显式传 `edition=None`，核对 `*-matrix.json` 的 `legacy_cluster` 为真。

```python
from pathlib import Path
import sys

root = Path("/path/to/skill")
sys.path.insert(0, str(root / "scripts"))
from profile_matrix import render

render(root / "references/inputs/profile.csv", "C10", "cluster",
       unit="Pearson r", edition=None)
```

## 配色和辨读

先确定零点有明确含义，再设定共同的 `--step`。正负表示量的方向，不代表好坏、显著性或优先级。先核对参考图附带色号。从对应色板取六个原色，用两组三档表示正负两侧。在同等偏差上保持相近的视觉权重。方向不清或有已定语义时可跨卡补足。以上未指定颜色的命令用于检查布局。只有明确需要限制来源时才在 `--palette` 后传单张卡名。

| 选色方式 | `--palette` 中带引号的逗号分隔 HEX 顺序 | `--color-map` 名称表的键 |
|---|---|---|
| 两端 | 最负、最正 | `negative`、`positive` |
| 六档 | 最负至最正，跳过零 | `-3`、`-2`、`-1`、`1`、`2`、`3` |

[名称表](style-check.md#按名称复用项目配色)按键匹配，不依赖 JSON 书写顺序。两种键选一种。默认热图使用六个原色，两侧都要越靠近零越亮。核查每侧由浅至深能否连续辨读。色板不足六色时，优先另选适合的色阶并写明依据。仅需固定两端色生成量化色阶时，显式传入两个端点并加 `--allow-tints`（Python 用 `allow_tints=True`）。此时从近零到远离零分别用 25%、60% 和完整原色，按[白底实色配方](style-check.md)登记。此例外也适用于配对组图 `paired_plate.py` 的定量色阶。图例、范围端点圆点、分档范围条和逐项观测共用分界。深色格的读数与负号反白，真零留白，缺测用叉号。灰度阅读时对照带符号的查数版检查方向。

`bars` 用两端原色区分方向，长度编码量级，可与 `--strict-colors` 同用。严格模式、方向柱和已经给出六档的量表均不接受 `--allow-tints`。记录文件的 `palette`、`strict_colors`、`tints` 和 `inks` 可供重建配色。`inks` 按从负到正的顺序列出两种柱色或六个非零档位，零与缺测的白底另计。

## 聚类与交付检查

双树用完整行上的欧氏距离和平均连接，优化叶序，按原单位比较，不标准化、不插补。要求至少三行完整记录，且每个轴的对象不能全相同。聚类行之间的距离基于所有来源，聚类列之间的距离只用完整的对象。两棵树共享图内距离标尺。缺项行按原始相对次序单列在底部，标为 Partial，不参与任何聚类。时间顺序或预先定义的分组有意义时优先选择前两种视图。

右侧两端表示已观测最小至最大区间，不能当成置信区间或组内频数。查数版浮动条的内部颜色只标经过的数值档位，不表示中间有观测。只有一个观测值时条位用叉号，查数版列出两端读数。多项完全同值时主图画一个圆点，查数版画短竖线。主图中间距小于 1.9 mm 的两端改用竖线避免圆点重叠。图注注明缺测、距离和派生读数的口径。

按[已有依赖](../requirements.txt)运行并保留脚本目录中的同级模块。图宽 180 mm，输出到 `figures/` 的分层 SVG、印刷 PDF 和 300 dpi PNG，独立底图及标注在 `layers/`。核对 `lab-notebook/<name>-matrix.json` 中的表、文件摘要、行列顺序、色阶、树合并记录和已观测分母。索引从 0 开始，行树叶号映射到 `complete` 列表，列树叶号映射到 `sites`。SVG 的 r 与 c 编号对应原始行列。最终重开核对最接近零的条形、并列值、交叉缺测、成对的树叶与色块。灰度下仍可按减号或柱的方向辨正负。逐格量级需要精确判断时同时展示带符号数字的查数版。
