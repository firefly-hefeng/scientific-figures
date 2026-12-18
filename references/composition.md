# 组成、总量与相邻转移

[composition.py](../scripts/composition.py) 用同一份计数生成不同读图路径。三个模式均输出 180 mm 宽的单面统计图。需要独立组间的均值、误差或重复观测时，保留相应的统计结构，不能用构成比替代。

| 读者要核对的问题 | 模式 | 精确读数在哪里 |
|---|---|---|
| 总量和内部结构怎样同时改变 | `count` 竖向堆叠 | 上方是各组总量，色段是分类计数，下方同序微条使用各组内的比例。若有段过窄，所有分类计数移到下方，微条仍读比例 |
| 不同分母下，哪类占比更高 | `percent` 100% 横向堆叠 | 每行使用本组分母，右侧保留各类计数和总量。窄段省略内部百分数，可以用右侧数字复算 |
| 同一批对象下一期去了哪里 | `flow` 相邻转移流带与矩阵 | 色带按该段起点着色，高度随转移数线性变化。下方每张矩阵的行是起点、列是终点，数字是计数，粗体是留在原类的数目，微条按行归一化 |

## 输入

在项目副本中准备 UTF-8 CSV，保留原表。列名、状态和组名用本机字体能显示的短标签。阶段按列顺序，各组或状态保持输入顺序。空值、缺列、重复 ID、重复组、负数、非整数、零分母与常见缺失符号会报错。每组计数总和限 1–999999。整数 0 仅表示确实未观察到该类。若失访是研究问题的一部分，先按设计把失访明列为独立状态，不能因追踪中断将对象归到其他类。过滤不完整记录时在图注记录排除数、理由和分母。

1. **互斥分类汇总**　首列名为 `group`，每行一组，其他各列是互斥且覆盖组内全部对象的分类。组分母为该行总和。参见[模拟岩芯颗粒计数](inputs/composition_counts.csv)。只有这类边际汇总时禁止推算相邻转移，多重标签的重叠计数也不能直接求和。
2. **逐个对象的完整轨迹**　首列名为 `id`，每个对象一行且 ID 唯一，其后按时间依次列各阶段状态。各阶段使用一致的状态词表。类别排序按从第一行起逐行从左到右首次出现的顺序。程序不输出对象 ID。
3. **完整轨迹的频数表**　首列名为 `count`，每行是同一个完整状态轨迹的正整数频数，后续列与逐个对象表相同。重复轨迹合并计数。参见[模拟通道的四阶段观测](inputs/composition_paths.csv)。**必须先掌握真实对应关系**。程序只验证格式及转移守恒，不能核实原始匹配是否成立。

## 示例命令

在新的输出目录执行，将技能路径替换为本机安装位置。后两例读取同一份材料，分别回答四个阶段的构成与三次相邻转移。

```sh
python /path/to/skill/scripts/composition.py /path/to/skill/references/inputs/composition_counts.csv --mode count --name C05 --unit Grains --palette Lilac
python /path/to/skill/scripts/composition.py /path/to/skill/references/inputs/composition_paths.csv --mode percent --name C06 --unit Channels --palette Estuary
python /path/to/skill/scripts/composition.py /path/to/skill/references/inputs/composition_paths.csv --mode flow --name C07 --unit Channels --palette Estuary
```

`--unit` 是计数对象名称，默认 `Units`。`--palette` 可选 Estuary、Lilac、Canopy 和 Porcelain。2–5 类默认 Estuary，6 类只用 Porcelain。堆叠支持 2–10 组、2–6 类。流带支持 2–5 个阶段、2–4 类，要求表中有完整轨迹。非零节点过矮或流带低于 0.42 mm 时会提示扩图或另用矩阵，不擅自增厚。若同一时点某类为零，后续该行的条件比例无定义，以短横表示。窄列使用与矩阵左侧对应的序号。

**转移图只表达相邻转移。** 同一节点内的对象会重新汇总，越过节点沿同色追踪无法还原单个对象的全程。交叉处按先大后小顺序覆盖，查数字请看下方矩阵。比例按未舍入数据确定长度，标值按一位小数四舍五入，合计可能与 100% 略异。极小段按原比例显示，读数以计数和分母为准。

## 输出与核对

`figures/` 下为分层 SVG、矢量 PDF 和 300 dpi PNG，`layers/` 存放独立底图和标注。`lab-notebook/` 内的 `*-composition.json` 记录输入与脚本摘要、色卡、组序、类别、分母、计数、来源到目标矩阵和布局参数。图例与数据颜色、文字和路径位置由画前规则检查。核对实际尺寸、灰度和细小色段，重点复算至少一组的分母、一次转移和一个零值。源脚本依赖同级 `waterfall.py` 的矢量标记工具，连同 `studio.py`、`palettes.py`、`style_guard.py` 和 `layout_guard.py` 一起保留。改动后用 `python -B -m unittest discover -s tests -p test_composition.py` 核对真实 SVG 的堆叠几何、转移矩阵及各带宽。
