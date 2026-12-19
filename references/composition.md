# 组成、总量与相邻转移

[composition.py](../scripts/composition.py) 用同一份计数生成不同读图路径。三个模式均输出 180 mm 宽的单面统计图。需要独立组间的均值、误差或重复观测时，保留相应的统计结构，不能用构成比替代。

命令行和 Python 的 `render()` 均默认生成主图 `main`。用 `--edition detail` 选明细图。两版读取同一份原表，组序、分类和分母一致。

| 读者要核对的问题 | 主图 main | 明细图 detail |
|---|---|---|
| `count` 总量和内部结构怎样同时改变 | 柱顶标组内总数，色段高度表示分类计数。下方按堆叠顺序列百分数，右侧细条按同一百分比尺度绘制。列窄时只列百分数 | 标出分类计数和组内比例。若有段过窄，所有分类计数移到下方，框内细条仍读组内比例 |
| `percent` 各组中哪类占比更高 | 横条内标百分数。某色段过窄或为零时，全部百分数移到右侧同序表。完整轨迹共享一个 n，独立汇总组即使总量相同也逐行列出 n | 保留各类计数和逐行总量。窄段省略内部百分数，可用右侧数字复算 |
| `flow` 同一批对象下一期去了哪里 | 流带高度表示计数。下方数字与细条也读计数，所有矩阵的细条按全图最大单格计数统一缩放，等长即等量 | 沿用主图的计数标尺，每行另列 Row %。百分数等于该格计数除以该行起点总数。起点总数为零时该比例无定义，以短横表示 |

两版转移图都按该段起点着色。下方矩阵以行为起点、列为终点，粗体对角线是留在原类的数量。随附模拟表中，Ramp 到 Hold 和 Hold 到 Release 的 Laminar 留存数均为 44。两版对应的细条都等长，明细图另标 44/69 和 44/44 对应的 63.8% 和 100%。

## 输入

在项目副本中准备 UTF-8 CSV，保留原表。列名、状态和组名用本机字体能显示的短标签。阶段按列顺序，各组或状态保持输入顺序。空值、缺列、重复 ID、重复组、负数、非整数、零分母与常见缺失符号会报错。每组计数总和限 1–999999。整数 0 仅表示确实未观察到该类。若失访是研究问题的一部分，先按设计把失访明列为独立状态，不能因追踪中断将对象归到其他类。过滤不完整记录时在图注记录排除数、理由和分母。

1. **互斥分类汇总**　首列名为 `group`，每行一组，其他各列是互斥且覆盖组内全部对象的分类。组分母为该行总和。参见[模拟岩芯颗粒计数](inputs/composition_counts.csv)。只有这类边际汇总时禁止推算相邻转移，多重标签的重叠计数也不能直接求和。
2. **逐个对象的完整轨迹**　首列名为 `id`，每个对象一行且 ID 唯一，其后按时间依次列各阶段状态。各阶段使用一致的状态词表。类别排序按从第一行起逐行从左到右首次出现的顺序。程序不输出对象 ID。
3. **完整轨迹的频数表**　首列名为 `count`，每行是同一个完整状态轨迹的正整数频数，后续列与逐个对象表相同。重复轨迹合并计数。参见[模拟通道的四阶段观测](inputs/composition_paths.csv)。**必须先掌握真实对应关系**。程序只验证格式及转移守恒，不能核实原始匹配是否成立。

## 示例命令

在新的输出目录执行，将技能路径替换为本机安装位置。后两例读取同一份材料，分别回答四个阶段的构成与三次相邻转移。

```sh
python -B /path/to/skill/scripts/composition.py /path/to/skill/references/inputs/composition_counts.csv --mode count --name D07 --unit Grains --palette Lilac --edition main
python -B /path/to/skill/scripts/composition.py /path/to/skill/references/inputs/composition_paths.csv --mode percent --name D08 --unit Channels --palette Estuary --edition main
python -B /path/to/skill/scripts/composition.py /path/to/skill/references/inputs/composition_paths.csv --mode flow --name D09 --unit Channels --palette Estuary --edition main
```

切换版本或试色前换一个输出目录或 `--name`，避免覆盖已改过的图。`--unit` 是计数对象名称，默认 `Units`。不使用名称配色表时 `--palette` 可选 Estuary、Lilac、Canopy 和 Porcelain。2–5 类默认 Estuary，6 类只用 Porcelain。主图的百分比色段和图例统一用 80% 原色加白底。转移图用 60% 原色绘流带，节点保留原色。Lilac 计数主图的第 1、3 类在原色下与相邻类灰度接近，堆叠段和图例分别使用 60%、40% 原色，短比例条仍用原色。固定层序与下表行序，灰度下按文字复核。计数图分隔线用 40% 黑色，细条以 25% 同类色铺满 100% 长度作参照。所有混色固定为不透明色并在绘制前登记。加 `--strict-colors` 限于原卡和黑白，此时计数图保留比例细条并移除浅色底轨。明细图沿用原色。

堆叠支持 2–10 组、2–6 类。流带支持 2–5 个阶段、2–4 类，要求表中有完整轨迹。非零节点过矮或流带低于 0.42 mm 时会提示扩图或另用矩阵，不擅自增厚。窄列使用与矩阵左侧对应的序号。

**转移图只表达相邻转移。** 同一节点内的对象会重新汇总，越过节点沿同色追踪无法还原单个对象的全程。交叉处按先大后小顺序覆盖，查数字请看下方矩阵。比例按未舍入数据确定长度，标值按一位小数四舍五入，合计可能与 100% 略异。极小段按原比例显示，读数以计数和分母为准。

## 跨图对照颜色

如果图组包含流向图，首次拟定颜色时用 `palettes.py --flow` 同时比较节点与流带，必要时加 `--cvd`。同一状态在占比、计数、流图复现时，为全集生成一份[配色表](style-check.md#按名称复用项目配色)，每次传 `--color-map states.json`。可使用任一张有足够原色的卡，状态按名称匹配，灰度下仍按文字和行序核对。计数主图的堆叠和键使用映射原色，细条共用最浅类别色的 25% 浅色底轨。转移带继承来源的颜色，跨过节点后只对应新一段的来源。百分比和流带仍使用各自的浅色比例，严格模式不派生浅色。内嵌计数或百分比按实际底色切换黑白字，移出色块后仍为黑字。

## 核对早期样图

[六张样图](series-gallery.png)中 C05 的分类计数与比例可用明细版复核。C06 同理。

```sh
python -B /path/to/skill/scripts/composition.py /path/to/skill/references/inputs/composition_counts.csv --mode count --name C05 --unit Grains --palette Lilac --edition detail
python -B /path/to/skill/scripts/composition.py /path/to/skill/references/inputs/composition_paths.csv --mode percent --name C06 --unit Channels --palette Estuary --edition detail
```

**C07 的细条按行内百分比缩放。** 早期图中的矩阵数字是计数，带框细条是条件比例。同为 44 的两格在旧图上条长不同。仅在复核这一版时用下列 Python 代码显式传 `edition=None`，核对记录中的 `legacy_flow` 应为真。当前命令行的两种版式都按计数缩放。

```python
from pathlib import Path
import sys

root = Path("/path/to/skill")
sys.path.insert(0, str(root / "scripts"))
from composition import render

render(root / "references/inputs/composition_paths.csv", "C07", "flow",
       unit="Channels", palette="Estuary", edition=None)
```

## 输出与核对

`figures/` 下为分层 SVG、矢量 PDF 和 300 dpi PNG，`layers/` 存放独立底图和标注。`lab-notebook/` 内的 `*-composition.json` 记录输入与脚本摘要、版本、色卡和混色配方、组序、类别、分母、计数、来源到目标矩阵和布局参数。图例与数据颜色、文字和路径位置由画前规则检查。核对实际尺寸、灰度和细小色段，重点复算至少一组的分母、一次转移和一个零值。源脚本依赖同级 `waterfall.py` 的矢量标记工具，连同 `studio.py`、`palettes.py`、`style_guard.py` 和 `layout_guard.py` 一起保留。改动后用 `python -B -m unittest discover -s tests -p test_composition.py` 核对真实 SVG 的堆叠几何、转移矩阵及各带宽。
